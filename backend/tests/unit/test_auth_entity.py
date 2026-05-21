"""Unit tests for backend.app.domain.entities.auth module.

Tests cover:
- Frozen VO immutability (AuthUserData, TokenPairData, RegistrationResult)
- parse_scopes: None, list, empty str, JSON array, CSV, garbage
- validate_user_active: active / inactive paths
- validate_password_change: correct, wrong current, same-as-new
- build_revoke_key: access & refresh prefixes
- build_user_revoke_key: user-level revocation key
- Constants exposed correctly
"""

from __future__ import annotations

import pytest

from app.domain.entities.auth import (
    DEFAULT_USER_SCOPES,
    AuthUserData,
    RegistrationResult,
    TokenPairData,
    parse_scopes,
    validate_password_change,
    validate_user_active,
)
from shared.core.timezone import KST
from app.infrastructure.cache.auth_revocation_keys import (
    REVOKE_ACCESS_PREFIX,
    REVOKE_REFRESH_PREFIX,
    REVOKE_USER_PREFIX,
    TOKEN_PREFIX_LENGTH,
    build_revoke_key,
    build_user_revoke_key,
)
from shared.core.exceptions import AuthenticationError, ValidationError


# -- helpers --------------------------------------------------------------------

def _make_user(**overrides) -> AuthUserData:
    defaults = dict(
        id=1,
        username="alice",
        email="alice@example.com",
        hashed_password="$2b$12$hashed",
    )
    defaults.update(overrides)
    return AuthUserData(**defaults)


# -- Constants ------------------------------------------------------------------


class TestConstants:
    def test_default_user_scopes(self):
        assert DEFAULT_USER_SCOPES == ["read", "trade"]

    def test_revoke_access_prefix(self):
        assert REVOKE_ACCESS_PREFIX == "auth:revoked:access:"

    def test_revoke_refresh_prefix(self):
        assert REVOKE_REFRESH_PREFIX == "auth:revoked:refresh:"

    def test_revoke_user_prefix(self):
        assert REVOKE_USER_PREFIX == "auth:revoked:user:"

    def test_token_prefix_length(self):
        assert TOKEN_PREFIX_LENGTH == 72


# -- Value Objects --------------------------------------------------------------


class TestAuthUserData:
    def test_frozen(self):
        u = _make_user()
        with pytest.raises(AttributeError):
            u.username = "bob"  # type: ignore[misc]

    def test_defaults(self):
        u = _make_user()
        assert u.is_active is True
        assert u.is_verified is False
        assert u.is_superuser is False
        assert u.scopes_raw is None
        assert u.full_name is None
        assert u.phone is None
        assert u.last_login_at is None
        assert u.created_at is None

    def test_all_fields(self):
        from datetime import datetime, timezone
        now = datetime.now(KST)
        u = _make_user(
            full_name="Alice W.",
            phone="010-1234",
            is_active=False,
            is_verified=True,
            is_superuser=True,
            scopes_raw='["admin"]',
            last_login_at=now,
            created_at=now,
        )
        assert u.full_name == "Alice W."
        assert u.is_superuser is True
        assert u.last_login_at == now


class TestTokenPairData:
    def test_frozen(self):
        t = TokenPairData(access_token="a", refresh_token="r")
        with pytest.raises(AttributeError):
            t.access_token = "b"  # type: ignore[misc]

    def test_default_token_type(self):
        t = TokenPairData(access_token="a", refresh_token="r")
        assert t.token_type == "bearer"


class TestRegistrationResult:
    def test_frozen(self):
        r = RegistrationResult(success=True, message="ok", username="u", email="e")
        with pytest.raises(AttributeError):
            r.success = False  # type: ignore[misc]

    def test_fields(self):
        r = RegistrationResult(success=True, message="Done", username="u1", email="e1")
        assert r.success is True
        assert r.username == "u1"
        assert r.email == "e1"


# -- parse_scopes --------------------------------------------------------------


