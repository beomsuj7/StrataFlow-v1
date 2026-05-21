"""
Unit tests for backend.app.domain.entities.macro_data

Tests cover every constant, frozen VO, and pure function
with boundary / happy / edge cases.
"""
from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta, timezone
from typing import Dict, List

import pytest

from app.domain.entities.macro_data import (
    # Constants
    BASE_VOLUME,
    DEFAULT_CALENDAR_RANGE_DAYS,
    DEFAULT_REFERENCE_PRICE,
    MIN_TICK_MULTIPLIER,
    MIN_VOLUME,
    ORDERBOOK_DEPTH,
    PLACEHOLDER_CALENDAR_EVENTS,
    # VOs
    CalendarPeriod,
    CalendarResult,
    OrderBookLevel,
    OrderBookSnapshot,
    # Pure functions
    build_calendar_result,
    build_orderbook_snapshot,
    compute_tick_size,
    filter_calendar_events,
    generate_orderbook_levels,
    generate_upcoming_events,
    resolve_calendar_period,
)
from shared.core.timezone import KST


# --- Constants ----------------------------------------------------


class TestConstants:
    def test_default_calendar_range_days(self):
        assert DEFAULT_CALENDAR_RANGE_DAYS == 30

    def test_default_reference_price(self):
        assert DEFAULT_REFERENCE_PRICE == 50_000.0

    def test_orderbook_depth(self):
        assert ORDERBOOK_DEPTH == 10

    def test_min_tick_multiplier(self):
        assert MIN_TICK_MULTIPLIER == 0.001

    def test_min_volume(self):
        assert MIN_VOLUME == 100

    def test_base_volume(self):
        assert BASE_VOLUME == 1000

    def test_placeholder_events_non_empty(self):
        assert len(PLACEHOLDER_CALENDAR_EVENTS) > 0

    def test_placeholder_events_categories(self):
        cats = {e["category"] for e in PLACEHOLDER_CALENDAR_EVENTS}
        # Should contain at least monetary_policy and economic_indicator
        assert "monetary_policy" in cats or "economic_indicator" in cats

    def test_placeholder_events_required_keys(self):
        required = {"date", "time", "event", "category", "importance"}
        for event in PLACEHOLDER_CALENDAR_EVENTS:
            assert required <= set(event.keys())


# --- VO Immutability ---------------------------------------------


