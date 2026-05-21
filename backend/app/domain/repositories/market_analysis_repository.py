"""
Market Analysis Repository Interface

Abstract interface for market price data persistence operations.
Domain layer -- no infrastructure dependencies.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Dict, List


class IMarketAnalysisRepository(ABC):
    """Port for fetching market price data used by analysis features."""

    @abstractmethod
    async def fetch_close_prices(
        self,
        symbols: List[str],
        period_days: int,
        timeframe: str = "1d",
    ) -> Dict[str, List[Decimal]]:
        """Fetch daily close prices for multiple symbols.

        Returns:
            dict mapping symbol -> list of close prices ordered by timestamp.
        """
        ...

    @abstractmethod
    async def fetch_available_symbols(
        self,
        period_days: int,
        min_data_points: int,
        timeframe: str = "1d",
    ) -> List[str]:
        """Fetch distinct symbols that have at least *min_data_points* in the period.

        Returns:
            list of symbol strings.
        """
        ...
