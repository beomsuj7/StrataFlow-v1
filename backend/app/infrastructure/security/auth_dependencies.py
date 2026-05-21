"""
FastAPI Authentication Dependencies
Provides dependency injection for JWT authentication and authorization
"""
from typing import List, Optional
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.security.jwt_auth import (
    decode_token,
    TokenData,
    User,
    Scopes,
    has_scope,
    validate_scopes,
    TradingPlatformError
)
# Lazy import to avoid circular dependency:
# security.__init__ -> auth_dependencies -> api.dependencies -> api.__init__ -> api.main -> routers -> security
# get_db_session and get_redis_cache are imported inside functions that use them.
from app.infrastructure.database.repositories.user_repository import UserRepository


async def _get_db_session_proxy():
    """Lazy proxy for get_db_session to break circular import chain."""
    from app.api.dependencies import get_db_session
    async for session in get_db_session():
        yield session
from app.infrastructure.cache.auth_revocation_keys import (
    REVOKE_ACCESS_PREFIX,
    build_revoke_key,
    build_user_revoke_key,
)
from shared.core.logger import get_logger

logger = get_logger(__name__)


# ============================================================================
# SECURITY SCHEMES
# ============================================================================

# OAuth2 password bearer (for /token endpoint)
# auto_error=False so internal service requests (X-Internal-Service header)
# are not rejected before get_current_token can check the header.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="api/v1/auth/token",
    scopes={
        Scopes.READ: "Read access to market data and positions",
        Scopes.TRADE: "Execute trades and modify orders",
        Scopes.ADMIN: "Full administrative access"
    },
    auto_error=False,
)

# HTTP Bearer (alternative, for Authorization header)
http_bearer = HTTPBearer(auto_error=False)

# Sentinel value returned by get_current_token for validated internal service requests
_INTERNAL_SERVICE_SENTINEL = "__INTERNAL_SERVICE__"


# ============================================================================
# CORE DEPENDENCIES
# ============================================================================

async def get_current_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(http_bearer),
    token: Optional[str] = Depends(oauth2_scheme)
) -> str:
    """
    Extract JWT token from request (supports Bearer header, OAuth2, and
    internal service-to-service ``X-Internal-Service`` header).

    Args:
        request: FastAPI Request object (for header access)
        credentials: HTTP Bearer credentials
        token: OAuth2 token

    Returns:
        JWT token string, or _INTERNAL_SERVICE_SENTINEL for internal calls

    Raises:
        HTTPException: If no token provided
    """
    # Internal service-to-service authentication (e.g. Crawler -> Backend)
    from shared.core.config import settings  # late import to avoid circular deps
    internal_header = request.headers.get("X-Internal-Service")
    if internal_header and internal_header == settings.internal_service_token:
        return _INTERNAL_SERVICE_SENTINEL

    # Try HTTP Bearer first
    if credentials:
        return credentials.credentials
    
    # Fall back to OAuth2
    if token:
        return token
    
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user_token_data(
    token: str = Depends(get_current_token)
) -> TokenData:
    """
    Decode JWT token, verify it hasn't been revoked, and return token data.
    
    Revocation checks (Cycle 74):
    1. Individual access-token revocation (``/auth/logout``)
    2. User-level revocation timestamp (``/auth/logout/all``)
    
    Args:
        token: JWT token string
        
    Returns:
        TokenData object
        
    Raises:
        HTTPException: If token is invalid, expired, or revoked
    """
    # -- Internal service bypass ------------------------------------------
    if token == _INTERNAL_SERVICE_SENTINEL:
        return TokenData(
            username="__internal_service__",
            user_id=0,
            scopes=[Scopes.READ, Scopes.TRADE, Scopes.ADMIN],
            iat=None,
        )

    try:
        token_data = decode_token(token, token_type="access")
        logger.debug(f"Authenticated user: {token_data.username}")
    except TradingPlatformError as e:
        logger.warning(f"Authentication failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )

    # -- Revocation check against Redis blacklist --------------------------
    try:
        from app.api.dependencies import get_redis_cache
        cache = get_redis_cache()
        # 1) Individual access-token revocation
        access_key = build_revoke_key(REVOKE_ACCESS_PREFIX, token)
        if await cache.exists(access_key):
            logger.info("Revoked access token used by user=%s", token_data.username)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )
        # 2) User-level revocation (logout_all)
        if token_data.user_id is not None and token_data.iat is not None:
            user_key = build_user_revoke_key(token_data.user_id)
            revoked_ts = await cache.get(user_key)
            if revoked_ts is not None:
                revoked_at = int(revoked_ts)
                if int(token_data.iat.timestamp()) <= revoked_at:
                    logger.info(
                        "All-session-revoked token used by user=%s",
                        token_data.username,
                    )
                    raise HTTPException(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        detail="All sessions have been revoked",
                        headers={"WWW-Authenticate": "Bearer"},
                    )
    except HTTPException:
        raise  # Re-raise intentional 401s
    except Exception as exc:
        # Fail-closed: if Redis is unavailable, deny access for security.
        # Revoked tokens could slip through otherwise.
        logger.error("Revocation check FAILED (Redis unavailable?) -- denying request: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable. Please retry.",
            headers={"WWW-Authenticate": "Bearer", "Retry-After": "5"},
        )

    return token_data


