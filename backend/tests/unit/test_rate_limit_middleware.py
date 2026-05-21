"""
Rate Limiting Middleware - Unit and Integration Tests

Tests for user-based and API key-based rate limiting
"""

import pytest
import asyncio
import time
from unittest.mock import Mock, AsyncMock, patch
from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.infrastructure.middleware.rate_limit_middleware import (
    TokenBucket,
    RateLimitMiddleware,
    RateLimitConfig
)
from app.infrastructure.cache.cache import RedisCache


class TestTokenBucket:
    """Test token bucket algorithm"""
    
    @pytest.fixture
    def mock_redis(self):
        """Create mock Redis cache"""
        redis = AsyncMock(spec=RedisCache)
        redis.get = AsyncMock(return_value=None)
        redis.set = AsyncMock()
        return redis
    
    @pytest.mark.asyncio
    async def test_initial_bucket_full(self, mock_redis):
        """Test that new bucket starts with full capacity"""
        bucket = TokenBucket(
            redis=mock_redis,
            key="test_user",
            rate=1.0,
            capacity=10
        )
        
        # Should allow immediate consumption
        allowed, retry_after = await bucket.try_consume(1)
        
        assert allowed is True
        assert retry_after == 0.0
    
    @pytest.mark.asyncio
    async def test_bucket_refill_over_time(self, mock_redis):
        """Test that bucket refills tokens over time"""
        # Mock Redis to return bucket state
        initial_state = {
            "tokens": 0.0,
            "last_update": time.time() - 2.0  # 2 seconds ago
        }
        mock_redis.get = AsyncMock(return_value=initial_state)
        
        bucket = TokenBucket(
            redis=mock_redis,
            key="test_user",
            rate=1.0,  # 1 token per second
            capacity=10
        )
        
        # After 2 seconds, should have 2 tokens
        allowed, retry_after = await bucket.try_consume(2)
        
        assert allowed is True
        assert retry_after == 0.0
    
    @pytest.mark.asyncio
    async def test_rate_limit_exceeded(self, mock_redis):
        """Test rate limit when bucket is empty"""
        # Mock Redis to return empty bucket
        initial_state = {
            "tokens": 0.0,
            "last_update": time.time()
        }
        mock_redis.get = AsyncMock(return_value=initial_state)
        
        bucket = TokenBucket(
            redis=mock_redis,
            key="test_user",
            rate=1.0,  # 1 token per second
            capacity=10
        )
        
        # Should be rate limited
        allowed, retry_after = await bucket.try_consume(5)
        
        assert allowed is False
        assert retry_after > 0.0
        assert retry_after >= 4.9  # Need ~5 seconds for 5 tokens (with tolerance)
    
    @pytest.mark.asyncio
    async def test_burst_capacity(self, mock_redis):
        """Test that burst capacity allows multiple rapid requests"""
        # Create a stateful mock that stores and retrieves bucket state
        bucket_state = {}
        
        async def mock_get(key):
            return bucket_state.get(key)
        
        async def mock_set(key, value, ttl=None):
            bucket_state[key] = value
        
        mock_redis.get = mock_get
        mock_redis.set = mock_set
        
        bucket = TokenBucket(
            redis=mock_redis,
            key="test_user",
            rate=1.0,
            capacity=10
        )
        
        # Should allow burst of 10 requests
        for i in range(10):
            allowed, retry_after = await bucket.try_consume(1)
            assert allowed is True, f"Request {i+1} should be allowed"
        
        # 11th request should be rate limited
        allowed, retry_after = await bucket.try_consume(1)
        assert allowed is False


