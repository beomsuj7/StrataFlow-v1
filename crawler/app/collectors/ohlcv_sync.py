"""
OHLCV (Daily Candle) Sync Collector
=====================================

Fetches historical daily OHLCV candles from KIS API and stores them
in the ``market_data`` table so that backend services
(technical indicators -- SMA-5/20/60, 52-week high/low, etc.)
can compute from **real** data instead of returning NULL.

Data Flow:
  KIS OpenAPI ``inquire_daily_price``  ->  ``market_data`` DB table
                                              ↕
  Backend ``get_indicators_raw_prices()`` reads ``market_data``
  Backend ``get_quote()``               reads 52-week high/low

Design:
  - Fetches last 30 trading-day candles per symbol (KIS API limit)
  - Uses UPSERT (ON CONFLICT DO UPDATE) on unique
    ``(symbol, timeframe, timestamp)`` index
  - Runs once on startup (seed historical data) + daily after market close
  - Shares KIS auth initialisation with ``stock_price_sync``

Runs as a scheduled task inside the Crawler service via APScheduler.
"""
from __future__ import annotations

import os
import re
import time
from datetime import datetime, timezone, timedelta
from typing import List, Tuple, Optional, Dict, Any

import httpx

from shared.core.logger import get_logger
from shared.core.timezone import KST as _KST
from shared.database.sync_session import DatabaseConnectionManager

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# KIS Auth
# ---------------------------------------------------------------------------

_kis_auth_ok: bool = False


def _init_kis_auth() -> bool:
    """Initialise sync KIS auth session (reuses global token)."""
    global _kis_auth_ok
    if _kis_auth_ok:
        return True

    try:
        from shared.clients.kis.functions import kis_auth as ka

        kis_mode = os.getenv("KIS_MODE", os.getenv("KIS_IS_REAL", "local"))
        if kis_mode.lower() in ("true", "1", "yes"):
            kis_mode = "real"
        elif kis_mode.lower() in ("false", "0", "no"):
            kis_mode = "paper"
        svr = "prod" if kis_mode == "real" else "vps"
        ka.auth(svr=svr)
        _kis_auth_ok = True
        logger.info("KIS auth (OHLCV sync) OK -- server=%s", svr)
        return True
    except Exception as exc:
        logger.error("KIS auth failed for OHLCV sync: %s", exc)
        return False


# ---------------------------------------------------------------------------
# Fetch helpers
# ---------------------------------------------------------------------------


def _fetch_daily_candles(symbol: str, period: str = "D", max_retries: int = 3) -> Optional[List[Dict[str, Any]]]:
    """
    Fetch the last 30 candles for *symbol* via KIS ``inquire_daily_price``.

    Args:
        symbol: 6-digit stock code
        period: "D" (daily), "W" (weekly), "M" (monthly)
        max_retries: Number of retry attempts on transient errors

    Returns a list of dicts with keys:
        date, open, high, low, close, volume
    or ``None`` on failure.
    """
    import time as _time

    from shared.clients.kis.functions import domestic_stock_functions as dsf

    kis_mode = os.getenv("KIS_MODE", os.getenv("KIS_IS_REAL", "local"))
    if kis_mode.lower() in ("true", "1", "yes"):
        kis_mode = "real"
    elif kis_mode.lower() in ("false", "0", "no"):
        kis_mode = "paper"
    env_dv = "real" if kis_mode == "real" else "demo"

    last_exc = None
    for attempt in range(max_retries):
        try:
            df = dsf.inquire_daily_price(
                env_dv=env_dv,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
                fid_period_div_code=period,
                fid_org_adj_prc="1",       # 수정주가 반영
            )

            if df is None or df.empty:
                logger.warning("No daily candle data returned for %s", symbol)
                return None

            candles: List[Dict[str, Any]] = []
            for _, row in df.iterrows():
                date_str = str(row.get("stck_bsop_date", "")).strip()
                if not date_str or len(date_str) != 8:
                    continue

                def _safe(val, default="0"):
                    s = str(val).strip() if val is not None else default
                    return s if s and s != "nan" else default

                candles.append({
                    "date": date_str,        # "YYYYMMDD"
                    "open": _safe(row.get("stck_oprc")),
                    "high": _safe(row.get("stck_hgpr")),
                    "low": _safe(row.get("stck_lwpr")),
                    "close": _safe(row.get("stck_clpr")),
                    "volume": _safe(row.get("acml_vol"), "0"),
                })

            logger.debug("Fetched %d candles for %s", len(candles), symbol)
            return candles if candles else None

        except (ConnectionError, TimeoutError, OSError) as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                wait = 2 ** attempt * 2
                logger.debug("Daily candle fetch retry %d/%d for %s in %ds: %s",
                             attempt + 1, max_retries, symbol, wait, exc)
                _time.sleep(wait)
                continue
        except Exception as exc:
            logger.warning("Daily candle fetch failed for %s: %s", symbol, exc)
            return None

    logger.warning("Daily candle fetch failed for %s after %d retries: %s",
                   symbol, max_retries, last_exc)
    return None


