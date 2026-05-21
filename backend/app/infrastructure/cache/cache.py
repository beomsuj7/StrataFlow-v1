"""
Redis Cache Adapter with Async Support
Unified caching layer with automatic serialization

NOTE: This is the CANONICAL Redis cache implementation.
      Merged from cache.py + redis_cache.py per MRG-01.
      Error policy: raise CacheError / CacheConnectionError.
"""
import json
from typing import Any, Optional, List, Dict
from redis.asyncio import Redis, ConnectionPool
from datetime import timedelta

from shared.core.config import settings
from shared.core.logger import get_logger
from shared.core.exceptions import CacheConnectionError, CacheError

logger = get_logger(__name__)


# -- TTL Constants ----------------------------------------------

class CacheTTL:
    """Cache TTL settings for different data types (seconds)"""

    REAL_TIME = 5          # 5 seconds - real-time quotes
    FAST = 30              # 30 seconds - frequently changing data
    MEDIUM = 300           # 5 minutes - moderately changing data
    SLOW = 3600            # 1 hour - slowly changing data
    DAILY = 86400          # 24 hours - daily data


# -- Cache Key Builders -----------------------------------------

class CacheKeys:
    """Centralized cache key definitions"""

    @staticmethod
    def stock_quote(symbol: str) -> str:
        return f"stock:quote:{symbol}"

    @staticmethod
    def stock_prices(symbol: str, limit: int) -> str:
        return f"stock:prices:{symbol}:{limit}"

    @staticmethod
    def stock_indicators(symbol: str, limit: int) -> str:
        return f"stock:indicators:{symbol}:{limit}"

    @staticmethod
    def market_overview() -> str:
        return "market:overview"

    @staticmethod
    def top_movers(direction: str, limit: int) -> str:
        return f"market:movers:{direction}:{limit}"

    @staticmethod
    def search_results(query: str, limit: int) -> str:
        return f"search:{query}:{limit}"

    @staticmethod
    def account_balance(account_id: str) -> str:
        return f"account:balance:{account_id}"

    @staticmethod
    def positions(account_id: str) -> str:
        return f"account:positions:{account_id}"

    @staticmethod
    def strategies(account_id: str) -> str:
        return f"strategies:{account_id}"


# -- RedisCache -------------------------------------------------


