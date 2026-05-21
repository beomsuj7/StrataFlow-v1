"""
Admin Domain Entities

관리자 기능 관련 도메인 엔티티.VO.검증 로직.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from shared.core.exceptions import ValidationError


# ============================================================================
# CONSTANTS
# ============================================================================

SERVICE_NAME = "kis-trading-platform"
SERVICE_VERSION = "2.0.0"
SERVICE_ENVIRONMENT = "development"

VALID_LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR"})
"""허용된 로그 레벨."""

VALID_CONFIG_KEYS = frozenset({"log_level", "rate_limit_enabled", "maintenance_mode"})
"""런타임 변경 가능한 설정 키."""


# ============================================================================
# VALUE OBJECTS -- System
# ============================================================================


@dataclass(frozen=True)
class DatabaseStatsData:
    """데이터베이스 풀 통계.

    Attributes:
        total_connections: 전체 연결 수.
        active_connections: 활성 연결 수.
        idle_connections: 유휴 연결 수.
        pool_size: 풀 크기.
        pool_overflow: 풀 오버플로우.
    """

    total_connections: int = 0
    active_connections: int = 0
    idle_connections: int = 0
    pool_size: int = 0
    pool_overflow: int = 0


@dataclass(frozen=True)
class CacheStatsData:
    """캐시 통계.

    Attributes:
        total_keys: 키 수.
        memory_used_mb: 사용 메모리(MB).
        hit_rate: 캐시 히트율(%).
        connected: 연결 상태.
    """

    total_keys: int = 0
    memory_used_mb: float = 0.0
    hit_rate: float = 0.0
    connected: bool = False


@dataclass(frozen=True)
class SystemInfoData:
    """시스템 정보.

    Attributes:
        service: 서비스명.
        version: 버전.
        environment: 환경.
        uptime_seconds: 가동 시간(초).
        timestamp: 현재 시각.
    """

    service: str = SERVICE_NAME
    version: str = SERVICE_VERSION
    environment: str = SERVICE_ENVIRONMENT
    uptime_seconds: float = 0.0
    timestamp: str = ""


@dataclass(frozen=True)
class SystemHealthData:
    """시스템 헬스 종합.

    Attributes:
        status: 전체 상태 ('healthy' | 'degraded').
        timestamp: 체크 시각.
        database: DB 통계.
        cache: 캐시 통계.
        system: 시스템 정보.
    """

    status: str = "healthy"
    timestamp: str = ""
    database: DatabaseStatsData = DatabaseStatsData()
    cache: CacheStatsData = CacheStatsData()
    system: SystemInfoData = SystemInfoData()


def determine_health_status(cache_connected: bool) -> str:
    """캐시 연결 상태로 전체 시스템 상태를 결정한다.

    Args:
        cache_connected: Redis 연결 여부.

    Returns:
        'healthy' 또는 'degraded'.
    """
    return "healthy" if cache_connected else "degraded"


# ============================================================================
# VALUE OBJECTS -- Config
# ============================================================================


@dataclass(frozen=True)
class ConfigUpdateResult:
    """설정 변경 결과.

    Attributes:
        key: 변경된 설정 키.
        old_value: 이전 값.
        new_value: 새 값.
    """

    key: str
    old_value: Any = None
    new_value: Any = None


def validate_config_update(key: str, value: Any) -> Any:
    """런타임 설정 변경을 검증하고 정규화된 값을 반환한다.

    Args:
        key: 설정 키.
        value: 설정 값.

    Returns:
        정규화된 설정 값.

    Raises:
        ValidationError: 지원하지 않는 키 또는 잘못된 값.
    """
    if key not in VALID_CONFIG_KEYS:
        raise ValidationError(
            f"지원하지 않는 설정 키입니다: {key}"
        )

    if key == "log_level":
        if value not in VALID_LOG_LEVELS:
            raise ValidationError(
                f"잘못된 로그 레벨입니다. {sorted(VALID_LOG_LEVELS)} 중 하나여야 합니다: {value}"
            )
        return value

    if key in ("rate_limit_enabled", "maintenance_mode"):
        return bool(value)

    return value  # pragma: no cover


# ============================================================================
# VALUE OBJECTS -- Admin User
# ============================================================================


@dataclass(frozen=True)
class AdminUserData:
    """관리자용 사용자 정보.

    Attributes:
        id: 사용자 PK.
        username: 사용자명.
        email: 이메일.
        full_name: 이름.
        is_active: 활성 여부.
        is_verified: 인증 여부.
        is_superuser: 관리자 여부.
        scopes: 권한 스코프 (JSON 문자열).
        last_login_at: 최근 로그인 시각.
        created_at: 생성 시각.
    """

    id: int = 0
    username: str = ""
    email: str = ""
    full_name: Optional[str] = None
    is_active: bool = True
    is_verified: bool = False
    is_superuser: bool = False
    scopes: str = "[]"
    last_login_at: Optional[str] = None
    created_at: str = ""


@dataclass(frozen=True)
class PaginatedAdminUsers:
    """페이지네이션된 사용자 목록.

    Attributes:
        users: 사용자 리스트.
        total: 전체 수.
        page: 현재 페이지.
        page_size: 페이지 크기.
    """

    users: tuple[AdminUserData, ...] = ()
    total: int = 0
    page: int = 1
    page_size: int = 20


# ============================================================================
# VALUE OBJECTS -- DLQ
# ============================================================================


@dataclass(frozen=True)
class DlqReplayResult:
    """DLQ 재실행 결과.

    Attributes:
        replayed_count: 재실행 성공 수.
        total_requested: 요청된 전체 수.
    """

    replayed_count: int = 0
    total_requested: int = 0