# ---------------------------------------------------------------------------
# Naver Finance OHLCV Fallback
# ---------------------------------------------------------------------------

_NAVER_SISE_URL = "https://fchart.stock.naver.com/siseJson.nhn"
_NAVER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
_NAVER_ROW_RE = re.compile(
    r'\["(\d{8})",\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)'
)


# Naver timeframe mapping: KIS period code -> Naver timeframe param
_NAVER_TF_MAP = {"D": "day", "W": "week", "M": "month"}


def _fetch_naver_candles(
    symbol: str, days: int = 365, period: str = "D"
) -> Optional[List[Dict[str, Any]]]:
    """
    Fetch OHLCV candles from Naver Finance chart API (no auth needed).

    Args:
        symbol: stock code (e.g. '005930')
        days: number of calendar days to look back (default 365)
        period: 'D' (daily), 'W' (weekly), 'M' (monthly)

    Returns list of dicts with keys: date, open, high, low, close, volume.
    """
    end_dt = datetime.now(_KST)
    start_dt = end_dt - timedelta(days=days)
    naver_tf = _NAVER_TF_MAP.get(period, "day")
    params = {
        "symbol": symbol,
        "requestType": "1",
        "startTime": start_dt.strftime("%Y%m%d"),
        "endTime": end_dt.strftime("%Y%m%d"),
        "timeframe": naver_tf,
    }
    try:
        r = httpx.get(
            _NAVER_SISE_URL,
            params=params,
            timeout=10.0,
            headers={"User-Agent": _NAVER_UA},
        )
        r.raise_for_status()

        candles: List[Dict[str, Any]] = []
        for m in _NAVER_ROW_RE.finditer(r.text):
            candles.append({
                "date": m.group(1),
                "open": m.group(2),
                "high": m.group(3),
                "low": m.group(4),
                "close": m.group(5),
                "volume": m.group(6),
            })

        if candles:
            logger.debug("Naver: fetched %d candles for %s", len(candles), symbol)
            return candles
        return None
    except Exception as exc:
        logger.warning("Naver candle fetch failed for %s: %s", symbol, exc)
        return None


# ---------------------------------------------------------------------------
# LS Securities OHLCV Fallback (t8410 daily/weekly/monthly chart)
# ---------------------------------------------------------------------------

_LS_GUBUN_MAP = {"D": "2", "W": "3", "M": "4"}


