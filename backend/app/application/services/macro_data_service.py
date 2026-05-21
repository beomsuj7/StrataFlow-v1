"""
Macro Data Application Service

Orchestrates economic calendar and order book operations
using domain pure functions.  DB access is injected via callables.
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Optional

from shared.core.logger import get_logger

from app.domain.entities.macro_data import (
    DEFAULT_REFERENCE_PRICE,
    build_calendar_result,
    build_orderbook_snapshot,
    filter_calendar_events,
    generate_upcoming_events,
    resolve_calendar_period,
    CalendarResult,
    OrderBookSnapshot,
)

logger = get_logger(__name__)


# --- DI callable type aliases ------------------------------------

GetLatestPriceFn = Callable[[str], Awaitable[Optional[float]]]
"""``(symbol) -> Optional[float]`` -- return latest close price or None."""


# --- Service -----------------------------------------------------

class MacroDataService:
    """Orchestrator for macro endpoints.

    All infrastructure (DB queries) is injected via callables so the
    service is fully testable without a database.
    """

    def __init__(self, *, get_latest_price_fn: GetLatestPriceFn) -> None:
        self._get_latest_price = get_latest_price_fn

    async def get_calendar(
        self,
        start_date: Optional[str],
        end_date: Optional[str],
        category: Optional[str],
    ) -> CalendarResult:
        period = resolve_calendar_period(start_date, end_date)
        events = generate_upcoming_events(period.start_date, period.end_date)
        events = filter_calendar_events(events, category)
        return build_calendar_result(events, period)

    async def get_orderbook(self, symbol: str) -> OrderBookSnapshot:
        price = await self._get_latest_price(symbol)
        if price is None:
            from shared.core.exceptions import MarketDataError
            raise MarketDataError(
                f"No price data available for {symbol} -- cannot generate order book without real price"
            )
        return build_orderbook_snapshot(symbol, price)

    # ------------------------------------------------------------------
    # KIS Bond / Index Data
    # ------------------------------------------------------------------

    async def get_kis_index_price(self, index_code: str = "0001") -> dict | None:
        """Fetch KIS index price data (inquire_index_price).

        Common index codes: 0001 (KOSPI), 1001 (KOSDAQ), 2001 (KOSPI200).
        """
        import asyncio
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.inquire_index_price, pdno=index_code)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS index_price failed for %s: %s", index_code, exc)
        return None

    async def get_kis_bond_price(self, bond_code: str) -> dict | None:
        """Fetch KIS domestic bond price data (bond_inquire_price)."""
        import asyncio
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dbf.inquire_price, fid_cond_mrkt_div_code="B", fid_input_iscd=bond_code)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")[0]
        except Exception as exc:
            logger.warning("KIS bond inquire_price failed for %s: %s", bond_code, exc)
        return None

    async def get_kis_bond_daily_price(self, bond_code: str) -> list[dict]:
        """Fetch KIS domestic bond daily price (bond_inquire_daily_price)."""
        import asyncio
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dbf.inquire_daily_price, fid_cond_mrkt_div_code="B", fid_input_iscd=bond_code)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS bond inquire_daily_price failed for %s: %s", bond_code, exc)
        return []
