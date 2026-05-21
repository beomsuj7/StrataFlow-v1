"""
Unit tests for backend.app.domain.entities.circuit_breaker_mgmt

Tests cover every constant, frozen VO, and pure function
with boundary / happy / edge cases.
"""
from __future__ import annotations

import dataclasses

import pytest

from app.domain.entities.circuit_breaker_mgmt import (
    # Constants
    DEFAULT_EVENT_LIMIT,
    MAX_CIRCUIT_BREAKER_EVENTS,
    STATE_CLOSED,
    STATE_HALF_OPEN,
    STATE_OPEN,
    # VOs
    BreakerEvent,
    BreakerHealthSummary,
    BreakerResetAllResult,
    BreakerResetResult,
    BreakerStatusDetail,
    # Pure functions
    build_breaker_status,
    build_breaker_status_list,
    build_force_open_result,
    build_reset_all_result,
    build_reset_result,
    classify_health,
    create_breaker_event,
    filter_events,
)


# --- Constants ----------------------------------------------------


class TestConstants:
    def test_max_events(self):
        assert MAX_CIRCUIT_BREAKER_EVENTS == 200

    def test_default_event_limit(self):
        assert DEFAULT_EVENT_LIMIT == 50

    def test_state_closed(self):
        assert STATE_CLOSED == "CLOSED"

    def test_state_open(self):
        assert STATE_OPEN == "OPEN"

    def test_state_half_open(self):
        assert STATE_HALF_OPEN == "HALF_OPEN"


# --- VO Immutability ---------------------------------------------


