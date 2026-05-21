"""
Unit tests for ``backend.app.application.services.system_monitoring_service``

Tests ``SystemMonitoringService`` and ``AlertStore`` with faked callables.
"""
from __future__ import annotations

import asyncio
from typing import Dict, List, Optional, Tuple

import pytest

from app.application.services.system_monitoring_service import (
    AlertStore,
    SystemMonitoringService,
)
from app.domain.entities.system_monitoring import (
    ConnectionPoolStats,
    ConnectionsSnapshot,
    LogEntry,
    LogQueryResult,
    RedisConnectionStats,
    SystemAlert,
    SystemMetrics,
    TcpStats,
)


# ------------------------------------------------------------------
# Fakes / Helpers
# ------------------------------------------------------------------
def _make_cpu_fn(value: float = 25.0):
    def fn() -> float:
        return value
    return fn


def _make_memory_fn(percent: float = 50.0, avail_bytes: float = 8 * 1024**3):
    def fn() -> Tuple[float, float]:
        return (percent, avail_bytes)
    return fn


def _make_disk_fn(percent: float = 30.0, avail_bytes: float = 100 * 1024**3):
    def fn() -> Tuple[float, float]:
        return (percent, avail_bytes)
    return fn


def _make_read_logs_fn(file_name: Optional[str] = "app.log", lines: Optional[List[str]] = None):
    _lines = lines if lines is not None else [
        "2026-01-01 00:00:01 INFO test_mod: line one",
        "2026-01-01 00:00:02 ERROR test_mod: line two error",
        "2026-01-01 00:00:03 WARNING test_mod: line three warning",
    ]
    def fn() -> Tuple[Optional[str], List[str]]:
        return (file_name, _lines)
    return fn


async def _fake_db_pool_stats() -> ConnectionPoolStats:
    return ConnectionPoolStats(status="connected", pool_size=5, checked_in=3, checked_out=2)


async def _fake_redis_stats() -> RedisConnectionStats:
    return RedisConnectionStats(status="connected", connected_clients=10, blocked_clients=0)


def _fake_tcp_stats() -> TcpStats:
    return TcpStats(tcp_established=20, tcp_listen=3)


def _build_service(
    *,
    cpu_value: float = 25.0,
    mem_pct: float = 50.0,
    mem_avail: float = 8 * 1024**3,
    disk_pct: float = 30.0,
    disk_avail: float = 100 * 1024**3,
    log_file: Optional[str] = "app.log",
    log_lines: Optional[List[str]] = None,
    alert_store: Optional[AlertStore] = None,
) -> SystemMonitoringService:
    return SystemMonitoringService(
        cpu_percent_fn=_make_cpu_fn(cpu_value),
        memory_info_fn=_make_memory_fn(mem_pct, mem_avail),
        disk_info_fn=_make_disk_fn(disk_pct, disk_avail),
        read_log_lines_fn=_make_read_logs_fn(log_file, log_lines),
        db_pool_stats_fn=_fake_db_pool_stats,
        redis_stats_fn=_fake_redis_stats,
        tcp_stats_fn=_fake_tcp_stats,
        alert_store=alert_store or AlertStore(),
    )


# ------------------------------------------------------------------
# AlertStore
# ------------------------------------------------------------------
class TestAlertStore:
    def test_add_returns_system_alert(self):
        store = AlertStore()
        alert = store.add(level="ERROR", message="disk full", source="monitor")
        assert isinstance(alert, SystemAlert)
        assert alert.level == "ERROR"
        assert alert.message == "disk full"
        assert alert.source == "monitor"

    def test_sequential_ids(self):
        store = AlertStore()
        a1 = store.add(level="INFO", message="a")
        a2 = store.add(level="INFO", message="b")
        assert a2.id == a1.id + 1

    def test_list_all(self):
        store = AlertStore()
        store.add(level="INFO", message="a")
        store.add(level="WARNING", message="b")
        assert len(store.list_all()) == 2

    def test_total_property(self):
        store = AlertStore()
        assert store.total == 0
        store.add(level="INFO", message="a")
        assert store.total == 1

    def test_maxlen_evicts_oldest(self):
        store = AlertStore(max_alerts=3)
        store.add(level="INFO", message="1")
        store.add(level="INFO", message="2")
        store.add(level="INFO", message="3")
        store.add(level="INFO", message="4")
        assert store.total == 3
        # Oldest (message "1") evicted
        messages = [a.message for a in store.list_all()]
        assert "1" not in messages
        assert "4" in messages

    def test_default_details_empty_dict(self):
        store = AlertStore()
        alert = store.add(level="INFO", message="x")
        assert alert.details == {}

    def test_custom_details(self):
        store = AlertStore()
        alert = store.add(level="ERROR", message="x", details={"key": "val"})
        assert alert.details == {"key": "val"}

    def test_acknowledged_default_false(self):
        store = AlertStore()
        alert = store.add(level="INFO", message="x")
        assert alert.acknowledged is False


