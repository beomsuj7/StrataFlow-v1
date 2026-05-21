"""
Security Infrastructure Module
JWT Authentication, Authorization, and Security Utilities
"""
from app.infrastructure.security.jwt_auth import (
    create_access_token,
    create_refresh_token,
    create_token_pair,
    decode_token,
    verify_password,
    get_password_hash,
    Token,
    TokenWithRefresh,
    TokenData,
    User,
    UserInDB,
    Scopes,
    has_scope,
    validate_scopes
)

from app.infrastructure.security.auth_dependencies import (
    get_current_user,
    get_current_active_user,
    get_current_username,
    get_current_token,
    RequireScope,
    RequireScopes,
    RequireRead,
    RequireTrade,
    RequireAdmin,
    oauth2_scheme
)

__all__ = [
    # JWT utilities
    "create_access_token",
    "create_refresh_token",
    "create_token_pair",
    "decode_token",
    "verify_password",
    "get_password_hash",
    
    # Models
    "Token",
    "TokenWithRefresh",
    "TokenData",
    "User",
    "UserInDB",
    
    # Scopes
    "Scopes",
    "has_scope",
    "validate_scopes",
    
    # Dependencies
    "get_current_user",
    "get_current_active_user",
    "get_current_username",
    "get_current_token",
    "RequireScope",
    "RequireScopes",
    "RequireRead",
    "RequireTrade",
    "RequireAdmin",
    "oauth2_scheme"
]
