"""
Advanced API Rate Limiting Middleware

Implements user-based and API key-based rate limiting with:
- Per-user rate limiting (by user_id)
- Per-API-key rate limiting
- Per-endpoint granular limits
- Token bucket algorithm for burst control
- Redis-backed distributed rate limiting
- Automatic cooldown and retry-after headers
"""

import time
import hashlib
from typing import Optional, Dict, Callable, Awaitable
from datetime import datetime, timezone

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from shared.core.logger import get_logger
from shared.core.config import settings
from app.infrastructure.cache.cache import RedisCache

logger = get_logger(__name__)


class RateLimitConfig:
    """Rate limit configuration per endpoint or user tier"""
    
    # Default limits (requests per minute)
    DEFAULT_LIMIT = 60
    ANONYMOUS_LIMIT = 20
    AUTHENTICATED_LIMIT = 100
    PREMIUM_LIMIT = 500
    ADMIN_LIMIT = 10000
    
    # Endpoint-specific limits (requests per minute)
    ENDPOINT_LIMITS = {
        "/api/v1/orders": 30,  # Order submission is critical
        "/api/v1/market/realtime": 120,  # High-frequency data
        "/api/v1/ai/analyze": 10,  # Resource-intensive AI analysis
        "/api/v1/backtest": 5,  # Very resource-intensive
    }
    
    # Burst multiplier (allows short bursts)
    BURST_MULTIPLIER = 1.5


