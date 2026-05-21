"""
Admin Authentication Middleware

Provides admin-only access control for sensitive endpoints
"""

from typing import Callable, Awaitable, Optional, Set
from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)


class AdminAuthMiddleware(BaseHTTPMiddleware):
    """
    Admin authentication middleware for protecting admin endpoints
    
    Features:
    - Path-based admin endpoint protection
    - API key validation for admin access
    - User role verification (if authenticated)
    - IP whitelist support (optional)
    - Detailed audit logging
    """
    
    # Admin endpoints that require authentication
    ADMIN_PATHS = {
        "/api/v1/admin",
        "/api/v1/circuit-breaker/reset",
        "/api/v1/circuit-breaker/reset-all",
    }
    
    # Read-only admin endpoints (no authentication required)
    ADMIN_READ_ONLY_PATHS = {
        "/api/v1/admin/health",
        "/api/v1/circuit-breaker/status",
        "/api/v1/circuit-breaker/health-check",
    }
    
    def __init__(
        self,
        app,
        admin_api_keys: Optional[Set[str]] = None,
        allowed_ips: Optional[Set[str]] = None
    ):
        """
        Initialize admin auth middleware
        
        Args:
            app: FastAPI application
            admin_api_keys: Set of valid admin API keys
            allowed_ips: Set of allowed IP addresses (None = allow all)
        """
        super().__init__(app)
        
        # Get admin API keys from settings or use provided
        self.admin_api_keys = admin_api_keys or self._get_admin_api_keys()
        self.allowed_ips = allowed_ips
    
    def _get_admin_api_keys(self) -> Set[str]:
        """Get admin API keys from settings"""
        # Try to get from settings
        admin_key = getattr(settings, 'admin_api_key', None)
        if admin_key:
            return {admin_key}
        
        # Fallback to environment variable or default
        import os
        admin_keys_str = os.getenv('ADMIN_API_KEYS', '')
        if admin_keys_str:
            return set(admin_keys_str.split(','))
        
        # No admin keys configured -- generate a random dev key so the app can
        # start, but admin endpoints remain effectively locked.
        import secrets
        dev_key = secrets.token_urlsafe(32)
        logger.warning(
            "SECURITY: No admin API keys configured. "
            "A random dev key has been generated. "
            "Set ADMIN_API_KEYS env variable for production use. "
            f"Dev admin key: {dev_key}"
        )
        return {dev_key}
    
    def _is_admin_path(self, path: str) -> bool:
        """Check if path requires admin authentication"""
        # Check exact matches
        if path in self.ADMIN_PATHS:
            return True
        
        # Check prefix matches
        return any(path.startswith(admin_path) for admin_path in self.ADMIN_PATHS)
    
    def _is_read_only_path(self, path: str) -> bool:
        """Check if path is read-only (no auth required)"""
        return any(path.startswith(readonly_path) for readonly_path in self.ADMIN_READ_ONLY_PATHS)
    
    def _validate_api_key(self, api_key: str) -> bool:
        """Validate admin API key"""
        return api_key in self.admin_api_keys
    
    def _validate_ip(self, client_ip: str) -> bool:
        """Validate client IP address"""
        # If no IP whitelist, allow all
        if not self.allowed_ips:
            return True
        
        return client_ip in self.allowed_ips
    
    def _check_user_admin_role(self, request: Request) -> bool:
        """Check if authenticated user has admin role"""
        if hasattr(request.state, "user") and request.state.user:
            user = request.state.user
            
            # Check is_admin attribute
            if hasattr(user, "is_admin") and user.is_admin:
                return True
            
            # Check role attribute
            if hasattr(user, "role") and user.role == "admin":
                return True
            
            # Check roles list
            if hasattr(user, "roles") and "admin" in user.roles:
                return True
        
        return False
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """
        Process request and enforce admin authentication
        """
        path = request.url.path
        
        # Skip non-admin paths
        if not self._is_admin_path(path):
            return await call_next(request)
        
        # Allow read-only paths without authentication
        if self._is_read_only_path(path):
            return await call_next(request)
        
        # Internal service-to-service authentication (e.g. Crawler -> Backend)
        internal_token = request.headers.get("X-Internal-Service")
        if internal_token and internal_token == getattr(settings, "internal_service_token", None):
            return await call_next(request)
        
        # Get client IP
        client_ip = request.client.host if request.client else "unknown"
        
        # Validate IP whitelist
        if not self._validate_ip(client_ip):
            logger.warning(
                "Admin access denied: IP not whitelisted",
                path=path,
                client_ip=client_ip
            )
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "error": "access_denied",
                    "message": "Your IP address is not authorized for admin access",
                    "details": {
                        "client_ip": client_ip,
                        "path": path
                    }
                }
            )
        
        # Check for admin API key in headers
        api_key = request.headers.get("X-Admin-API-Key")
        
        if api_key and self._validate_api_key(api_key):
            # Valid admin API key - grant access
            logger.info(
                "Admin access granted via API key",
                path=path,
                client_ip=client_ip
            )
            return await call_next(request)
        
        # Check if user has admin role
        if self._check_user_admin_role(request):
            logger.info(
                "Admin access granted via user role",
                path=path,
                user_id=getattr(request.state.user, "id", None),
                client_ip=client_ip
            )
            return await call_next(request)
        
        # Access denied - no valid credentials
        logger.warning(
            "Admin access denied: Invalid credentials",
            path=path,
            client_ip=client_ip,
            has_api_key=api_key is not None,
            has_user=hasattr(request.state, "user")
        )
        
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={
                "error": "unauthorized",
                "message": "Admin authentication required",
                "details": {
                    "required_auth": [
                        "Valid X-Admin-API-Key header",
                        "OR Authenticated user with admin role"
                    ],
                    "path": path
                }
            },
            headers={
                "WWW-Authenticate": "X-Admin-API-Key"
            }
        )


# Factory function
def create_admin_auth_middleware(
    app,
    admin_api_keys: Optional[Set[str]] = None,
    allowed_ips: Optional[Set[str]] = None
) -> AdminAuthMiddleware:
    """
    Create admin auth middleware instance
    
    Args:
        app: ASGI application to wrap
        admin_api_keys: Set of valid admin API keys
        allowed_ips: Set of allowed IP addresses
    
    Returns:
        Configured AdminAuthMiddleware instance
    """
    return AdminAuthMiddleware(
        app=app,
        admin_api_keys=admin_api_keys,
        allowed_ips=allowed_ips
    )
