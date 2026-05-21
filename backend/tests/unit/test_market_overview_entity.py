"""
Unit Tests -- Market Overview Entity (VOs + Pure Functions)

Tests: compute_price_change, build_index_data, build_stock_mover_data,
       compute_sentiment, build_market_overview, VO immutability
"""
from __future__ import annotations

import dataclasses
from decimal import Decimal

import pytest

from app.domain.entities.market_overview import (
    BEARISH_THRESHOLD,
    BULLISH_THRESHOLD,
    DEFAULT_FEAR_GREED,
    IndexData,
    MarketOverviewData,
    PriceChange,
    SentimentData,
    StockMoverData,
    build_index_data,
    build_market_overview,
    build_stock_mover_data,
    compute_price_change,
    compute_sentiment,
)


# ===============================================================
# compute_price_change
# ===============================================================

class TestComputePriceChange:
    def test_normal_gain(self):
        pc = compute_price_change(Decimal("110"), Decimal("100"))
        assert pc.change == Decimal("10")
        assert pc.change_percent == 10.0

    def test_normal_loss(self):
        pc = compute_price_change(Decimal("90"), Decimal("100"))
        assert pc.change == Decimal("-10")
        assert pc.change_percent == -10.0

    def test_no_change(self):
        pc = compute_price_change(Decimal("100"), Decimal("100"))
        assert pc.change == Decimal("0")
        assert pc.change_percent == 0.0

    def test_none_current_price(self):
        pc = compute_price_change(None, Decimal("100"))
        assert pc == PriceChange(Decimal("0"), 0.0)

    def test_none_previous_close(self):
        pc = compute_price_change(Decimal("100"), None)
        assert pc == PriceChange(Decimal("0"), 0.0)

    def test_zero_previous_close(self):
        pc = compute_price_change(Decimal("100"), Decimal("0"))
        assert pc == PriceChange(Decimal("0"), 0.0)

    def test_both_none(self):
        pc = compute_price_change(None, None)
        assert pc == PriceChange(Decimal("0"), 0.0)

    def test_rounding(self):
        pc = compute_price_change(Decimal("103"), Decimal("97"))
        # change = 6.0, pct = 6/97*100 = 6.185567...
        assert pc.change == Decimal("6")
        assert pc.change_percent == 6.19

    def test_small_fractional_change(self):
        pc = compute_price_change(Decimal("100.01"), Decimal("100"))
        assert pc.change == Decimal("0.01")
        assert pc.change_percent == 0.01

    def test_large_gain(self):
        pc = compute_price_change(Decimal("200"), Decimal("100"))
        assert pc.change == Decimal("100")
        assert pc.change_percent == 100.0


# ===============================================================
# build_index_data
# ===============================================================

class TestBuildIndexData:
    def test_normal_index(self):
        idx = build_index_data(
            name="KOSPI", symbol="KS11",
            current_price=Decimal("2500"), previous_close=Decimal("2450"),
            last_updated="2025-01-01T09:00:00",
        )
        assert idx.name == "KOSPI"
        assert idx.code == "KS11"
        assert idx.value == Decimal("2500")
        assert idx.change == Decimal("50")
        assert idx.change_percent == 2.04
        assert idx.timestamp == "2025-01-01T09:00:00"

    def test_none_current_price(self):
        idx = build_index_data(
            name="KOSDAQ", symbol="KQ11",
            current_price=None, previous_close=Decimal("700"),
            last_updated="2025-01-01T09:00:00",
        )
        assert idx.value == Decimal("0")
        assert idx.change == Decimal("0")

    def test_none_last_updated_falls_back(self):
        idx = build_index_data(
            name="S&P 500", symbol="SPX",
            current_price=Decimal("5000"), previous_close=Decimal("4990"),
            last_updated=None,
        )
        assert idx.timestamp  # should be a non-empty ISO string

    def test_losing_index(self):
        idx = build_index_data(
            name="KOSPI", symbol="KS11",
            current_price=Decimal("2400"), previous_close=Decimal("2500"),
            last_updated="2025-01-01T09:00:00",
        )
        assert idx.change == Decimal("-100")
        assert idx.change_percent == -4.0