class RedisCache:
    """
    Async Redis cache adapter
    
    Features:
    - Automatic JSON serialization/deserialization
    - TTL support
    - Connection pooling
    - Error handling with logging
    
    Usage:
        cache = RedisCache()
        await cache.set("key", {"data": "value"}, ttl=300)
        value = await cache.get("key")
    """
    
    def __init__(self):
        self._pool: Optional[ConnectionPool] = None
        self._redis: Optional[Redis] = None
    
    @property
    def client(self) -> Optional[Redis]:
        """
        Get the underlying Redis client
        
        Returns:
            Redis client instance
        """
        return self._redis
    
    async def connect(self) -> None:
        """Initialize Redis connection"""
        try:
            self._pool = ConnectionPool.from_url(
                settings.redis_url,
                decode_responses=True,
                max_connections=settings.redis_max_connections,
                socket_timeout=settings.redis_socket_timeout,
                socket_connect_timeout=settings.redis_socket_connect_timeout,
            )
            
            self._redis = Redis(connection_pool=self._pool)
            
            # Test connection
            await self._redis.ping()
            
            logger.info(
                "Redis connected",
                url=settings.redis_url.split("@")[1] if "@" in settings.redis_url else settings.redis_url
            )
        except Exception as e:
            logger.error("Failed to connect to Redis", error=str(e))
            raise CacheConnectionError(str(e))
    
    async def close(self) -> None:
        """Close Redis connection"""
        if self._redis:
            await self._redis.close()
        if self._pool:
            await self._pool.disconnect()
        logger.info("Redis disconnected")
    
    def _serialize(self, value: Any) -> str:
        """Serialize value to JSON"""
        return json.dumps(value, default=str)
    
    def _deserialize(self, value: str) -> Any:
        """Deserialize value from JSON"""
        if value is None:
            return None
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value  # Return as-is if not JSON
    
    async def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache
        
        Args:
            key: Cache key
        
        Returns:
            Cached value or None
        """
        if self._redis is None:
            logger.debug("Redis not connected, cache miss", key=key)
            return None
        try:
            value = await self._redis.get(key)
            if value is None:
                return None
            return self._deserialize(value)
        except Exception as e:
            logger.error("Cache get error", key=key, error=str(e))
            raise CacheError(f"Error getting key {key}")
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Set value in cache
        
        Args:
            key: Cache key
            value: Value to cache (will be JSON serialized)
            ttl: Time-to-live in seconds (None = no expiration)
        
        Returns:
            True if successful
        """
        if self._redis is None:
            logger.debug("Redis not connected, cache write skipped", key=key)
            return False
        try:
            serialized = self._serialize(value)
            
            if ttl:
                await self._redis.setex(key, ttl, serialized)
            else:
                await self._redis.set(key, serialized)
            
            return True
        except Exception as e:
            logger.error("Cache set error", key=key, error=str(e))
            raise CacheError(f"Error setting key {key}")
    
    async def delete(self, key: str) -> bool:
        """
        Delete key from cache
        
        Args:
            key: Cache key
        
        Returns:
            True if deleted, False if not found
        """
        try:
            result = await self._redis.delete(key)
            return result > 0
        except Exception as e:
            logger.error("Cache delete error", key=key, error=str(e))
            raise CacheError(f"Error deleting key {key}")
    
    async def exists(self, key: str) -> bool:
        """Check if key exists"""
        try:
            return await self._redis.exists(key) > 0
        except Exception as e:
            logger.error("Cache exists error", key=key, error=str(e))
            return False
    
    async def expire(self, key: str, ttl: int) -> bool:
        """Set TTL on existing key"""
        try:
            return await self._redis.expire(key, ttl)
        except Exception as e:
            logger.error("Cache expire error", key=key, error=str(e))
            return False
    
    async def ttl(self, key: str) -> int:
        """Get remaining TTL for key"""
        try:
            return await self._redis.ttl(key)
        except Exception as e:
            logger.error("Cache TTL error", key=key, error=str(e))
            return -1

    async def get_ttl(self, key: str) -> Optional[int]:
        """Get remaining TTL for key (compat alias for ttl())"""
        result = await self.ttl(key)
        return result if result > 0 else None
    
    async def keys(self, pattern: str = "*") -> List[str]:
        """Get keys matching pattern"""
        try:
            return await self._redis.keys(pattern)
        except Exception as e:
            logger.error("Cache keys error", pattern=pattern, error=str(e))
            return []
    
    async def flush(self, pattern: Optional[str] = None) -> int:
        """
        Flush cache keys
        
        Args:
            pattern: Optional pattern to match keys (None = flush all)
        
        Returns:
            Number of keys deleted
        """
        try:
            if pattern:
                keys = await self.keys(pattern)
                if keys:
                    return await self._redis.delete(*keys)
                return 0
            else:
                await self._redis.flushdb()
                return -1  # Unknown count
        except Exception as e:
            logger.error("Cache flush error", pattern=pattern, error=str(e))
            return 0
    
    async def increment(self, key: str, amount: int = 1) -> int:
        """Increment numeric value"""
        try:
            return await self._redis.incrby(key, amount)
        except Exception as e:
            logger.error("Cache increment error", key=key, error=str(e))
            raise CacheError(f"Error incrementing key {key}")
    
    async def decrement(self, key: str, amount: int = 1) -> int:
        """Decrement numeric value"""
        try:
            return await self._redis.decrby(key, amount)
        except Exception as e:
            logger.error("Cache decrement error", key=key, error=str(e))
            raise CacheError(f"Error decrementing key {key}")
    
    # Hash operations
    
    async def hget(self, name: str, key: str) -> Optional[Any]:
        """Get value from hash"""
        try:
            value = await self._redis.hget(name, key)
            return self._deserialize(value) if value else None
        except Exception as e:
            logger.error("Cache hget error", name=name, key=key, error=str(e))
            return None
    
    async def hset(self, name: str, key: str, value: Any) -> bool:
        """Set value in hash"""
        try:
            serialized = self._serialize(value)
            await self._redis.hset(name, key, serialized)
            return True
        except Exception as e:
            logger.error("Cache hset error", name=name, key=key, error=str(e))
            return False
    
    async def hgetall(self, name: str) -> dict:
        """Get all values from hash"""
        try:
            data = await self._redis.hgetall(name)
            return {k: self._deserialize(v) for k, v in data.items()}
        except Exception as e:
            logger.error("Cache hgetall error", name=name, error=str(e))
            return {}
    
    async def hdel(self, name: str, *keys: str) -> int:
        """Delete keys from hash"""
        try:
            return await self._redis.hdel(name, *keys)
        except Exception as e:
            logger.error("Cache hdel error", name=name, error=str(e))
            return 0
    
    # List operations
    
    async def lpush(self, name: str, *values: Any) -> int:
        """Push values to list (left)"""
        try:
            serialized = [self._serialize(v) for v in values]
            return await self._redis.lpush(name, *serialized)
        except Exception as e:
            logger.error("Cache lpush error", name=name, error=str(e))
            raise CacheError(f"Error pushing to list {name}")
    
    async def rpush(self, name: str, *values: Any) -> int:
        """Push values to list (right)"""
        try:
            serialized = [self._serialize(v) for v in values]
            return await self._redis.rpush(name, *serialized)
        except Exception as e:
            logger.error("Cache rpush error", name=name, error=str(e))
            raise CacheError(f"Error pushing to list {name}")
    
    async def lrange(self, name: str, start: int = 0, end: int = -1) -> List[Any]:
        """Get range from list"""
        try:
            values = await self._redis.lrange(name, start, end)
            return [self._deserialize(v) for v in values]
        except Exception as e:
            logger.error("Cache lrange error", name=name, error=str(e))
            return []

    # -- Batch / Pipeline operations ----------------------------

    async def get_many(self, keys: List[str]) -> Dict[str, Any]:
        """
        Get multiple cache values at once using mget.

        Args:
            keys: List of cache keys

        Returns:
            Dictionary of key -> deserialized value (misses omitted)
        """
        try:
            values = await self._redis.mget(keys)
            result: Dict[str, Any] = {}
            for key, value in zip(keys, values):
                if value is not None:
                    result[key] = self._deserialize(value)
            return result
        except Exception as e:
            logger.error("Cache get_many error", count=len(keys), error=str(e))
            raise CacheError(f"Error in get_many ({len(keys)} keys)")

    async def set_many(self, items: Dict[str, Any], ttl: Optional[int] = None) -> int:
        """
        Batch-set multiple cache values using Redis pipeline.

        Uses pipelining to reduce network round-trips:
        - Standard: N keys = N calls -> ~N × RTT
        - Pipeline:  N keys = 1 call  -> ~1 × RTT

        Args:
            items: key -> value mapping
            ttl:   TTL in seconds (None = no expiration)

        Returns:
            Number of keys successfully set
        """
        if not items:
            return 0
        try:
            pipeline = self._redis.pipeline()
            for key, value in items.items():
                serialized = self._serialize(value)
                if ttl:
                    pipeline.setex(key, ttl, serialized)
                else:
                    pipeline.set(key, serialized)
            results = await pipeline.execute()
            success = sum(1 for r in results if r)
            logger.debug("Cache set_many", total=len(items), success=success)
            return success
        except Exception as e:
            logger.error("Cache set_many error", count=len(items), error=str(e))
            raise CacheError(f"Error in set_many ({len(items)} keys)")

    async def delete_many(self, keys: List[str]) -> int:
        """
        Delete multiple cache keys using pipeline.

        Returns:
            Number of keys deleted
        """
        if not keys:
            return 0
        try:
            pipeline = self._redis.pipeline()
            for key in keys:
                pipeline.delete(key)
            results = await pipeline.execute()
            deleted = sum(results)
            logger.debug("Cache delete_many", total=len(keys), deleted=deleted)
            return deleted
        except Exception as e:
            logger.error("Cache delete_many error", count=len(keys), error=str(e))
            raise CacheError(f"Error in delete_many ({len(keys)} keys)")

    async def increment_many(self, keys: List[str], amount: int = 1) -> Dict[str, int]:
        """
        Increment multiple counters using pipeline.

        Returns:
            key -> new value mapping
        """
        if not keys:
            return {}
        try:
            pipeline = self._redis.pipeline()
            for key in keys:
                pipeline.incrby(key, amount)
            results = await pipeline.execute()
            return dict(zip(keys, results))
        except Exception as e:
            logger.error("Cache increment_many error", count=len(keys), error=str(e))
            raise CacheError(f"Error in increment_many ({len(keys)} keys)")

    async def delete_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching pattern using scan_iter (memory-efficient).

        Args:
            pattern: Redis glob pattern (e.g. "stock:*")

        Returns:
            Number of keys deleted
        """
        try:
            keys: List[str] = []
            async for key in self._redis.scan_iter(pattern):
                keys.append(key)
            if keys:
                deleted = await self._redis.delete(*keys)
                logger.debug("Cache delete_pattern", pattern=pattern, deleted=deleted)
                return deleted
            return 0
        except Exception as e:
            logger.error("Cache delete_pattern error", pattern=pattern, error=str(e))
            raise CacheError(f"Error deleting pattern {pattern}")

    # -- Server info --------------------------------------------

    async def get_info(self) -> Dict[str, Any]:
        """Get Redis server info and statistics."""
        try:
            return await self._redis.info()
        except Exception as e:
            logger.error("Cache get_info error", error=str(e))
            return {}

    async def get_queue_sizes(self) -> Dict[str, int]:
        """Get sizes of all Redis list-type keys (queues)."""
        try:
            queue_sizes: Dict[str, int] = {}
            for match_pattern in ["queue:*", "task:*", "job:*", "order:*"]:
                async for key in self._redis.scan_iter(match=match_pattern, _type="list"):
                    if key not in queue_sizes:
                        queue_sizes[key] = await self._redis.llen(key)
            return queue_sizes
        except Exception as e:
            logger.error("Cache get_queue_sizes error", error=str(e))
            return {}

    async def get_db_size(self) -> int:
        """Get total number of keys in current database."""
        try:
            return await self._redis.dbsize()
        except Exception as e:
            logger.error("Cache get_db_size error", error=str(e))
            return 0


# Global cache instance
_cache: Optional[RedisCache] = None


async def get_cache() -> RedisCache:
    """Get or create Redis cache instance"""
    global _cache
    
    if _cache is None:
        _cache = RedisCache()
        await _cache.connect()
    
    return _cache


async def close_cache() -> None:
    """Close Redis cache connection"""
    global _cache
    
    if _cache is not None:
        await _cache.close()
        _cache = None


# Backward-compat aliases (were in redis_cache.py)
CacheService = RedisCache  # type alias for old imports


def get_cache_manager() -> RedisCache:
    """Return a (lazy) RedisCache instance -- sync factory for DI in __init__."""
    global _cache
    if _cache is None:
        _cache = RedisCache()
    return _cache
