"""
Admin Domain Entity Tests

admin 도메인 엔티티의 VO.검증.상수 로직을 단위 테스트한다.
"""
import pytest

from app.domain.entities.admin import (
    SERVICE_ENVIRONMENT,
    SERVICE_NAME,
    SERVICE_VERSION,
    VALID_CONFIG_KEYS,
    VALID_LOG_LEVELS,
    AdminUserData,
    CacheStatsData,
    ConfigUpdateResult,
    DatabaseStatsData,
    DlqReplayResult,
    PaginatedAdminUsers,
    SystemHealthData,
    SystemInfoData,
    determine_health_status,
    validate_config_update,
)
from shared.core.exceptions import ValidationError


# ============================================================================
# Constants
# ============================================================================


class TestConstants:
    """상수 값 확인."""

    def test_service_name(self):
        assert SERVICE_NAME == "kis-trading-platform"

    def test_service_version(self):
        assert SERVICE_VERSION == "2.0.0"

    def test_valid_log_levels(self):
        assert VALID_LOG_LEVELS == frozenset({"DEBUG", "INFO", "WARNING", "ERROR"})

    def test_valid_config_keys(self):
        assert VALID_CONFIG_KEYS == frozenset(
            {"log_level", "rate_limit_enabled", "maintenance_mode"},
        )


# ============================================================================
# determine_health_status
# ============================================================================


class TestDetermineHealthStatus:
    """헬스 상태 결정."""

    def test_connected_healthy(self):
        assert determine_health_status(True) == "healthy"

    def test_disconnected_degraded(self):
        assert determine_health_status(False) == "degraded"


# ============================================================================
# validate_config_update
# ============================================================================


class TestValidateConfigUpdate:
    """설정 변경 검증."""

    def test_log_level_debug(self):
        assert validate_config_update("log_level", "DEBUG") == "DEBUG"

    def test_log_level_info(self):
        assert validate_config_update("log_level", "INFO") == "INFO"

    def test_log_level_warning(self):
        assert validate_config_update("log_level", "WARNING") == "WARNING"

    def test_log_level_error(self):
        assert validate_config_update("log_level", "ERROR") == "ERROR"

    def test_log_level_invalid(self):
        with pytest.raises(ValidationError):
            validate_config_update("log_level", "TRACE")

    def test_rate_limit_true(self):
        assert validate_config_update("rate_limit_enabled", True) is True

    def test_rate_limit_false(self):
        assert validate_config_update("rate_limit_enabled", False) is False

    def test_rate_limit_truthy(self):
        assert validate_config_update("rate_limit_enabled", 1) is True

    def test_maintenance_mode_true(self):
        assert validate_config_update("maintenance_mode", True) is True

    def test_maintenance_mode_false(self):
        assert validate_config_update("maintenance_mode", 0) is False

    def test_unsupported_key(self):
        with pytest.raises(ValidationError):
            validate_config_update("unknown_key", "value")

    def test_empty_key(self):
        with pytest.raises(ValidationError):
            validate_config_update("", "value")


# ============================================================================
# DatabaseStatsData
# ============================================================================


class TestDatabaseStatsData:
    """DB 통계 VO."""

    def test_defaults(self):
        d = DatabaseStatsData()
        assert d.total_connections == 0
        assert d.active_connections == 0
        assert d.idle_connections == 0
        assert d.pool_size == 0
        assert d.pool_overflow == 0

    def test_creation(self):
        d = DatabaseStatsData(
            total_connections=10,
            active_connections=3,
            idle_connections=7,
            pool_size=5,
            pool_overflow=2,
        )
        assert d.total_connections == 10

    def test_frozen(self):
        d = DatabaseStatsData()
        with pytest.raises(AttributeError):
            d.total_connections = 5  # type: ignore[misc]


# ============================================================================
# CacheStatsData
# ============================================================================


class TestCacheStatsData:
    """캐시 통계 VO."""

    def test_defaults(self):
        c = CacheStatsData()
        assert c.total_keys == 0
        assert c.memory_used_mb == 0.0
        assert c.hit_rate == 0.0
        assert c.connected is False

    def test_connected(self):
        c = CacheStatsData(connected=True, total_keys=100)
        assert c.connected is True
        assert c.total_keys == 100

    def test_frozen(self):
        c = CacheStatsData()
        with pytest.raises(AttributeError):
            c.connected = True  # type: ignore[misc]


# ============================================================================
# SystemInfoData
# ============================================================================


