"""
Stock Price Sync Collector
===========================

Periodically fetches live stock prices and updates the ``stocks``
table in PostgreSQL so that backend API endpoints
(``/stocks/{symbol}/quote``, market overview, gainers/losers, etc.)
return fresh data instead of stale seed values.

This bridges the gap between:
  - Real-time price sources (KIS, LS, Naver)
  - ``stocks`` DB table  (source of truth for cached price display)

Runs as a scheduled task inside the Crawler service via APScheduler.

Fallback Chain:
  1. **KIS direct** (full OHLCV data via ``inquire_price``)
  2. **PriceProvider** (KIS -> LS -> Naver, current_price only)

When KIS direct fails for a symbol, PriceProvider picks up the slack
using its three-tier fallback (KIS -> LS -> Naver).  This ensures
prices are always updated even when KIS API is down.

Features:
  - Batch-updates all existing stocks in DB
  - Three-tier fallback via PriceProvider when KIS direct fails
  - Respects KIS API rate limits (0.5s per call for virtual trading)
  - Graceful error handling per-symbol (one failure ≠ all fail)
  - Market hours awareness (skips outside 09:00-15:30 KST weekdays)
"""
from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Tuple

from shared.clients.price_provider import PriceProvider
from shared.core.logger import get_logger
from shared.core.timezone import KST as _KST
from shared.database.sync_session import DatabaseConnectionManager

logger = get_logger(__name__)


def _is_market_hours() -> bool:
    """Check if Korean stock market is currently open (weekday 09:00-15:30 KST)."""
    now_kst = datetime.now(_KST)
    # Weekday check: Mon=0 .. Fri=4
    if now_kst.weekday() > 4:
        return False
    market_open = now_kst.replace(hour=9, minute=0, second=0, microsecond=0)
    market_close = now_kst.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now_kst <= market_close


def _is_extended_market_hours() -> bool:
    """Check if within extended trading window (weekday 08:00-20:00 KST).

    Covers regular market (09:00-15:30), pre-market (08:00-09:00),
    after-hours (15:40-18:00), and NXT night trading (up to 20:00).
    Outside this window (20:00-08:00 and weekends), stock price sync
    is skipped entirely since no trading occurs.
    """
    now_kst = datetime.now(_KST)
    if now_kst.weekday() > 4:
        return False
    ext_open = now_kst.replace(hour=8, minute=0, second=0, microsecond=0)
    ext_close = now_kst.replace(hour=20, minute=0, second=0, microsecond=0)
    return ext_open <= now_kst <= ext_close


def _init_kis_auth() -> bool:
    """Initialize KIS API auth if not already done. Returns True if auth OK."""
    try:
        from shared.clients.kis.functions import kis_auth as ka

        # Check if token is already valid
        try:
            token = ka.getTREnv().my_token
            if token:
                return True
        except AttributeError:
            pass

        # Authenticate
        kis_mode = os.getenv("KIS_MODE", os.getenv("KIS_IS_REAL", "local"))
        # Backward compat: accept legacy bool values
        if kis_mode.lower() in ("true", "1", "yes"):
            kis_mode = "real"
        elif kis_mode.lower() in ("false", "0", "no"):
            kis_mode = "paper"
        svr = "prod" if kis_mode == "real" else "vps"
        ka.auth(svr=svr)
        logger.info("KIS auth OK (svr=%s)", svr)
        return True
    except Exception as exc:
        logger.warning("KIS auth failed -- will rely on PriceProvider fallback: %s", exc)
        return False


def _fetch_symbol_price(symbol: str) -> Optional[dict]:
    """
    Fetch current price data for a single symbol from KIS API.

    Returns dict with price fields or None on failure.
    """
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        env_dv = "demo" if ka.isPaperTrading() else "real"

        df = dsf.inquire_price(
            env_dv=env_dv,
            fid_cond_mrkt_div_code="J",
            fid_input_iscd=symbol,
        )

        if df is None or df.empty:
            logger.warning("inquire_price returned empty for %s", symbol)
            return None

        row = df.iloc[0]

        def _safe_decimal(val, default="0"):
            """Convert KIS field to decimal-safe string."""
            s = str(val).replace(",", "").strip()
            return s if s and s != "nan" else default

        return {
            "current_price": _safe_decimal(row.get("stck_prpr")),
            "open_price": _safe_decimal(row.get("stck_oprc")),
            "high_price": _safe_decimal(row.get("stck_hgpr")),
            "low_price": _safe_decimal(row.get("stck_lwpr")),
            "previous_close": _safe_decimal(row.get("stck_sdpr")),
            "volume": _safe_decimal(row.get("acml_vol"), "0"),
        }
    except Exception as exc:
        logger.warning("KIS direct price fetch failed for %s: %s", symbol, exc)
        return None


