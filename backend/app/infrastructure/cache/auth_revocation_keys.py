"""Redis key construction for token revocation.

This module was extracted from ``domain.entities.auth`` to respect Clean
Architecture boundaries.  Redis key prefixes and the helper functions
that assemble them are *infrastructure* concerns -- the domain layer must
remain free of storage-technology knowledge.

Consumers
---------
- ``application.services.auth_service`` -- revokes / checks token revocation.
- ``infrastructure.security.auth_dependencies`` -- validates incoming tokens
  against Redis revocation state.
"""

from __future__ import annotations

# -- Key prefixes ----------------------------------------------------------------

REVOKE_ACCESS_PREFIX: str = "auth:revoked:access:"
"""Redis key prefix for revoked access tokens."""

REVOKE_REFRESH_PREFIX: str = "auth:revoked:refresh:"
"""Redis key prefix for revoked refresh tokens."""

REVOKE_USER_PREFIX: str = "auth:revoked:user:"
"""Redis key prefix for user-level revocation timestamps."""

TOKEN_PREFIX_LENGTH: int = 72
"""Number of leading characters used as the Redis revocation key suffix.

.. note:: Must be > 37 (the fixed HS256 JWT header is 36 chars + 1 dot).
   Using 72 ensures the key includes enough payload characters to be
   unique per token (user_id, iat, exp differ in each JWT payload).
"""


# -- Key builders ----------------------------------------------------------------

def build_revoke_key(prefix: str, token: str) -> str:
    """Build a Redis revocation key from a token prefix.

    Args:
        prefix: One of :data:`REVOKE_ACCESS_PREFIX` or
                :data:`REVOKE_REFRESH_PREFIX`.
        token: Full JWT token string.

    Returns:
        Redis key string, e.g. ``"auth:revoked:access:<first-32-chars>"``.
    """
    return f"{prefix}{token[:TOKEN_PREFIX_LENGTH]}"


def build_user_revoke_key(user_id: int) -> str:
    """Build a Redis key for user-level token revocation.

    Args:
        user_id: User's database primary key.

    Returns:
        Redis key string, e.g. ``"auth:revoked:user:42"``.
    """
    return f"{REVOKE_USER_PREFIX}{user_id}"
