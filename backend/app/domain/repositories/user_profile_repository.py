"""
User Profile Repository Interface

사용자 프로필 및 환경설정 영속화의 추상 인터페이스.
도메인 계층에서 인프라스트럭처에 대한 의존성 역전(DIP)을 보장한다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple

from app.domain.entities.user_profile import UserProfile, UserPreferences


class IUserProfileRepository(ABC):
    """사용자 프로필/환경설정 저장소 인터페이스."""

    @abstractmethod
    async def get_profile(self, user_id: int) -> Optional[UserProfile]:
        """사용자 프로필을 조회한다.

        Args:
            user_id: 사용자 PK.

        Returns:
            UserProfile 또는 None (미존재 시).
        """
        ...

    @abstractmethod
    async def update_profile(
        self, user_id: int, updates: Dict[str, object],
    ) -> UserProfile:
        """프로필 필드를 업데이트한다.

        Args:
            user_id: 사용자 PK.
            updates: 변경할 필드 딕셔너리.

        Returns:
            업데이트된 UserProfile.

        Raises:
            RecordNotFoundError: 사용자 미존재 시.
        """
        ...

    @abstractmethod
    async def get_preferences(self, user_id: int) -> UserPreferences:
        """사용자 환경설정을 조회한다.

        Args:
            user_id: 사용자 PK.

        Returns:
            UserPreferences (DB에 설정 없으면 기본값).
        """
        ...

    @abstractmethod
    async def save_preferences(
        self, user_id: int, preferences: UserPreferences,
    ) -> None:
        """환경설정을 저장한다.

        Args:
            user_id: 사용자 PK.
            preferences: 저장할 환경설정.

        Raises:
            RecordNotFoundError: 사용자 미존재 시.
        """
        ...

    @abstractmethod
    async def get_monthly_report_subscribers(
        self,
    ) -> List[Tuple[int, str]]:
        """월간 보고서 구독 중인 활성 사용자 목록을 조회한다.

        Returns:
            ``(user_id, email)`` 튜플 리스트.
        """
        ...