# ------------------------------------------------------------------ #
# DB helpers (sync -- called from thread or sync context)
# ------------------------------------------------------------------ #

def _get_tradable_symbols() -> List[str]:
    """Fetch all tradable stock symbols from the DB."""
    db = DatabaseConnectionManager()
    try:
        conn = db.connect()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT symbol FROM stocks WHERE stock_type != 'INDEX' AND is_tradable = true AND symbol ~ '^[0-9]{6}$'"
        )
        return [row[0] for row in cursor.fetchall()]
    finally:
        db.close()


def _update_stock_full(symbol: str, data: dict, conn=None) -> bool:
    """Update stocks table with full OHLCV + volume data (KIS direct).

    Args:
        conn: Optional existing psycopg2 connection to reuse.
    """
    own_conn = conn is None
    db = None
    try:
        if own_conn:
            db = DatabaseConnectionManager()
            conn = db.connect()
        cursor = conn.cursor()

        # Calculate average_volume from market_data (20-day SMA)
        cursor.execute(
            """
            SELECT AVG(volume) FROM (
                SELECT volume FROM market_data
                WHERE symbol = %(symbol)s AND timeframe = '1d' AND volume > 0
                ORDER BY timestamp DESC
                LIMIT 20
            ) sub
            """,
            {"symbol": symbol},
        )
        avg_vol_row = cursor.fetchone()
        avg_vol = int(avg_vol_row[0]) if avg_vol_row and avg_vol_row[0] else None

        cursor.execute(
            """
            UPDATE stocks
            SET current_price = %(current_price)s,
                open_price    = %(open_price)s,
                high_price    = %(high_price)s,
                low_price     = %(low_price)s,
                previous_close= %(previous_close)s,
                close_price   = %(current_price)s,
                volume        = %(volume)s,
                average_volume= COALESCE(%(avg_vol)s, average_volume),
                last_updated  = NOW()
            WHERE symbol = %(symbol)s
            """,
            {**data, "symbol": symbol, "avg_vol": avg_vol},
        )
        conn.commit()
        logger.debug("Updated %s (full): price=%s vol=%s", symbol, data["current_price"], data["volume"])
        return True
    except Exception as exc:
        if conn and not conn.closed:
            conn.rollback()
        logger.error("DB update (full) failed for %s: %s", symbol, exc)
        return False
    finally:
        if own_conn and db:
            db.close()


