"""
User Profile Repository -- SQLAlchemy Implementation

UserModel을 사용하여 프로필 및 환경설정을 영속화한다.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.exceptions import RecordNotFoundError
from shared.core.logger import get_logger
from shared.database.models import UserModel
from app.domain.entities.user_profile import UserPreferences, UserProfile
from app.domain.repositories.user_profile_repository import IUserProfileRepository
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class UserProfileRepository(IUserProfileRepository):
    """SQLAlchemy 기반 사용자 프로필/환경설정 리포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_profile(self, user_id: int) -> Optional[UserProfile]:
        """사용자 프로필을 조회한다."""
        stmt = select(UserModel).where(UserModel.id == user_id)
        result = await self._session.execute(stmt)
        user = result.scalar_one_or_none()
        if user is None:
            return None
        return self._to_profile(user)

    async def update_profile(
        self, user_id: int, updates: Dict[str, object],
    ) -> UserProfile:
        """프로필 필드를 업데이트한다."""
        updates["updated_at"] = _now_kst()

        stmt = (
            update(UserModel)
            .where(UserModel.id == user_id)
            .values(**updates)
        )
        result = await self._session.execute(stmt)

        if result.rowcount == 0:
            raise RecordNotFoundError("User", str(user_id))

        await self._session.commit()

        # Re-fetch to return consistent data
        profile = await self.get_profile(user_id)
        if profile is None:
            raise RecordNotFoundError("User", str(user_id))
        return profile

    async def get_preferences(self, user_id: int) -> UserPreferences:
        """환경설정을 조회한다 (DB JSON -> UserPreferences)."""
        stmt = select(UserModel.settings).where(UserModel.id == user_id)
        result = await self._session.execute(stmt)
        raw_settings = result.scalar_one_or_none()

        if not raw_settings:
            return UserPreferences()

        try:
            data = json.loads(raw_settings)
        except (json.JSONDecodeError, TypeError):
            return UserPreferences()

        return UserPreferences.from_dict(data)

    async def save_preferences(
        self, user_id: int, preferences: UserPreferences,
    ) -> None:
        """환경설정을 저장한다 (UserPreferences -> DB JSON)."""
        serialized = json.dumps(preferences.to_dict())

        stmt = (
            update(UserModel)
            .where(UserModel.id == user_id)
            .values(
                settings=serialized,
                updated_at=_now_kst(),
            )
        )
        result = await self._session.execute(stmt)

        if result.rowcount == 0:
            raise RecordNotFoundError("User", str(user_id))

        await self._session.commit()

    async def get_monthly_report_subscribers(
        self,
    ) -> List[Tuple[int, str]]:
        """월간 보고서 구독 활성 사용자 ``(user_id, email)`` 목록 조회.

        ``settings`` JSON 컬럼에 ``subscribeMonthlyReport: true``가 있고
        ``is_active=True``인 사용자를 반환한다.
        """
        stmt = select(UserModel.id, UserModel.email, UserModel.settings).where(
            UserModel.is_active.is_(True),
        )
        result = await self._session.execute(stmt)
        rows = result.all()

        subscribers: List[Tuple[int, str]] = []
        for row in rows:
            user_id, email, raw_settings = row
            if not raw_settings or not email:
                continue
            try:
                data = json.loads(raw_settings)
            except (json.JSONDecodeError, TypeError):
                continue
            if data.get("subscribeMonthlyReport") is True:
                subscribers.append((user_id, email))

        return subscribers

    # ------------------------------------------------------------------
    # PRIVATE
    # ------------------------------------------------------------------

    @staticmethod
    def _to_profile(model: UserModel) -> UserProfile:
        """ORM 모델 -> 도메인 엔티티 변환."""
        return UserProfile(
            user_id=model.id,
            username=model.username,
            email=model.email or "",
            full_name=model.full_name,
            phone=model.phone,
            is_active=model.is_active,
            is_verified=getattr(model, "is_verified", False),
            created_at=(
                model.created_at.isoformat() if model.created_at else None
            ),
        )
