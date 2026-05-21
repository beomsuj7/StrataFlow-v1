"""Unit tests for backend.app.application.services.auth_service.AuthService.

All infrastructure dependencies (repository, cache, security functions) are
mocked so tests run fast and in isolation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List, Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.application.services.auth_service import AuthService
from app.domain.entities.auth import (
    AuthUserData,
    RegistrationResult,
    TokenPairData,
)
from shared.core.timezone import KST
from shared.core.exceptions import (
    AuthenticationError,
    DuplicateRecordError,
    RecordNotFoundError,
    ValidationError,
)


# -- Helpers --------------------------------------------------------------------


def _make_user(**overrides) -> AuthUserData:
    defaults = dict(
        id=1,
        username="alice",
        email="alice@example.com",
        hashed_password="$2b$12$hashed",
        full_name="Alice",
        is_active=True,
        scopes_raw=["read", "trade"],
    )
    defaults.update(overrides)
    return AuthUserData(**defaults)


@dataclass
class _FakeTokenObj:
    access_token: str = "access_tok"
    refresh_token: str = "refresh_tok"


@dataclass
class _FakeTokenData:
    username: str = "alice"
    user_id: int = 1
    scopes: list = None
    iat: Any = None

    def __post_init__(self):
        if self.scopes is None:
            self.scopes = ["read"]


def _build_service(
    repo: Any = None,
    cache: Any = None,
    verify_pw: Any = None,
    hash_pw: Any = None,
    create_pair: Any = None,
    create_access: Any = None,
    decode: Any = None,
) -> AuthService:
    return AuthService(
        repo=repo or AsyncMock(),
        cache=cache or AsyncMock(),
        verify_password_fn=verify_pw or MagicMock(return_value=True),
        hash_password_fn=hash_pw or MagicMock(return_value="$new_hash"),
        create_token_pair_fn=create_pair or MagicMock(return_value=_FakeTokenObj()),
        create_access_token_fn=create_access or MagicMock(return_value="new_access"),
        decode_token_fn=decode or MagicMock(return_value=_FakeTokenData()),
    )


# -- login ----------------------------------------------------------------------


class TestLogin:
    @pytest.mark.asyncio
    async def test_success(self):
        repo = AsyncMock()
        user = _make_user()
        repo.get_by_username.return_value = user
        repo.update_last_login.return_value = None

        svc = _build_service(repo=repo)
        result = await svc.login("alice", "secret")

        assert isinstance(result, TokenPairData)
        assert result.access_token == "access_tok"
        assert result.refresh_token == "refresh_tok"
        repo.update_last_login.assert_awaited_once_with(1)

    @pytest.mark.asyncio
    async def test_user_not_found(self):
        repo = AsyncMock()
        repo.get_by_username.return_value = None

        svc = _build_service(repo=repo)
        with pytest.raises(AuthenticationError):
            await svc.login("nobody", "secret")

    @pytest.mark.asyncio
    async def test_wrong_password(self):
        repo = AsyncMock()
        repo.get_by_username.return_value = _make_user()

        svc = _build_service(repo=repo, verify_pw=MagicMock(return_value=False))
        with pytest.raises(AuthenticationError):
            await svc.login("alice", "wrong")

    @pytest.mark.asyncio
    async def test_inactive_user(self):
        repo = AsyncMock()
        repo.get_by_username.return_value = _make_user(is_active=False)

        svc = _build_service(repo=repo)
        with pytest.raises(AuthenticationError, match="비활성화"):
            await svc.login("alice", "secret")


# -- refresh_access_token -------------------------------------------------------


class TestRefreshAccessToken:
    @pytest.mark.asyncio
    async def test_success(self):
        cache = AsyncMock()
        cache.exists.return_value = False

        svc = _build_service(cache=cache)
        result = await svc.refresh_access_token("refresh_tok_" + "x" * 50)

        assert result == "new_access"

    @pytest.mark.asyncio
    async def test_revoked_refresh_token(self):
        cache = AsyncMock()
        cache.exists.return_value = True
        cache.setex = AsyncMock()

        svc = _build_service(cache=cache)
        with pytest.raises(AuthenticationError, match="폐기"):
            await svc.refresh_access_token("revoked_tok_" + "x" * 50)

    @pytest.mark.asyncio
    async def test_invalid_token(self):
        decode_fn = MagicMock(side_effect=ValueError("bad token"))
        svc = _build_service(decode=decode_fn)
        with pytest.raises(AuthenticationError):
            await svc.refresh_access_token("bad")

    @pytest.mark.asyncio
    async def test_user_level_revocation_blocks_refresh(self):
        """Cycle 74: refresh_access_token must reject tokens issued before
        logout_all revocation timestamp."""
        from datetime import datetime, timezone

        issued_at = datetime(2026, 1, 1, 0, 0, 0, tzinfo=KST)
        revoked_ts = str(int(issued_at.timestamp()) + 1)  # revoked AFTER iat

        td = _FakeTokenData(username="alice", user_id=1, iat=issued_at)
        cache = AsyncMock()
        cache.exists.return_value = False  # individual revocation: not revoked
        cache.get.return_value = revoked_ts  # user-level: revoked

        svc = _build_service(cache=cache, decode=MagicMock(return_value=td))
        with pytest.raises(AuthenticationError, match="세션"):
            await svc.refresh_access_token("refresh_tok_" + "x" * 50)

    @pytest.mark.asyncio
    async def test_user_level_revocation_allows_newer_token(self):
        """Tokens issued after logout_all should pass."""
        from datetime import datetime, timezone

        issued_at = datetime(2026, 1, 1, 0, 0, 10, tzinfo=KST)
        revoked_ts = str(int(issued_at.timestamp()) - 5)  # revoked BEFORE iat

        td = _FakeTokenData(username="alice", user_id=1, iat=issued_at)
        cache = AsyncMock()
        cache.exists.return_value = False
        cache.get.return_value = revoked_ts

        svc = _build_service(cache=cache, decode=MagicMock(return_value=td))
        result = await svc.refresh_access_token("refresh_tok_" + "x" * 50)
        assert result == "new_access"


# -- logout ---------------------------------------------------------------------


class TestLogout:
    @pytest.mark.asyncio
    async def test_revokes_access_token(self):
        cache = AsyncMock()
        svc = _build_service(cache=cache)

        token = "a" * 64
        await svc.logout(access_token=token)

        cache.setex.assert_awaited_once()
        key = cache.setex.call_args[0][0]
        assert key.startswith("auth:revoked:access:")

    @pytest.mark.asyncio
    async def test_revokes_both_tokens(self):
        cache = AsyncMock()
        svc = _build_service(cache=cache)

        await svc.logout(access_token="a" * 64, refresh_token="r" * 64)
        assert cache.setex.await_count == 2

    @pytest.mark.asyncio
    async def test_no_tokens_no_cache_calls(self):
        cache = AsyncMock()
        svc = _build_service(cache=cache)

        await svc.logout()
        cache.setex.assert_not_awaited()


# -- logout_all -----------------------------------------------------------------


class TestLogoutAll:
    @pytest.mark.asyncio
    async def test_sets_user_revoke_key(self):
        cache = AsyncMock()
        svc = _build_service(cache=cache)

        await svc.logout_all(user_id=42)
        cache.setex.assert_awaited_once()
        key = cache.setex.call_args[0][0]
        assert key == "auth:revoked:user:42"


# -- register -------------------------------------------------------------------


class TestRegister:
    @pytest.mark.asyncio
    async def test_success(self):
        repo = AsyncMock()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        repo.create_user.return_value = None

        svc = _build_service(repo=repo)
        result = await svc.register(
            username="bob",
            email="bob@test.com",
            password="secure123",
            full_name="Bob",
        )

        assert isinstance(result, RegistrationResult)
        assert result.success is True
        assert result.username == "bob"
        repo.create_user.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_duplicate_username(self):
        repo = AsyncMock()
        repo.get_by_username.return_value = _make_user()

        svc = _build_service(repo=repo)
        with pytest.raises(DuplicateRecordError):
            await svc.register("alice", "new@test.com", "password123")

    @pytest.mark.asyncio
    async def test_duplicate_email(self):
        repo = AsyncMock()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = _make_user()

        svc = _build_service(repo=repo)
        with pytest.raises(DuplicateRecordError):
            await svc.register("newuser", "alice@example.com", "password123")


# -- change_password ------------------------------------------------------------


class TestChangePassword:
    @pytest.mark.asyncio
    async def test_success(self):
        repo = AsyncMock()
        repo.get_by_id.return_value = _make_user()
        repo.update_password.return_value = None

        verify = MagicMock(side_effect=[True, False])  # current OK, not same
        svc = _build_service(repo=repo, verify_pw=verify)

        await svc.change_password(user_id=1, current_password="old", new_password="new1234567")
        repo.update_password.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_user_not_found(self):
        repo = AsyncMock()
        repo.get_by_id.return_value = None

        svc = _build_service(repo=repo)
        with pytest.raises(RecordNotFoundError):
            await svc.change_password(1, "old", "new1234567")

    @pytest.mark.asyncio
    async def test_wrong_current_password(self):
        repo = AsyncMock()
        repo.get_by_id.return_value = _make_user()

        verify = MagicMock(side_effect=[False, False])
        svc = _build_service(repo=repo, verify_pw=verify)

        with pytest.raises(ValidationError, match="현재 비밀번호"):
            await svc.change_password(1, "wrong", "new1234567")

    @pytest.mark.asyncio
    async def test_same_password_rejected(self):
        repo = AsyncMock()
        repo.get_by_id.return_value = _make_user()

        verify = MagicMock(side_effect=[True, True])  # current OK, same
        svc = _build_service(repo=repo, verify_pw=verify)

        with pytest.raises(ValidationError, match="달라야"):
            await svc.change_password(1, "old", "old")
