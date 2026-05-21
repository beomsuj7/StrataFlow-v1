"""
Watchlist Write-Through Repository

Redis를 캐시로, PostgreSQL을 영속 저장소로 사용하는 복합 IWatchlistRepository 구현체.
Write-Through 패턴: 쓰기는 DB 먼저 -> Redis 동기화, 읽기는 Redis 우선 -> DB 폴백.
"""
from __future__ import annotations

from typing import List, Optional

from shared.core.logger import get_logger
from app.domain.entities.watchlist import WatchlistGroup
from app.domain.repositories.watchlist_repository import IWatchlistRepository

logger = get_logger(__name__)


class WatchlistWriteThroughRepository(IWatchlistRepository):
    """Redis 캐시 + SQL 영속성을 결합한 관심목록 저장소.

    Args:
        sql_repo: PostgreSQL 기반 IWatchlistRepository 구현체.
        cache_repo: Redis 기반 IWatchlistRepository 구현체.
    """

    def __init__(
        self,
        sql_repo: IWatchlistRepository,
        cache_repo: IWatchlistRepository,
    ) -> None:
        self._sql = sql_repo
        self._cache = cache_repo

    async def get_default(self, user_id: int) -> Optional[WatchlistGroup]:
        # Try Redis first
        group = await self._cache.get_default(user_id)
        if group is not None:
            return group
        # Fallback to DB
        group = await self._sql.get_default(user_id)
        if group is not None:
            # Populate cache
            try:
                await self._cache.save(group)
            except Exception as e:
                logger.warning("Redis 캐시 동기화 실패 (get_default)", error=str(e))
        return group

    async def save(self, group: WatchlistGroup) -> WatchlistGroup:
        # Write to DB first (source of truth)
        saved = await self._sql.save(group)
        # Sync to Redis cache
        try:
            await self._cache.save(saved)
        except Exception as e:
            logger.warning("Redis 캐시 동기화 실패 (save)", error=str(e))
        return saved

    async def get_by_id(
        self, user_id: int, list_id: str
    ) -> Optional[WatchlistGroup]:
        group = await self._cache.get_by_id(user_id, list_id)
        if group is not None:
            return group
        group = await self._sql.get_by_id(user_id, list_id)
        if group is not None:
            try:
                await self._cache.save(group)
            except Exception as e:
                logger.warning("Redis 캐시 동기화 실패 (get_by_id)", error=str(e))
        return group

    async def list_by_user(self, user_id: int) -> List[WatchlistGroup]:
        groups = await self._cache.list_by_user(user_id)
        if groups:
            return groups
        groups = await self._sql.list_by_user(user_id)
        for g in groups:
            try:
                await self._cache.save(g)
            except Exception as e:
                logger.warning("Redis 캐시 동기화 실패 (list_by_user)", error=str(e))
                break
        return groups

    async def delete(self, user_id: int, list_id: str) -> bool:
        # Delete from DB first
        result = await self._sql.delete(user_id, list_id)
        # Then remove from cache
        try:
            await self._cache.delete(user_id, list_id)
        except Exception as e:
            logger.warning("Redis 캐시 삭제 실패 (delete)", error=str(e))
        return result

    async def count_by_user(self, user_id: int) -> int:
        try:
            count = await self._cache.count_by_user(user_id)
            if count > 0:
                return count
        except Exception:
            pass
        return await self._sql.count_by_user(user_id)
