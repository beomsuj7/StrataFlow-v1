"""
Admin User Repository Interface

관리자용 사용자 관리 리포지토리 추상 인터페이스.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from app.domain.entities.admin import AdminUserData, PaginatedAdminUsers


class IAdminUserRepository(ABC):
    """관리자용 사용자 관리 리포지토리."""

    @abstractmethod
    async def list_users(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> PaginatedAdminUsers:
        """사용자 목록을 페이지네이션으로 조회한다.

        Args:
            page: 페이지 번호 (1-based).
            page_size: 페이지 크기.
            search: 사용자명/이메일 검색어.
            is_active: 활성 상태 필터.

        Returns:
            PaginatedAdminUsers.
        """

    @abstractmethod
    async def get_by_id(self, user_id: int) -> Optional[AdminUserData]:
        """사용자 ID로 조회한다.

        Args:
            user_id: 사용자 PK.

        Returns:
            AdminUserData 또는 None.
        """

    @abstractmethod
    async def update_role(
        self,
        user_id: int,
        *,
        is_active: Optional[bool] = None,
        is_superuser: Optional[bool] = None,
        scopes: Optional[str] = None,
    ) -> Optional[AdminUserData]:
        """사용자 역할/상태를 변경한다.

        Args:
            user_id: 사용자 PK.
            is_active: 활성 상태.
            is_superuser: 관리자 플래그.
            scopes: 권한 스코프 JSON.

        Returns:
            업데이트된 AdminUserData 또는 None (사용자 미발견).
        """

    @abstractmethod
    async def deactivate(self, user_id: int) -> Optional[AdminUserData]:
        """사용자를 비활성화한다.

        Args:
            user_id: 사용자 PK.

        Returns:
            비활성화된 AdminUserData 또는 None (사용자 미발견).
        """
