"""
Admin Application Service

관리자 기능 비즈니스 워크플로우를 조율한다.
시스템 모니터링, 설정 관리, 사용자 관리를 통합 처리한다.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from shared.core.exceptions import RecordNotFoundError, ValidationError
from shared.core.logger import get_logger

from app.domain.entities.admin import (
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
    SERVICE_NAME,
    SERVICE_VERSION,
    SERVICE_ENVIRONMENT,
)
from shared.core.timezone import KST
from app.domain.repositories.admin_user_repository import (
    IAdminUserRepository,
)

logger = get_logger(__name__)

# Module-level startup time
_startup_time = datetime.now(KST)


class AdminService:
    """관리자 애플리케이션 서비스.

    Args:
        user_repo: 사용자 관리 리포지토리.
    """

    def __init__(self, user_repo: IAdminUserRepository) -> None:
        self._user_repo = user_repo

    # ------------------------------------------------------------------
    # 1. System Health
    # ------------------------------------------------------------------

    async def get_system_health(
        self,
        *,
        db_session: Any,
        cache: Any,
    ) -> SystemHealthData:
        """시스템 헬스를 종합 조회한다.

        Args:
            db_session: AsyncSession (health check용).
            cache: Redis 캐시 인스턴스.

        Returns:
            SystemHealthData.
        """
        # Database stats
        try:
            from sqlalchemy import text
            await db_session.execute(text("SELECT 1"))

            engine = db_session.get_bind()
            pool = engine.pool
            db_stats = DatabaseStatsData(
                total_connections=pool.checkedin() + pool.checkedout(),
                active_connections=pool.checkedout(),
                idle_connections=pool.checkedin(),
                pool_size=pool.size(),
                pool_overflow=pool.overflow(),
            )
        except Exception as e:
            logger.error("Failed to get database stats", error=str(e))
            db_stats = DatabaseStatsData()

        # Cache stats
        try:
            cache_info = await cache.get("_health_check_stats") or {}
            cache_stats = CacheStatsData(
                total_keys=cache_info.get("total_keys", 0),
                memory_used_mb=cache_info.get("memory_mb", 0.0),
                hit_rate=cache_info.get("hit_rate", 0.0),
                connected=True,
            )
        except Exception as e:
            logger.error("Failed to get cache stats", error=str(e))
            cache_stats = CacheStatsData()

        # System info
        now = datetime.now(KST)
        uptime = (now - _startup_time).total_seconds()
        system_info = SystemInfoData(
            service=SERVICE_NAME,
            version=SERVICE_VERSION,
            environment=SERVICE_ENVIRONMENT,
            uptime_seconds=uptime,
            timestamp=now.isoformat(),
        )

        status = determine_health_status(cache_stats.connected)

        return SystemHealthData(
            status=status,
            timestamp=now.isoformat(),
            database=db_stats,
            cache=cache_stats,
            system=system_info,
        )

    # ------------------------------------------------------------------
    # 2. System Info
    # ------------------------------------------------------------------

    def get_system_info(self) -> SystemInfoData:
        """시스템 정보를 반환한다."""
        now = datetime.now(KST)
        uptime = (now - _startup_time).total_seconds()

        return SystemInfoData(
            service=SERVICE_NAME,
            version=SERVICE_VERSION,
            environment=SERVICE_ENVIRONMENT,
            uptime_seconds=uptime,
            timestamp=now.isoformat(),
        )

    # ------------------------------------------------------------------
    # 3. Cache Flush
    # ------------------------------------------------------------------

    async def flush_cache(self, cache: Any) -> int:
        """Redis 캐시를 클리어한다.

        Args:
            cache: Redis 캐시 인스턴스.

        Returns:
            삭제된 키 수.
        """
        keys_deleted = await cache.flush()
        logger.warning(
            "Redis cache flushed by admin",
            keys_deleted=keys_deleted,
        )
        return max(keys_deleted, 0)

    # ------------------------------------------------------------------
    # 4. Config Update
    # ------------------------------------------------------------------

    async def update_config(
        self,
        key: str,
        value: Any,
    ) -> ConfigUpdateResult:
        """런타임 설정을 변경한다.

        Raises:
            ValidationError: 지원하지 않는 키 또는 잘못된 값.
        """
        # Domain validation
        new_value = validate_config_update(key, value)

        # Read current value
        try:
            from shared.core.config import settings
            old_value = getattr(settings, key, None)
        except Exception:
            old_value = None

        # Apply the config change
        if key == "log_level":
            import logging
            logging.getLogger().setLevel(new_value)

        logger.warning(
            "Configuration updated by admin",
            key=key,
            old_value=old_value,
            new_value=new_value,
        )

        return ConfigUpdateResult(
            key=key,
            old_value=old_value,
            new_value=new_value,
        )

    # ------------------------------------------------------------------
    # 5. DLQ Replay
    # ------------------------------------------------------------------

    async def get_dlq_tasks(
        self,
        *,
        redis_client: Any,
        limit: int = 100,
    ) -> dict[str, Any]:
        """DLQ 태스크 목록과 통계를 조회한다.

        Args:
            redis_client: Redis 클라이언트.
            limit: 최대 태스크 수.

        Returns:
            pending, abandoned 태스크 목록과 통계를 포함하는 dict.
        """
        from app.worker.dlq_processor import DLQProcessor

        dlq = DLQProcessor(redis=redis_client)
        pending = await dlq.get_pending_tasks(limit=limit)
        abandoned = await dlq.get_abandoned_tasks(limit=limit)
        stats = await dlq.get_dlq_stats()

        return {
            "pending": [t.to_dict() for t in pending],
            "abandoned": [t.to_dict() for t in abandoned],
            "stats": stats,
        }

    async def replay_dlq_tasks(
        self,
        task_ids: list[str],
        *,
        redis_client: Any,
    ) -> DlqReplayResult:
        """DLQ 태스크를 재실행한다.

        Args:
            task_ids: 재실행할 태스크 ID 리스트.
            redis_client: Redis 클라이언트.

        Returns:
            DlqReplayResult.
        """
        from app.worker.dlq_processor import DLQProcessor

        dlq = DLQProcessor(redis=redis_client)
        replayed = await dlq.manual_replay(task_ids)

        return DlqReplayResult(
            replayed_count=replayed,
            total_requested=len(task_ids),
        )

    # ------------------------------------------------------------------
    # 6. User -- List
    # ------------------------------------------------------------------

    async def list_users(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> PaginatedAdminUsers:
        """사용자 목록을 조회한다."""
        return await self._user_repo.list_users(
            page=page,
            page_size=page_size,
            search=search,
            is_active=is_active,
        )

    # ------------------------------------------------------------------
    # 7. User -- Get
    # ------------------------------------------------------------------

    async def get_user(self, user_id: int) -> AdminUserData:
        """사용자를 ID로 조회한다.

        Raises:
            RecordNotFoundError: 사용자 미발견.
        """
        user = await self._user_repo.get_by_id(user_id)
        if user is None:
            raise RecordNotFoundError("User", str(user_id))
        return user

    # ------------------------------------------------------------------
    # 8. User -- Update Role
    # ------------------------------------------------------------------

    async def update_user_role(
        self,
        user_id: int,
        *,
        is_active: Optional[bool] = None,
        is_superuser: Optional[bool] = None,
        scopes: Optional[str] = None,
    ) -> AdminUserData:
        """사용자 역할/상태를 변경한다.

        Raises:
            RecordNotFoundError: 사용자 미발견.
        """
        user = await self._user_repo.update_role(
            user_id,
            is_active=is_active,
            is_superuser=is_superuser,
            scopes=scopes,
        )
        if user is None:
            raise RecordNotFoundError("User", str(user_id))

        logger.info(
            f"Admin updated user {user_id}",
            is_active=user.is_active,
            is_superuser=user.is_superuser,
        )
        return user

    # ------------------------------------------------------------------
    # 9. User -- Deactivate
    # ------------------------------------------------------------------

    async def deactivate_user(self, user_id: int) -> AdminUserData:
        """사용자를 비활성화한다.

        Raises:
            RecordNotFoundError: 사용자 미발견.
        """
        user = await self._user_repo.deactivate(user_id)
        if user is None:
            raise RecordNotFoundError("User", str(user_id))

        logger.info(
            f"Admin deactivated user {user_id} ({user.username})",
        )
        return user
