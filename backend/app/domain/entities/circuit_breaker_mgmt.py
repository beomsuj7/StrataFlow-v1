"""
Circuit Breaker Management Domain Entities

Frozen value objects and pure functions for circuit breaker
monitoring, health checks, and event logging.
No I/O or framework imports -- fully unit-testable.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence


# --- Constants ----------------------------------------------------

MAX_CIRCUIT_BREAKER_EVENTS: int = 200
"""Maximum number of events retained in the in-memory event log."""

DEFAULT_EVENT_LIMIT: int = 50
"""Default number of events returned when querying the log."""

STATE_CLOSED: str = "CLOSED"
STATE_OPEN: str = "OPEN"
STATE_HALF_OPEN: str = "HALF_OPEN"


# --- Value Objects ------------------------------------------------

@dataclass(frozen=True)
class BreakerStatusDetail:
    """Fully resolved status for one circuit breaker."""
    name: str
    state: str
    failure_count: int
    success_count: int
    last_failure_time: Optional[float]
    is_open: bool
    is_closed: bool


@dataclass(frozen=True)
class BreakerHealthSummary:
    """Quick health-check summary across all breakers."""
    healthy: bool
    open_circuits: List[str] = field(default_factory=list)
    half_open_circuits: List[str] = field(default_factory=list)
    total_circuits: int = 0


@dataclass(frozen=True)
class BreakerEvent:
    """Single circuit breaker state-change event."""
    breaker_name: str
    action: str
    previous_state: str
    new_state: str
    timestamp: float


@dataclass(frozen=True)
class BreakerResetResult:
    """Outcome of resetting a single circuit breaker."""
    name: str
    previous_state: str
    current_state: str
    message: str


@dataclass(frozen=True)
class BreakerResetAllResult:
    """Outcome of resetting all circuit breakers."""
    reset_count: int
    message: str


# --- Pure Functions -----------------------------------------------

def build_breaker_status(
    stat: Dict[str, Any],
    *,
    open_value: str = STATE_OPEN,
    closed_value: str = STATE_CLOSED,
) -> BreakerStatusDetail:
    """Convert a raw stats dict to a frozen ``BreakerStatusDetail``.

    Parameters
    ----------
    stat:
        Dict with keys ``name``, ``state``, ``failure_count``,
        ``success_count``, ``last_failure_time``.
    open_value / closed_value:
        String values to compare against ``stat["state"]``.
    """
    state = stat["state"]
    return BreakerStatusDetail(
        name=stat["name"],
        state=state,
        failure_count=stat["failure_count"],
        success_count=stat["success_count"],
        last_failure_time=stat.get("last_failure_time"),
        is_open=state == open_value,
        is_closed=state == closed_value,
    )


def build_breaker_status_list(
    stats: Sequence[Dict[str, Any]],
) -> List[BreakerStatusDetail]:
    """Convert a sequence of raw stats dicts to a list of VOs."""
    return [build_breaker_status(s) for s in stats]


def classify_health(
    stats: Sequence[Dict[str, Any]],
    *,
    open_value: str = STATE_OPEN,
    half_open_value: str = STATE_HALF_OPEN,
) -> BreakerHealthSummary:
    """Classify the overall health of all circuit breakers.

    Returns a frozen ``BreakerHealthSummary`` indicating which
    breakers are open or half-open.
    """
    open_circuits = [
        s["name"] for s in stats if s["state"] == open_value
    ]
    half_open_circuits = [
        s["name"] for s in stats if s["state"] == half_open_value
    ]
    return BreakerHealthSummary(
        healthy=len(open_circuits) == 0,
        open_circuits=open_circuits,
        half_open_circuits=half_open_circuits,
        total_circuits=len(stats),
    )


def create_breaker_event(
    breaker_name: str,
    action: str,
    previous_state: str,
    new_state: str,
    *,
    epoch: Optional[float] = None,
) -> BreakerEvent:
    """Create a frozen circuit breaker event.

    Parameters
    ----------
    epoch:
        Override for the event timestamp (useful in tests).
        Defaults to ``time.time()``.
    """
    return BreakerEvent(
        breaker_name=breaker_name,
        action=action,
        previous_state=previous_state,
        new_state=new_state,
        timestamp=epoch if epoch is not None else time.time(),
    )


def build_reset_result(
    breaker_name: str,
    previous_state: str,
    current_state: str = STATE_CLOSED,
) -> BreakerResetResult:
    """Build the result VO for a single breaker reset."""
    return BreakerResetResult(
        name=breaker_name,
        previous_state=previous_state,
        current_state=current_state,
        message=f"서킷 브레이커 '{breaker_name}'이(가) {current_state} 상태로 초기화되었습니다",
    )


def build_force_open_result(
    breaker_name: str,
    previous_state: str,
) -> BreakerResetResult:
    """Build the result VO for a force-open action."""
    return BreakerResetResult(
        name=breaker_name,
        previous_state=previous_state,
        current_state=STATE_OPEN,
        message=(
            f"서킷 브레이커 '{breaker_name}'이(가) 강제로 OPEN 상태로 변경되었습니다. "
            f"수동으로 초기화할 때까지 모든 요청이 차단됩니다."
        ),
    )


def build_reset_all_result(count: int) -> BreakerResetAllResult:
    """Build the result VO for a reset-all action."""
    return BreakerResetAllResult(
        reset_count=count,
        message=f"{count}개의 서킷 브레이커가 {STATE_CLOSED} 상태로 초기화되었습니다",
    )


def filter_events(
    events: Sequence[BreakerEvent],
    *,
    breaker_name: Optional[str] = None,
    limit: int = DEFAULT_EVENT_LIMIT,
) -> List[BreakerEvent]:
    """Filter and limit events, returning most-recent first."""
    filtered: Sequence[BreakerEvent] = events
    if breaker_name:
        filtered = [e for e in filtered if e.breaker_name == breaker_name]
    # Most recent last in the deque -> take the tail, then reverse
    tail = list(filtered[-limit:]) if limit < len(filtered) else list(filtered)
    tail.reverse()
    return tail
