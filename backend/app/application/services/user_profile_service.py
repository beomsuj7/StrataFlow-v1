"""
User Profile Application Service

프로필 조회/수정 및 환경설정 관리 유스케이스를 오케스트레이션한다.
"""
from __future__ import annotations

from typing import Dict, Optional

from shared.core.exceptions import RecordNotFoundError, ValidationError
from shared.core.logger import get_logger
from app.domain.entities.user_profile import UserProfile, UserPreferences
from app.domain.repositories.user_profile_repository import IUserProfileRepository

logger = get_logger(__name__)


class UserProfileService:
    """사용자 프로필/환경설정 Application Service.

    Args:
        repository: IUserProfileRepository 구현체 (DI로 주입).
    """

    def __init__(self, repository: IUserProfileRepository) -> None:
        self._repository = repository

    # ------------------------------------------------------------------
    # PROFILE
    # ------------------------------------------------------------------

    async def get_profile(self, user_id: int) -> UserProfile:
        """사용자 프로필을 조회한다.

        Args:
            user_id: 사용자 PK.

        Returns:
            UserProfile.

        Raises:
            RecordNotFoundError: 사용자 미존재 시.
        """
        profile = await self._repository.get_profile(user_id)
        if profile is None:
            raise RecordNotFoundError("User", str(user_id))
        return profile

    async def update_profile(
        self,
        user_id: int,
        email: Optional[str] = None,
        full_name: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> UserProfile:
        """프로필 필드를 업데이트한다.

        Args:
            user_id: 사용자 PK.
            email: 새 이메일 (None이면 변경 안 함).
            full_name: 새 표시명.
            phone: 새 전화번호.

        Returns:
            업데이트된 UserProfile.

        Raises:
            ValidationError: 업데이트할 항목이 없거나 검증 실패 시.
            RecordNotFoundError: 사용자 미존재 시.
        """
        # 현재 프로필로 도메인 검증
        profile = await self.get_profile(user_id)

        update_data: Dict[str, object] = {}
        if email is not None:
            profile.update_email(email)
            update_data["email"] = email
        if full_name is not None:
            profile.update_full_name(full_name)
            update_data["full_name"] = full_name
        if phone is not None:
            profile.update_phone(phone)
            update_data["phone"] = phone

        if not update_data:
            raise ValidationError("업데이트할 항목이 없습니다.")

        return await self._repository.update_profile(user_id, update_data)

    # ------------------------------------------------------------------
    # PREFERENCES
    # ------------------------------------------------------------------

    async def get_preferences(self, user_id: int) -> UserPreferences:
        """환경설정을 조회한다.

        Args:
            user_id: 사용자 PK.

        Returns:
            UserPreferences (설정 없으면 기본값).
        """
        return await self._repository.get_preferences(user_id)

    async def update_preferences(
        self, user_id: int, updates: dict,
    ) -> UserPreferences:
        """환경설정을 부분 업데이트한다.

        Args:
            user_id: 사용자 PK.
            updates: camelCase 키의 업데이트 딕셔너리.

        Returns:
            업데이트된 UserPreferences.

        Raises:
            ValidationError: 빈 업데이트 또는 검증 실패 시.
            RecordNotFoundError: 사용자 미존재 시.
        """
        prefs = await self._repository.get_preferences(user_id)
        prefs.merge(updates)  # 도메인에서 검증 수행
        await self._repository.save_preferences(user_id, prefs)
        return prefs