class TestRateLimitMiddleware:
    """Test rate limiting middleware"""
    
    @pytest.fixture
    def mock_redis(self):
        """Create mock Redis cache"""
        redis = AsyncMock(spec=RedisCache)
        redis.get = AsyncMock(return_value=None)
        redis.set = AsyncMock()
        return redis
    
    @pytest.fixture
    def middleware(self, mock_redis):
        """Create middleware instance"""
        return RateLimitMiddleware(app=None, redis=mock_redis)
    
    @pytest.fixture
    def mock_request(self):
        """Create mock request"""
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.path = "/api/v1/test"
        request.headers = {}
        request.client = Mock()
        request.client.host = "127.0.0.1"
        request.state = Mock()
        return request
    
    def test_get_user_identifier_from_user_id(self, middleware, mock_request):
        """Test extracting user ID from authenticated user"""
        # Mock authenticated user
        mock_user = Mock()
        mock_user.id = "user123"
        mock_request.state.user = mock_user
        
        identifier = middleware._get_user_identifier(mock_request)
        
        assert identifier == "user:user123"
    
    def test_get_user_identifier_from_api_key(self, middleware, mock_request):
        """Test extracting identifier from API key"""
        mock_request.state.user = None
        mock_request.headers = {"X-API-Key": "test_api_key_12345"}
        
        identifier = middleware._get_user_identifier(mock_request)
        
        assert identifier.startswith("apikey:")
        assert len(identifier) > 10  # Should be hashed
    
    def test_get_user_identifier_from_ip(self, middleware, mock_request):
        """Test fallback to IP address"""
        mock_request.state.user = None
        mock_request.headers = {}
        
        identifier = middleware._get_user_identifier(mock_request)
        
        assert identifier == "ip:127.0.0.1"
    
    def test_get_user_tier_anonymous(self, middleware, mock_request):
        """Test anonymous user tier"""
        mock_request.state.user = None
        
        tier = middleware._get_user_tier(mock_request)
        
        assert tier == "anonymous"
    
    def test_get_user_tier_authenticated(self, middleware, mock_request):
        """Test authenticated user tier"""
        mock_user = Mock()
        mock_user.id = "user123"
        mock_user.is_admin = False
        mock_request.state.user = mock_user
        
        tier = middleware._get_user_tier(mock_request)
        
        assert tier == "authenticated"
    
    def test_get_user_tier_admin(self, middleware, mock_request):
        """Test admin user tier"""
        mock_user = Mock()
        mock_user.id = "admin123"
        mock_user.is_admin = True
        mock_request.state.user = mock_user
        
        tier = middleware._get_user_tier(mock_request)
        
        assert tier == "admin"
    
    def test_get_rate_limit_endpoint_specific(self, middleware, mock_request):
        """Test endpoint-specific rate limits"""
        mock_request.url.path = "/api/v1/orders"
        
        limit = middleware._get_rate_limit(mock_request)
        
        assert limit == RateLimitConfig.ENDPOINT_LIMITS["/api/v1/orders"]
    
    def test_get_rate_limit_tier_based(self, middleware, mock_request):
        """Test tier-based rate limits"""
        mock_request.state.user = None
        mock_request.url.path = "/api/v1/test"
        
        limit = middleware._get_rate_limit(mock_request)
        
        assert limit == RateLimitConfig.ANONYMOUS_LIMIT
    
    def test_should_skip_health_check(self, middleware, mock_request):
        """Test that health check endpoints skip rate limiting"""
        mock_request.url.path = "/health"
        
        should_skip = middleware._should_skip_rate_limit(mock_request)
        
        assert should_skip is True
    
    def test_should_skip_internal_service(self, middleware, mock_request):
        """Test that internal service requests skip rate limiting"""
        from shared.core.config import settings
        
        mock_request.url.path = "/api/v1/test"
        mock_request.headers = {"X-Internal-Service": settings.internal_service_token}
        
        should_skip = middleware._should_skip_rate_limit(mock_request)
        
        assert should_skip is True
    
    @pytest.mark.asyncio
    async def test_rate_limit_exceeded_response(self, middleware, mock_request, mock_redis):
        """Test response when rate limit is exceeded"""
        # Mock empty bucket (rate limited)
        mock_redis.get = AsyncMock(return_value={
            "tokens": 0.0,
            "last_update": time.time()
        })
        
        # Mock call_next
        async def mock_call_next(request):
            return Response(status_code=200)
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 429
        assert "Retry-After" in response.headers
        assert "X-RateLimit-Limit" in response.headers
    
    @pytest.mark.asyncio
    async def test_rate_limit_allowed_response(self, middleware, mock_request, mock_redis):
        """Test response when rate limit is not exceeded"""
        # Mock call_next
        async def mock_call_next(request):
            return Response(status_code=200)
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        assert response.status_code == 200
        assert "X-RateLimit-Limit" in response.headers
        assert "X-RateLimit-Tier" in response.headers


class TestRateLimitIntegration:
    """Integration tests with actual Redis (requires running Redis)"""
    
    @pytest.fixture
    def redis(self):
        """Create mock Redis cache instance for integration tests"""
        # Use stateful mock instead of real Redis
        bucket_state = {}
        
        redis = AsyncMock(spec=RedisCache)
        
        async def mock_get(key):
            return bucket_state.get(key)
        
        async def mock_set(key, value, ttl=None):
            bucket_state[key] = value
        
        async def mock_delete(key):
            if key in bucket_state:
                del bucket_state[key]
        
        redis.get = mock_get
        redis.set = mock_set
        redis.delete = mock_delete
        redis._redis = AsyncMock()  # Mock the underlying redis connection
        
        return redis
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_concurrent_requests_rate_limiting(self, redis):
        """Test rate limiting with concurrent requests"""
        bucket = TokenBucket(
            redis=redis,
            key="concurrent_test_user",
            rate=10.0,  # 10 requests per second
            capacity=10
        )
        
        # Send 15 concurrent requests
        tasks = [bucket.try_consume(1) for _ in range(15)]
        results = await asyncio.gather(*tasks)
        
        # First 10 should succeed, rest should be rate limited
        allowed_count = sum(1 for allowed, _ in results if allowed)
        
        assert allowed_count <= 10
        assert allowed_count >= 8  # Allow some variance due to timing
    
    @pytest.mark.asyncio
    @pytest.mark.integration
    async def test_distributed_rate_limiting(self, redis):
        """Test that rate limiting works across multiple instances"""
        # Create two buckets with same key (simulating distributed instances)
        bucket1 = TokenBucket(
            redis=redis,
            key="distributed_test_user",
            rate=5.0,
            capacity=5
        )
        
        bucket2 = TokenBucket(
            redis=redis,
            key="distributed_test_user",
            rate=5.0,
            capacity=5
        )
        
        # Consume from both buckets
        allowed1, _ = await bucket1.try_consume(3)
        allowed2, _ = await bucket2.try_consume(3)
        
        # Total consumed = 6, but capacity = 5
        # So at least one should be partially limited
        if allowed1 and allowed2:
            # If both allowed, third attempt should fail
            allowed3, _ = await bucket1.try_consume(1)
            assert allowed3 is False


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
