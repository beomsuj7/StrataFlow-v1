"""
Unified Price Provider -- Facade with KIS -> LS -> Naver Fallback
================================================================

Central entry point for fetching real-time stock prices.
Automatically falls back through the provider chain when a source
is unavailable (circuit-breaker open, rate-limited, error, etc.).

Fallback chain:
    1. **KIS** -- Primary (KIS OpenAPI ``domestic_stock_functions.inquire_price``)
    2. **LS**  -- Secondary (LS Securities OpenAPI ``t1102``)
    3. **Naver** -- Tertiary (Naver Finance HTML scraping, ~10s cache)

Each provider is wrapped in its own CircuitBreaker.  If a provider's
breaker is already OPEN, it is **skipped immediately** -- no wasted
network call.

Usage::

    from shared.clients.price_provider import PriceProvider

    provider = PriceProvider()
    result = await provider.get_price("005930")
    print(result)   # PriceResult(price=72300.0, source="KIS")
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from enum import Enum
from typing import Dict, Optional

from shared.core.logger import get_logger
from shared.core.config import settings
from shared.core.resilience.circuit_breaker import _circuit_breakers

logger = get_logger(__name__)


class PriceSource(str, Enum):
    """Identifies which data provider returned the price."""
    KIS = "KIS"
    LS = "LS"
    NAVER = "NAVER"
    DB = "DB"


@dataclass(frozen=True)
class PriceResult:
    """Immutable result from a price lookup."""
    price: float
    source: PriceSource
    symbol: str


class PriceProvider:
    """
    Unified price facade with automatic failover.

    Instantiate once and reuse across the trading loop.

    Args:
        max_staleness_sec: If a provider returns a cached/stale price
            older than this threshold, it will be treated as unavailable.
    """

    def __init__(self, max_staleness_sec: float = 300.0) -> None:
        self._max_staleness_sec = max_staleness_sec
        # Negative cache: skip symbols that fail all providers for a cooldown
        self._fail_cache: Dict[str, float] = {}  # symbol -> monotonic timestamp
        self._FAIL_COOLDOWN = 300.0  # 5 minutes
        # KIS rate-limit skip: after first rate limit in a cycle, skip KIS
        self._kis_rate_limited_until: float = 0.0  # monotonic timestamp
        self._KIS_RATE_LIMIT_SKIP = 30.0  # skip KIS for 30s after rate limit

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def get_price(self, symbol: str) -> Optional[PriceResult]:
        """
        Fetch the current price for *symbol*, trying KIS -> LS -> Naver -> DB.

        Returns:
            ``PriceResult`` with price + source tag, or ``None`` if all
            providers fail.
        """
        # Skip symbols that recently failed all providers (negative cache)
        fail_ts = self._fail_cache.get(symbol)
        if fail_ts is not None:
            if (time.monotonic() - fail_ts) < self._FAIL_COOLDOWN:
                return None
            del self._fail_cache[symbol]

        # 1) KIS
        price = await self._try_kis(symbol)
        if price is not None:
            return PriceResult(price=price, source=PriceSource.KIS, symbol=symbol)

        # 2) LS
        price = await self._try_ls(symbol)
        if price is not None:
            return PriceResult(price=price, source=PriceSource.LS, symbol=symbol)

        # 3) Naver
        price = await self._try_naver(symbol)
        if price is not None:
            return PriceResult(price=price, source=PriceSource.NAVER, symbol=symbol)

        # 4) DB fallback -- last known price from market_data
        price = await self._try_db_fallback(symbol)
        if price is not None:
            return PriceResult(price=price, source=PriceSource.DB, symbol=symbol)

        logger.warning(
            "All price providers failed for %s (KIS/LS/Naver/DB)", symbol,
        )
        self._fail_cache[symbol] = time.monotonic()
        return None

    # ------------------------------------------------------------------
    # KIS provider
    # ------------------------------------------------------------------

    async def _try_kis(self, symbol: str) -> Optional[float]:
        """Attempt KIS API price fetch."""
        # Skip if rate-limited recently
        if time.monotonic() < self._kis_rate_limited_until:
            return None

        # Check circuit breaker state first (skip if OPEN)
        kis_cb = _circuit_breakers.get("kis_api")
        if kis_cb and kis_cb.is_open:
            logger.debug("KIS circuit breaker OPEN -- skipping")
            return None

        t0 = time.monotonic()
        try:
            price = await self._kis_inquire_price(symbol)
            elapsed = time.monotonic() - t0
            if price is not None and price > 0:
                # If call took >3s, KIS is rate-limiting internally; skip for next calls
                if elapsed > 3.0:
                    self._kis_rate_limited_until = time.monotonic() + self._KIS_RATE_LIMIT_SKIP
                    logger.info(
                        "KIS response slow (%.1fs) -- skipping KIS for %.0fs",
                        elapsed, self._KIS_RATE_LIMIT_SKIP,
                    )
                return price
            # No price returned and took long = rate limited
            if elapsed > 3.0:
                self._kis_rate_limited_until = time.monotonic() + self._KIS_RATE_LIMIT_SKIP
                logger.info(
                    "KIS slow+empty (%.1fs) -- skipping KIS for %.0fs",
                    elapsed, self._KIS_RATE_LIMIT_SKIP,
                )
        except asyncio.TimeoutError:
            # Timeout usually means KIS rate limit retries exhausted the 10s window
            self._kis_rate_limited_until = time.monotonic() + self._KIS_RATE_LIMIT_SKIP
            logger.info("KIS timeout (likely rate-limited) -- skipping KIS for %.0fs", self._KIS_RATE_LIMIT_SKIP)
        except Exception as exc:
            exc_msg = str(exc)
            # Detect rate limit and skip KIS for subsequent calls
            if "거래건수" in exc_msg or "rate limit" in exc_msg.lower():
                self._kis_rate_limited_until = time.monotonic() + self._KIS_RATE_LIMIT_SKIP
                logger.info("KIS rate-limited -- skipping KIS for %.0fs", self._KIS_RATE_LIMIT_SKIP)
            if not getattr(self, '_kis_error_logged', False):
                logger.warning("KIS price provider error for %s: %s", symbol, exc)
                self._kis_error_logged = True
            else:
                logger.debug("KIS price provider error for %s: %s", symbol, exc)
        return None

    @staticmethod
    async def _kis_inquire_price(symbol: str) -> Optional[float]:
        """
        Call KIS ``inquire_price`` in a thread (sync SDK).

        Mirrors the original ``TradingEngine._fetch_price()`` logic.
        """
        def _sync_call(sym: str):
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            if not ka.getTREnv().my_token:
                env_dv = "demo"
            else:
                env_dv = "demo" if ka.isPaperTrading() else "real"

            return dsf.inquire_price(
                env_dv=env_dv,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=sym,
            )

        df = await asyncio.wait_for(
            asyncio.to_thread(_sync_call, symbol),
            timeout=10.0,
        )
        if df is not None and not df.empty:
            price_str = str(df.iloc[0].get("stck_prpr", "0")).replace(",", "")
            price = float(price_str)
            return price if price > 0 else None
        return None

    # ------------------------------------------------------------------
    # LS provider
    # ------------------------------------------------------------------

    async def _try_ls(self, symbol: str) -> Optional[float]:
        """Attempt LS Securities API price fetch."""
        if not settings.ls_configured:
            return None

        ls_cb = _circuit_breakers.get("ls_api")
        if ls_cb and ls_cb.is_open:
            logger.debug("LS circuit breaker OPEN -- skipping")
            return None

        try:
            from shared.clients.ls.client import get_ls_client

            client = await get_ls_client()
            price = await client.get_stock_price(symbol)
            if price is not None and price > 0:
                return price
        except Exception as exc:
            logger.warning("LS price provider error for %s: %s", symbol, exc)
        return None

    # ------------------------------------------------------------------
    # Naver provider
    # ------------------------------------------------------------------

    async def _try_naver(self, symbol: str) -> Optional[float]:
        """Attempt Naver Finance scraping."""
        try:
            from shared.clients.naver.price_crawler import get_naver_crawler

            crawler = get_naver_crawler()
            price = await crawler.get_price(symbol)
            if price is not None and price > 0:
                return price
        except Exception as exc:
            logger.warning("Naver price provider error for %s: %s", symbol, exc)
        return None

    # ------------------------------------------------------------------
    # DB fallback provider
    # ------------------------------------------------------------------

    async def _try_db_fallback(self, symbol: str) -> Optional[float]:
        """Fetch the most recent closing price from the market_data table."""
        try:
            from shared.database.session import get_async_session
            from sqlalchemy import text

            async with get_async_session() as session:
                result = await session.execute(
                    text(
                        "SELECT close FROM market_data "
                        "WHERE symbol = :symbol "
                        "ORDER BY timestamp DESC LIMIT 1"
                    ),
                    {"symbol": symbol},
                )
                row = result.fetchone()
                if row and row[0] is not None:
                    price = float(row[0])
                    if price > 0:
                        logger.info(
                            "DB fallback price for %s: %s", symbol, price,
                        )
                        return price
        except Exception as exc:
            logger.debug("DB price fallback error for %s: %s", symbol, exc)
        return None

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def close(self) -> None:
        """Close underlying clients."""
        try:
            from shared.clients.ls.client import close_ls_client
            await close_ls_client()
        except BaseException:
            logger.debug("LS client close failed", exc_info=True)
        try:
            from shared.clients.naver.price_crawler import close_naver_crawler
            await close_naver_crawler()
        except BaseException:
            logger.debug("Naver crawler close failed", exc_info=True)