# ===============================================================
# build_stock_mover_data
# ===============================================================

class TestBuildStockMoverData:
    def test_gainer(self):
        m = build_stock_mover_data(
            symbol="005930", name="Samsung",
            current_price=Decimal("70000"), previous_close=Decimal("65000"),
            volume=1_000_000, market_cap=Decimal("400000000000"),
        )
        assert m.symbol == "005930"
        assert m.name == "Samsung"
        assert m.price == Decimal("70000")
        assert m.change == Decimal("5000")
        assert m.change_percent == 7.69
        assert m.volume == 1_000_000
        assert m.market_cap == Decimal("400000000000")

    def test_loser(self):
        m = build_stock_mover_data(
            symbol="000660", name="SK Hynix",
            current_price=Decimal("120000"), previous_close=Decimal("130000"),
            volume=500_000, market_cap=None,
        )
        assert m.change == Decimal("-10000")
        assert m.change_percent == -7.69
        assert m.market_cap is None

    def test_none_volume_defaults_to_zero(self):
        m = build_stock_mover_data(
            symbol="A", name="X", current_price=Decimal("100"),
            previous_close=Decimal("90"), volume=None, market_cap=None,
        )
        assert m.volume == 0

    def test_none_current_price(self):
        m = build_stock_mover_data(
            symbol="A", name="X", current_price=None,
            previous_close=Decimal("100"), volume=100, market_cap=None,
        )
        assert m.price == Decimal("0")
        assert m.change == Decimal("0")

    def test_none_previous_close(self):
        m = build_stock_mover_data(
            symbol="A", name="X", current_price=Decimal("100"),
            previous_close=None, volume=100, market_cap=None,
        )
        assert m.change == Decimal("0")
        assert m.change_percent == 0.0


# ===============================================================
# compute_sentiment
# ===============================================================

class TestComputeSentiment:
    def test_zero_total(self):
        s = compute_sentiment(0, 0, 0)
        assert s.overall == "neutral"
        assert s.bullish_percent == 0.0
        assert s.bearish_percent == 0.0
        assert s.neutral_percent == 0.0
        assert s.fear_greed_index == DEFAULT_FEAR_GREED

    def test_bullish(self):
        # 60 up, 20 down, 20 neutral out of 100
        s = compute_sentiment(100, 60, 20)
        assert s.overall == "bullish"
        assert s.bullish_percent == 60.0
        assert s.bearish_percent == 20.0
        assert s.neutral_percent == 20.0
        # Fear & Greed: int((60 - 20 + 100)/2) = int(140/2) = 70
        assert s.fear_greed_index == 70

    def test_bearish(self):
        # 20 up, 60 down, 20 neutral
        s = compute_sentiment(100, 20, 60)
        assert s.overall == "bearish"
        assert s.bearish_percent == 60.0
        # Fear & Greed: int((20 - 60 + 100)/2) = int(60/2) = 30
        assert s.fear_greed_index == 30

    def test_neutral_exact_threshold(self):
        # bp = 55.0 (not > 55: neutral), brp = 45.0
        s = compute_sentiment(100, 55, 45)
        assert s.overall == "neutral"

    def test_sentiment_above_threshold(self):
        # bp = 56.0 -> bullish
        s = compute_sentiment(100, 56, 20)
        assert s.overall == "bullish"

    def test_fear_greed_clamped_min(self):
        # 0 up, 100 down -> fg = int((0 - 100 + 100)/2) = 0
        s = compute_sentiment(100, 0, 100)
        assert s.fear_greed_index == 0

    def test_fear_greed_clamped_max(self):
        # 100 up, 0 down -> fg = int((100 - 0 + 100)/2) = 100
        s = compute_sentiment(100, 100, 0)
        assert s.fear_greed_index == 100

    def test_equal_up_down(self):
        # 40 up, 40 down, 20 neutral
        s = compute_sentiment(100, 40, 40)
        assert s.overall == "neutral"
        # fg = int((40-40+100)/2) = 50
        assert s.fear_greed_index == 50

    def test_updated_at_is_set(self):
        s = compute_sentiment(10, 5, 3)
        assert s.updated_at  # non-empty ISO string
        assert "T" in s.updated_at  # ISO format


