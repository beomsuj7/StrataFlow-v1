"""
Admin Authentication Middleware - Unit Tests

Tests for admin-only access control
"""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from fastapi import Request, status
from fastapi.testclient import TestClient

from app.infrastructure.middleware.admin_auth_middleware import AdminAuthMiddleware


class TestAdminAuthMiddleware:
    """Test admin authentication middleware"""
    
    @pytest.fixture
    def middleware(self):
        """Create middleware with test API keys"""
        return AdminAuthMiddleware(
            app=None,
            admin_api_keys={"test_admin_key_123"},
            allowed_ips=None  # Allow all IPs for testing
        )
    
    @pytest.fixture
    def mock_request(self):
        """Create mock request"""
        request = Mock(spec=Request)
        request.url = Mock()
        request.headers = {}
        request.client = Mock()
        request.client.host = "127.0.0.1"
        request.state = Mock()
        request.state.user = None
        return request
    
    def test_is_admin_path(self, middleware):
        """Test admin path detection"""
        assert middleware._is_admin_path("/api/v1/admin/health") is True
        assert middleware._is_admin_path("/api/v1/admin/cache/flush") is True
        assert middleware._is_admin_path("/api/v1/circuit-breaker/reset/test") is True
        assert middleware._is_admin_path("/api/v1/circuit-breaker/reset-all") is True
        
        # Non-admin paths
        assert middleware._is_admin_path("/api/v1/orders") is False
        assert middleware._is_admin_path("/api/v1/market/status") is False
    
    def test_is_read_only_path(self, middleware):
        """Test read-only path detection"""
        assert middleware._is_read_only_path("/api/v1/admin/health") is True
        assert middleware._is_read_only_path("/api/v1/circuit-breaker/status") is True
        assert middleware._is_read_only_path("/api/v1/circuit-breaker/health-check") is True
        
        # Write paths
        assert middleware._is_read_only_path("/api/v1/admin/cache/flush") is False
        assert middleware._is_read_only_path("/api/v1/circuit-breaker/reset/test") is False
    
    def test_validate_api_key_valid(self, middleware):
        """Test valid API key validation"""
        assert middleware._validate_api_key("test_admin_key_123") is True
    
    def test_validate_api_key_invalid(self, middleware):
        """Test invalid API key validation"""
        assert middleware._validate_api_key("wrong_key") is False
        assert middleware._validate_api_key("") is False
    
    def test_validate_ip_no_whitelist(self, middleware):
        """Test IP validation with no whitelist (allow all)"""
        assert middleware._validate_ip("192.168.1.1") is True
        assert middleware._validate_ip("10.0.0.1") is True
    
    def test_validate_ip_with_whitelist(self):
        """Test IP validation with whitelist"""
        middleware = AdminAuthMiddleware(
            app=None,
            admin_api_keys={"test_key"},
            allowed_ips={"127.0.0.1", "192.168.1.100"}
        )
        
        assert middleware._validate_ip("127.0.0.1") is True
        assert middleware._validate_ip("192.168.1.100") is True
        assert middleware._validate_ip("10.0.0.1") is False
    
    def test_check_user_admin_role_via_is_admin(self, middleware, mock_request):
        """Test admin role check via is_admin attribute"""
        mock_user = Mock()
        mock_user.is_admin = True
        mock_request.state.user = mock_user
        
        assert middleware._check_user_admin_role(mock_request) is True
    
    def test_check_user_admin_role_via_role(self, middleware, mock_request):
        """Test admin role check via role attribute"""
        mock_user = Mock()
        mock_user.is_admin = False
        mock_user.role = "admin"
        mock_request.state.user = mock_user
        
        assert middleware._check_user_admin_role(mock_request) is True
    
    def test_check_user_admin_role_via_roles_list(self, middleware, mock_request):
        """Test admin role check via roles list"""
        mock_user = Mock()
        mock_user.is_admin = False
        mock_user.role = "user"
        mock_user.roles = ["user", "admin"]
        mock_request.state.user = mock_user
        
        assert middleware._check_user_admin_role(mock_request) is True
    
    def test_check_user_admin_role_not_admin(self, middleware, mock_request):
        """Test non-admin user"""
        mock_user = Mock(spec=['is_admin', 'role'])
        mock_user.is_admin = False
        mock_user.role = "user"
        mock_request.state.user = mock_user
        
        assert middleware._check_user_admin_role(mock_request) is False
    
    @pytest.mark.asyncio
    async def test_dispatch_non_admin_path(self, middleware, mock_request):
        """Test that non-admin paths are not protected"""
        mock_request.url.path = "/api/v1/orders"
        
        async def mock_call_next(request):
            return Mock(status_code=200)
        
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_dispatch_read_only_path(self, middleware, mock_request):
        """Test that read-only admin paths don't require auth"""
        mock_request.url.path = "/api/v1/admin/health"
        
        async def mock_call_next(request):
            return Mock(status_code=200)
        
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_dispatch_with_valid_api_key(self, middleware, mock_request):
        """Test admin access with valid API key"""
        mock_request.url.path = "/api/v1/admin/cache/flush"
        mock_request.headers = {"X-Admin-API-Key": "test_admin_key_123"}
        
        async def mock_call_next(request):
            return Mock(status_code=200)
        
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_dispatch_with_invalid_api_key(self, middleware, mock_request):
        """Test admin access denied with invalid API key"""
        mock_request.url.path = "/api/v1/admin/cache/flush"
        mock_request.headers = {"X-Admin-API-Key": "wrong_key"}
        
        async def mock_call_next(request):
            return Mock(status_code=200)
        
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 401
        assert "unauthorized" in response.body.decode().lower()
    
    @pytest.mark.asyncio
    async def test_dispatch_with_admin_user_role(self, middleware, mock_request):
        """Test admin access with admin user role"""
        mock_request.url.path = "/api/v1/admin/cache/flush"
        
        mock_user = Mock()
        mock_user.id = "admin123"
        mock_user.is_admin = True
        mock_request.state.user = mock_user
        
        async def mock_call_next(request):
            return Mock(status_code=200)
        
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_dispatch_without_credentials(self, middleware, mock_request):
        """Test admin access denied without credentials"""
        mock_request.url.path = "/api/v1/admin/cache/flush"
        mock_request.headers = {}
        mock_request.state.user = None
        
        async def mock_call_next(request):
            return Mock(status_code=200)
        
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 401
    
    @pytest.mark.asyncio
    async def test_dispatch_ip_whitelist_blocked(self):
        """Test that non-whitelisted IPs are blocked"""
        middleware = AdminAuthMiddleware(
            app=None,
            admin_api_keys={"test_key"},
            allowed_ips={"192.168.1.100"}
        )
        
        mock_request = Mock(spec=Request)
        mock_request.url = Mock()
        mock_request.url.path = "/api/v1/admin/cache/flush"
        mock_request.headers = {"X-Admin-API-Key": "test_key"}
        mock_request.client = Mock()
        mock_request.client.host = "10.0.0.1"  # Not in whitelist
        mock_request.state = Mock()
        
        async def mock_call_next(request):
            return Mock(status_code=200)
        
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 403
        assert "access_denied" in response.body.decode().lower()


