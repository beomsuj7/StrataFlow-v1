"""
Redis Client Management
Provides singleton Redis client and connection management
"""

import asyncio
from typing import Optional
from redis.asyncio import Redis, ConnectionPool
from shared.core.config import settings
from shared.core.logger import get_logger

logger = get_logger(__name__)

# Global Redis client instance
_redis_client: Optional[Redis] = None
_connection_pool: Optional[ConnectionPool] = None
_redis_loop_id: Optional[int] = None


async def get_redis() -> Redis:
    """
    Get or create Redis client singleton.
    
    Automatically recreates the client if the event loop changed
    (prevents 'Event loop is closed' errors).
    
    Returns:
        Redis: Async Redis client instance
    """
    global _redis_client, _connection_pool, _redis_loop_id
    
    current_loop_id = id(asyncio.get_running_loop())
    
    if _redis_client is not None and _redis_loop_id != current_loop_id:
        logger.warning("Event loop changed, recreating Redis client")
        _redis_client = None
        _connection_pool = None
    
    if _redis_client is None:
        try:
            # Create connection pool
            _connection_pool = ConnectionPool.from_url(
                settings.redis_url,
                max_connections=settings.redis_max_connections,
                decode_responses=True,
                encoding='utf-8'
            )
            
            # Create Redis client
            _redis_client = Redis(connection_pool=_connection_pool)
            _redis_loop_id = current_loop_id
            
            # Test connection
            await _redis_client.ping()
            logger.info("Redis client connected successfully", redis_url=settings.redis_url)
            
        except Exception as e:
            logger.error("Failed to connect to Redis", error=str(e), redis_url=settings.redis_url, exc_info=True)
            raise
    
    return _redis_client


async def close_redis() -> None:
    """
    Close Redis connection and cleanup resources
    """
    global _redis_client, _connection_pool, _redis_loop_id
    
    if _redis_client:
        try:
            await _redis_client.aclose()
            logger.info("Redis client closed")
        except Exception as e:
            logger.warning("Error closing Redis client", error=str(e))
        finally:
            _redis_client = None
            _connection_pool = None
            _redis_loop_id = None


class RedisClient:
    """
    Redis client wrapper for dependency injection
    
    Usage:
        redis = RedisClient(await get_redis())
        await redis.set("key", "value")
    """
    
    def __init__(self, client: Redis):
        self._client = client
    
    @property
    def client(self) -> Redis:
        """Get underlying Redis client"""
        return self._client
    
    async def get(self, key: str) -> Optional[str]:
        """Get value from Redis"""
        return await self._client.get(key)
    
    async def set(self, key: str, value: str, ex: Optional[int] = None) -> bool:
        """Set value in Redis with optional expiration"""
        return await self._client.set(key, value, ex=ex)
    
    async def delete(self, *keys: str) -> int:
        """Delete keys from Redis"""
        return await self._client.delete(*keys)
    
    async def exists(self, *keys: str) -> int:
        """Check if keys exist"""
        return await self._client.exists(*keys)
    
    async def expire(self, key: str, seconds: int) -> bool:
        """Set expiration on key"""
        return await self._client.expire(key, seconds)
    
    async def ping(self) -> bool:
        """Check Redis connection"""
        try:
            await self._client.ping()
            return True
        except Exception:
            return False


__all__ = ['get_redis', 'close_redis', 'RedisClient']