def _fetch_ls_candles(
    symbol: str, period: str = "D", max_pages: int = 5
) -> Optional[List[Dict[str, Any]]]:
    """
    Fetch OHLCV candles from LS Securities t8410 API (sync wrapper).

    Args:
        symbol: 6-digit stock code
        period: "D" (daily), "W" (weekly), "M" (monthly)
        max_pages: Maximum continuation pages (each up to 2000 records)

    Returns list of dicts with keys: date, open, high, low, close, volume.
    """
    import asyncio

    async def _inner():
        try:
            from shared.clients.ls.client import get_ls_client
            from shared.clients.ls.functions.stock_chart import t8410_stock_chart

            ls = await get_ls_client()
            gubun = _LS_GUBUN_MAP.get(period, "2")

            all_candles: List[Dict[str, Any]] = []
            cts_date = ""

            for _ in range(max_pages):
                result = await t8410_stock_chart(
                    ls,
                    shcode=symbol,
                    gubun=gubun,
                    qrycnt=2000,
                    sdate="",
                    edate="99999999",
                    cts_date=cts_date,
                    sujung="Y",
                )

                records = result.get("t8410OutBlock1", [])
                if isinstance(records, dict):
                    records = [records]
                if not records:
                    break

                for rec in records:
                    date_str = str(rec.get("date", "")).strip()
                    if not date_str or len(date_str) != 8:
                        continue
                    all_candles.append({
                        "date": date_str,
                        "open": str(rec.get("open", "0")),
                        "high": str(rec.get("high", "0")),
                        "low": str(rec.get("low", "0")),
                        "close": str(rec.get("close", "0")),
                        "volume": str(rec.get("jdiff_vol", "0")),
                    })

                out_block = result.get("t8410OutBlock", {})
                next_cts = str(out_block.get("cts_date", "")).strip()
                if not next_cts or next_cts == cts_date:
                    break
                cts_date = next_cts

            if all_candles:
                logger.debug("LS t8410: fetched %d %s candles for %s", len(all_candles), period, symbol)
                return all_candles
            return None
        except Exception as exc:
            logger.warning("LS candle fetch failed for %s: %s", symbol, exc)
            return None

    try:
        # When called from asyncio.to_thread, there is no running event loop
        # in the worker thread. Using asyncio.run() is safe here because it
        # creates a fresh temporary loop scoped to this call.
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # Running inside an async context — spawn a new thread
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(asyncio.run, _inner())
                return future.result(timeout=30)
        else:
            # No running loop (e.g. called from asyncio.to_thread worker)
            return asyncio.run(_inner())
    except Exception as exc:
        logger.warning("LS candle async wrapper failed for %s: %s", symbol, exc)
        return None


# ---------------------------------------------------------------------------
# Fix stale previous_close
# ---------------------------------------------------------------------------


