"""
Yield Curve Analysis - Application Service (Thin Orchestrator)

Owns only async I/O orchestration and delegates all computation
to pure domain functions in ``yield_curve_analysis`` entity.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.domain.entities.yield_curve_analysis import (
    build_curve_points_from_tenors,
    build_simulated_curve,
    build_simulated_historical_spreads,
    build_yield_curve_data,
    compute_historical_spreads,
    compute_spread,
    format_date,
    is_curve_inverted,
    safe_float,
    spread_entries_to_dicts,
    yield_curve_data_to_dict,
)
from shared.core.timezone import KST
from shared.core.exceptions import MarketDataError
from shared.core.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Dependency-injection type aliases
# ---------------------------------------------------------------------------

FetchLatestDateFn = Callable[[], Awaitable[Optional[Any]]]
"""``async () -> Optional[date]`` - return the newest curve date, or *None*."""

FetchCurveDataFn = Callable[[Any], Awaitable[Optional[Dict[str, Any]]]]
"""``async (date) -> Optional[Dict]`` - tenor dict keyed by maturity + ``"date"``."""

FetchPrevCurveDataFn = Callable[[Any], Awaitable[Optional[Dict[str, Any]]]]
"""``async (date) -> Optional[Dict]`` - tenor dict for the business day before *date*."""

FetchHistoricalDataFn = Callable[[Any, Any], Awaitable[List[Dict[str, Any]]]]
"""``async (start_date, end_date) -> List[Dict]`` - historical-row dicts."""

NowFn = Callable[[], str]
"""``() -> str`` - current UTC timestamp in ISO-8601."""


def _default_now() -> str:  # pragma: no cover - trivial wall-clock wrapper
    return datetime.now(KST).isoformat()


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class YieldCurveAnalysisService:
    """Thin orchestrator: I/O -> pure domain -> serialisation."""

    __slots__ = (
        "_fetch_latest_date",
        "_fetch_curve_data",
        "_fetch_prev_curve_data",
        "_fetch_historical_data",
        "_now",
    )

    def __init__(
        self,
        *,
        fetch_latest_date_fn: FetchLatestDateFn,
        fetch_curve_data_fn: FetchCurveDataFn,
        fetch_historical_data_fn: FetchHistoricalDataFn,
        fetch_prev_curve_data_fn: Optional[FetchPrevCurveDataFn] = None,
        now_fn: NowFn = _default_now,
    ) -> None:
        self._fetch_latest_date = fetch_latest_date_fn
        self._fetch_curve_data = fetch_curve_data_fn
        self._fetch_prev_curve_data = fetch_prev_curve_data_fn
        self._fetch_historical_data = fetch_historical_data_fn
        self._now = now_fn

    # ------------------------------------------------------------------
    # get_yield_curve
    # ------------------------------------------------------------------

    async def get_yield_curve(
        self,
        country: str = "KOR",
        instrument_type: str = "TREASURY",
    ) -> Dict[str, Any]:
        """Return a yield-curve dict ready for API serialisation."""
        try:
            as_of_date = await self._fetch_latest_date()
            if as_of_date is None:
                logger.warning(
                    "No yield curve data in database for %s/%s, "
                    "returning simulated data",
                    country,
                    instrument_type,
                )
                return yield_curve_data_to_dict(
                    build_simulated_curve(country, instrument_type, self._now())
                )

            row = await self._fetch_curve_data(as_of_date)
            if row is None:
                logger.warning(
                    "No yield curve row for %s/%s on %s, "
                    "returning simulated data",
                    country,
                    instrument_type,
                    as_of_date,
                )
                return yield_curve_data_to_dict(
                    build_simulated_curve(country, instrument_type, self._now())
                )

            # Build curve from tenor dict
            tenor_data = {
                k: row.get(k) for k in (
                    "1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y",
                    "10Y", "20Y", "30Y",
                )
            }

            # Fetch previous day data for change calculation
            prev_tenor_data = None
            if self._fetch_prev_curve_data is not None:
                prev_row = await self._fetch_prev_curve_data(as_of_date)
                if prev_row is not None:
                    prev_tenor_data = {
                        k: prev_row.get(k) for k in (
                            "1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y",
                            "10Y", "20Y", "30Y",
                        )
                    }

            curve = build_curve_points_from_tenors(tenor_data, prev_tenor_data)

            rate_10y = safe_float(row.get("10Y"))
            rate_2y = safe_float(row.get("2Y"))
            spread = compute_spread(rate_10y, rate_2y)

            data = build_yield_curve_data(
                country=country,
                instrument_type=instrument_type,
                timestamp=format_date(row.get("date", "")),
                curve=curve,
                spread_10y_2y=spread,
                is_inverted=is_curve_inverted(spread),
            )
            return yield_curve_data_to_dict(data)

        except MarketDataError:
            raise
        except Exception as exc:
            logger.error("Failed to fetch yield curve: %s", exc)
            raise MarketDataError(
                f"Failed to retrieve yield curve data: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # get_historical_spread
    # ------------------------------------------------------------------

    async def get_historical_spread(
        self,
        country: str = "KOR",
        instrument_type: str = "TREASURY",
        days: int = 30,
    ) -> List[Dict[str, Any]]:
        """Return historical 10Y-2Y spread list for API serialisation."""
        try:
            end_date = datetime.now(KST).replace(tzinfo=None)
            start_date = end_date - timedelta(days=days)

            rows = await self._fetch_historical_data(start_date, end_date)
            spreads = compute_historical_spreads(rows)

            if not spreads:
                logger.warning(
                    "No historical spread data found, returning simulated data"
                )
                base = datetime.now(KST) - timedelta(days=days)
                date_strings = [
                    (base + timedelta(days=i)).isoformat() for i in range(days)
                ]
                return spread_entries_to_dicts(
                    build_simulated_historical_spreads(date_strings)
                )

            return spread_entries_to_dicts(spreads)

        except MarketDataError:
            raise
        except Exception as exc:
            logger.error("Failed to fetch historical spread: %s", exc)
            raise MarketDataError(
                f"Failed to retrieve historical spread data: {exc}"
            ) from exc

    # ------------------------------------------------------------------
    # KIS Bond Data for Yield Curve Enrichment
    # ------------------------------------------------------------------

    async def get_kis_bond_daily_prices(self, bond_code: str) -> List[Dict[str, Any]]:
        """Fetch daily bond prices from KIS for yield calculations.

        Uses ``bond_inquire_daily_price`` from ``domestic_bond_functions``.
        """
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

    async def get_kis_bond_search(self, bond_name: str = "") -> List[Dict[str, Any]]:
        """Search KIS bond listings.

        Uses ``bond_search`` from ``domestic_bond_functions``.
        """
        import asyncio
        try:
            from shared.clients.kis.functions import domestic_bond_functions as dbf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dbf.search_bond_info, pdno=bond_name, prdt_type_cd="302")
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS search_bond_info failed: %s", exc)
        return []
