"""
Unit Tests -- Market Overview Service

Tests MarketOverviewService with a FakeRepo (in-memory).
"""
from __future__ import annotations

from decimal import Decimal
from typing import List

import pytest

from app.application.services.market_overview_service import (
    MarketOverviewService,
)
from app.domain.entities.market_overview import (
    IndexData,
    MarketOverviewData,
    SentimentData,
    StockMoverData,
)
from app.domain.repositories.market_overview_repository import (
    IMarketOverviewRepository,
    SentimentCounts,
    StockRow,
)


# -- Fake Repository -------------------------------------------

class FakeRepo(IMarketOverviewRepository):
    """In-memory repository for testing."""

    def __init__(
        self,
        indices: List[StockRow] | None = None,
        gainers: List[StockRow] | None = None,
        losers: List[StockRow] | None = None,
        active: List[StockRow] | None = None,
        sentiment: SentimentCounts | None = None,
    ):
        self._indices = indices or []
        self._gainers = gainers or []
        self._losers = losers or []
        self._active = active or []
        self._sentiment = sentiment or SentimentCounts(total=0, up=0, down=0)

    async def fetch_indices(self) -> List[StockRow]:
        return self._indices

    async def fetch_top_gainers(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        return self._gainers[:limit]

    async def fetch_top_losers(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        return self._losers[:limit]

    async def fetch_most_active(self, limit: int = 10, period: str = "1d") -> List[StockRow]:
        return self._active[:limit]

    async def fetch_sentiment_counts(self) -> SentimentCounts:
        return self._sentiment


# -- Helpers ----------------------------------------------------

def _row(**overrides) -> StockRow:
    defaults = dict(
        symbol="005930", name="Samsung",
        current_price=Decimal("70000"), previous_close=Decimal("65000"),
        volume=1_000_000, market_cap=Decimal("400000000000"),
        last_updated="2025-01-01T09:00:00",
        stock_type="COMMON",
    )
    defaults.update(overrides)
    return StockRow(**defaults)


def _index_row(**overrides) -> StockRow:
    defaults = dict(
        symbol="KS11", name="KOSPI",
        current_price=Decimal("2500"), previous_close=Decimal("2450"),
        volume=0, market_cap=None,
        last_updated="2025-01-01T09:00:00",
        stock_type="INDEX",
    )
    defaults.update(overrides)
    return StockRow(**defaults)


# ===============================================================
# Service Tests
# ===============================================================

class TestGetIndices:
    @pytest.mark.asyncio
    async def test_returns_index_data(self):
        repo = FakeRepo(indices=[_index_row()])
        svc = MarketOverviewService(repo)
        result = await svc.get_indices()
        assert len(result) == 1
        assert isinstance(result[0], IndexData)
        assert result[0].name == "KOSPI"
        assert result[0].code == "KS11"
        assert result[0].value == Decimal("2500")

    @pytest.mark.asyncio
    async def test_empty_indices(self):
        svc = MarketOverviewService(FakeRepo())
        result = await svc.get_indices()
        assert result == []


class TestGetTopGainers:
    @pytest.mark.asyncio
    async def test_returns_movers(self):
        repo = FakeRepo(gainers=[_row(), _row(symbol="000660", name="SK Hynix")])
        svc = MarketOverviewService(repo)
        result = await svc.get_top_gainers(limit=10)
        assert len(result) == 2
        assert all(isinstance(m, StockMoverData) for m in result)

    @pytest.mark.asyncio
    async def test_respects_limit(self):
        rows = [_row(symbol=f"S{i}") for i in range(5)]
        repo = FakeRepo(gainers=rows)
        svc = MarketOverviewService(repo)
        result = await svc.get_top_gainers(limit=2)
        assert len(result) == 2


class TestGetTopLosers:
    @pytest.mark.asyncio
    async def test_returns_losers(self):
        repo = FakeRepo(losers=[_row(current_price=Decimal("60000"))])
        svc = MarketOverviewService(repo)
        result = await svc.get_top_losers()
        assert len(result) == 1
        assert result[0].change < 0


class TestGetMostActive:
    @pytest.mark.asyncio
    async def test_returns_active(self):
        repo = FakeRepo(active=[_row(volume=5_000_000)])
        svc = MarketOverviewService(repo)
        result = await svc.get_most_active()
        assert len(result) == 1
        assert result[0].volume == 5_000_000


class TestGetSentiment:
    @pytest.mark.asyncio
    async def test_zero_total(self):
        svc = MarketOverviewService(FakeRepo())
        result = await svc.get_sentiment()
        assert isinstance(result, SentimentData)
        assert result.overall == "neutral"
        assert result.fear_greed_index == 50

    @pytest.mark.asyncio
    async def test_bullish_sentiment(self):
        repo = FakeRepo(sentiment=SentimentCounts(total=100, up=70, down=10))
        svc = MarketOverviewService(repo)
        result = await svc.get_sentiment()
        assert result.overall == "bullish"
        assert result.bullish_percent == 70.0

    @pytest.mark.asyncio
    async def test_bearish_sentiment(self):
        repo = FakeRepo(sentiment=SentimentCounts(total=100, up=10, down=70))
        svc = MarketOverviewService(repo)
        result = await svc.get_sentiment()
        assert result.overall == "bearish"


class TestGetOverview:
    @pytest.mark.asyncio
    async def test_composite_overview(self):
        repo = FakeRepo(
            indices=[_index_row()],
            gainers=[_row()],
            losers=[_row(current_price=Decimal("60000"))],
            active=[_row(volume=5_000_000)],
            sentiment=SentimentCounts(total=100, up=60, down=20),
        )
        svc = MarketOverviewService(repo)
        result = await svc.get_overview()
        assert isinstance(result, MarketOverviewData)
        assert len(result.indices) == 1
        assert len(result.top_gainers) == 1
        assert len(result.top_losers) == 1
        assert len(result.most_active) == 1
        assert result.sentiment.overall == "bullish"
        assert result.updated_at  # non-empty

    @pytest.mark.asyncio
    async def test_empty_overview(self):
        svc = MarketOverviewService(FakeRepo())
        result = await svc.get_overview()
        assert result.indices == []
        assert result.top_gainers == []
        assert result.sentiment.overall == "neutral"
