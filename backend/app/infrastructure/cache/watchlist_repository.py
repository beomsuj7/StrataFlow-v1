"""
Watchlist Redis Repository

Redis를 사용하여 관심목록 데이터를 영속화하는 IWatchlistRepository 구현체.
기존 Redis 키 구조와 100% 호환되어 무중단 마이그레이션이 가능하다.

Redis Key Patterns:
  - watchlist:user:{uid}:default -> List[str] (기본 관심목록 종목)
  - watchlist:user:{uid}:lists  -> List[dict] (다중 그룹 메타데이터 + symbols)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from shared.core.logger import get_logger
from app.domain.entities.watchlist import (
    DEFAULT_COLOR,
    DEFAULT_LIST_ID,
    WatchlistGroup,
    WatchlistSymbol,
)
from shared.core.timezone import KST
from app.domain.repositories.watchlist_repository import IWatchlistRepository
from app.infrastructure.cache.cache import RedisCache

logger = get_logger(__name__)

# Redis TTL: 1 year (matches original router)
_TTL = 86400 * 365

# Key templates
_DEFAULT_KEY = "watchlist:user:{user_id}:default"
_LISTS_KEY = "watchlist:user:{user_id}:lists"


class WatchlistRedisRepository(IWatchlistRepository):
    """Redis 기반 관심목록 저장소.

    기존 라우터의 Redis 키 구조를 그대로 사용하여
    데이터 호환성을 유지한다.

    Args:
        redis: RedisCache 인스턴스 (DI 주입).
    """

    def __init__(self, redis: RedisCache) -> None:
        self._redis = redis

    # ------------------------------------------------------------------
    # DEFAULT WATCHLIST
    # ------------------------------------------------------------------

    async def get_default(self, user_id: int) -> Optional[WatchlistGroup]:
        """기본 관심목록을 조회한다.

        Redis 키: watchlist:user:{uid}:default -> List[str]
        """
        key = _DEFAULT_KEY.format(user_id=user_id)
        data = await self._redis.get(key)

        if data is None:
            return None

        if isinstance(data, list):
            return self._symbols_to_group(user_id, data)

        return None

    # ------------------------------------------------------------------
    # SAVE (CREATE / UPDATE)
    # ------------------------------------------------------------------

    async def save(self, group: WatchlistGroup) -> WatchlistGroup:
        """관심목록 그룹을 저장한다.

        - 기본 관심목록: default 키에 종목 리스트 저장
        - 일반 그룹: lists 키에 전체 그룹 목록 저장
        """
        if group.list_id == DEFAULT_LIST_ID:
            await self._save_default(group)
        else:
            await self._save_to_lists(group)

        return group

    async def _save_default(self, group: WatchlistGroup) -> None:
        """기본 관심목록을 Redis에 저장한다."""
        key = _DEFAULT_KEY.format(user_id=group.user_id)
        symbols = group.get_symbol_codes()
        await self._redis.set(key, symbols, ttl=_TTL)

    async def _save_to_lists(self, group: WatchlistGroup) -> None:
        """비-기본 그룹을 lists 키에 저장한다."""
        key = _LISTS_KEY.format(user_id=group.user_id)
        lists_data = await self._redis.get(key)

        if lists_data is None or not isinstance(lists_data, list):
            lists_data = []

        # Find and replace, or append
        found = False
        for i, item in enumerate(lists_data):
            if isinstance(item, dict) and item.get("list_id") == group.list_id:
                lists_data[i] = self._group_to_dict(group)
                found = True
                break

        if not found:
            lists_data.append(self._group_to_dict(group))

        await self._redis.set(key, lists_data, ttl=_TTL)

    # ------------------------------------------------------------------
    # GET BY ID
    # ------------------------------------------------------------------

    async def get_by_id(
        self, user_id: int, list_id: str
    ) -> Optional[WatchlistGroup]:
        """특정 관심목록 그룹을 조회한다."""
        if list_id == DEFAULT_LIST_ID:
            return await self.get_default(user_id)

        key = _LISTS_KEY.format(user_id=user_id)
        lists_data = await self._redis.get(key)

        if lists_data is None or not isinstance(lists_data, list):
            return None

        for item in lists_data:
            if isinstance(item, dict) and item.get("list_id") == list_id:
                return self._dict_to_group(user_id, item)

        return None

    # ------------------------------------------------------------------
    # LIST BY USER
    # ------------------------------------------------------------------

    async def list_by_user(self, user_id: int) -> List[WatchlistGroup]:
        """사용자의 모든 관심목록 그룹을 조회한다.

        기본 관심목록 + lists 키의 커스텀 그룹을 합산하여 반환한다.
        """
        result: List[WatchlistGroup] = []

        # Default watchlist
        default_group = await self.get_default(user_id)
        if default_group is not None:
            result.append(default_group)

        # Custom groups
        key = _LISTS_KEY.format(user_id=user_id)
        lists_data = await self._redis.get(key)

        if lists_data and isinstance(lists_data, list):
            for item in lists_data:
                if isinstance(item, dict):
                    result.append(self._dict_to_group(user_id, item))

        return result

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------

    async def delete(self, user_id: int, list_id: str) -> bool:
        """관심목록 그룹을 삭제한다. 기본 관심목록은 삭제 불가."""
        if list_id == DEFAULT_LIST_ID:
            return False

        key = _LISTS_KEY.format(user_id=user_id)
        lists_data = await self._redis.get(key)

        if lists_data is None or not isinstance(lists_data, list):
            return False

        original_len = len(lists_data)
        lists_data = [
            item
            for item in lists_data
            if not (isinstance(item, dict) and item.get("list_id") == list_id)
        ]

        if len(lists_data) == original_len:
            return False

        await self._redis.set(key, lists_data, ttl=_TTL)
        return True

    # ------------------------------------------------------------------
    # COUNT
    # ------------------------------------------------------------------

    async def count_by_user(self, user_id: int) -> int:
        """사용자의 관심목록 수를 반환한다."""
        count = 0

        default_key = _DEFAULT_KEY.format(user_id=user_id)
        if await self._redis.get(default_key) is not None:
            count += 1

        lists_key = _LISTS_KEY.format(user_id=user_id)
        lists_data = await self._redis.get(lists_key)
        if lists_data and isinstance(lists_data, list):
            count += len(lists_data)

        return count

    # ------------------------------------------------------------------
    # CONVERTERS
    # ------------------------------------------------------------------

    @staticmethod
    def _symbols_to_group(
        user_id: int, symbols: List[str]
    ) -> WatchlistGroup:
        """종목 리스트를 기본 WatchlistGroup으로 변환한다."""
        now = datetime.now(KST)
        ws_list = [
            WatchlistSymbol(symbol=s, added_at=now, sort_order=i)
            for i, s in enumerate(symbols)
        ]
        return WatchlistGroup(
            list_id=DEFAULT_LIST_ID,
            user_id=user_id,
            name="My Watchlist",
            description="Default watchlist",
            color="#3B82F6",
            icon="star",
            symbols=ws_list,
            is_default=True,
            created_at=now,
            updated_at=now,
        )

    @staticmethod
    def _dict_to_group(user_id: int, data: Dict[str, Any]) -> WatchlistGroup:
        """Redis dict를 WatchlistGroup 엔티티로 변환한다."""
        now = datetime.now(KST)
        raw_symbols = data.get("symbols", [])
        ws_list = [
            WatchlistSymbol(symbol=s, added_at=now, sort_order=i)
            for i, s in enumerate(raw_symbols)
        ]
        return WatchlistGroup(
            list_id=data.get("list_id", str(uuid.uuid4())[:8]),
            user_id=user_id,
            name=data.get("name", "Unnamed"),
            description=data.get("description"),
            color=data.get("color", DEFAULT_COLOR),
            icon=data.get("icon"),
            symbols=ws_list,
            is_default=False,
            created_at=now,
            updated_at=now,
        )

    @staticmethod
    def _group_to_dict(group: WatchlistGroup) -> Dict[str, Any]:
        """WatchlistGroup을 Redis 저장용 dict로 변환한다."""
        return {
            "list_id": group.list_id,
            "name": group.name,
            "description": group.description,
            "color": group.color,
            "icon": group.icon,
            "symbols": group.get_symbol_codes(),
        }