class TestSystemInfoData:
    """시스템 정보 VO."""

    def test_defaults(self):
        s = SystemInfoData()
        assert s.service == SERVICE_NAME
        assert s.version == SERVICE_VERSION
        assert s.environment == SERVICE_ENVIRONMENT
        assert s.uptime_seconds == 0.0

    def test_custom(self):
        s = SystemInfoData(uptime_seconds=120.5, timestamp="2025-01-01T00:00:00")
        assert s.uptime_seconds == 120.5
        assert s.timestamp == "2025-01-01T00:00:00"

    def test_frozen(self):
        s = SystemInfoData()
        with pytest.raises(AttributeError):
            s.service = "other"  # type: ignore[misc]


# ============================================================================
# SystemHealthData
# ============================================================================


class TestSystemHealthData:
    """시스템 헬스 종합 VO."""

    def test_defaults(self):
        h = SystemHealthData()
        assert h.status == "healthy"
        assert isinstance(h.database, DatabaseStatsData)
        assert isinstance(h.cache, CacheStatsData)
        assert isinstance(h.system, SystemInfoData)

    def test_custom(self):
        h = SystemHealthData(
            status="degraded",
            timestamp="t",
            database=DatabaseStatsData(total_connections=5),
            cache=CacheStatsData(connected=False),
        )
        assert h.status == "degraded"
        assert h.database.total_connections == 5
        assert h.cache.connected is False

    def test_frozen(self):
        h = SystemHealthData()
        with pytest.raises(AttributeError):
            h.status = "degraded"  # type: ignore[misc]


# ============================================================================
# ConfigUpdateResult
# ============================================================================


class TestConfigUpdateResult:
    """설정 변경 결과 VO."""

    def test_creation(self):
        r = ConfigUpdateResult(key="log_level", old_value="INFO", new_value="DEBUG")
        assert r.key == "log_level"
        assert r.old_value == "INFO"
        assert r.new_value == "DEBUG"

    def test_frozen(self):
        r = ConfigUpdateResult(key="k")
        with pytest.raises(AttributeError):
            r.key = "other"  # type: ignore[misc]


# ============================================================================
# AdminUserData
# ============================================================================


class TestAdminUserData:
    """관리자용 사용자 VO."""

    def test_defaults(self):
        u = AdminUserData()
        assert u.id == 0
        assert u.username == ""
        assert u.email == ""
        assert u.is_active is True
        assert u.is_verified is False
        assert u.is_superuser is False
        assert u.scopes == "[]"
        assert u.last_login_at is None
        assert u.created_at == ""

    def test_custom(self):
        u = AdminUserData(
            id=1,
            username="admin",
            email="admin@test.com",
            full_name="Admin User",
            is_active=True,
            is_verified=True,
            is_superuser=True,
            scopes='["admin"]',
            last_login_at="2025-01-01T00:00:00",
            created_at="2024-01-01T00:00:00",
        )
        assert u.id == 1
        assert u.username == "admin"
        assert u.is_superuser is True

    def test_frozen(self):
        u = AdminUserData(id=1, username="admin")
        with pytest.raises(AttributeError):
            u.username = "other"  # type: ignore[misc]


# ============================================================================
# PaginatedAdminUsers
# ============================================================================


class TestPaginatedAdminUsers:
    """페이지네이션 사용자 목록 VO."""

    def test_defaults(self):
        p = PaginatedAdminUsers()
        assert p.users == ()
        assert p.total == 0
        assert p.page == 1
        assert p.page_size == 20

    def test_with_users(self):
        users = (
            AdminUserData(id=1, username="a"),
            AdminUserData(id=2, username="b"),
        )
        p = PaginatedAdminUsers(users=users, total=10, page=2, page_size=5)
        assert len(p.users) == 2
        assert p.total == 10
        assert p.page == 2

    def test_frozen(self):
        p = PaginatedAdminUsers()
        with pytest.raises(AttributeError):
            p.total = 5  # type: ignore[misc]


# ============================================================================
# DlqReplayResult
# ============================================================================


class TestDlqReplayResult:
    """DLQ 재실행 결과 VO."""

    def test_defaults(self):
        r = DlqReplayResult()
        assert r.replayed_count == 0
        assert r.total_requested == 0

    def test_custom(self):
        r = DlqReplayResult(replayed_count=3, total_requested=5)
        assert r.replayed_count == 3
        assert r.total_requested == 5

    def test_frozen(self):
        r = DlqReplayResult()
        with pytest.raises(AttributeError):
            r.replayed_count = 1  # type: ignore[misc]
