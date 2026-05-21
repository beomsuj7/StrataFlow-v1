"""
Request/Response Logging Middleware - Unit Tests

Tests for microsecond-precision logging and Elasticsearch integration
"""

import pytest
import json
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.infrastructure.middleware.request_logging_middleware import (
    RequestResponseLoggingMiddleware
)


class TestRequestResponseLoggingMiddleware:
    """Test logging middleware functionality"""
    
    @pytest.fixture
    def middleware(self):
        """Create middleware instance"""
        return RequestResponseLoggingMiddleware(app=None, enable_body_logging=True)
    
    @pytest.fixture
    def mock_request(self):
        """Create mock request"""
        request = Mock(spec=Request)
        request.method = "POST"
        request.url = Mock()
        request.url.path = "/api/v1/orders"
        request.url.query = "limit=10"
        request.headers = {
            "content-type": "application/json",
            "authorization": "Bearer secret_token_12345",
            "x-correlation-id": "test-correlation-123"
        }
        request.client = Mock()
        request.client.host = "127.0.0.1"
        request.state = Mock()
        request.state.user = None
        return request
    
    def test_should_skip_health_check(self, middleware):
        """Test that health check endpoints are skipped"""
        assert middleware._should_skip_logging("/health") is True
        assert middleware._should_skip_logging("/metrics") is True
        assert middleware._should_skip_logging("/docs") is True
        assert middleware._should_skip_logging("/api/v1/orders") is False
    
    def test_sanitize_headers(self, middleware):
        """Test that sensitive headers are redacted"""
        headers = {
            "content-type": "application/json",
            "authorization": "Bearer secret_token",
            "x-api-key": "my_api_key_123",
            "user-agent": "Mozilla/5.0"
        }
        
        sanitized = middleware._sanitize_headers(headers)
        
        assert sanitized["content-type"] == "application/json"
        assert sanitized["authorization"] == "***REDACTED***"
        assert sanitized["x-api-key"] == "***REDACTED***"
        assert sanitized["user-agent"] == "Mozilla/5.0"
    
    def test_sanitize_body_simple(self, middleware):
        """Test body sanitization with simple dict"""
        body = {
            "username": "testuser",
            "password": "secret123",
            "email": "test@example.com"
        }
        
        sanitized = middleware._sanitize_body(body)
        
        assert sanitized["username"] == "testuser"
        assert sanitized["password"] == "***REDACTED***"
        assert sanitized["email"] == "test@example.com"
    
    def test_sanitize_body_nested(self, middleware):
        """Test body sanitization with nested dicts"""
        body = {
            "user": {
                "username": "testuser",
                "password": "secret123"
            },
            "api_key": "my_key_123",
            "settings": {
                "token": "access_token"
            }
        }
        
        sanitized = middleware._sanitize_body(body)
        
        assert sanitized["user"]["username"] == "testuser"
        assert sanitized["user"]["password"] == "***REDACTED***"
        assert sanitized["api_key"] == "***REDACTED***"
        assert sanitized["settings"]["token"] == "***REDACTED***"
    
    def test_sanitize_body_with_list(self, middleware):
        """Test body sanitization with lists"""
        body = {
            "users": [
                {"username": "user1", "password": "pass1"},
                {"username": "user2", "password": "pass2"}
            ]
        }
        
        sanitized = middleware._sanitize_body(body)
        
        assert sanitized["users"][0]["username"] == "user1"
        assert sanitized["users"][0]["password"] == "***REDACTED***"
        assert sanitized["users"][1]["username"] == "user2"
        assert sanitized["users"][1]["password"] == "***REDACTED***"
    
    @pytest.mark.asyncio
    async def test_read_request_body_json(self, middleware, mock_request):
        """Test reading JSON request body"""
        body_data = {"symbol": "005930", "quantity": 10}
        mock_request.body = AsyncMock(return_value=json.dumps(body_data).encode("utf-8"))
        
        body_str = await middleware._read_request_body(mock_request)
        
        assert body_str is not None
        parsed = json.loads(body_str)
        assert parsed["symbol"] == "005930"
        assert parsed["quantity"] == 10
    
    @pytest.mark.asyncio
    async def test_read_request_body_too_large(self, middleware, mock_request):
        """Test handling of oversized request body"""
        large_body = "x" * (middleware.MAX_BODY_SIZE + 1000)
        mock_request.body = AsyncMock(return_value=large_body.encode("utf-8"))
        
        body_str = await middleware._read_request_body(mock_request)
        
        assert "<body too large:" in body_str
    
    @pytest.mark.asyncio
    async def test_read_request_body_disabled(self):
        """Test that body logging can be disabled"""
        middleware = RequestResponseLoggingMiddleware(app=None, enable_body_logging=False)
        mock_request = Mock(spec=Request)
        
        body_str = await middleware._read_request_body(mock_request)
        
        assert body_str is None
    
    def test_extract_response_body_json(self, middleware):
        """Test extracting JSON response body"""
        response_data = {"status": "success", "order_id": "ORD-12345"}
        response = JSONResponse(content=response_data)
        
        body_str = middleware._extract_response_body(response)
        
        assert body_str is not None
        parsed = json.loads(body_str)
        assert parsed["status"] == "success"
        assert parsed["order_id"] == "ORD-12345"
    
    def test_get_user_info_anonymous(self, middleware, mock_request):
        """Test extracting user info for anonymous user"""
        mock_request.state.user = None
        
        user_info = middleware._get_user_info(mock_request)
        
        assert user_info["authenticated"] is False
        assert user_info["user_id"] is None
        assert user_info["tier"] == "anonymous"
    
    def test_get_user_info_authenticated(self, middleware, mock_request):
        """Test extracting user info for authenticated user"""
        mock_user = Mock(spec=['id', 'username', 'is_admin'])
        mock_user.id = "user123"
        mock_user.username = "testuser"
        mock_user.is_admin = False
        mock_request.state.user = mock_user
        
        user_info = middleware._get_user_info(mock_request)
        
        assert user_info["authenticated"] is True
        assert user_info["user_id"] == "user123"
        assert user_info["username"] == "testuser"
        assert user_info["tier"] == "authenticated"
    
    def test_get_user_info_admin(self, middleware, mock_request):
        """Test extracting user info for admin user"""
        mock_user = Mock()
        mock_user.id = "admin123"
        mock_user.username = "admin"
        mock_user.is_admin = True
        mock_request.state.user = mock_user
        
        user_info = middleware._get_user_info(mock_request)
        
        assert user_info["tier"] == "admin"
    
    def test_create_log_entry_structure(self, middleware, mock_request):
        """Test that log entry has correct structure"""
        response = JSONResponse(content={"status": "ok"}, status_code=200)
        
        log_entry = middleware._create_log_entry(
            request=mock_request,
            response=response,
            duration_us=12500,
            request_body='{"test": "data"}',
            response_body='{"status": "ok"}',
            error=None
        )
        
        # Check required fields
        assert "@timestamp" in log_entry
        assert "correlation_id" in log_entry
        assert "request_id" in log_entry
        assert "http" in log_entry
        assert "user" in log_entry
        assert "timing" in log_entry
        assert "app" in log_entry
        assert "response" in log_entry
        assert "success" in log_entry
        
        # Check HTTP details
        assert log_entry["http"]["method"] == "POST"
        assert log_entry["http"]["path"] == "/api/v1/orders"
        assert log_entry["http"]["query_string"] == "limit=10"
        
        # Check timing
        assert log_entry["timing"]["duration_us"] == 12500
        assert log_entry["timing"]["duration_ms"] == 12.5
        assert log_entry["timing"]["duration_s"] == 0.0125
        
        # Check response
        assert log_entry["response"]["status_code"] == 200
        
        # Check success
        assert log_entry["success"] is True
    
    def test_create_log_entry_with_error(self, middleware, mock_request):
        """Test log entry creation when error occurs"""
        error = ValueError("Invalid request")
        
        log_entry = middleware._create_log_entry(
            request=mock_request,
            response=None,
            duration_us=5000,
            request_body=None,
            response_body=None,
            error=error
        )
        
        # Check error details
        assert "error" in log_entry
        assert log_entry["error"]["type"] == "ValueError"
        assert log_entry["error"]["message"] == "Invalid request"
        assert "traceback" in log_entry["error"]
        assert log_entry["success"] is False
    
    @pytest.mark.asyncio
    async def test_dispatch_success(self, middleware, mock_request):
        """Test successful request processing"""
        # Mock call_next
        async def mock_call_next(request):
            return JSONResponse(content={"status": "ok"}, status_code=200)
        
        # Mock body method
        mock_request.body = AsyncMock(return_value=b'{"test": "data"}')
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_dispatch_skip_logging(self, middleware):
        """Test that excluded paths skip detailed logging"""
        mock_request = Mock(spec=Request)
        mock_request.url = Mock()
        mock_request.url.path = "/health"
        
        # Mock call_next
        async def mock_call_next(request):
            return Response(status_code=200)
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 200
    
    @pytest.mark.asyncio
    async def test_timing_precision(self, middleware, mock_request):
        """Test that timing is captured with microsecond precision"""
        import asyncio
        
        # Mock call_next with delay
        async def mock_call_next(request):
            await asyncio.sleep(0.01)  # 10ms delay
            return JSONResponse(content={"status": "ok"}, status_code=200)
        
        mock_request.body = AsyncMock(return_value=b'{}')
        mock_request.url.path = "/api/v1/test"
        
        # Mock _send_to_elasticsearch to capture log entry
        captured_log = None
        
        async def capture_log(log_entry):
            nonlocal captured_log
            captured_log = log_entry
        
        middleware._send_to_elasticsearch = capture_log
        
        # Process request
        await middleware.dispatch(mock_request, mock_call_next)
        
        # Check timing precision
        assert captured_log is not None
        assert captured_log["timing"]["duration_us"] >= 10000  # At least 10ms = 10000µs
        assert captured_log["timing"]["duration_us"] < 50000  # But not too much more


# Integration test
@pytest.mark.asyncio
@pytest.mark.integration
async def test_full_logging_flow():
    """Test complete logging flow with real FastAPI app"""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    
    app = FastAPI()
    app.add_middleware(RequestResponseLoggingMiddleware, enable_body_logging=True)
    
    @app.post("/api/v1/test")
    async def test_endpoint(data: dict):
        return {"status": "success", "received": data}
    
    client = TestClient(app)
    
    # Make request
    response = client.post(
        "/api/v1/test",
        json={"test": "data", "password": "secret123"},
        headers={"X-Correlation-ID": "test-123"}
    )
    
    assert response.status_code == 200
    assert response.json()["status"] == "success"


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
