"""
Unit tests for backend.app.application.services.circuit_breaker_mgmt_service

Tests cover CircuitBreakerEventLog and CircuitBreakerMgmtService
with fully injected callables -- no real circuit breakers needed.
"""
from __future__ import annotations

import dataclasses
from enum import Enum
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock

import pytest

from app.application.services.circuit_breaker_mgmt_service import (
    CircuitBreakerEventLog,
    CircuitBreakerMgmtService,
    GetAllStatsFn,
    GetBreakerFn,
    ResetAllBreakersFn,
)
from app.domain.entities.circuit_breaker_mgmt import (
    BreakerEvent,
    BreakerHealthSummary,
    BreakerResetAllResult,
    BreakerResetResult,
    BreakerStatusDetail,
    MAX_CIRCUIT_BREAKER_EVENTS,
)


# --- Helpers ------------------------------------------------------


class FakeState(Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class FakeBreaker:
    """Minimal fake circuit breaker for injection."""
    def __init__(self, name: str, state: str = "CLOSED", failure_count: int = 0):
        self._name = name
        self.state = FakeState(state)
        self._failure_count = failure_count

    def get_stats(self) -> Dict[str, Any]:
        return {
            "name": self._name,
            "state": self.state.value,
            "failure_count": self._failure_count,
            "success_count": 0,
            "last_failure_time": None,
        }

    def reset(self):
        self.state = FakeState.CLOSED

    def force_open(self):
        self.state = FakeState.OPEN


def _make_stats(names_states: list[tuple[str, str]]) -> List[Dict[str, Any]]:
    return [
        {
            "name": n,
            "state": s,
            "failure_count": 0,
            "success_count": 0,
            "last_failure_time": None,
        }
        for n, s in names_states
    ]


def _make_service(
    breakers: Optional[Dict[str, FakeBreaker]] = None,
    stats: Optional[List[Dict[str, Any]]] = None,
    event_log: Optional[CircuitBreakerEventLog] = None,
) -> CircuitBreakerMgmtService:
    breakers = breakers or {}
    stats = stats or []
    log = event_log or CircuitBreakerEventLog()

    def _get_breaker(name: str):
        return breakers[name]

    def _get_all_stats():
        return stats

    def _reset_all():
        for b in breakers.values():
            b.reset()

    return CircuitBreakerMgmtService(
        get_breaker_fn=_get_breaker,
        get_all_stats_fn=_get_all_stats,
        reset_all_fn=_reset_all,
        event_log=log,
    )


# --- CircuitBreakerEventLog --------------------------------------


class TestEventLog:
    def test_record_creates_event(self):
        log = CircuitBreakerEventLog()
        evt = log.record("db", "force_open", "CLOSED", "OPEN")
        assert isinstance(evt, BreakerEvent)
        assert evt.breaker_name == "db"

    def test_total(self):
        log = CircuitBreakerEventLog()
        assert log.total == 0
        log.record("a", "x", "A", "B")
        log.record("b", "y", "C", "D")
        assert log.total == 2

    def test_list_all(self):
        log = CircuitBreakerEventLog()
        log.record("a", "x", "A", "B")
        log.record("b", "y", "C", "D")
        all_events = log.list_all()
        assert len(all_events) == 2
        assert all_events[0].breaker_name == "a"

    def test_maxlen_enforcement(self):
        log = CircuitBreakerEventLog(maxlen=3)
        for i in range(5):
            log.record(f"b{i}", "test", "A", "B")
        assert log.total == 3

    def test_query_limit(self):
        log = CircuitBreakerEventLog()
        for i in range(10):
            log.record("db", "test", "A", "B")
        result = log.query(limit=3)
        assert len(result) == 3

    def test_query_breaker_name(self):
        log = CircuitBreakerEventLog()
        log.record("db", "test", "A", "B")
        log.record("redis", "test", "A", "B")
        log.record("db", "test", "A", "B")
        result = log.query(breaker_name="redis")
        assert len(result) == 1
        assert result[0].breaker_name == "redis"

    def test_query_returns_reversed(self):
        log = CircuitBreakerEventLog()
        log.record("a", "first", "A", "B")
        log.record("a", "second", "A", "B")
        result = log.query()
        assert result[0].action == "second"
        assert result[1].action == "first"

    def test_default_maxlen(self):
        log = CircuitBreakerEventLog()
        assert log._events.maxlen == MAX_CIRCUIT_BREAKER_EVENTS


# --- CircuitBreakerMgmtService -----------------------------------


class TestMgmtServiceGetAllStatuses:
    def test_returns_status_list(self):
        stats = _make_stats([("db", "CLOSED"), ("redis", "OPEN")])
        svc = _make_service(stats=stats)
        result = svc.get_all_statuses()
        assert len(result) == 2
        assert isinstance(result[0], BreakerStatusDetail)
        assert result[1].is_open is True

    def test_empty(self):
        svc = _make_service(stats=[])
        assert svc.get_all_statuses() == []


class TestMgmtServiceGetStatus:
    def test_returns_single_status(self):
        breaker = FakeBreaker("db", "CLOSED")
        svc = _make_service(breakers={"db": breaker})
        result = svc.get_status("db")
        assert isinstance(result, BreakerStatusDetail)
        assert result.name == "db"
        assert result.is_closed is True


class TestMgmtServiceResetBreaker:
    def test_resets_and_returns_result(self):
        breaker = FakeBreaker("db", "OPEN")
        svc = _make_service(breakers={"db": breaker})
        result = svc.reset_breaker("db")
        assert isinstance(result, BreakerResetResult)
        assert result.previous_state == "OPEN"
        assert result.current_state == "CLOSED"
        assert breaker.state == FakeState.CLOSED


class TestMgmtServiceResetAll:
    def test_resets_all(self):
        b1 = FakeBreaker("db", "OPEN")
        b2 = FakeBreaker("redis", "OPEN")
        stats = _make_stats([("db", "OPEN"), ("redis", "OPEN")])
        svc = _make_service(breakers={"db": b1, "redis": b2}, stats=stats)
        result = svc.reset_all()
        assert isinstance(result, BreakerResetAllResult)
        assert result.reset_count == 2
        assert b1.state == FakeState.CLOSED
        assert b2.state == FakeState.CLOSED


class TestMgmtServiceForceOpen:
    def test_force_opens_and_records_event(self):
        breaker = FakeBreaker("api", "CLOSED")
        log = CircuitBreakerEventLog()
        svc = _make_service(breakers={"api": breaker}, event_log=log)
        result = svc.force_open("api")
        assert isinstance(result, BreakerResetResult)
        assert result.current_state == "OPEN"
        assert breaker.state == FakeState.OPEN
        assert log.total == 1
        assert log.list_all()[0].action == "force_open"


class TestMgmtServiceHealthCheck:
    def test_healthy(self):
        stats = _make_stats([("db", "CLOSED"), ("redis", "CLOSED")])
        svc = _make_service(stats=stats)
        result = svc.health_check()
        assert isinstance(result, BreakerHealthSummary)
        assert result.healthy is True

    def test_unhealthy(self):
        stats = _make_stats([("db", "CLOSED"), ("redis", "OPEN")])
        svc = _make_service(stats=stats)
        result = svc.health_check()
        assert result.healthy is False
        assert "redis" in result.open_circuits


class TestMgmtServiceGetEvents:
    def test_returns_events(self):
        log = CircuitBreakerEventLog()
        log.record("db", "force_open", "CLOSED", "OPEN")
        svc = _make_service(event_log=log)
        events = svc.get_events(limit=10)
        assert len(events) == 1

    def test_empty(self):
        svc = _make_service()
        assert svc.get_events() == []
