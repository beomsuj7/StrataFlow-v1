"""
Sector Analysis -- Application Service

Thin orchestration layer that wires injectable I/O callables to the pure
domain functions in ``domain.entities.sector_rotation``.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List

import logging

from app.domain.entities.sector_rotation import (
    build_empty_rotation_result,
    build_rotation_result,
    build_sector_performance,
    classify_rotation_sectors,
    classify_stock_sector,
    compute_change_percent,
    compute_rotation_stats,
    map_sectors_to_items,
    MappedSectorItem,
    performance_to_dict,
    rotation_result_to_dict,
    sort_sector_performances,
)
from shared.core.timezone import KST

logger = logging.getLogger(__name__)

# -- DI type aliases --------------------------------------------

FetchTradableStocksFn = Callable[[], Awaitable[List[Dict[str, Any]]]]
"""() -> list of stock dicts with keys: symbol, name, current_price,
previous_close, volume, market_cap."""

NowFn = Callable[[], str]
"""() -> ISO-8601 UTC timestamp string.  Injectable for testability."""


def _default_now() -> str:
    return datetime.now(KST).isoformat()


class SectorRotationService:
    """Orchestrates sector analysis via dependency injection.

    All I/O is performed through callable dependencies injected at
    construction time, keeping this class fully testable without a database.
    """

    def __init__(
        self,
        *,
        fetch_tradable_stocks_fn: FetchTradableStocksFn,
        now_fn: NowFn = _default_now,
    ) -> None:
        self._fetch_tradable_stocks = fetch_tradable_stocks_fn
        self._now = now_fn

    # -- Sector performance -------------------------------------

    async def get_sector_performance(self) -> List[Dict]:
        """Return sector performance list sorted by avg change (desc)."""
        raw_stocks = await self._fetch_tradable_stocks()
        if not raw_stocks:
            logger.warning("No tradable stocks available -- returning empty sector performance (no simulated data)")
            return []

        # Group stocks by sector
        sector_groups: Dict[str, List[Dict]] = {}
        for stock in raw_stocks:
            sector = classify_stock_sector(stock.get("name", ""))
            change = compute_change_percent(
                stock.get("current_price", 0),
                stock.get("previous_close", 0),
            )
            entry = {
                "symbol": stock.get("symbol", ""),
                "name": stock.get("name", ""),
                "change_percent": change,
                "volume": stock.get("volume", 0),
                "market_cap": stock.get("market_cap", 0),
            }
            sector_groups.setdefault(sector, []).append(entry)

        # Build performance VOs -> dicts
        perf_dicts = [
            performance_to_dict(build_sector_performance(sector, stocks))
            for sector, stocks in sector_groups.items()
        ]
        return sort_sector_performances(perf_dicts, descending=True)

    # -- Rotation detection -------------------------------------

    async def get_rotation_signals(self) -> Dict:
        """Detect sector rotation patterns."""
        sector_performances = await self.get_sector_performance()
        if not sector_performances:
            return build_empty_rotation_result()

        mean, std_dev = compute_rotation_stats(sector_performances)
        hot, cold, detected = classify_rotation_sectors(
            sector_performances, mean, std_dev
        )
        result = build_rotation_result(
            hot, cold, detected, mean, std_dev, analysis_time=self._now()
        )
        return rotation_result_to_dict(result)

    # -- Frontend mapping ---------------------------------------

    async def get_mapped_performance(self) -> tuple[List[MappedSectorItem], str]:
        """Return frontend-ready items + timestamp."""
        perf = await self.get_sector_performance()
        items = map_sectors_to_items(perf)
        return items, self._now()
