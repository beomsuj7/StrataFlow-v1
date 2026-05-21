"""
Market Overview Repository Interface

Abstract interface for market overview data access.
Domain layer -- no infrastructure dependencies.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional


@dataclass(frozen=True)
class StockRow:
    """Lightweight DTO for stock rows returned by repository.

    Abstracts the ORM model so the service/domain never sees SQLAlchemy.
    All monetary values are Decimal -- never float.
    """
    symbol: str
    name: str
    current_price: Optional[Decimal]
    previous_close: Optional[Decimal]
    volume: Optional[int]
    market_cap: Optional[Decimal]
    last_updated: Optional[str]
    stock_type: Optional[str] = None
    market: Optional[str] = None


@dataclass(frozen=True)
class SentimentCounts:
    """Raw aggregate counts for sentiment calculation."""
    total: int
    up: int
    down: int
    news_sentiment_avg: float = 0.5  # avg sentiment_score from recent news (0=neg, 0.5=neutral, 1=pos)
    news_count: int = 0  # number of recent news articles used


class IMarketOverviewRepository(ABC):
    """Port for market overview data queries."""

    @abstractmethod
    async def fetch_indices(self) -> List[StockRow]:
        """Fetch INDEX-type tradable stocks."""
        ...

    @abstractmethod
    async def fetch_top_gainers(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        """Fetch top gaining stocks ordered by change% desc.

        Args:
            period: '1d' (vs previous_close), '1w' (vs 7d ago), '1m' (vs 30d ago).
        """
        ...

    @abstractmethod
    async def fetch_top_losers(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        """Fetch top losing stocks ordered by change% asc.

        Args:
            period: '1d', '1w', '1m'.
        """
        ...

    @abstractmethod
    async def fetch_most_active(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        """Fetch most active stocks ordered by volume desc.

        Args:
            period: '1d' (today), '1w' (sum over 7d), '1m' (sum over 30d).
        """
        ...

    @abstractmethod
    async def fetch_sentiment_counts(self) -> SentimentCounts:
        """Fetch aggregate up/down/total counts for sentiment."""
        ...