async def get_current_username(
    token_data: TokenData = Depends(get_current_user_token_data)
) -> str:
    """
    Get current authenticated username
    
    Args:
        token_data: Token data from JWT
        
    Returns:
        Username string
    """
    return token_data.username


# ============================================================================
# USER LOOKUP (Database-backed via UserRepository)
# ============================================================================

async def get_current_user(
    token_data: TokenData = Depends(get_current_user_token_data),
    session: AsyncSession = Depends(_get_db_session_proxy)
) -> User:
    """
    Get current authenticated user object from database
    
    Args:
        token_data: Token data from JWT
        session: Database session
        
    Returns:
        User object
        
    Raises:
        HTTPException: If user not found or inactive
    """
    # -- Internal service bypass (no DB lookup required) ------------------
    if token_data.username == "__internal_service__":
        return User(
            id=0,
            username="__internal_service__",
            email="internal@service.local",
            full_name="Internal Service",
            is_active=True,
            scopes=[Scopes.READ, Scopes.TRADE, Scopes.ADMIN],
        )

    try:
        user_repo = UserRepository(session)
        db_user = await user_repo.get_by_username(token_data.username)
    except Exception as e:
        logger.error(f"Database error during user lookup: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="User service temporarily unavailable",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if db_user is None:
        logger.warning(f"User not found: {token_data.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not db_user.is_active:
        logger.warning(f"Inactive user attempted access: {token_data.username}")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user"
        )
    
    # Map repository User entity to JWT User model
    # Use the integer PK from the JWT (token_data.user_id) which was set
    # during login by AuthService.login() -> create_token_pair(user_id=user.id).
    # This is the real auto-increment PK (1, 2, 3, …) that AuthUserRepository
    # and change_password / logout_all / update_last_login all query against.
    user_id = token_data.user_id if token_data.user_id is not None else hash(str(db_user.id))
    return User(
        id=user_id,
        username=db_user.username,
        email=db_user.email,
        full_name=db_user.full_name,
        is_active=db_user.is_active,
        scopes=db_user.scopes or []
    )


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Get current active user (alias for backward compatibility)
    
    Args:
        current_user: Current user from get_current_user
        
    Returns:
        User object
    """
    return current_user


# ============================================================================
# SCOPE-BASED AUTHORIZATION
# ============================================================================

class RequireScope:
    """
    Dependency class for requiring specific scopes
    
    Usage:
        @router.get("/protected", dependencies=[Depends(RequireScope(Scopes.TRADE))])
        async def protected_endpoint():
            return {"message": "You have trade access"}
    """
    
    def __init__(self, required_scope: str):
        self.required_scope = required_scope
    
    async def __call__(self, current_user: User = Depends(get_current_user)):
        if not has_scope(current_user.scopes, self.required_scope):
            logger.warning(
                f"User {current_user.username} denied access. "
                f"Required scope: {self.required_scope}, Has: {current_user.scopes}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required scope: {self.required_scope}"
            )
        return current_user


class RequireScopes:
    """
    Dependency class for requiring multiple scopes
    
    Usage:
        @router.delete("/admin", dependencies=[Depends(RequireScopes([Scopes.TRADE, Scopes.ADMIN]))])
        async def admin_only():
            return {"message": "You are admin"}
    """
    
    def __init__(self, required_scopes: List[str]):
        self.required_scopes = required_scopes
    
    async def __call__(self, current_user: User = Depends(get_current_user)):
        if not validate_scopes(current_user.scopes, self.required_scopes):
            logger.warning(
                f"User {current_user.username} denied access. "
                f"Required scopes: {self.required_scopes}, Has: {current_user.scopes}"
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required scopes: {', '.join(self.required_scopes)}"
            )
        return current_user


# ============================================================================
# CONVENIENCE DEPENDENCIES
# ============================================================================

# Pre-configured scope requirements (use as factories)
def RequireRead():
    """Dependency factory for READ scope"""
    return RequireScope(Scopes.READ)

def RequireTrade():
    """Dependency factory for TRADE scope"""
    return RequireScope(Scopes.TRADE)

def RequireAdmin():
    """Dependency factory for ADMIN scope"""
    return RequireScope(Scopes.ADMIN)

