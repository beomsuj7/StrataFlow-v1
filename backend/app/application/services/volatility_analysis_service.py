"""
Volatility Analysis -- Application Service

Thin orchestration layer that wires injectable I/O callables to the pure
domain functions in ``domain.entities.volatility_analysis``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Awaitable, Callable, Dict, List, Optional

from app.domain.entities.volatility_analysis import (
    build_batch_item,
    build_failed_batch_item,
    build_percentile_ranking,
    build_percentile_response,
    build_volatility_metrics,
    metrics_to_dict,
    sort_by_annualized_vol,
    BatchVolatilityItem,
    DEFAULT_PERIOD_DAYS,
)
from shared.core.timezone import KST
from shared.core.exceptions import MarketDataError

# -- DI type aliases --------------------------------------------

FetchPricesFn = Callable[[str, int], Awaitable[List[float]]]
"""(symbol, extra_buffer_days) -> list of closing prices sorted by time."""

CheckStockExistsFn = Callable[[str], Awaitable[bool]]
"""(symbol) -> True if the stock exists in the database."""

FetchTradableSymbolsFn = Callable[[int], Awaitable[List[str]]]
"""(limit) -> list of tradable stock symbols."""

NowFn = Callable[[], str]
"""() -> ISO-8601 UTC timestamp string.  Injectable for testability."""


def _default_now() -> str:
    return datetime.now(KST).isoformat()


class VolatilityAnalysisService:
    """Orchestrates volatility calculations via dependency injection.

    All I/O is performed through callable dependencies injected at
    construction time, keeping this class fully testable without a database.
    """

    def __init__(
        self,
        *,
        fetch_prices_fn: FetchPricesFn,
        check_stock_exists_fn: CheckStockExistsFn,
        fetch_tradable_symbols_fn: FetchTradableSymbolsFn,
        now_fn: NowFn = _default_now,
    ) -> None:
        self._fetch_prices = fetch_prices_fn
        self._check_stock_exists = check_stock_exists_fn
        self._fetch_tradable_symbols = fetch_tradable_symbols_fn
        self._now = now_fn

    # -- Single-symbol volatility -------------------------------

    async def get_volatility(
        self,
        symbol: str,
        period_days: int = DEFAULT_PERIOD_DAYS,
    ) -> Dict:
        """Return volatility metrics dict for *symbol*.

        Falls back to simulated data when the stock is not found or
        insufficient price data is available.
        """
        exists = await self._check_stock_exists(symbol)
        if not exists:
            raise MarketDataError(
                f"Stock {symbol} not found. Cannot calculate volatility."
            )

        prices = await self._fetch_prices(symbol, period_days)
        if len(prices) < 2:
            raise MarketDataError(
                f"Insufficient price data for {symbol} "
                f"(got {len(prices)} records, need ≥ 2). "
                f"Populate market_data table via OHLCV sync."
            )

        m = build_volatility_metrics(symbol, prices, period_days, timestamp=self._now())
        return metrics_to_dict(m)

    # -- Multi-symbol comparison --------------------------------

    async def compare_volatility(
        self,
        symbols: List[str],
        period_days: int = DEFAULT_PERIOD_DAYS,
    ) -> List[Dict]:
        """Compare volatility across *symbols*, sorted descending."""
        results: List[Dict] = []
        for sym in symbols:
            try:
                vol = await self.get_volatility(sym, period_days)
                results.append(vol)
            except Exception:
                continue
        return sort_by_annualized_vol(results, descending=True)

    # -- Percentile ranking -------------------------------------

    async def get_percentile(
        self,
        symbol: str,
        period_days: int = DEFAULT_PERIOD_DAYS,
    ) -> Dict:
        """Return volatility metrics with percentile vs. market."""
        target = await self.get_volatility(symbol, period_days)

        tradable = await self._fetch_tradable_symbols(100)
        all_vols: List[float] = []
        for sym in tradable:
            try:
                vol = await self.get_volatility(sym, period_days)
                all_vols.append(vol["annualized_volatility"])
            except Exception:
                continue

        ranking = build_percentile_ranking(
            target["annualized_volatility"], all_vols
        )
        return build_percentile_response(target, ranking)

    # -- Batch volatility ---------------------------------------

    async def batch_volatility(
        self,
        symbols: List[str],
        period_days: int = DEFAULT_PERIOD_DAYS,
    ) -> List[BatchVolatilityItem]:
        """Compute volatility for multiple symbols; never raises per-symbol."""
        results: List[BatchVolatilityItem] = []
        for sym in symbols:
            try:
                exists = await self._check_stock_exists(sym)
                if not exists:
                    prices_list: List[float] = []
                else:
                    prices_list = await self._fetch_prices(sym, period_days)

                if len(prices_list) < 2:
                    results.append(
                        build_failed_batch_item(
                            sym,
                            f"Insufficient price data for {sym} (got {len(prices_list)} records)",
                        )
                    )
                    continue
                else:
                    m = build_volatility_metrics(
                        sym, prices_list, period_days, timestamp=self._now()
                    )
                results.append(build_batch_item(sym, m))
            except Exception:
                results.append(
                    build_failed_batch_item(sym, period_days, timestamp=self._now())
                )
        return results