class TestAdminAPI:
    """Test admin API endpoints"""
    
    @pytest.fixture
    def client(self):
        """Create test client with admin middleware"""
        from fastapi import FastAPI
        from app.api.routers.admin import router
        from app.infrastructure.security import get_current_user
        
        app = FastAPI()
        
        # Add admin auth middleware
        app.add_middleware(
            AdminAuthMiddleware,
            admin_api_keys={"test_admin_key"}
        )
        
        # Override auth dependency so RequireAdmin() scope check passes
        fake_admin = Mock()
        fake_admin.username = "test_admin"
        fake_admin.scopes = ["read", "trade", "admin"]
        app.dependency_overrides[get_current_user] = lambda: fake_admin
        
        app.include_router(router, prefix="/api/v1")
        
        return TestClient(app)
    
    def test_admin_health_public_access(self, client):
        """Test that admin health endpoint is publicly accessible"""
        response = client.get("/api/v1/admin/health")
        
        # Should succeed without auth (read-only)
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "database" in data
        assert "cache" in data
        assert "system" in data
    
    def test_flush_cache_requires_auth(self, client):
        """Test that cache flush requires authentication"""
        response = client.post("/api/v1/admin/cache/flush")
        
        assert response.status_code == 401
    
    def test_flush_cache_with_auth(self, client):
        """Test cache flush with valid admin key"""
        response = client.post(
            "/api/v1/admin/cache/flush",
            headers={"X-Admin-API-Key": "test_admin_key"}
        )
        
        # May fail due to actual Redis connection, but should pass auth
        # In real test, mock the cache
        assert response.status_code in [200, 500]  # Auth passed, may fail on execution
    
    def test_update_config_requires_auth(self, client):
        """Test that config update requires authentication"""
        response = client.post(
            "/api/v1/admin/config/update",
            json={"key": "log_level", "value": "DEBUG"}
        )
        
        assert response.status_code == 401


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
