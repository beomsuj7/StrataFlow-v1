"""
Admin Application Service Tests

AdminService의 비즈니스 워크플로우를 In-Memory 목 리포지토리로 검증한다.
"""
from typing import Dict, List, Optional

import pytest

from app.domain.entities.admin import (
    AdminUserData,
    PaginatedAdminUsers,
)
from app.application.services.admin_service import AdminService
from shared.core.exceptions import RecordNotFoundError, ValidationError


# ============================================================================
# IN-MEMORY MOCK REPOSITORY
# ============================================================================


class InMemoryAdminUserRepository:
    """테스트용 In-Memory 리포지토리.

    ABC를 상속하지 않아 isinstance 교차 모듈 문제를 회피한다.
    """

    def __init__(self) -> None:
        self._users: Dict[int, AdminUserData] = {}
        self._next_id = 1

    # --- helpers ---

    def add_user(self, user: AdminUserData) -> AdminUserData:
        """테스트 데이터 추가. id==0이면 자동 생성."""
        if user.id == 0:
            uid = self._next_id
            self._next_id += 1
        else:
            uid = user.id
            if uid >= self._next_id:
                self._next_id = uid + 1

        # Reconstruct with proper id
        u = AdminUserData(
            id=uid,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            is_verified=user.is_verified,
            is_superuser=user.is_superuser,
            scopes=user.scopes,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
        )
        self._users[uid] = u
        return u

    # --- interface methods ---

    async def list_users(
        self,
        *,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> PaginatedAdminUsers:
        users = list(self._users.values())

        if search:
            q = search.lower()
            users = [
                u for u in users
                if q in u.username.lower() or q in u.email.lower()
            ]
        if is_active is not None:
            users = [u for u in users if u.is_active == is_active]

        total = len(users)
        start = (page - 1) * page_size
        end = start + page_size
        page_users = users[start:end]

        return PaginatedAdminUsers(
            users=tuple(page_users),
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_by_id(self, user_id: int) -> Optional[AdminUserData]:
        return self._users.get(user_id)

    async def update_role(
        self,
        user_id: int,
        *,
        is_active: Optional[bool] = None,
        is_superuser: Optional[bool] = None,
        scopes: Optional[str] = None,
    ) -> Optional[AdminUserData]:
        user = self._users.get(user_id)
        if user is None:
            return None

        # Reconstruct with updates (frozen dataclass)
        updated = AdminUserData(
            id=user.id,
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            is_active=is_active if is_active is not None else user.is_active,
            is_verified=user.is_verified,
            is_superuser=is_superuser if is_superuser is not None else user.is_superuser,
            scopes=scopes if scopes is not None else user.scopes,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
        )
        self._users[user_id] = updated
        return updated

    async def deactivate(self, user_id: int) -> Optional[AdminUserData]:
        return await self.update_role(user_id, is_active=False)


# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def repo() -> InMemoryAdminUserRepository:
    return InMemoryAdminUserRepository()


@pytest.fixture
def service(repo: InMemoryAdminUserRepository) -> AdminService:
    return AdminService(repo)  # type: ignore[arg-type]


def _make_user(
    uid: int = 0,
    username: str = "testuser",
    email: str = "test@example.com",
    is_active: bool = True,
    is_superuser: bool = False,
) -> AdminUserData:
    return AdminUserData(
        id=uid,
        username=username,
        email=email,
        is_active=is_active,
        is_superuser=is_superuser,
        created_at="2025-01-01T00:00:00",
    )


# ============================================================================
# list_users
# ============================================================================


class TestListUsers:
    """사용자 목록 조회."""

    async def test_empty(self, service, repo):
        result = await service.list_users()
        assert result.total == 0
        assert result.users == ()

    async def test_returns_all(self, service, repo):
        repo.add_user(_make_user(uid=1, username="alice"))
        repo.add_user(_make_user(uid=2, username="bob"))

        result = await service.list_users()
        assert result.total == 2
        assert len(result.users) == 2

    async def test_search_filter(self, service, repo):
        repo.add_user(_make_user(uid=1, username="alice", email="alice@t.com"))
        repo.add_user(_make_user(uid=2, username="bob", email="bob@t.com"))

        result = await service.list_users(search="alice")
        assert result.total == 1
        assert result.users[0].username == "alice"

    async def test_active_filter(self, service, repo):
        repo.add_user(_make_user(uid=1, username="active", is_active=True))
        repo.add_user(_make_user(uid=2, username="inactive", is_active=False))

        result = await service.list_users(is_active=True)
        assert result.total == 1
        assert result.users[0].username == "active"

    async def test_pagination(self, service, repo):
        for i in range(1, 6):
            repo.add_user(_make_user(uid=i, username=f"u{i}"))

        result = await service.list_users(page=2, page_size=2)
        assert result.total == 5
        assert len(result.users) == 2
        assert result.page == 2


# ============================================================================
# get_user
# ============================================================================


class TestGetUser:
    """사용자 조회."""

    async def test_found(self, service, repo):
        repo.add_user(_make_user(uid=1, username="alice"))
        user = await service.get_user(1)
        assert user.username == "alice"

    async def test_not_found(self, service, repo):
        with pytest.raises(RecordNotFoundError):
            await service.get_user(999)


# ============================================================================
# update_user_role
# ============================================================================


class TestUpdateUserRole:
    """사용자 역할 변경."""

    async def test_update_active(self, service, repo):
        repo.add_user(_make_user(uid=1, is_active=True))
        user = await service.update_user_role(1, is_active=False)
        assert user.is_active is False

    async def test_update_superuser(self, service, repo):
        repo.add_user(_make_user(uid=1, is_superuser=False))
        user = await service.update_user_role(1, is_superuser=True)
        assert user.is_superuser is True

    async def test_update_scopes(self, service, repo):
        repo.add_user(_make_user(uid=1))
        user = await service.update_user_role(1, scopes='["admin", "read"]')
        assert user.scopes == '["admin", "read"]'

    async def test_update_multiple(self, service, repo):
        repo.add_user(_make_user(uid=1, is_active=True, is_superuser=False))
        user = await service.update_user_role(
            1, is_active=False, is_superuser=True,
        )
        assert user.is_active is False
        assert user.is_superuser is True

    async def test_not_found(self, service, repo):
        with pytest.raises(RecordNotFoundError):
            await service.update_user_role(999, is_active=False)


# ============================================================================
# deactivate_user
# ============================================================================


class TestDeactivateUser:
    """사용자 비활성화."""

    async def test_deactivate(self, service, repo):
        repo.add_user(_make_user(uid=1, is_active=True))
        user = await service.deactivate_user(1)
        assert user.is_active is False

    async def test_already_inactive(self, service, repo):
        repo.add_user(_make_user(uid=1, is_active=False))
        user = await service.deactivate_user(1)
        assert user.is_active is False

    async def test_not_found(self, service, repo):
        with pytest.raises(RecordNotFoundError):
            await service.deactivate_user(999)


# ============================================================================
# get_system_info
# ============================================================================


class TestGetSystemInfo:
    """시스템 정보 조회."""

    def test_returns_info(self, service):
        info = service.get_system_info()
        assert info.service == "kis-trading-platform"
        assert info.version == "2.0.0"
        assert info.uptime_seconds >= 0
        assert "T" in info.timestamp

    def test_environment(self, service):
        info = service.get_system_info()
        assert info.environment == "development"


# ============================================================================
# update_config
# ============================================================================


class TestUpdateConfig:
    """설정 변경."""

    async def test_log_level(self, service):
        result = await service.update_config("log_level", "DEBUG")
        assert result.key == "log_level"
        assert result.new_value == "DEBUG"

    async def test_rate_limit(self, service):
        result = await service.update_config("rate_limit_enabled", True)
        assert result.key == "rate_limit_enabled"
        assert result.new_value is True

    async def test_maintenance_mode(self, service):
        result = await service.update_config("maintenance_mode", False)
        assert result.key == "maintenance_mode"
        assert result.new_value is False

    async def test_invalid_key(self, service):
        with pytest.raises(ValidationError):
            await service.update_config("unknown", "value")

    async def test_invalid_log_level(self, service):
        with pytest.raises(ValidationError):
            await service.update_config("log_level", "TRACE")
