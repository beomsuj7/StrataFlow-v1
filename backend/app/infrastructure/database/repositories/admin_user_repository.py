"""
Admin User Repository -- SQLAlchemy Implementation

UserModel을 이용한 관리자용 사용자 관리 리포지토리 구현체.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.admin import AdminUserData, PaginatedAdminUsers
from shared.database.models.account import UserModel


class AdminUserRepository:
    """관리자용 사용자 관리 리포지토리 (SQLAlchemy).

    Args:
        session: 비동기 DB 세션.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _to_domain(user: UserModel) -> AdminUserData:
        """UserModel -> AdminUserData 변환."""
        return AdminUserData(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            is_verified=user.is_verified,
            is_superuser=user.is_superuser,
            scopes=user.scopes or "[]",
            last_login_at=(
                user.last_login_at.isoformat() if user.last_login_at else None
            ),
            created_at=(
                user.created_at.isoformat() if user.created_at else ""
            ),
        )

    # ------------------------------------------------------------------
    # Interface Methods
    # ------------------------------------------------------------------

    async def list_users(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> PaginatedAdminUsers:
        """사용자 목록을 페이지네이션으로 조회한다."""
        query = select(UserModel)

        if search:
            query = query.where(
                UserModel.username.ilike(f"%{search}%")
                | UserModel.email.ilike(f"%{search}%")
            )
        if is_active is not None:
            query = query.where(UserModel.is_active == is_active)

        # Count
        count_q = select(func.count()).select_from(query.subquery())
        total_result = await self._session.execute(count_q)
        total = total_result.scalar() or 0

        # Paginated results
        query = (
            query.order_by(desc(UserModel.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        result = await self._session.execute(query)
        users = result.scalars().all()

        return PaginatedAdminUsers(
            users=tuple(self._to_domain(u) for u in users),
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_by_id(self, user_id: int) -> Optional[AdminUserData]:
        """사용자 ID로 조회한다."""
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == user_id)
        )
        user = result.scalar_one_or_none()
        return self._to_domain(user) if user else None

    async def update_role(
        self,
        user_id: int,
        *,
        is_active: Optional[bool] = None,
        is_superuser: Optional[bool] = None,
        scopes: Optional[str] = None,
    ) -> Optional[AdminUserData]:
        """사용자 역할/상태를 변경한다."""
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == user_id)
        )
        user = result.scalar_one_or_none()
        if not user:
            return None

        if is_active is not None:
            user.is_active = is_active
        if is_superuser is not None:
            user.is_superuser = is_superuser
        if scopes is not None:
            user.scopes = scopes

        await self._session.commit()
        await self._session.refresh(user)
        return self._to_domain(user)

    async def deactivate(self, user_id: int) -> Optional[AdminUserData]:
        """사용자를 비활성화한다."""
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == user_id)
        )
        user = result.scalar_one_or_none()
        if not user:
            return None

        user.is_active = False
        await self._session.commit()
        await self._session.refresh(user)
        return self._to_domain(user)
