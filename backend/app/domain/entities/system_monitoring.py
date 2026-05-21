"""
System Monitoring -- Domain Value Objects and Pure Functions

Extracts business rules from the ``system`` router into testable,
infrastructure-free units.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

# --- Constants ---------------------------------------------------
DEFAULT_LOG_LIMIT = 100
MAX_LOG_LIMIT = 1000
DEFAULT_ALERT_LIMIT = 50
MAX_ALERT_LIMIT = 200

VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})

# Regex for standard log format: "2026-02-09 10:30:45 ERROR module: message"
_STANDARD_LOG_PATTERN = re.compile(
    r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})\s+"
    r"(DEBUG|INFO|WARNING|ERROR|CRITICAL)\s+"
    r"(\w+):\s+(.+)"
)


# --- Value Objects (frozen) --------------------------------------
@dataclass(frozen=True, slots=True)
class SystemMetrics:
    """Snapshot of OS-level metrics."""

    cpu_percent: float
    memory_percent: float
    memory_available_gb: float
    disk_percent: float
    disk_available_gb: float


@dataclass(frozen=True, slots=True)
class LogEntry:
    """A single parsed log line."""

    timestamp: str
    level: str
    module: str
    message: str
    line_number: Optional[int] = None
    extra: Dict = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class LogQueryResult:
    """Result of querying logs with filters."""

    total_lines: int
    filtered_lines: int
    logs: List[LogEntry]
    log_file: Optional[str]
    level_filter: Optional[str]
    limit: int
    search_filter: Optional[str]


@dataclass(frozen=True, slots=True)
class ConnectionPoolStats:
    """Database connection-pool statistics."""

    status: str
    pool_size: Optional[int] = None
    checked_in: Optional[int] = None
    checked_out: Optional[int] = None
    overflow: Optional[int] = None
    note: Optional[str] = None
    error: Optional[str] = None


@dataclass(frozen=True, slots=True)
class RedisConnectionStats:
    """Redis connection statistics."""

    status: str
    connected_clients: int = 0
    blocked_clients: int = 0
    error: Optional[str] = None


@dataclass(frozen=True, slots=True)
class TcpStats:
    """System-level TCP statistics."""

    tcp_established: int = 0
    tcp_listen: int = 0
    note: Optional[str] = None


@dataclass(frozen=True, slots=True)
class ConnectionsSnapshot:
    """Aggregate connection status across all subsystems."""

    database: ConnectionPoolStats
    redis: RedisConnectionStats
    tcp: TcpStats
    websocket_active: int = 0


@dataclass(frozen=True, slots=True)
class SystemAlert:
    """A single system alert entry."""

    id: int
    level: str
    message: str
    source: str
    details: Dict
    timestamp: str
    acknowledged: bool


# --- Pure Functions ----------------------------------------------

def build_system_metrics(
    cpu_percent: float,
    memory_percent: float,
    memory_available_bytes: float,
    disk_percent: float,
    disk_available_bytes: float,
) -> SystemMetrics:
    """Build a ``SystemMetrics`` VO from raw OS values."""
    return SystemMetrics(
        cpu_percent=round(cpu_percent, 2),
        memory_percent=round(memory_percent, 2),
        memory_available_gb=round(memory_available_bytes / (1024 ** 3), 2),
        disk_percent=round(disk_percent, 2),
        disk_available_gb=round(disk_available_bytes / (1024 ** 3), 2),
    )


def parse_log_line(line: str) -> LogEntry:
    """Parse a raw log line into a ``LogEntry`` value object.

    Supports:
    - JSON / structlog format
    - Standard format: ``YYYY-MM-DD HH:MM:SS LEVEL module: message``
    - Fallback: raw line as INFO-level message
    """
    # 1. Try JSON (structlog)
    try:
        data = json.loads(line)
        timestamp = data.get("timestamp", data.get("time", ""))
        level = data.get("level", data.get("severity", "INFO")).upper()
        message = data.get("event", data.get("message", line))
        module = data.get("logger", data.get("module", ""))
        lineno = data.get("lineno")
        extra = {
            k: v
            for k, v in data.items()
            if k not in {"timestamp", "time", "level", "severity", "event", "message", "logger", "module", "lineno"}
        }
        return LogEntry(
            timestamp=str(timestamp),
            level=level,
            module=str(module),
            message=str(message),
            line_number=lineno,
            extra=extra,
        )
    except (json.JSONDecodeError, ValueError, TypeError):
        pass

    # 2. Try standard format
    match = _STANDARD_LOG_PATTERN.match(line)
    if match:
        return LogEntry(
            timestamp=match.group(1),
            level=match.group(2).upper(),
            module=match.group(3),
            message=match.group(4),
        )

    # 3. Fallback
    return LogEntry(
        timestamp="",
        level="INFO",
        module="unknown",
        message=line,
    )


def filter_log_entries(
    entries: Sequence[LogEntry],
    *,
    level: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = DEFAULT_LOG_LIMIT,
) -> List[LogEntry]:
    """Apply level/search filters and respect the limit."""
    result: List[LogEntry] = []
    level_upper = level.upper() if level else None
    search_lower = search.lower() if search else None

    for entry in entries:
        if len(result) >= limit:
            break
        if level_upper and entry.level != level_upper:
            continue
        if search_lower and search_lower not in entry.message.lower():
            continue
        result.append(entry)
    return result


def build_log_query_result(
    *,
    total_lines: int,
    filtered_entries: List[LogEntry],
    log_file: Optional[str],
    level_filter: Optional[str],
    limit: int,
    search_filter: Optional[str],
) -> LogQueryResult:
    """Assemble a ``LogQueryResult`` from pre-filtered entries."""
    return LogQueryResult(
        total_lines=total_lines,
        filtered_lines=len(filtered_entries),
        logs=list(filtered_entries),
        log_file=log_file,
        level_filter=level_filter,
        limit=limit,
        search_filter=search_filter,
    )


def filter_alerts(
    alerts: Sequence[SystemAlert],
    *,
    level: Optional[str] = None,
    acknowledged: Optional[bool] = None,
    limit: int = DEFAULT_ALERT_LIMIT,
) -> List[SystemAlert]:
    """Filter and limit system alerts (most-recent first)."""
    filtered = list(alerts)

    if level:
        level_upper = level.upper()
        filtered = [a for a in filtered if a.level.upper() == level_upper]

    if acknowledged is not None:
        filtered = [a for a in filtered if a.acknowledged == acknowledged]

    # Most recent last in deque -> take the tail, then reverse
    filtered = list(reversed(filtered[-limit:]))
    return filtered