class TokenBucket:
    """
    Token bucket algorithm for rate limiting with Redis persistence
    
    Allows burst traffic while maintaining average rate limit
    """
    
    def __init__(self, redis: RedisCache, key: str, rate: float, capacity: int, window: int = 60):
        """
        Initialize token bucket
        
        Args:
            redis: Redis cache instance for distributed rate limiting
            key: Unique identifier for this bucket (user_id, api_key, etc.)
            rate: Tokens added per second
            capacity: Maximum tokens (burst size)
            window: Time window in seconds (default: 60s)
        """
        self.redis = redis
        self.key = f"rate_limit:{key}"
        self.rate = rate
        self.capacity = capacity
        self.window = window
    
    async def _get_bucket_state(self) -> Dict[str, float]:
        """Get current bucket state from Redis"""
        state = await self.redis.get(self.key)
        if state:
            return state
        
        # Initialize new bucket
        now = time.time()
        return {
            "tokens": float(self.capacity),
            "last_update": now
        }
    
    async def _save_bucket_state(self, state: Dict[str, float]) -> None:
        """Save bucket state to Redis with TTL"""
        await self.redis.set(
            self.key,
            state,
            ttl=self.window * 2  # Keep state for 2x window duration
        )
    
    async def try_consume(self, tokens: int = 1) -> tuple[bool, float]:
        """
        Try to consume tokens from bucket
        
        Args:
            tokens: Number of tokens to consume
        
        Returns:
            Tuple of (success: bool, retry_after: float)
            - success: True if tokens were consumed, False if rate limited
            - retry_after: Seconds to wait before retrying (0 if success)
        """
        state = await self._get_bucket_state()
        now = time.time()
        elapsed = now - state["last_update"]
        
        # Refill tokens based on elapsed time
        new_tokens = min(
            self.capacity,
            state["tokens"] + elapsed * self.rate
        )
        
        # Check if enough tokens available
        if new_tokens >= tokens:
            # Consume tokens
            state["tokens"] = new_tokens - tokens
            state["last_update"] = now
            await self._save_bucket_state(state)
            return True, 0.0
        else:
            # Rate limited - calculate wait time
            needed_tokens = tokens - new_tokens
            retry_after = needed_tokens / self.rate
            
            # Update last_update to prevent drift
            state["tokens"] = new_tokens
            state["last_update"] = now
            await self._save_bucket_state(state)
            
            return False, retry_after


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Advanced rate limiting middleware with user and API key support
    
    Features:
    - Per-user rate limiting (extracted from JWT or session)
    - Per-API-key rate limiting (from X-API-Key header)
    - Per-endpoint granular limits
    - Distributed rate limiting via Redis
    - Automatic retry-after headers
    - Detailed logging and metrics
    """
    
    def __init__(self, app, redis: Optional[RedisCache] = None):
        super().__init__(app)
        self.redis = redis or RedisCache()
        self.config = RateLimitConfig()
    
    def _get_user_identifier(self, request: Request) -> Optional[str]:
        """
        Extract user identifier from request
        
        Priority:
        1. user_id from JWT token (request.state.user)
        2. API key from X-API-Key header
        3. IP address as fallback
        
        Returns:
            Unique identifier string or None
        """
        # Try to get user from request state (set by auth middleware)
        if hasattr(request.state, "user") and request.state.user:
            user = request.state.user
            user_id = getattr(user, "id", None) or getattr(user, "user_id", None)
            if user_id:
                return f"user:{user_id}"
        
        # Try to get API key from header
        api_key = request.headers.get("X-API-Key")
        if api_key:
            # Hash API key for privacy
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()[:16]
            return f"apikey:{key_hash}"
        
        # Fallback to IP address (least preferred)
        client_ip = request.client.host if request.client else "unknown"
        return f"ip:{client_ip}"
    
    def _get_user_tier(self, request: Request) -> str:
        """
        Determine user tier for rate limiting
        
        Returns:
            Tier name: "anonymous", "authenticated", "premium", "admin"
        """
        if hasattr(request.state, "user") and request.state.user:
            user = request.state.user
            
            # Check for admin role
            if hasattr(user, "is_admin") and user.is_admin:
                return "admin"
            
            # Check for premium tier
            if hasattr(user, "tier") and user.tier == "premium":
                return "premium"
            
            # Authenticated user
            return "authenticated"
        
        # Check if API key is present (treated as authenticated)
        if request.headers.get("X-API-Key"):
            return "authenticated"
        
        # Anonymous user
        return "anonymous"
    
    def _get_rate_limit(self, request: Request) -> int:
        """
        Get rate limit for this request based on endpoint and user tier
        
        Returns:
            Rate limit (requests per minute)
        """
        # Check endpoint-specific limits first
        path = request.url.path
        for endpoint, limit in self.config.ENDPOINT_LIMITS.items():
            if path.startswith(endpoint):
                return limit
        
        # Use tier-based limits
        tier = self._get_user_tier(request)
        tier_limits = {
            "anonymous": self.config.ANONYMOUS_LIMIT,
            "authenticated": self.config.AUTHENTICATED_LIMIT,
            "premium": self.config.PREMIUM_LIMIT,
            "admin": self.config.ADMIN_LIMIT,
        }
        
        return tier_limits.get(tier, self.config.DEFAULT_LIMIT)
    
    def _should_skip_rate_limit(self, request: Request) -> bool:
        """Check if request should skip rate limiting"""
        # Skip health check endpoints
        if request.url.path in ["/health", "/", "/docs", "/redoc", "/openapi.json"]:
            return True
        
        # Skip internal service requests (from same cluster)
        if request.headers.get("X-Internal-Service") == settings.internal_service_token:
            return True
        
        return False
    
    async def dispatch(
        self, 
        request: Request, 
        call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """
        Process request and apply rate limiting
        """
        # Skip rate limiting for certain endpoints
        if self._should_skip_rate_limit(request):
            return await call_next(request)
        
        # Get user identifier and rate limit
        user_id = self._get_user_identifier(request)
        rate_limit = self._get_rate_limit(request)
        user_tier = self._get_user_tier(request)
        
        # Calculate burst capacity
        burst_capacity = int(rate_limit * self.config.BURST_MULTIPLIER)
        
        # Create token bucket
        bucket_key = f"{user_id}:{request.url.path}"
        bucket = TokenBucket(
            redis=self.redis,
            key=bucket_key,
            rate=rate_limit / 60.0,  # Convert to requests per second
            capacity=burst_capacity,
            window=60
        )
        
        # Try to consume token (fail open if Redis is unavailable)
        try:
            allowed, retry_after = await bucket.try_consume(tokens=1)
        except Exception as e:
            logger.warning(
                "Rate limit check failed, allowing request",
                error=str(e),
                user_id=user_id,
                path=request.url.path
            )
            allowed = True
            retry_after = 0
        
        if not allowed:
            # Rate limit exceeded
            logger.warning(
                "Rate limit exceeded",
                user_id=user_id,
                tier=user_tier,
                path=request.url.path,
                limit=rate_limit,
                retry_after=retry_after
            )
            
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "rate_limit_exceeded",
                    "message": f"Rate limit exceeded. Please retry after {retry_after:.1f} seconds.",
                    "details": {
                        "limit": rate_limit,
                        "window": "60 seconds",
                        "retry_after": retry_after,
                        "tier": user_tier
                    }
                },
                headers={
                    "Retry-After": str(int(retry_after) + 1),
                    "X-RateLimit-Limit": str(rate_limit),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time() + retry_after))
                }
            )
        
        # Process request
        response = await call_next(request)
        
        # Add rate limit headers to response
        response.headers["X-RateLimit-Limit"] = str(rate_limit)
        response.headers["X-RateLimit-Tier"] = user_tier
        
        # Log successful request with rate limit info
        logger.debug(
            "Request processed with rate limiting",
            user_id=user_id,
            tier=user_tier,
            path=request.url.path,
            limit=rate_limit
        )
        
        return response


# Factory function for easy integration
def create_rate_limit_middleware(app, redis: Optional[RedisCache] = None) -> RateLimitMiddleware:
    """
    Create rate limit middleware instance
    
    Args:
        app: ASGI application to wrap
        redis: Optional Redis cache instance (creates new if None)
    
    Returns:
        Configured RateLimitMiddleware instance
    """
    return RateLimitMiddleware(app=app, redis=redis)