# ------------------------------------------------------------------
# SystemMonitoringService.get_metrics
# ------------------------------------------------------------------
class TestGetMetrics:
    def test_returns_system_metrics(self):
        svc = _build_service()
        m = svc.get_metrics()
        assert isinstance(m, SystemMetrics)

    def test_cpu_value_propagated(self):
        svc = _build_service(cpu_value=75.5)
        m = svc.get_metrics()
        assert m.cpu_percent == 75.5

    def test_memory_converted_to_gb(self):
        svc = _build_service(mem_pct=60.0, mem_avail=4 * 1024**3)
        m = svc.get_metrics()
        assert m.memory_percent == 60.0
        assert m.memory_available_gb == 4.0

    def test_disk_converted_to_gb(self):
        svc = _build_service(disk_pct=20.0, disk_avail=200 * 1024**3)
        m = svc.get_metrics()
        assert m.disk_percent == 20.0
        assert m.disk_available_gb == 200.0


# ------------------------------------------------------------------
# SystemMonitoringService.get_recent_logs
# ------------------------------------------------------------------
class TestGetRecentLogs:
    def test_returns_log_query_result(self):
        svc = _build_service()
        result = svc.get_recent_logs()
        assert isinstance(result, LogQueryResult)

    def test_parses_all_lines(self):
        svc = _build_service()
        result = svc.get_recent_logs()
        # Default fixture has 3 non-empty lines
        assert result.total_lines == 3
        assert result.filtered_lines == 3

    def test_filter_by_level(self):
        svc = _build_service()
        result = svc.get_recent_logs(level="ERROR")
        assert result.filtered_lines == 1
        assert result.logs[0].level == "ERROR"

    def test_filter_by_search(self):
        svc = _build_service()
        result = svc.get_recent_logs(search="warning")
        assert result.filtered_lines == 1

    def test_limit_applied(self):
        svc = _build_service()
        result = svc.get_recent_logs(limit=1)
        assert result.filtered_lines == 1
        assert result.limit == 1

    def test_empty_log(self):
        svc = _build_service(log_lines=[], log_file=None)
        result = svc.get_recent_logs()
        assert result.total_lines == 0
        assert result.filtered_lines == 0
        assert result.log_file is None

    def test_reversed_order(self):
        """Most recent lines should appear first (reverse chronological)."""
        lines = [
            "2026-01-01 00:00:01 INFO mod: first",
            "2026-01-01 00:00:02 INFO mod: second",
            "2026-01-01 00:00:03 INFO mod: third",
        ]
        svc = _build_service(log_lines=lines)
        result = svc.get_recent_logs()
        assert result.logs[0].message == "third"
        assert result.logs[-1].message == "first"


# ------------------------------------------------------------------
# SystemMonitoringService.get_connections
# ------------------------------------------------------------------
class TestGetConnections:
    @pytest.fixture
    def svc(self):
        return _build_service()

    async def test_returns_connections_snapshot(self, svc):
        result = await svc.get_connections()
        assert isinstance(result, ConnectionsSnapshot)

    async def test_db_pool_stats(self, svc):
        result = await svc.get_connections()
        assert result.database.status == "connected"
        assert result.database.pool_size == 5

    async def test_redis_stats(self, svc):
        result = await svc.get_connections()
        assert result.redis.status == "connected"
        assert result.redis.connected_clients == 10

    async def test_tcp_stats(self, svc):
        result = await svc.get_connections()
        assert result.tcp.tcp_established == 20
        assert result.tcp.tcp_listen == 3


# ------------------------------------------------------------------
# SystemMonitoringService.get_alerts + add_alert
# ------------------------------------------------------------------
class TestAlerts:
    def test_add_and_retrieve(self):
        store = AlertStore()
        svc = _build_service(alert_store=store)
        svc.add_alert(level="ERROR", message="oops", source="test")
        alerts, total = svc.get_alerts()
        assert total == 1
        assert alerts[0].message == "oops"

    def test_filter_by_level(self):
        store = AlertStore()
        svc = _build_service(alert_store=store)
        svc.add_alert(level="ERROR", message="e1")
        svc.add_alert(level="INFO", message="i1")
        alerts, total = svc.get_alerts(level="ERROR")
        assert len(alerts) == 1
        assert total == 2

    def test_filter_by_acknowledged(self):
        store = AlertStore()
        svc = _build_service(alert_store=store)
        svc.add_alert(level="INFO", message="a")
        svc.add_alert(level="INFO", message="b")
        # All new alerts are unacknowledged
        alerts, _ = svc.get_alerts(acknowledged=False)
        assert len(alerts) == 2
        alerts_ack, _ = svc.get_alerts(acknowledged=True)
        assert len(alerts_ack) == 0

    def test_limit(self):
        store = AlertStore()
        svc = _build_service(alert_store=store)
        for i in range(10):
            svc.add_alert(level="INFO", message=f"m{i}")
        alerts, total = svc.get_alerts(limit=3)
        assert len(alerts) == 3
        assert total == 10