def _fix_previous_close(cursor, conn) -> None:
    """
    Update stocks.previous_close from the second-most-recent daily candle
    in market_data. This corrects stale previous_close values when KIS API
    is unable to update them directly.
    """
    try:
        cursor.execute("""
            WITH ranked AS (
                SELECT symbol, close,
                       ROW_NUMBER() OVER (
                           PARTITION BY symbol ORDER BY timestamp DESC
                       ) AS rn
                FROM market_data
                WHERE timeframe = '1d'
            )
            UPDATE stocks s
            SET previous_close = r.close
            FROM ranked r
            WHERE r.symbol = s.symbol
              AND r.rn = 2
              AND (s.previous_close IS NULL
                   OR s.previous_close != r.close)
        """)
        updated = cursor.rowcount
        conn.commit()
        if updated > 0:
            logger.info("Fixed previous_close for %d stocks from OHLCV data", updated)
    except Exception as exc:
        conn.rollback()
        logger.warning("Failed to fix previous_close: %s", exc)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def sync_ohlcv_candles() -> Tuple[int, int]:
    """
    Main entry point -- fetch daily OHLCV candles for all tradable stocks
    and UPSERT into ``market_data`` table.

    Returns:
        (inserted_or_updated_count, error_count)
    """
    logger.info("=== OHLCV Candle Sync started ===")

    # 1. Initialize KIS auth
    kis_ok = _init_kis_auth()
    if not kis_ok:
        logger.warning("KIS auth failed -- will use Naver Finance fallback for OHLCV")

    # 2. Get all tradable symbols from DB
    db = DatabaseConnectionManager()
    try:
        conn = db.connect()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT symbol FROM stocks WHERE stock_type != 'INDEX' AND is_tradable = true"
        )
        symbols: List[str] = [row[0] for row in cursor.fetchall()]
        logger.info("Found %d tradable stocks for OHLCV sync", len(symbols))

        if not symbols:
            logger.warning("No tradable stocks -- nothing to sync")
            return (0, 0)

        # 3. Fetch and upsert for each symbol (daily + weekly + monthly)
        total_upserted = 0
        total_errors = 0

        period_tf_map = [("D", "1d"), ("W", "1w"), ("M", "1mo")]

        for symbol in symbols:
            for period, tf in period_tf_map:
                candles = None

                # Try KIS first, then LS fallback, then Naver fallback
                if kis_ok:
                    candles = _fetch_daily_candles(symbol, period=period)

                if candles is None:
                    candles = _fetch_ls_candles(symbol, period=period)

                if candles is None:
                    naver_days = {"D": 3650, "W": 3650, "M": 7300}  # 10y / 10y / 20y
                    candles = _fetch_naver_candles(symbol, days=naver_days.get(period, 365), period=period)

                if candles is None:
                    if period == "D":
                        total_errors += 1
                    continue

                # Batch upsert -- single executemany instead of per-row execute
                params = []
                for c in candles:
                    try:
                        ts = datetime.strptime(c["date"], "%Y%m%d").replace(tzinfo=_KST)
                        params.append({
                            "symbol": symbol,
                            "timestamp": ts,
                            "timeframe": tf,
                            "open": c["open"],
                            "high": c["high"],
                            "low": c["low"],
                            "close": c["close"],
                            "volume": c["volume"],
                        })
                    except Exception as exc:
                        logger.error(
                            "Parse failed for %s date=%s: %s",
                            symbol, c.get("date"), exc,
                        )

                if params:
                    try:
                        cursor.executemany(
                            """
                            INSERT INTO market_data
                                (symbol, timestamp, timeframe, open, high, low, close, volume, created_at)
                            VALUES
                                (%(symbol)s, %(timestamp)s, %(timeframe)s,
                                 %(open)s, %(high)s, %(low)s, %(close)s, %(volume)s, NOW())
                            ON CONFLICT (symbol, timeframe, timestamp)
                            DO UPDATE SET
                                open   = EXCLUDED.open,
                                high   = EXCLUDED.high,
                                low    = EXCLUDED.low,
                                close  = EXCLUDED.close,
                                volume = EXCLUDED.volume
                            """,
                            params,
                        )
                        conn.commit()
                        total_upserted += len(params)
                        logger.debug("Upserted %d %s candles for %s", len(params), tf, symbol)
                    except Exception as exc:
                        try:
                            conn.rollback()
                        except Exception:
                            # Connection may be broken — reconnect
                            logger.warning("DB connection lost during OHLCV sync, reconnecting...")
                            try:
                                db.close()
                            except Exception:
                                pass
                            conn = db.connect()
                            cursor = conn.cursor()
                        total_errors += 1
                        logger.error("DB batch upsert failed for %s (%s): %s", symbol, tf, exc)

                # Rate limit: KIS 0.5s, Naver 0.3s
                time.sleep(0.5 if kis_ok else 0.3)

        logger.info(
            "=== OHLCV Candle Sync complete: %d candles upserted, %d symbol errors (of %d symbols) ===",
            total_upserted, total_errors, len(symbols),
        )

        # 4. Fix stale previous_close from OHLCV data
        if total_upserted > 0:
            _fix_previous_close(cursor, conn)

        return (total_upserted, total_errors)

    except Exception as exc:
        logger.exception("OHLCV candle sync failed: %s", exc)
        return (0, 0)
    finally:
        db.close()


# ---------------------------------------------------------------------------
# KIS Overtime (시간외) Price Data
# ---------------------------------------------------------------------------

def fetch_overtime_daily(symbol: str) -> Optional[List[Dict[str, Any]]]:
    """Fetch overtime (시간외) daily price history via KIS API.

    Uses ``inquire_daily_overtime_price`` (tr_id: FHKST11400000).
    Returns list of dicts with date/close/volume or None on failure.
    """
    if not _kis_auth_ok:
        _init_kis_auth()
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = dsf.inquire_daily_overtime_price(pdno=symbol)
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")
    except Exception as exc:
        logger.warning("KIS overtime daily failed for %s: %s", symbol, exc)
    return None


def fetch_overtime_asking_price(symbol: str) -> Optional[Dict[str, Any]]:
    """Fetch current overtime asking price via KIS API.

    Uses ``inquire_overtime_asking_price`` (시간외 호가).
    """
    if not _kis_auth_ok:
        _init_kis_auth()
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        result = dsf.inquire_overtime_asking_price(pdno=symbol)
        ka.smart_sleep()
        if result is not None:
            if hasattr(result, "to_dict"):
                return result.to_dict(orient="records")[0] if not result.empty else None
            return result
    except Exception as exc:
        logger.warning("KIS overtime asking price failed for %s: %s", symbol, exc)
    return None