class TestParseScopes:
    def test_none_returns_default(self):
        assert parse_scopes(None) == ["read", "trade"]

    def test_empty_string_returns_default(self):
        assert parse_scopes("") == ["read", "trade"]

    def test_whitespace_string_returns_default(self):
        assert parse_scopes("   ") == ["read", "trade"]

    def test_list_passthrough(self):
        assert parse_scopes(["read", "trade"]) == ["read", "trade"]

    def test_list_strips_whitespace(self):
        assert parse_scopes([" read ", " trade "]) == ["read", "trade"]

    def test_list_filters_empty(self):
        assert parse_scopes(["read", "", None]) == ["read"]

    def test_json_array(self):
        assert parse_scopes('["read", "admin"]') == ["read", "admin"]

    def test_csv(self):
        assert parse_scopes("read,trade,admin") == ["read", "trade", "admin"]

    def test_csv_with_spaces(self):
        assert parse_scopes("read , trade , admin") == ["read", "trade", "admin"]

    def test_single_scope(self):
        assert parse_scopes("admin") == ["admin"]

    def test_invalid_json_falls_back_to_csv(self):
        assert parse_scopes("[invalid json") == ["[invalid json"]

    def test_non_string_non_list_returns_default(self):
        assert parse_scopes(42) == ["read", "trade"]


# -- validate_user_active -----------------------------------------------------


class TestValidateUserActive:
    def test_active_user_passes(self):
        u = _make_user(is_active=True)
        validate_user_active(u)  # no exception

    def test_inactive_user_raises(self):
        u = _make_user(is_active=False)
        with pytest.raises(AuthenticationError, match="비활성화"):
            validate_user_active(u)


# -- validate_password_change -------------------------------------------------


class TestValidatePasswordChange:
    def test_valid_change_passes(self):
        validate_password_change(current_matches=True, same_as_new=False)

    def test_wrong_current_raises(self):
        with pytest.raises(ValidationError, match="현재 비밀번호"):
            validate_password_change(current_matches=False, same_as_new=False)

    def test_same_password_raises(self):
        with pytest.raises(ValidationError, match="현재 비밀번호와 달라야"):
            validate_password_change(current_matches=True, same_as_new=True)


# -- build_revoke_key ---------------------------------------------------------


class TestBuildRevokeKey:
    def test_access_prefix(self):
        token = "a" * 128
        key = build_revoke_key(REVOKE_ACCESS_PREFIX, token)
        assert key == f"auth:revoked:access:{'a' * 72}"

    def test_refresh_prefix(self):
        token = "r" * 128
        key = build_revoke_key(REVOKE_REFRESH_PREFIX, token)
        assert key == f"auth:revoked:refresh:{'r' * 72}"

    def test_short_token(self):
        # Token shorter than TOKEN_PREFIX_LENGTH -- uses entire token
        key = build_revoke_key(REVOKE_ACCESS_PREFIX, "short")
        assert key == "auth:revoked:access:short"


# -- build_user_revoke_key ----------------------------------------------------


class TestBuildUserRevokeKey:
    def test_user_key(self):
        assert build_user_revoke_key(42) == "auth:revoked:user:42"

    def test_user_key_zero(self):
        assert build_user_revoke_key(0) == "auth:revoked:user:0"


# -- get_current_user id mapping ------------------------------------------------
# Verifies that token_data.user_id (JWT int PK) is used as User.id,
# NOT a UUID-derived hash.  Cycle 73 fix.

import importlib.util as _ilu
import pathlib as _pathlib

_jwt_path = _pathlib.Path(__file__).resolve().parents[2] / "app" / "infrastructure" / "security" / "jwt_auth.py"
_spec = _ilu.spec_from_file_location("_jwt_auth_isolated", str(_jwt_path))
_jwt_auth = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_jwt_auth)

_create_token_pair = _jwt_auth.create_token_pair
_decode_token = _jwt_auth.decode_token
_User = _jwt_auth.User
_TokenData = _jwt_auth.TokenData


