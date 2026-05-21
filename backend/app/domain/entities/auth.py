"""Authentication domain entities and pure functions.

This module contains:

- Frozen value objects for authentication data flow.
- Pure functions for scope parsing and user validation.

.. note::

   Redis key-prefix constants and key-builder functions were moved to
   ``backend.app.infrastructure.cache.auth_revocation_keys`` to respect
   Clean Architecture boundaries (domain must not know about Redis).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, List, Optional

from shared.core.exceptions import AuthenticationError, ValidationError


# -- Constants ------------------------------------------------------------------

DEFAULT_USER_SCOPES: List[str] = ["read", "trade"]
"""Default permission scopes assigned to newly-registered users."""


# -- Value Objects --------------------------------------------------------------


@dataclass(frozen=True)
class AuthUserData:
    """User data scoped to authentication operations.

    Attributes:
        id: Database primary key (integer).
        username: Unique login name.
        email: User e-mail address.
        hashed_password: Bcrypt-hashed password.
        full_name: Display name.
        phone: Phone number.
        is_active: Whether the account is enabled.
        is_verified: Whether the e-mail is verified.
        is_superuser: Superuser flag.
        scopes_raw: Raw scopes value (JSON/CSV string or list).
        last_login_at: Last successful login timestamp.
        created_at: Account creation timestamp.
    """

    id: int
    username: str
    email: str
    hashed_password: str
    full_name: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool = True
    is_verified: bool = False
    is_superuser: bool = False
    scopes_raw: Any = None  # str | list | None
    last_login_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


@dataclass(frozen=True)
class TokenPairData:
    """Access + refresh token pair returned after login.

    Attributes:
        access_token: Signed JWT access token.
        refresh_token: Signed JWT refresh token.
        token_type: OAuth2 token type (always ``"bearer"``).
    """

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


@dataclass(frozen=True)
class RegistrationResult:
    """Result of a successful user registration.

    Attributes:
        success: Always ``True`` on success.
        message: Human-readable message.
        username: Registered username.
        email: Registered e-mail.
    """

    success: bool
    message: str
    username: str
    email: str


# -- Pure Functions -------------------------------------------------------------


def parse_scopes(raw: Any) -> List[str]:
    """Normalise raw scope data to a list of scope strings.

    Args:
        raw: Scopes stored as a comma-separated string, JSON list, or
             Python list.  ``None`` returns :data:`DEFAULT_USER_SCOPES`.

    Returns:
        List of scope strings.
    """
    if raw is None:
        return list(DEFAULT_USER_SCOPES)
    if isinstance(raw, list):
        return [str(s).strip() for s in raw if s]
    if isinstance(raw, str):
        raw = raw.strip()
        if not raw:
            return list(DEFAULT_USER_SCOPES)
        # Try JSON array first
        if raw.startswith("["):
            import json
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(s).strip() for s in parsed if s]
            except (json.JSONDecodeError, TypeError):
                pass
        # Fallback: comma-separated
        return [s.strip() for s in raw.split(",") if s.strip()]
    return list(DEFAULT_USER_SCOPES)


def validate_user_active(user: AuthUserData) -> None:
    """Raise :class:`AuthenticationError` if the user account is disabled.

    Args:
        user: User data to validate.

    Raises:
        AuthenticationError: When ``user.is_active`` is ``False``.
    """
    if not user.is_active:
        raise AuthenticationError("사용자 계정이 비활성화되었습니다")


def validate_password_change(
    current_matches: bool,
    same_as_new: bool,
) -> None:
    """Enforce password-change business rules.

    Args:
        current_matches: Whether the supplied current password is correct.
        same_as_new: Whether the new password is identical to the current one.

    Raises:
        ValidationError: On rule violation.
    """
    if not current_matches:
        raise ValidationError("현재 비밀번호가 올바르지 않습니다")
    if same_as_new:
        raise ValidationError("새 비밀번호는 현재 비밀번호와 달라야 합니다")
