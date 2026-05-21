"""
Unit tests for ``backend.app.domain.entities.system_monitoring``

Tests pure functions and value objects for system monitoring logic.
"""
import json

import pytest

from app.domain.entities.system_monitoring import (
    DEFAULT_LOG_LIMIT,
    MAX_LOG_LIMIT,
    DEFAULT_ALERT_LIMIT,
    MAX_ALERT_LIMIT,
    VALID_LOG_LEVELS,
    SystemMetrics,
    LogEntry,
    LogQueryResult,
    ConnectionPoolStats,
    RedisConnectionStats,
    TcpStats,
    ConnectionsSnapshot,
    SystemAlert,
    build_system_metrics,
    parse_log_line,
    filter_log_entries,
    build_log_query_result,
    filter_alerts,
)


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
class TestConstants:
    def test_default_log_limit(self):
        assert DEFAULT_LOG_LIMIT == 100

    def test_max_log_limit(self):
        assert MAX_LOG_LIMIT == 1000

    def test_default_alert_limit(self):
        assert DEFAULT_ALERT_LIMIT == 50

    def test_max_alert_limit(self):
        assert MAX_ALERT_LIMIT == 200

    def test_valid_log_levels(self):
        assert VALID_LOG_LEVELS == {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

    def test_valid_log_levels_is_frozenset(self):
        assert isinstance(VALID_LOG_LEVELS, frozenset)


# ------------------------------------------------------------------
# VO immutability
# ------------------------------------------------------------------
class TestVOImmutability:
    def test_system_metrics_frozen(self):
        m = SystemMetrics(cpu_percent=10.0, memory_percent=50.0, memory_available_gb=8.0, disk_percent=30.0, disk_available_gb=100.0)
        with pytest.raises(AttributeError):
            m.cpu_percent = 99.0

    def test_log_entry_frozen(self):
        e = LogEntry(timestamp="", level="INFO", module="test", message="hello")
        with pytest.raises(AttributeError):
            e.level = "ERROR"

    def test_connection_pool_stats_frozen(self):
        c = ConnectionPoolStats(status="connected")
        with pytest.raises(AttributeError):
            c.status = "error"

    def test_system_alert_frozen(self):
        a = SystemAlert(id=1, level="INFO", message="test", source="sys", details={}, timestamp="", acknowledged=False)
        with pytest.raises(AttributeError):
            a.acknowledged = True

    def test_connections_snapshot_frozen(self):
        cs = ConnectionsSnapshot(
            database=ConnectionPoolStats(status="ok"),
            redis=RedisConnectionStats(status="ok"),
            tcp=TcpStats(),
        )
        with pytest.raises(AttributeError):
            cs.websocket_active = 5


# ------------------------------------------------------------------
# build_system_metrics
# ------------------------------------------------------------------
class TestBuildSystemMetrics:
    def test_basic(self):
        m = build_system_metrics(
            cpu_percent=45.678,
            memory_percent=60.123,
            memory_available_bytes=8 * 1024**3,
            disk_percent=30.999,
            disk_available_bytes=100 * 1024**3,
        )
        assert m.cpu_percent == 45.68
        assert m.memory_percent == 60.12
        assert m.memory_available_gb == 8.0
        assert m.disk_percent == 31.0
        assert m.disk_available_gb == 100.0

    def test_zero_values(self):
        m = build_system_metrics(0, 0, 0, 0, 0)
        assert m.cpu_percent == 0.0
        assert m.memory_available_gb == 0.0

    def test_rounding(self):
        m = build_system_metrics(
            cpu_percent=33.333,
            memory_percent=66.666,
            memory_available_bytes=1024**3 * 3.5,
            disk_percent=22.225,
            disk_available_bytes=1024**3 * 50.499,
        )
        assert m.cpu_percent == 33.33
        assert m.memory_percent == 66.67
        assert m.memory_available_gb == 3.5
        assert m.disk_percent == 22.23  # 22.225 rounds to 22.23 (banker's rounding might differ)
        # disk_available_bytes = 1024**3 * 50.499; / 1024**3 = 50.499; round to 50.5
        assert m.disk_available_gb == 50.5


# ------------------------------------------------------------------
# parse_log_line
# ------------------------------------------------------------------
class TestParseLogLine:
    def test_json_structlog_format(self):
        line = json.dumps({
            "timestamp": "2026-02-09T10:30:45",
            "level": "error",
            "event": "KIS API failed",
            "logger": "kis_client",
            "lineno": 123,
            "extra_field": "value",
        })
        entry = parse_log_line(line)
        assert entry.level == "ERROR"
        assert entry.message == "KIS API failed"
        assert entry.module == "kis_client"
        assert entry.line_number == 123
        assert entry.extra == {"extra_field": "value"}

    def test_json_with_severity_key(self):
        line = json.dumps({"severity": "WARNING", "message": "slow query", "time": "12:00"})
        entry = parse_log_line(line)
        assert entry.level == "WARNING"
        assert entry.message == "slow query"
        assert entry.timestamp == "12:00"

    def test_standard_format(self):
        line = "2026-02-09 10:30:45 ERROR mymodule: Something went wrong"
        entry = parse_log_line(line)
        assert entry.timestamp == "2026-02-09 10:30:45"
        assert entry.level == "ERROR"
        assert entry.module == "mymodule"
        assert entry.message == "Something went wrong"

    def test_standard_format_debug(self):
        line = "2026-01-01 00:00:00 DEBUG test_mod: debug msg"
        entry = parse_log_line(line)
        assert entry.level == "DEBUG"
        assert entry.module == "test_mod"

    def test_standard_format_critical(self):
        line = "2026-12-31 23:59:59 CRITICAL core: system down"
        entry = parse_log_line(line)
        assert entry.level == "CRITICAL"

    def test_fallback_raw_line(self):
        line = "some random log output without format"
        entry = parse_log_line(line)
        assert entry.level == "INFO"
        assert entry.module == "unknown"
        assert entry.message == line

    def test_empty_string(self):
        entry = parse_log_line("")
        assert entry.message == ""
        assert entry.level == "INFO"

    def test_returns_log_entry_type(self):
        entry = parse_log_line("test")
        assert isinstance(entry, LogEntry)


# ------------------------------------------------------------------
# filter_log_entries
# ------------------------------------------------------------------
class TestFilterLogEntries:
    @pytest.fixture
    def sample_entries(self):
        return [
            LogEntry(timestamp="1", level="INFO", module="a", message="hello world"),
            LogEntry(timestamp="2", level="ERROR", module="b", message="bad request"),
            LogEntry(timestamp="3", level="WARNING", module="c", message="slow query"),
            LogEntry(timestamp="4", level="ERROR", module="d", message="connection timeout"),
            LogEntry(timestamp="5", level="INFO", module="e", message="request complete"),
        ]

    def test_no_filters(self, sample_entries):
        result = filter_log_entries(sample_entries)
        assert len(result) == 5

    def test_filter_by_level(self, sample_entries):
        result = filter_log_entries(sample_entries, level="ERROR")
        assert len(result) == 2
        assert all(e.level == "ERROR" for e in result)

    def test_filter_by_level_case_insensitive(self, sample_entries):
        result = filter_log_entries(sample_entries, level="error")
        assert len(result) == 2

    def test_filter_by_search(self, sample_entries):
        result = filter_log_entries(sample_entries, search="request")
        assert len(result) == 2  # "bad request" and "request complete"

    def test_filter_by_search_case_insensitive(self, sample_entries):
        result = filter_log_entries(sample_entries, search="HELLO")
        assert len(result) == 1

    def test_combined_level_and_search(self, sample_entries):
        result = filter_log_entries(sample_entries, level="ERROR", search="timeout")
        assert len(result) == 1
        assert result[0].message == "connection timeout"

    def test_limit(self, sample_entries):
        result = filter_log_entries(sample_entries, limit=2)
        assert len(result) == 2

    def test_limit_with_filter(self, sample_entries):
        result = filter_log_entries(sample_entries, level="INFO", limit=1)
        assert len(result) == 1

    def test_no_matches(self, sample_entries):
        result = filter_log_entries(sample_entries, level="CRITICAL")
        assert result == []

    def test_empty_entries(self):
        result = filter_log_entries([])
        assert result == []


# ------------------------------------------------------------------
# build_log_query_result
# ------------------------------------------------------------------
class TestBuildLogQueryResult:
    def test_basic(self):
        entries = [LogEntry(timestamp="t", level="INFO", module="x", message="m")]
        r = build_log_query_result(
            total_lines=100,
            filtered_entries=entries,
            log_file="app.log",
            level_filter="INFO",
            limit=50,
            search_filter=None,
        )
        assert r.total_lines == 100
        assert r.filtered_lines == 1
        assert r.log_file == "app.log"
        assert r.level_filter == "INFO"
        assert r.limit == 50

    def test_no_log_file(self):
        r = build_log_query_result(
            total_lines=0,
            filtered_entries=[],
            log_file=None,
            level_filter=None,
            limit=100,
            search_filter=None,
        )
        assert r.log_file is None
        assert r.filtered_lines == 0

    def test_is_log_query_result_type(self):
        r = build_log_query_result(
            total_lines=0, filtered_entries=[], log_file=None,
            level_filter=None, limit=100, search_filter=None,
        )
        assert isinstance(r, LogQueryResult)


# ------------------------------------------------------------------
# filter_alerts
# ------------------------------------------------------------------
class TestFilterAlerts:
    @pytest.fixture
    def sample_alerts(self):
        return [
            SystemAlert(id=1, level="INFO", message="a", source="sys", details={}, timestamp="t1", acknowledged=False),
            SystemAlert(id=2, level="WARNING", message="b", source="sys", details={}, timestamp="t2", acknowledged=True),
            SystemAlert(id=3, level="ERROR", message="c", source="sys", details={}, timestamp="t3", acknowledged=False),
            SystemAlert(id=4, level="ERROR", message="d", source="sys", details={}, timestamp="t4", acknowledged=False),
            SystemAlert(id=5, level="INFO", message="e", source="sys", details={}, timestamp="t5", acknowledged=True),
        ]

    def test_no_filters(self, sample_alerts):
        result = filter_alerts(sample_alerts)
        assert len(result) == 5

    def test_filter_by_level(self, sample_alerts):
        result = filter_alerts(sample_alerts, level="ERROR")
        assert len(result) == 2

    def test_filter_by_acknowledged(self, sample_alerts):
        result = filter_alerts(sample_alerts, acknowledged=False)
        assert len(result) == 3

    def test_filter_by_acknowledged_true(self, sample_alerts):
        result = filter_alerts(sample_alerts, acknowledged=True)
        assert len(result) == 2

    def test_limit(self, sample_alerts):
        result = filter_alerts(sample_alerts, limit=2)
        assert len(result) == 2

    def test_most_recent_first(self, sample_alerts):
        result = filter_alerts(sample_alerts, limit=3)
        # Most recent (highest id) should be first
        assert result[0].id == 5
        assert result[1].id == 4
        assert result[2].id == 3

    def test_combined_filters(self, sample_alerts):
        result = filter_alerts(sample_alerts, level="ERROR", acknowledged=False)
        assert len(result) == 2

    def test_empty_alerts(self):
        result = filter_alerts([])
        assert result == []