# ===============================================================
# build_market_overview
# ===============================================================

class TestBuildMarketOverview:
    def _make_sentiment(self) -> SentimentData:
        return compute_sentiment(100, 60, 20)

    def _make_index(self) -> IndexData:
        return build_index_data(
            name="KOSPI", symbol="KS11",
            current_price=Decimal("2500"), previous_close=Decimal("2450"),
            last_updated="2025-01-01T09:00:00",
        )

    def _make_mover(self) -> StockMoverData:
        return build_stock_mover_data(
            symbol="005930", name="Samsung",
            current_price=Decimal("70000"), previous_close=Decimal("65000"),
            volume=1_000_000, market_cap=Decimal("400000000000"),
        )

    def test_build_overview(self):
        idx = self._make_index()
        mover = self._make_mover()
        sent = self._make_sentiment()
        overview = build_market_overview(
            indices=[idx],
            top_gainers=[mover],
            top_losers=[],
            most_active=[mover],
            sentiment=sent,
        )
        assert isinstance(overview, MarketOverviewData)
        assert len(overview.indices) == 1
        assert len(overview.top_gainers) == 1
        assert len(overview.top_losers) == 0
        assert overview.sentiment.overall == "bullish"
        assert overview.updated_at  # non-empty

    def test_empty_overview(self):
        sent = self._make_sentiment()
        overview = build_market_overview(
            indices=[], top_gainers=[], top_losers=[],
            most_active=[], sentiment=sent,
        )
        assert overview.indices == []
        assert overview.top_gainers == []


# ===============================================================
# VO Immutability
# ===============================================================

class TestVOImmutability:
    def test_price_change_frozen(self):
        pc = PriceChange(change=Decimal("1"), change_percent=0.5)
        with pytest.raises(dataclasses.FrozenInstanceError):
            pc.change = Decimal("2")  # type: ignore[misc]

    def test_index_data_frozen(self):
        idx = IndexData(name="X", code="Y", value=Decimal("1"), change=Decimal("0"), change_percent=0.0, timestamp="t")
        with pytest.raises(dataclasses.FrozenInstanceError):
            idx.value = Decimal("999")  # type: ignore[misc]

    def test_stock_mover_data_frozen(self):
        m = StockMoverData(symbol="A", name="B", price=Decimal("1"), change=Decimal("0"), change_percent=0.0, volume=0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            m.price = Decimal("999")  # type: ignore[misc]

    def test_sentiment_data_frozen(self):
        s = SentimentData(overall="neutral", bullish_percent=0.0, bearish_percent=0.0, neutral_percent=0.0, fear_greed_index=50, updated_at="t")
        with pytest.raises(dataclasses.FrozenInstanceError):
            s.overall = "bullish"  # type: ignore[misc]

    def test_market_overview_data_frozen(self):
        s = SentimentData(overall="neutral", bullish_percent=0.0, bearish_percent=0.0, neutral_percent=0.0, fear_greed_index=50, updated_at="t")
        o = MarketOverviewData(indices=[], top_gainers=[], top_losers=[], most_active=[], sentiment=s, updated_at="t")
        with pytest.raises(dataclasses.FrozenInstanceError):
            o.updated_at = "x"  # type: ignore[misc]


# ===============================================================
# Constants
# ===============================================================

class TestConstants:
    def test_thresholds(self):
        assert BULLISH_THRESHOLD == 55.0
        assert BEARISH_THRESHOLD == 55.0

    def test_default_fear_greed(self):
        assert DEFAULT_FEAR_GREED == 50