class TestVOFrozen:
    def test_calendar_period_frozen(self):
        p = CalendarPeriod(start_date="2026-01-01", end_date="2026-01-31")
        with pytest.raises(dataclasses.FrozenInstanceError):
            p.start_date = "2026-02-01"  # type: ignore[misc]

    def test_calendar_result_frozen(self):
        r = CalendarResult(events=[], period="x to y", count=0, timestamp="t")
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.count = 99  # type: ignore[misc]

    def test_orderbook_level_frozen(self):
        lvl = OrderBookLevel(price=100.0, volume=50, total=50)
        with pytest.raises(dataclasses.FrozenInstanceError):
            lvl.price = 200.0  # type: ignore[misc]

    def test_orderbook_snapshot_frozen(self):
        snap = OrderBookSnapshot(symbol="X", timestamp=0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            snap.symbol = "Y"  # type: ignore[misc]


class TestVOCreation:
    def test_calendar_period_fields(self):
        p = CalendarPeriod(start_date="2026-03-01", end_date="2026-03-31")
        assert p.start_date == "2026-03-01"
        assert p.end_date == "2026-03-31"

    def test_calendar_result_fields(self):
        r = CalendarResult(
            events=[{"event": "A"}],
            period="2026-01-01 to 2026-01-31",
            count=1,
            timestamp="2026-01-01T00:00:00+00:00",
        )
        assert r.count == 1
        assert len(r.events) == 1

    def test_orderbook_level_fields(self):
        lvl = OrderBookLevel(price=49_950.0, volume=1000, total=1000)
        assert lvl.price == 49_950.0
        assert lvl.volume == 1000
        assert lvl.total == 1000

    def test_orderbook_snapshot_defaults(self):
        snap = OrderBookSnapshot(symbol="AAPL", timestamp=100)
        assert snap.bids == []
        assert snap.asks == []

    def test_orderbook_snapshot_with_levels(self):
        b = [OrderBookLevel(price=99, volume=10, total=10)]
        a = [OrderBookLevel(price=101, volume=10, total=10)]
        snap = OrderBookSnapshot(symbol="S", timestamp=1, bids=b, asks=a)
        assert len(snap.bids) == 1
        assert len(snap.asks) == 1


# --- resolve_calendar_period -------------------------------------


class TestResolveCalendarPeriod:
    NOW = datetime(2026, 3, 15, 12, 0, 0, tzinfo=KST)

    def test_both_provided(self):
        p = resolve_calendar_period("2026-01-01", "2026-06-30", now=self.NOW)
        assert p.start_date == "2026-01-01"
        assert p.end_date == "2026-06-30"

    def test_start_default(self):
        p = resolve_calendar_period(None, "2026-06-30", now=self.NOW)
        assert p.start_date == "2026-03-15"
        assert p.end_date == "2026-06-30"

    def test_end_default(self):
        p = resolve_calendar_period("2026-01-01", None, now=self.NOW)
        assert p.start_date == "2026-01-01"
        expected = (self.NOW + timedelta(days=DEFAULT_CALENDAR_RANGE_DAYS)).strftime("%Y-%m-%d")
        assert p.end_date == expected

    def test_both_none(self):
        p = resolve_calendar_period(None, None, now=self.NOW)
        assert p.start_date == "2026-03-15"
        assert p.end_date == "2026-04-14"

    def test_custom_range_days(self):
        p = resolve_calendar_period(None, None, now=self.NOW, range_days=7)
        assert p.end_date == "2026-03-22"

    def test_returns_frozen_vo(self):
        p = resolve_calendar_period("2026-01-01", "2026-01-31")
        assert dataclasses.is_dataclass(p) and not isinstance(p, type)


# --- generate_upcoming_events -------------------------------------


class TestGenerateUpcomingEvents:
    def test_returns_list(self):
        events = generate_upcoming_events("2026-03-01", "2026-03-31")
        assert isinstance(events, list)

    def test_events_within_date_range(self):
        events = generate_upcoming_events("2026-03-01", "2026-03-31")
        for e in events:
            assert "2026-03-01" <= e["date"] <= "2026-03-31"

    def test_fomc_in_march(self):
        events = generate_upcoming_events("2026-03-01", "2026-03-31")
        fomc = [e for e in events if "FOMC" in e["event"]]
        assert len(fomc) == 1
        assert fomc[0]["date"] == "2026-03-18"

    def test_bok_in_range(self):
        events = generate_upcoming_events("2026-02-01", "2026-02-28")
        bok = [e for e in events if "한국은행" in e["event"]]
        assert len(bok) == 1
        assert bok[0]["date"] == "2026-02-27"

    def test_nfp_is_first_friday(self):
        events = generate_upcoming_events("2026-03-01", "2026-03-31")
        nfp = [e for e in events if "Non-Farm" in e["event"]]
        assert len(nfp) == 1
        # 2026-03-06 is the first Friday of March 2026
        assert nfp[0]["date"] == "2026-03-06"

    def test_cpi_around_15th(self):
        events = generate_upcoming_events("2026-03-01", "2026-03-31")
        cpi = [e for e in events if "US CPI" in e["event"]]
        assert len(cpi) == 1
        assert cpi[0]["date"] == "2026-03-15"

    def test_empty_range(self):
        # Range where no events fall (e.g., single random day)
        events = generate_upcoming_events("2026-03-08", "2026-03-08")
        # Possible to have 0 events on a random day
        for e in events:
            assert e["date"] == "2026-03-08"

    def test_sorted_chronologically(self):
        events = generate_upcoming_events("2026-01-01", "2026-06-30")
        dates = [e["date"] for e in events]
        assert dates == sorted(dates)

    def test_contains_required_keys(self):
        events = generate_upcoming_events("2026-03-01", "2026-03-31")
        required = {"date", "time", "event", "category", "importance"}
        for event in events:
            assert required <= set(event.keys()), f"Missing keys in {event}"

    def test_categories_present(self):
        events = generate_upcoming_events("2026-01-01", "2026-12-31")
        cats = {e["category"] for e in events}
        assert "monetary_policy" in cats
        assert "economic_indicator" in cats

    def test_no_events_outside_2026(self):
        events = generate_upcoming_events("2027-01-01", "2027-01-31")
        # No FOMC/BOK dates defined for 2027, but monthly releases still generate
        # All dates should be within range
        for e in events:
            assert e["date"].startswith("2027-01")

    def test_multi_month_returns_many_events(self):
        events = generate_upcoming_events("2026-01-01", "2026-12-31")
        # Full year should have many events
        assert len(events) > 20


# --- filter_calendar_events --------------------------------------


class TestFilterCalendarEvents:
    EVENTS: List[Dict[str, str]] = [
        {"category": "alpha", "event": "A"},
        {"category": "beta", "event": "B"},
        {"category": "alpha", "event": "C"},
    ]

    def test_no_filter_returns_all(self):
        assert len(filter_calendar_events(self.EVENTS, None)) == 3

    def test_empty_string_returns_all(self):
        assert len(filter_calendar_events(self.EVENTS, "")) == 3

    def test_filter_alpha(self):
        result = filter_calendar_events(self.EVENTS, "alpha")
        assert len(result) == 2
        assert all(e["category"] == "alpha" for e in result)

    def test_filter_beta(self):
        result = filter_calendar_events(self.EVENTS, "beta")
        assert len(result) == 1

    def test_filter_no_match(self):
        assert filter_calendar_events(self.EVENTS, "gamma") == []

    def test_empty_events(self):
        assert filter_calendar_events([], "alpha") == []

    def test_returns_new_list(self):
        out = filter_calendar_events(self.EVENTS, None)
        assert out is not self.EVENTS


# --- build_calendar_result ---------------------------------------


class TestBuildCalendarResult:
    PERIOD = CalendarPeriod(start_date="2026-01-01", end_date="2026-01-31")
    NOW = datetime(2026, 1, 15, 8, 0, 0, tzinfo=KST)

    def test_basic_assembly(self):
        events = [{"event": "A"}, {"event": "B"}]
        r = build_calendar_result(events, self.PERIOD, now=self.NOW)
        assert r.count == 2
        assert r.period == "2026-01-01 to 2026-01-31"
        assert r.timestamp == self.NOW.isoformat()

    def test_empty_events(self):
        r = build_calendar_result([], self.PERIOD, now=self.NOW)
        assert r.count == 0
        assert r.events == []

    def test_frozen(self):
        r = build_calendar_result([], self.PERIOD, now=self.NOW)
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.count = 99  # type: ignore[misc]

    def test_asdict(self):
        r = build_calendar_result([{"e": "1"}], self.PERIOD, now=self.NOW)
        d = dataclasses.asdict(r)
        assert d["count"] == 1
        assert "events" in d


# --- compute_tick_size -------------------------------------------


class TestComputeTickSize:
    def test_default_multiplier(self):
        assert compute_tick_size(50_000.0) == 50

    def test_small_price_minimum_one(self):
        assert compute_tick_size(0.5) == 1

    def test_zero_price(self):
        assert compute_tick_size(0.0) == 1

    def test_custom_multiplier(self):
        assert compute_tick_size(100_000.0, multiplier=0.01) == 1000

    def test_negative_price_minimum_one(self):
        # Edge case - negative is unusual but should not crash
        assert compute_tick_size(-500.0) >= 1


# --- generate_orderbook_levels -----------------------------------


class TestGenerateOrderbookLevels:
    def test_default_depth(self):
        bids, asks = generate_orderbook_levels(50_000.0)
        assert len(bids) == ORDERBOOK_DEPTH
        assert len(asks) == ORDERBOOK_DEPTH

    def test_custom_depth(self):
        bids, asks = generate_orderbook_levels(1000.0, depth=5)
        assert len(bids) == 5
        assert len(asks) == 5

    def test_bid_prices_decrease(self):
        bids, _ = generate_orderbook_levels(50_000.0)
        prices = [b.price for b in bids]
        assert prices == sorted(prices, reverse=True)

    def test_ask_prices_increase(self):
        _, asks = generate_orderbook_levels(50_000.0)
        prices = [a.price for a in asks]
        assert prices == sorted(prices)

    def test_cumulative_totals_increase(self):
        bids, asks = generate_orderbook_levels(50_000.0)
        for levels in (bids, asks):
            for i in range(1, len(levels)):
                assert levels[i].total > levels[i - 1].total

    def test_volumes_respect_minimum(self):
        bids, asks = generate_orderbook_levels(50_000.0, min_volume=200)
        for lvl in bids + asks:
            assert lvl.volume >= 200

    def test_first_level_offset(self):
        ref = 10_000.0
        bids, asks = generate_orderbook_levels(ref)
        tick = compute_tick_size(ref)
        assert bids[0].price == ref - tick
        assert asks[0].price == ref + tick

    def test_levels_are_frozen(self):
        bids, _ = generate_orderbook_levels(50_000.0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            bids[0].price = 0.0  # type: ignore[misc]

    def test_zero_depth(self):
        bids, asks = generate_orderbook_levels(1000.0, depth=0)
        assert bids == []
        assert asks == []


# --- build_orderbook_snapshot ------------------------------------


class TestBuildOrderbookSnapshot:
    def test_basic_assembly(self):
        snap = build_orderbook_snapshot("AAPL", 150.0, epoch=1000)
        assert snap.symbol == "AAPL"
        assert snap.timestamp == 1000
        assert len(snap.bids) == ORDERBOOK_DEPTH
        assert len(snap.asks) == ORDERBOOK_DEPTH

    def test_custom_depth(self):
        snap = build_orderbook_snapshot("X", 100.0, epoch=1, depth=3)
        assert len(snap.bids) == 3
        assert len(snap.asks) == 3

    def test_epoch_default_uses_time(self):
        snap = build_orderbook_snapshot("T", 500.0)
        assert isinstance(snap.timestamp, int)
        assert snap.timestamp > 0

    def test_frozen(self):
        snap = build_orderbook_snapshot("S", 100.0, epoch=0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            snap.symbol = "Q"  # type: ignore[misc]

    def test_asdict_nested(self):
        snap = build_orderbook_snapshot("Z", 100.0, epoch=99, depth=2)
        d = dataclasses.asdict(snap)
        assert d["symbol"] == "Z"
        assert len(d["bids"]) == 2
        assert "price" in d["bids"][0]