class TestVOFrozen:
    def test_breaker_status_detail_frozen(self):
        s = BreakerStatusDetail(
            name="db", state="CLOSED", failure_count=0,
            success_count=0, last_failure_time=None,
            is_open=False, is_closed=True,
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            s.name = "x"  # type: ignore[misc]

    def test_breaker_health_summary_frozen(self):
        h = BreakerHealthSummary(healthy=True, total_circuits=1)
        with pytest.raises(dataclasses.FrozenInstanceError):
            h.healthy = False  # type: ignore[misc]

    def test_breaker_event_frozen(self):
        e = BreakerEvent(
            breaker_name="x", action="reset",
            previous_state="OPEN", new_state="CLOSED",
            timestamp=1.0,
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            e.action = "y"  # type: ignore[misc]

    def test_breaker_reset_result_frozen(self):
        r = BreakerResetResult(
            name="x", previous_state="OPEN",
            current_state="CLOSED", message="ok",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.name = "y"  # type: ignore[misc]

    def test_breaker_reset_all_result_frozen(self):
        r = BreakerResetAllResult(reset_count=3, message="ok")
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.reset_count = 0  # type: ignore[misc]


class TestVOCreation:
    def test_breaker_status_detail_fields(self):
        s = BreakerStatusDetail(
            name="redis", state="OPEN", failure_count=5,
            success_count=0, last_failure_time=1000.0,
            is_open=True, is_closed=False,
        )
        assert s.name == "redis"
        assert s.is_open is True
        assert s.last_failure_time == 1000.0

    def test_breaker_health_summary_defaults(self):
        h = BreakerHealthSummary(healthy=True)
        assert h.open_circuits == []
        assert h.half_open_circuits == []
        assert h.total_circuits == 0

    def test_breaker_event_fields(self):
        e = BreakerEvent(
            breaker_name="db", action="force_open",
            previous_state="CLOSED", new_state="OPEN",
            timestamp=12345.0,
        )
        assert e.breaker_name == "db"
        assert e.timestamp == 12345.0


# --- build_breaker_status ----------------------------------------


class TestBuildBreakerStatus:
    STAT_CLOSED = {
        "name": "database",
        "state": "CLOSED",
        "failure_count": 0,
        "success_count": 10,
        "last_failure_time": None,
    }
    STAT_OPEN = {
        "name": "redis",
        "state": "OPEN",
        "failure_count": 5,
        "success_count": 0,
        "last_failure_time": 999.9,
    }

    def test_closed_state(self):
        s = build_breaker_status(self.STAT_CLOSED)
        assert s.is_closed is True
        assert s.is_open is False
        assert s.failure_count == 0

    def test_open_state(self):
        s = build_breaker_status(self.STAT_OPEN)
        assert s.is_open is True
        assert s.is_closed is False

    def test_half_open_state(self):
        stat = {**self.STAT_CLOSED, "state": "HALF_OPEN"}
        s = build_breaker_status(stat)
        assert s.is_open is False
        assert s.is_closed is False
        assert s.state == "HALF_OPEN"

    def test_custom_state_values(self):
        stat = {**self.STAT_CLOSED, "state": "custom_open"}
        s = build_breaker_status(stat, open_value="custom_open", closed_value="custom_closed")
        assert s.is_open is True

    def test_returns_frozen_vo(self):
        s = build_breaker_status(self.STAT_CLOSED)
        assert dataclasses.is_dataclass(s) and not isinstance(s, type)

    def test_missing_last_failure_time(self):
        stat = {"name": "x", "state": "CLOSED", "failure_count": 0, "success_count": 0}
        s = build_breaker_status(stat)
        assert s.last_failure_time is None


# --- build_breaker_status_list -----------------------------------


class TestBuildBreakerStatusList:
    def test_empty_list(self):
        assert build_breaker_status_list([]) == []

    def test_multiple_stats(self):
        stats = [
            {"name": "a", "state": "CLOSED", "failure_count": 0, "success_count": 0, "last_failure_time": None},
            {"name": "b", "state": "OPEN", "failure_count": 3, "success_count": 0, "last_failure_time": 1.0},
        ]
        result = build_breaker_status_list(stats)
        assert len(result) == 2
        assert result[0].name == "a"
        assert result[1].is_open is True


# --- classify_health ---------------------------------------------


class TestClassifyHealth:
    def test_all_closed_healthy(self):
        stats = [
            {"name": "a", "state": "CLOSED"},
            {"name": "b", "state": "CLOSED"},
        ]
        h = classify_health(stats)
        assert h.healthy is True
        assert h.open_circuits == []
        assert h.total_circuits == 2

    def test_one_open_unhealthy(self):
        stats = [
            {"name": "a", "state": "CLOSED"},
            {"name": "b", "state": "OPEN"},
        ]
        h = classify_health(stats)
        assert h.healthy is False
        assert h.open_circuits == ["b"]

    def test_half_open_detected(self):
        stats = [
            {"name": "a", "state": "HALF_OPEN"},
            {"name": "b", "state": "CLOSED"},
        ]
        h = classify_health(stats)
        assert h.healthy is True  # half-open doesn't make it unhealthy
        assert h.half_open_circuits == ["a"]

    def test_empty_stats(self):
        h = classify_health([])
        assert h.healthy is True
        assert h.total_circuits == 0

    def test_all_open(self):
        stats = [{"name": "x", "state": "OPEN"}, {"name": "y", "state": "OPEN"}]
        h = classify_health(stats)
        assert h.healthy is False
        assert len(h.open_circuits) == 2

    def test_frozen(self):
        h = classify_health([])
        with pytest.raises(dataclasses.FrozenInstanceError):
            h.healthy = False  # type: ignore[misc]


# --- create_breaker_event ----------------------------------------


class TestCreateBreakerEvent:
    def test_with_epoch(self):
        e = create_breaker_event("db", "force_open", "CLOSED", "OPEN", epoch=42.0)
        assert e.breaker_name == "db"
        assert e.action == "force_open"
        assert e.timestamp == 42.0

    def test_without_epoch_uses_time(self):
        e = create_breaker_event("db", "reset", "OPEN", "CLOSED")
        assert isinstance(e.timestamp, float)
        assert e.timestamp > 0

    def test_frozen(self):
        e = create_breaker_event("x", "y", "A", "B", epoch=1.0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            e.action = "z"  # type: ignore[misc]


# --- build_reset_result ------------------------------------------


class TestBuildResetResult:
    def test_default_current_state(self):
        r = build_reset_result("db", "OPEN")
        assert r.current_state == "CLOSED"
        assert "db" in r.message
        assert "CLOSED" in r.message

    def test_custom_current_state(self):
        r = build_reset_result("db", "OPEN", current_state="HALF_OPEN")
        assert r.current_state == "HALF_OPEN"

    def test_frozen(self):
        r = build_reset_result("x", "OPEN")
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.name = "y"  # type: ignore[misc]


# --- build_force_open_result -------------------------------------


class TestBuildForceOpenResult:
    def test_result(self):
        r = build_force_open_result("redis", "CLOSED")
        assert r.current_state == "OPEN"
        assert "redis" in r.message
        assert "강제" in r.message

    def test_previous_state_preserved(self):
        r = build_force_open_result("api", "HALF_OPEN")
        assert r.previous_state == "HALF_OPEN"


# --- build_reset_all_result --------------------------------------


class TestBuildResetAllResult:
    def test_result(self):
        r = build_reset_all_result(5)
        assert r.reset_count == 5
        assert "5" in r.message
        assert "CLOSED" in r.message

    def test_zero(self):
        r = build_reset_all_result(0)
        assert r.reset_count == 0


# --- filter_events -----------------------------------------------


class TestFilterEvents:
    @staticmethod
    def _make_events(n: int, name: str = "db") -> list[BreakerEvent]:
        return [
            BreakerEvent(
                breaker_name=name, action="test",
                previous_state="A", new_state="B",
                timestamp=float(i),
            )
            for i in range(n)
        ]

    def test_no_filter_returns_all_reversed(self):
        events = self._make_events(3)
        result = filter_events(events)
        assert len(result) == 3
        # Most recent first
        assert result[0].timestamp == 2.0
        assert result[-1].timestamp == 0.0

    def test_limit(self):
        events = self._make_events(10)
        result = filter_events(events, limit=3)
        assert len(result) == 3
        # Should get the last 3, reversed
        assert result[0].timestamp == 9.0

    def test_breaker_name_filter(self):
        events = self._make_events(3, name="db") + self._make_events(2, name="redis")
        result = filter_events(events, breaker_name="redis")
        assert len(result) == 2
        assert all(e.breaker_name == "redis" for e in result)

    def test_breaker_name_filter_no_match(self):
        events = self._make_events(3)
        result = filter_events(events, breaker_name="nonexistent")
        assert result == []

    def test_empty_events(self):
        assert filter_events([]) == []

    def test_limit_larger_than_events(self):
        events = self._make_events(2)
        result = filter_events(events, limit=100)
        assert len(result) == 2

    def test_combined_filter_and_limit(self):
        db_events = self._make_events(5, name="db")
        redis_events = self._make_events(10, name="redis")
        all_events = db_events + redis_events
        result = filter_events(all_events, breaker_name="redis", limit=3)
        assert len(result) == 3
        assert all(e.breaker_name == "redis" for e in result)