def _update_stock_price_only(symbol: str, price: float, source: str, conn=None) -> bool:
    """Update stocks table with current_price and today's OHLCV from market_data (PriceProvider fallback).

    Args:
        conn: Optional existing psycopg2 connection to reuse.
    """
    own_conn = conn is None
    db = None
    try:
        if own_conn:
            db = DatabaseConnectionManager()
            conn = db.connect()
        cursor = conn.cursor()

        # Try to fetch today's OHLCV from market_data table
        cursor.execute(
            """
            SELECT open, high, low, close, volume
            FROM market_data
            WHERE symbol = %(symbol)s AND timeframe = '1d'
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            {"symbol": symbol},
        )
        row = cursor.fetchone()

        if row:
            cursor.execute(
                """
                UPDATE stocks
                SET current_price = %(price)s,
                    open_price    = %(open)s,
                    high_price    = %(high)s,
                    low_price     = %(low)s,
                    close_price   = %(price)s,
                    volume        = %(volume)s,
                    last_updated  = NOW()
                WHERE symbol = %(symbol)s
                """,
                {
                    "price": str(price),
                    "open": str(row[0]),
                    "high": str(row[1]),
                    "low": str(row[2]),
                    "volume": str(row[4]),
                    "symbol": symbol,
                },
            )
        else:
            cursor.execute(
                """
                UPDATE stocks
                SET current_price = %(price)s,
                    close_price   = %(price)s,
                    last_updated  = NOW()
                WHERE symbol = %(symbol)s
                """,
                {"price": str(price), "symbol": symbol},
            )

        conn.commit()
        logger.debug("Updated %s (price-only via %s): price=%.0f ohlcv=%s", symbol, source, price, "yes" if row else "no")
        return True
    except Exception as exc:
        if conn and not conn.closed:
            conn.rollback()
        logger.error("DB update (price-only) failed for %s: %s", symbol, exc)
        return False
    finally:
        if own_conn and db:
            db.close()


# ------------------------------------------------------------------ #
# Main entry point -- now async with PriceProvider fallback
# ------------------------------------------------------------------ #

async def sync_stock_prices() -> Tuple[int, int]:
    """
    Main entry point -- fetch stock prices and update DB.

    Two-pass approach:
      1. Try KIS direct (full OHLCV) for every symbol
      2. For any symbols that failed, fall back to PriceProvider
         (KIS -> LS -> Naver chain) for at least current_price

    Returns:
        (updated_count, error_count)
    """
    logger.info("=== Stock Price Sync started ===")

    # Skip entirely outside extended market hours — prices don't change
    # when market is closed, so there's no point hammering KIS API.
    if not _is_extended_market_hours():
        logger.info("=== Stock Price Sync skipped (outside market hours) ===")
        return (0, 0)

    in_market = _is_market_hours()

    # 1. Try KIS auth only during market hours
    kis_ok = False
    if in_market:
        kis_ok = await asyncio.to_thread(_init_kis_auth)

    # 2. Get all tradable symbols from DB
    symbols = await asyncio.to_thread(_get_tradable_symbols)
    logger.info("Found %d tradable stocks in DB", len(symbols))

    if not symbols:
        logger.warning("No tradable stocks found in DB -- nothing to sync")
        return (0, 0)

    # 3. Pass 1 -- KIS direct (full OHLCV data)
    updated = 0
    failed_symbols: List[str] = []

    if kis_ok:
        # Use a shared DB connection for the entire KIS pass
        db = DatabaseConnectionManager()
        shared_conn = await asyncio.to_thread(db.connect)
        try:
            for symbol in symbols:
                data = await asyncio.to_thread(_fetch_symbol_price, symbol)
                if data is not None:
                    ok = await asyncio.to_thread(_update_stock_full, symbol, data, shared_conn)
                    if ok:
                        updated += 1
                    else:
                        failed_symbols.append(symbol)
                else:
                    failed_symbols.append(symbol)
                # Rate limit: enforce minimum interval between KIS API calls
                await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            logger.warning("Stock price sync cancelled during KIS direct pass (%d/%d done)", updated, len(symbols))
            raise
        finally:
            await asyncio.to_thread(db.close)
    else:
        # KIS auth failed entirely -- all symbols need fallback
        failed_symbols = list(symbols)

    # 4. Pass 2 -- PriceProvider fallback for failed symbols
    fallback_updated = 0
    errors = 0

    if failed_symbols:
        logger.info(
            "KIS direct failed for %d symbol(s) -- trying PriceProvider fallback (LS/Naver)",
            len(failed_symbols),
        )
        provider = PriceProvider(max_staleness_sec=300.0)
        # Use a shared DB connection for the fallback pass
        fb_db = DatabaseConnectionManager()
        fb_conn = await asyncio.to_thread(fb_db.connect)
        try:
            for symbol in failed_symbols:
                result = await provider.get_price(symbol)
                if result is not None:
                    ok = await asyncio.to_thread(
                        _update_stock_price_only, symbol, result.price, result.source.value, fb_conn,
                    )
                    if ok:
                        fallback_updated += 1
                    else:
                        errors += 1
                else:
                    errors += 1
                # Small delay between provider calls
                await asyncio.sleep(0.3)
        finally:
            await provider.close()
            await asyncio.to_thread(fb_db.close)

    total_updated = updated + fallback_updated

    logger.info(
        "=== Stock Price Sync complete: %d updated (%d KIS direct, %d fallback), %d errors (of %d total) ===",
        total_updated, updated, fallback_updated, errors, len(symbols),
    )
    return (total_updated, errors)


# ------------------------------------------------------------------ #
# Index Price Sync (KOSPI / KOSDAQ)
# ------------------------------------------------------------------ #

# Mapping: DB symbol -> yfinance ticker
_INDEX_SYMBOLS = {
    "KOSPI": "^KS11",   # KOSPI (코스피)
    "KOSDAQ": "^KQ11",   # KOSDAQ (코스닥)
    "KS200": "^KS200",   # KOSPI 200
}

# Naver index code mapping
_NAVER_INDEX_CODES = {
    "KOSPI": "KOSPI",
    "KOSDAQ": "KOSDAQ",
    "KS200": "KPI200",
}

# yfinance rate limit cooldown: skip yfinance if recently 429'd
_yfinance_cooldown_until: float = 0.0
_YFINANCE_COOLDOWN_SECS = 600  # 10 minutes after 429


def _fetch_index_price_yfinance(yahoo_symbol: str) -> Optional[dict]:
    """Fetch index price from Yahoo Finance (yfinance)."""
    import time as _time
    global _yfinance_cooldown_until

    # Skip yfinance while in cooldown (rate limited)
    if _time.time() < _yfinance_cooldown_until:
        logger.debug("yfinance in cooldown, skipping %s", yahoo_symbol)
        return None

    try:
        import yfinance as yf

        ticker = yf.Ticker(yahoo_symbol)
        info = ticker.info

        price = info.get("regularMarketPrice") or info.get("currentPrice")
        if price is None:
            logger.warning("yfinance returned no price for %s", yahoo_symbol)
            return None

        prev_close = info.get("regularMarketPreviousClose") or info.get("previousClose")

        return {
            "current_price": str(price),
            "open_price": str(info.get("regularMarketOpen") or info.get("open") or price),
            "high_price": str(info.get("regularMarketDayHigh") or info.get("dayHigh") or price),
            "low_price": str(info.get("regularMarketDayLow") or info.get("dayLow") or price),
            "previous_close": str(prev_close or price),
            "volume": str(info.get("regularMarketVolume") or info.get("volume") or 0),
        }
    except Exception as exc:
        exc_str = str(exc)
        if "Too Many Requests" in exc_str or "429" in exc_str:
            _yfinance_cooldown_until = _time.time() + _YFINANCE_COOLDOWN_SECS
            logger.warning(
                "yfinance rate limited for %s — cooling down %ds, using Naver fallback",
                yahoo_symbol, _YFINANCE_COOLDOWN_SECS,
            )
        else:
            logger.warning("yfinance fetch failed for %s: %s", yahoo_symbol, exc)
        return None


def _fetch_index_price_naver(symbol: str) -> Optional[dict]:
    """
    Fallback: scrape KOSPI/KOSDAQ from Naver Finance sise page.
    Works even when yfinance is down.
    """
    import urllib.request
    import re as _re

    naver_code = _NAVER_INDEX_CODES.get(symbol)
    if not naver_code:
        return None

    url = f"https://finance.naver.com/sise/sise_index.naver?code={naver_code}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("euc-kr", errors="replace")

        # Extract current price from <em id="now_value">
        # Use DOTALL for pages where newlines appear between tag and content (e.g. KPI200)
        m = _re.search(r'id="now_value"[^>]*>([\d,\.]+)', html) or \
            _re.search(r'now_value.*?>([\d,\.]+)', html, _re.DOTALL)
        if not m:
            logger.warning("Naver index scrape: could not find price for %s", symbol)
            return None

        price_str = m.group(1).replace(",", "")
        return {
            "current_price": price_str,
            "open_price": price_str,
            "high_price": price_str,
            "low_price": price_str,
            "previous_close": price_str,
            "volume": "0",
        }
    except Exception as exc:
        logger.warning("Naver index scrape failed for %s: %s", symbol, exc)
        return None


async def sync_index_prices() -> Tuple[int, int]:
    """
    Fetch KOSPI / KOSDAQ index prices and update the stocks table.

    Uses yfinance as primary source with Naver Finance scrape as fallback.
    Runs independently of the stock price sync (no market-hours gate so
    the latest close is always available).

    Returns:
        (updated_count, error_count)
    """
    logger.info("=== Index Price Sync started ===")
    updated = 0
    errors = 0

    # Outside extended market hours, use Naver only (avoid yfinance rate limits)
    prefer_naver = not _is_extended_market_hours()

    for db_symbol, yahoo_symbol in _INDEX_SYMBOLS.items():
        data = None

        if not prefer_naver:
            # Try yfinance first during market hours
            data = await asyncio.to_thread(_fetch_index_price_yfinance, yahoo_symbol)

        # Fallback to Naver scrape
        if data is None:
            if not prefer_naver:
                logger.info("yfinance failed for %s -- trying Naver fallback", db_symbol)
            data = await asyncio.to_thread(_fetch_index_price_naver, db_symbol)

        if data is not None:
            ok = await asyncio.to_thread(_update_stock_full, db_symbol, data)
            if ok:
                updated += 1
                logger.info(
                    "Index %s updated: price=%s",
                    db_symbol, data["current_price"],
                )
            else:
                errors += 1
        else:
            errors += 1
            logger.error("All sources failed for index %s", db_symbol)

    logger.info(
        "=== Index Price Sync complete: %d updated, %d errors ===",
        updated, errors,
    )
    return (updated, errors)
