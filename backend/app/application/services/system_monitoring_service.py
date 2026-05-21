"""
System Monitoring Application Service

Orchestrates system metrics, log retrieval, connection monitoring,
and alert management.  All infrastructure dependencies are injected
via callables and protocols.
"""
from __future__ import annotations

import itertools
from collections import deque
from datetime import datetime, timezone
from decimal import Decimal
from typing import Awaitable, Callable, Dict, List, Optional, Sequence, Tuple

from shared.core.logger import get_logger

from app.domain.entities.system_monitoring import (
    ConnectionPoolStats,
    ConnectionsSnapshot,
    LogEntry,
    LogQueryResult,
    RedisConnectionStats,
    SystemAlert,
    SystemMetrics,
    TcpStats,
    build_log_query_result,
    build_system_metrics,
    filter_alerts,
    filter_log_entries,
    parse_log_line,
)
from shared.core.timezone import KST

logger = get_logger(__name__)


# --- Type aliases for DI callables ------------------------------
CpuPercentFn = Callable[[], float]
"""Return current CPU usage %."""

MemoryInfoFn = Callable[[], Tuple[float, float]]
"""Return (memory_percent, memory_available_bytes)."""

DiskInfoFn = Callable[[], Tuple[float, float]]
"""Return (disk_percent, disk_available_bytes)."""

ReadLogLinesFn = Callable[[], Tuple[Optional[str], List[str]]]
"""Return (log_file_name | None, raw_lines). Empty list if no log files found."""

DbPoolStatsFn = Callable[[], Awaitable[ConnectionPoolStats]]
"""Fetch DB connection-pool statistics."""

RedisStatsFn = Callable[[], Awaitable[RedisConnectionStats]]
"""Fetch Redis client statistics."""

TcpStatsFn = Callable[[], TcpStats]
"""Fetch TCP connection counts."""


class SystemMonitoringService:
    """Application-layer orchestrator for system monitoring.

    All infrastructure access (psutil, filesystem, DB pool, Redis)
    is injected via callables.
    """

    def __init__(
        self,
        *,
        cpu_percent_fn: CpuPercentFn,
        memory_info_fn: MemoryInfoFn,
        disk_info_fn: DiskInfoFn,
        read_log_lines_fn: ReadLogLinesFn,
        db_pool_stats_fn: DbPoolStatsFn,
        redis_stats_fn: RedisStatsFn,
        tcp_stats_fn: TcpStatsFn,
        alert_store: AlertStore,
    ):
        self._cpu_percent = cpu_percent_fn
        self._memory_info = memory_info_fn
        self._disk_info = disk_info_fn
        self._read_log_lines = read_log_lines_fn
        self._db_pool_stats = db_pool_stats_fn
        self._redis_stats = redis_stats_fn
        self._tcp_stats = tcp_stats_fn
        self._alerts = alert_store

    # -- Metrics --------------------------------------------------

    def get_metrics(self) -> SystemMetrics:
        """Collect OS-level metrics from injected callables."""
        cpu = self._cpu_percent()
        mem_pct, mem_avail = self._memory_info()
        disk_pct, disk_avail = self._disk_info()
        return build_system_metrics(
            cpu_percent=cpu,
            memory_percent=mem_pct,
            memory_available_bytes=mem_avail,
            disk_percent=disk_pct,
            disk_available_bytes=disk_avail,
        )

    # -- Logs -----------------------------------------------------

    def get_recent_logs(
        self,
        *,
        level: Optional[str] = None,
        limit: int = 100,
        search: Optional[str] = None,
    ) -> LogQueryResult:
        """Read, parse, filter, and return recent log entries."""
        log_file_name, raw_lines = self._read_log_lines()

        total_lines = len(raw_lines)

        # Parse in reverse (most recent first), limit pre-filter sample
        sample = raw_lines[-(limit * 2) :] if len(raw_lines) > limit * 2 else raw_lines
        parsed: List[LogEntry] = []
        for line in reversed(sample):
            stripped = line.strip()
            if stripped:
                parsed.append(parse_log_line(stripped))

        # Apply filters
        filtered = filter_log_entries(parsed, level=level, search=search, limit=limit)

        return build_log_query_result(
            total_lines=total_lines,
            filtered_entries=filtered,
            log_file=log_file_name,
            level_filter=level,
            limit=limit,
            search_filter=search,
        )

    # -- Connections ----------------------------------------------

    async def get_connections(self) -> ConnectionsSnapshot:
        """Aggregate connection statistics from all subsystems."""
        db_stats = await self._db_pool_stats()
        redis_stats = await self._redis_stats()
        tcp_stats = self._tcp_stats()
        return ConnectionsSnapshot(
            database=db_stats,
            redis=redis_stats,
            tcp=tcp_stats,
        )

    # -- Alerts ---------------------------------------------------

    def get_alerts(
        self,
        *,
        level: Optional[str] = None,
        limit: int = 50,
        acknowledged: Optional[bool] = None,
    ) -> Tuple[List[SystemAlert], int]:
        """Return filtered alerts and total count."""
        all_alerts = self._alerts.list_all()
        filtered = filter_alerts(
            all_alerts, level=level, acknowledged=acknowledged, limit=limit
        )
        return filtered, len(all_alerts)

    def add_alert(
        self,
        level: str,
        message: str,
        source: str = "system",
        details: Optional[Dict] = None,
    ) -> None:
        """Register a new system alert."""
        self._alerts.add(level=level, message=message, source=source, details=details)


# --- Alert Store (thin in-memory implementation) -----------------

class AlertStore:
    """In-memory alert store backed by a deque.

    Extracted from the router module to decouple mutable state from
    the presentation layer.  In production this can be swapped for a
    Redis-backed or DB-backed implementation.
    """

    def __init__(self, max_alerts: int = 500):
        self._alerts: deque[SystemAlert] = deque(maxlen=max_alerts)
        self._counter = itertools.count(1)

    def add(
        self,
        level: str,
        message: str,
        source: str = "system",
        details: Optional[Dict] = None,
    ) -> SystemAlert:
        alert = SystemAlert(
            id=next(self._counter),
            level=level,
            message=message,
            source=source,
            details=details or {},
            timestamp=datetime.now(KST).isoformat(),
            acknowledged=False,
        )
        self._alerts.append(alert)
        return alert

    def list_all(self) -> List[SystemAlert]:
        return list(self._alerts)

    @property
    def total(self) -> int:
        return len(self._alerts)
