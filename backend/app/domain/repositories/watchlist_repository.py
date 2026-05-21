"""
Watchlist Repository Interface

관심목록 영속성을 위한 추상 인터페이스.
도메인 계층에 위치하며, 인프라 계층에서 구현한다 (Dependency Inversion).
"""
from abc import ABC, abstractmethod
from typing import List, Optional

from app.domain.entities.watchlist import WatchlistGroup


class IWatchlistRepository(ABC):
    """관심목록 그룹의 CRUD 계약.

    구현체는 Redis, PostgreSQL, 또는 둘의 조합일 수 있다.
    """

    @abstractmethod
    async def get_default(self, user_id: int) -> Optional[WatchlistGroup]:
        """사용자의 기본 관심목록을 조회한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            기본 WatchlistGroup, 없으면 None.
        """

    @abstractmethod
    async def save(self, group: WatchlistGroup) -> WatchlistGroup:
        """관심목록 그룹을 저장(생성/갱신)한다.

        Args:
            group: 저장할 WatchlistGroup.

        Returns:
            저장된 WatchlistGroup.
        """

    @abstractmethod
    async def get_by_id(
        self, user_id: int, list_id: str
    ) -> Optional[WatchlistGroup]:
        """특정 관심목록 그룹을 조회한다.

        Args:
            user_id: 사용자 ID.
            list_id: 관심목록 식별자.

        Returns:
            WatchlistGroup, 없으면 None.
        """

    @abstractmethod
    async def list_by_user(self, user_id: int) -> List[WatchlistGroup]:
        """사용자의 모든 관심목록 그룹을 조회한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            WatchlistGroup 목록 (정렬 순서대로).
        """

    @abstractmethod
    async def delete(self, user_id: int, list_id: str) -> bool:
        """관심목록 그룹을 삭제한다.

        Args:
            user_id: 사용자 ID.
            list_id: 관심목록 식별자.

        Returns:
            삭제 성공 여부.
        """

    @abstractmethod
    async def count_by_user(self, user_id: int) -> int:
        """사용자의 관심목록 그룹 수를 반환한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            그룹 수.
        """
