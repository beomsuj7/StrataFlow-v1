"""
Unit tests for backend.app.application.services.macro_data_service

Tests cover MacroDataService with injected callables -- no DB needed.
"""
from __future__ import annotations

import dataclasses
from typing import Optional

import pytest

from app.application.services.macro_data_service import (
    GetLatestPriceFn,
    MacroDataService,
)
from app.domain.entities.macro_data import (
    DEFAULT_REFERENCE_PRICE,
    ORDERBOOK_DEPTH,
    CalendarResult,
    OrderBookSnapshot,
)


# --- Helpers ------------------------------------------------------


def _make_price_fn(price: Optional[float] = None) -> GetLatestPriceFn:
    """Build a fake ``get_latest_price`` that returns *price*."""
    async def _fn(symbol: str) -> Optional[float]:
        return price
    return _fn


def _make_service(price: Optional[float] = None) -> MacroDataService:
    return MacroDataService(get_latest_price_fn=_make_price_fn(price))


# --- Calendar -----------------------------------------------------


class TestGetCalendar:
    @pytest.mark.asyncio
    async def test_all_events_no_filter(self):
        svc = _make_service()
        result = await svc.get_calendar(None, None, None)
        assert isinstance(result, CalendarResult)
        # Dynamic events: should return > 0 real events for default 30-day range
        assert result.count > 0

    @pytest.mark.asyncio
    async def test_category_filter(self):
        svc = _make_service()
        result = await svc.get_calendar("2026-03-01", "2026-03-31", "monetary_policy")
        # March 2026 has FOMC on 3/18 -> at least 1 monetary_policy event
        assert result.count >= 1
        for e in result.events:
            assert e["category"] == "monetary_policy"

    @pytest.mark.asyncio
    async def test_category_filter_no_match(self):
        svc = _make_service()
        result = await svc.get_calendar(None, None, "nonexistent")
        assert result.count == 0
        assert result.events == []

    @pytest.mark.asyncio
    async def test_dates_pass_through(self):
        svc = _make_service()
        result = await svc.get_calendar("2026-06-01", "2026-06-30", None)
        assert "2026-06-01" in result.period
        assert "2026-06-30" in result.period

    @pytest.mark.asyncio
    async def test_result_is_frozen(self):
        svc = _make_service()
        result = await svc.get_calendar(None, None, None)
        with pytest.raises(dataclasses.FrozenInstanceError):
            result.count = 0  # type: ignore[misc]

    @pytest.mark.asyncio
    async def test_asdict_serializable(self):
        svc = _make_service()
        result = await svc.get_calendar(None, None, None)
        d = dataclasses.asdict(result)
        assert isinstance(d, dict)
        assert "events" in d

    @pytest.mark.asyncio
    async def test_timestamp_present(self):
        svc = _make_service()
        result = await svc.get_calendar(None, None, None)
        assert result.timestamp  # non-empty string

    @pytest.mark.asyncio
    async def test_economic_indicator_filter(self):
        svc = _make_service()
        result = await svc.get_calendar("2026-03-01", "2026-03-31", "economic_indicator")
        # March has CPI, NFP, Korean CPI, Korean Trade Balance at minimum
        assert result.count >= 2
        for e in result.events:
            assert e["category"] == "economic_indicator"

    @pytest.mark.asyncio
    async def test_events_within_requested_range(self):
        svc = _make_service()
        result = await svc.get_calendar("2026-05-01", "2026-05-31", None)
        for e in result.events:
            assert "2026-05-01" <= e["date"] <= "2026-05-31"


# --- Orderbook ----------------------------------------------------


class TestGetOrderbook:
    @pytest.mark.asyncio
    async def test_with_price(self):
        svc = _make_service(price=70_000.0)
        snap = await svc.get_orderbook("AAPL")
        assert isinstance(snap, OrderBookSnapshot)
        assert snap.symbol == "AAPL"
        assert len(snap.bids) == ORDERBOOK_DEPTH
        assert len(snap.asks) == ORDERBOOK_DEPTH

    @pytest.mark.asyncio
    async def test_fallback_to_default_price(self):
        from shared.core.exceptions import MarketDataError
        svc = _make_service(price=None)
        with pytest.raises(MarketDataError, match="No price data available for UNKNOWN"):
            await svc.get_orderbook("UNKNOWN")

    @pytest.mark.asyncio
    async def test_timestamp_is_int(self):
        svc = _make_service(price=100.0)
        snap = await svc.get_orderbook("X")
        assert isinstance(snap.timestamp, int)

    @pytest.mark.asyncio
    async def test_frozen(self):
        svc = _make_service(price=100.0)
        snap = await svc.get_orderbook("X")
        with pytest.raises(dataclasses.FrozenInstanceError):
            snap.symbol = "Y"  # type: ignore[misc]

    @pytest.mark.asyncio
    async def test_asdict_nested_levels(self):
        svc = _make_service(price=500.0)
        snap = await svc.get_orderbook("S")
        d = dataclasses.asdict(snap)
        assert "bids" in d and "asks" in d
        assert "price" in d["bids"][0]
        assert "volume" in d["asks"][0]

    @pytest.mark.asyncio
    async def test_injected_fn_called_with_symbol(self):
        called_with = []

        async def _track(symbol: str) -> Optional[float]:
            called_with.append(symbol)
            return 999.0

        svc = MacroDataService(get_latest_price_fn=_track)
        await svc.get_orderbook("TSLA")
        assert called_with == ["TSLA"]

    @pytest.mark.asyncio
    async def test_price_affects_levels(self):
        snap_low = await _make_service(price=100.0).get_orderbook("A")
        snap_high = await _make_service(price=100_000.0).get_orderbook("A")
        # Higher reference -> larger absolute price differences
        assert snap_high.asks[0].price - snap_high.bids[0].price > (
            snap_low.asks[0].price - snap_low.bids[0].price
        )

    @pytest.mark.asyncio
    async def test_exception_in_price_fn_propagates(self):
        async def _boom(symbol: str) -> Optional[float]:
            raise RuntimeError("db down")

        svc = MacroDataService(get_latest_price_fn=_boom)
        with pytest.raises(RuntimeError, match="db down"):
            await svc.get_orderbook("X")