class TestCurrentUserIdFromJWT:
    """Ensure JWT user_id flows through to User.id correctly."""

    def test_jwt_roundtrip_preserves_user_id(self):
        """create_token_pair(user_id=7) -> decode -> token_data.user_id == 7."""
        pair = _create_token_pair(username="alice", user_id=7, scopes=["read"])
        td = _decode_token(pair.access_token, token_type="access")
        assert td.user_id == 7

    def test_jwt_user_id_matches_db_pk(self):
        """User.id should be the JWT user_id, not a UUID hash."""
        pair = _create_token_pair(username="bob", user_id=42, scopes=["read"])
        td = _decode_token(pair.access_token, token_type="access")
        assert td.user_id == 42
        user_id = td.user_id if td.user_id is not None else -1
        user = _User(id=user_id, username="bob", email="bob@test.com")
        assert user.id == 42

    def test_revoke_key_matches_jwt_user_id(self):
        """logout_all(user_id) must use the same id as JWT's user_id."""
        db_pk = 5
        key = build_user_revoke_key(db_pk)
        assert key == "auth:revoked:user:5"
        pair = _create_token_pair(username="carol", user_id=db_pk, scopes=["read"])
        td = _decode_token(pair.access_token, token_type="access")
        assert td.user_id == db_pk
        user_id = td.user_id
        assert build_user_revoke_key(user_id) == key

    def test_user_id_none_fallback(self):
        """If JWT somehow has no user_id, fallback hash shouldn't crash."""
        td = _TokenData(username="legacy", user_id=None, scopes=["read"])
        user_id = td.user_id if td.user_id is not None else hash("legacy")
        assert isinstance(user_id, int)

    def test_change_password_user_id_path(self):
        """The user_id that change_password receives must be the DB PK."""
        db_pk = 99
        pair = _create_token_pair(username="dave", user_id=db_pk, scopes=["read", "trade"])
        td = _decode_token(pair.access_token, token_type="access")
        user_id = td.user_id
        assert user_id == db_pk


# -- Token iat (issued-at) claim ------------------------------------------------
# Cycle 74: Verify that decoded tokens carry iat for revocation timestamp
# comparison.

import time as _time

class TestTokenIatClaim:
    """Ensure JWT iat is round-tripped through encode/decode."""

    def test_access_token_has_iat(self):
        """Decoded access token must contain iat as datetime."""
        before = int(_time.time())
        pair = _create_token_pair(username="eve", user_id=1, scopes=["read"])
        td = _decode_token(pair.access_token, token_type="access")
        after = int(_time.time())
        assert td.iat is not None
        assert before <= int(td.iat.timestamp()) <= after

    def test_refresh_token_has_iat(self):
        """Decoded refresh token must contain iat as datetime."""
        before = int(_time.time())
        pair = _create_token_pair(username="frank", user_id=2, scopes=["read"])
        td = _decode_token(pair.refresh_token, token_type="refresh")
        after = int(_time.time())
        assert td.iat is not None
        assert before <= int(td.iat.timestamp()) <= after

    def test_iat_usable_for_revocation_comparison(self):
        """iat.timestamp() can be compared against an integer revocation ts."""
        pair = _create_token_pair(username="grace", user_id=3, scopes=["read"])
        td = _decode_token(pair.access_token, token_type="access")
        # Simulate: logout_all sets revocation ts = now
        revoked_at = int(_time.time())
        # Token was issued at or before revoked_at, so it should be rejected
        assert int(td.iat.timestamp()) <= revoked_at


class TestRevocationKeyConstruction:
    """Verify revocation keys match between write (logout) and read (dependency)."""

    def test_access_revoke_key_deterministic(self):
        """Same token always produces the same revoke key."""
        pair = _create_token_pair(username="heidi", user_id=10, scopes=["read"])
        token = pair.access_token
        from app.infrastructure.cache.auth_revocation_keys import (
            REVOKE_ACCESS_PREFIX, build_revoke_key, TOKEN_PREFIX_LENGTH
        )
        key1 = build_revoke_key(REVOKE_ACCESS_PREFIX, token)
        key2 = build_revoke_key(REVOKE_ACCESS_PREFIX, token)
        assert key1 == key2
        assert key1.startswith(REVOKE_ACCESS_PREFIX)
        assert len(key1) == len(REVOKE_ACCESS_PREFIX) + TOKEN_PREFIX_LENGTH

    def test_user_revoke_key_from_jwt_user_id(self):
        """User revoke key built from JWT user_id matches logout_all key."""
        pair = _create_token_pair(username="ivan", user_id=55, scopes=["read"])
        td = _decode_token(pair.access_token, token_type="access")
        key = build_user_revoke_key(td.user_id)
        assert key == "auth:revoked:user:55"
