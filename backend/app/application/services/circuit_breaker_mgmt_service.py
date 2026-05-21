"""
Circuit Breaker Event Log Application Service

Deque-backed in-memory event store for circuit breaker state
changes.  All infrastructure access (breaking / resetting) is
injected via callables so the service is fully testable.
"""
from __future__ import annotations

from collections import deque
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence

from shared.core.logger import get_logger

from app.domain.entities.circuit_breaker_mgmt import (
    MAX_CIRCUIT_BREAKER_EVENTS,
    BreakerEvent,
    BreakerStatusDetail,
    BreakerResetResult,
    BreakerResetAllResult,
    BreakerHealthSummary,
    build_breaker_status_list,
    build_reset_result,
    build_force_open_result,
    build_reset_all_result,
    classify_health,
    create_breaker_event,
    filter_events,
)

logger = get_logger(__name__)


# --- DI callable type aliases ------------------------------------

GetBreakerFn = Callable[[str], Any]
"""``(name) -> CircuitBreaker`` -- retrieve a circuit breaker by name."""

GetAllStatsFn = Callable[[], List[Dict[str, Any]]]
"""``() -> List[Dict]`` -- return stats dicts for all breakers."""

ResetAllBreakersFn = Callable[[], None]
"""``() -> None`` -- reset every circuit breaker."""


# --- Event Log ----------------------------------------------------

class CircuitBreakerEventLog:
    """Deque-backed in-memory event log for circuit breaker changes.

    Thread-safe enough for single-process async (GIL).  Use the
    ``record()`` method to append events and ``query()`` to
    retrieve them.
    """

    def __init__(self, maxlen: int = MAX_CIRCUIT_BREAKER_EVENTS) -> None:
        self._events: deque[BreakerEvent] = deque(maxlen=maxlen)

    # -- mutators --

    def record(
        self,
        breaker_name: str,
        action: str,
        previous_state: str,
        new_state: str,
    ) -> BreakerEvent:
        """Create and append a new event, returning it."""
        evt = create_breaker_event(breaker_name, action, previous_state, new_state)
        self._events.append(evt)
        return evt

    # -- queries --

    def query(
        self,
        *,
        limit: int = 50,
        breaker_name: Optional[str] = None,
    ) -> List[BreakerEvent]:
        """Return filtered events (most-recent first)."""
        return filter_events(
            list(self._events),
            breaker_name=breaker_name,
            limit=limit,
        )

    @property
    def total(self) -> int:
        return len(self._events)

    def list_all(self) -> List[BreakerEvent]:
        return list(self._events)


# --- Orchestrator Service -----------------------------------------

class CircuitBreakerMgmtService:
    """Orchestrator for circuit breaker management endpoints.

    All infrastructure (breaker registry) is injected so the service
    is fully testable without real circuit breakers.
    """

    def __init__(
        self,
        *,
        get_breaker_fn: GetBreakerFn,
        get_all_stats_fn: GetAllStatsFn,
        reset_all_fn: ResetAllBreakersFn,
        event_log: CircuitBreakerEventLog,
    ) -> None:
        self._get_breaker = get_breaker_fn
        self._get_all_stats = get_all_stats_fn
        self._reset_all = reset_all_fn
        self._event_log = event_log

    def get_all_statuses(self) -> List[BreakerStatusDetail]:
        stats = self._get_all_stats()
        return build_breaker_status_list(stats)

    def get_status(self, breaker_name: str) -> BreakerStatusDetail:
        breaker = self._get_breaker(breaker_name)
        stat = breaker.get_stats()
        from app.domain.entities.circuit_breaker_mgmt import build_breaker_status
        return build_breaker_status(stat)

    def reset_breaker(self, breaker_name: str) -> BreakerResetResult:
        breaker = self._get_breaker(breaker_name)
        previous_state = breaker.state.value
        breaker.reset()
        return build_reset_result(breaker_name, previous_state)

    def reset_all(self) -> BreakerResetAllResult:
        stats_before = self._get_all_stats()
        count = len(stats_before)
        self._reset_all()
        return build_reset_all_result(count)

    def force_open(self, breaker_name: str) -> BreakerResetResult:
        breaker = self._get_breaker(breaker_name)
        previous_state = breaker.state.value
        breaker.force_open()
        self._event_log.record(
            breaker_name, "force_open", previous_state, "OPEN",
        )
        return build_force_open_result(breaker_name, previous_state)

    def health_check(self) -> BreakerHealthSummary:
        stats = self._get_all_stats()
        return classify_health(stats)

    def get_events(
        self,
        limit: int = 50,
        breaker_name: Optional[str] = None,
    ) -> List[BreakerEvent]:
        return self._event_log.query(limit=limit, breaker_name=breaker_name)
