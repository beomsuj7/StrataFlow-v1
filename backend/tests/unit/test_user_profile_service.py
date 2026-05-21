"""
User Profile Application Service Tests

UserProfileService의 비즈니스 워크플로우를 In-Memory 목 리포지토리로 검증한다.
"""
from typing import Dict, Optional

import pytest

from app.domain.entities.user_profile import UserPreferences, UserProfile
from app.domain.repositories.user_profile_repository import IUserProfileRepository
from app.application.services.user_profile_service import UserProfileService
from shared.core.exceptions import RecordNotFoundError, ValidationError


# ============================================================================
# IN-MEMORY MOCK REPOSITORY
# ============================================================================


class InMemoryUserProfileRepository:
    """테스트용 In-Memory 리포지토리."""

    def __init__(self) -> None:
        self.profiles: Dict[int, UserProfile] = {}
        self.preferences: Dict[int, UserPreferences] = {}

    async def get_profile(self, user_id: int) -> Optional[UserProfile]:
        return self.profiles.get(user_id)

    async def update_profile(
        self, user_id: int, updates: Dict[str, object],
    ) -> UserProfile:
        profile = self.profiles.get(user_id)
        if profile is None:
            raise RecordNotFoundError("User", str(user_id))
        for key, value in updates.items():
            if key == "updated_at":
                continue
            if hasattr(profile, key):
                setattr(profile, key, value)
        return profile

    async def get_preferences(self, user_id: int) -> UserPreferences:
        return self.preferences.get(user_id, UserPreferences())

    async def save_preferences(
        self, user_id: int, preferences: UserPreferences,
    ) -> None:
        self.preferences[user_id] = preferences


# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def repo() -> InMemoryUserProfileRepository:
    return InMemoryUserProfileRepository()


@pytest.fixture
def service(repo: InMemoryUserProfileRepository) -> UserProfileService:
    return UserProfileService(repo)


def _make_profile(
    user_id: int = 1,
    username: str = "testuser",
    email: str = "test@example.com",
    full_name: Optional[str] = "테스트유저",
    phone: Optional[str] = "010-1234-5678",
) -> UserProfile:
    return UserProfile(
        user_id=user_id,
        username=username,
        email=email,
        full_name=full_name,
        phone=phone,
    )


# ============================================================================
# get_profile
# ============================================================================


class TestGetProfile:
    """get_profile 테스트."""

    @pytest.mark.asyncio
    async def test_returns_profile(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.profiles[1] = _make_profile()
        profile = await service.get_profile(1)
        assert profile.user_id == 1
        assert profile.username == "testuser"

    @pytest.mark.asyncio
    async def test_not_found_raises(self, service: UserProfileService):
        with pytest.raises(RecordNotFoundError):
            await service.get_profile(999)


# ============================================================================
# update_profile
# ============================================================================


class TestUpdateProfile:
    """update_profile 테스트."""

    @pytest.mark.asyncio
    async def test_update_email(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.profiles[1] = _make_profile()
        result = await service.update_profile(user_id=1, email="new@test.com")
        assert result.email == "new@test.com"

    @pytest.mark.asyncio
    async def test_update_full_name(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.profiles[1] = _make_profile()
        result = await service.update_profile(user_id=1, full_name="새이름")
        assert result.full_name == "새이름"

    @pytest.mark.asyncio
    async def test_update_phone(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.profiles[1] = _make_profile()
        result = await service.update_profile(user_id=1, phone="010-9999-8888")
        assert result.phone == "010-9999-8888"

    @pytest.mark.asyncio
    async def test_update_multiple_fields(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.profiles[1] = _make_profile()
        result = await service.update_profile(
            user_id=1, email="multi@test.com", full_name="멀티",
        )
        assert result.email == "multi@test.com"
        assert result.full_name == "멀티"

    @pytest.mark.asyncio
    async def test_update_nothing_raises(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.profiles[1] = _make_profile()
        with pytest.raises(ValidationError, match="업데이트할 항목"):
            await service.update_profile(user_id=1)

    @pytest.mark.asyncio
    async def test_update_not_found_raises(self, service: UserProfileService):
        with pytest.raises(RecordNotFoundError):
            await service.update_profile(user_id=999, email="x@y.com")

    @pytest.mark.asyncio
    async def test_update_email_too_long_raises(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.profiles[1] = _make_profile()
        with pytest.raises(ValidationError, match="email"):
            await service.update_profile(user_id=1, email="a" * 256)


# ============================================================================
# get_preferences
# ============================================================================


class TestGetPreferences:
    """get_preferences 테스트."""

    @pytest.mark.asyncio
    async def test_returns_defaults(self, service: UserProfileService):
        prefs = await service.get_preferences(1)
        assert prefs.one_click_trading is False
        assert prefs.default_order_quantity == 100

    @pytest.mark.asyncio
    async def test_returns_saved_prefs(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.preferences[1] = UserPreferences(
            one_click_trading=True, compact_mode=True,
        )
        prefs = await service.get_preferences(1)
        assert prefs.one_click_trading is True
        assert prefs.compact_mode is True


# ============================================================================
# update_preferences
# ============================================================================


class TestUpdatePreferences:
    """update_preferences 테스트."""

    @pytest.mark.asyncio
    async def test_merge_single(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.preferences[1] = UserPreferences()
        result = await service.update_preferences(1, {"soundEnabled": False})
        assert result.sound_enabled is False

    @pytest.mark.asyncio
    async def test_merge_multiple(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.preferences[1] = UserPreferences()
        result = await service.update_preferences(1, {
            "defaultOrderQuantity": 500,
            "oneClickTrading": True,
        })
        assert result.default_order_quantity == 500
        assert result.one_click_trading is True

    @pytest.mark.asyncio
    async def test_merge_empty_raises(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.preferences[1] = UserPreferences()
        with pytest.raises(ValidationError, match="업데이트"):
            await service.update_preferences(1, {})

    @pytest.mark.asyncio
    async def test_merge_invalid_raises(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        repo.preferences[1] = UserPreferences()
        with pytest.raises(ValidationError, match="default_order_type"):
            await service.update_preferences(1, {"defaultOrderType": "INVALID"})

    @pytest.mark.asyncio
    async def test_persists_after_merge(
        self, repo: InMemoryUserProfileRepository, service: UserProfileService,
    ):
        """업데이트 후 다시 조회하면 반영."""
        repo.preferences[1] = UserPreferences()
        await service.update_preferences(1, {"compactMode": True})
        prefs = await service.get_preferences(1)
        assert prefs.compact_mode is True
