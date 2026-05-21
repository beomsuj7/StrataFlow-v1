"""
Idempotency Key Management
Prevent duplicate requests using idempotency keys stored in Redis
"""
from typing import Optional
from datetime import timedelta
import hashlib
import json

from shared.core.logger import get_logger
from shared.core.exceptions import TradingPlatformError
from app.infrastructure.cache.cache import CacheService

logger = get_logger(__name__)


class IdempotencyKeyError(TradingPlatformError):
    """Exception raised for idempotency key violations"""
    
    def __init__(self, message: str, key: str):
        super().__init__(
            message=message,
            error_code="IDEMPOTENCY_KEY_ERROR",
            context={"idempotency_key": key}
        )


class IdempotencyManager:
    """
    Manage idempotency keys to prevent duplicate requests.
    
    How it works:
    1. Client sends request with `Idempotency-Key` header
    2. Server checks if key exists in cache
       - If exists and processing: return 409 Conflict (request in progress)
       - If exists and completed: return cached response (200 OK)
       - If not exists: process request and cache response
    3. Response is cached with TTL (default 24 hours)
    
    Use cases:
    - Order submission (prevent duplicate orders)
    - Payment processing
    - Account operations
    - Any non-idempotent operation that could be retried by client
    """
    
    # TTL for idempotency keys (24 hours)
    DEFAULT_TTL = timedelta(hours=24)
    
    # Processing marker TTL (5 minutes)
    PROCESSING_TTL = timedelta(minutes=5)
    
    def __init__(self, redis_cache: CacheService):
        """
        Initialize idempotency manager
        
        Args:
            redis_cache: Redis cache instance for storing keys
        """
        self.redis_cache = redis_cache
    
    def _make_cache_key(self, idempotency_key: str, namespace: str = "idempotency") -> str:
        """
        Generate Redis cache key for idempotency key
        
        Args:
            idempotency_key: Client-provided idempotency key
            namespace: Namespace for grouping keys
            
        Returns:
            Redis cache key
        """
        # Hash the key -- use full SHA-256 (64 hex chars) to minimize collision risk
        key_hash = hashlib.sha256(idempotency_key.encode()).hexdigest()
        return f"{namespace}:{key_hash}"
    
    async def check_key(self, idempotency_key: str, namespace: str = "order") -> Optional[dict]:
        """
        Check if idempotency key exists and return cached response if available
        
        Args:
            idempotency_key: Client-provided idempotency key
            namespace: Namespace for grouping related operations
            
        Returns:
            Cached response dict if key exists and completed, None otherwise
            
        Raises:
            IdempotencyKeyError: If key exists and request is still processing
        """
        cache_key = self._make_cache_key(idempotency_key, namespace)
        
        # Check if key exists
        cached_data = await self.redis_cache.get(cache_key)
        
        if not cached_data:
            # Key doesn't exist - this is a new request
            return None
        
        # Parse cached data
        try:
            data = json.loads(cached_data)
        except json.JSONDecodeError:
            logger.error(f"Failed to parse cached idempotency data: {cached_data}")
            return None
        
        # Check if request is still processing
        if data.get("status") == "processing":
            logger.warning(f"Duplicate request detected (processing): {idempotency_key}")
            raise IdempotencyKeyError(
                "Request with this idempotency key is already being processed",
                key=idempotency_key
            )
        
        # Request was completed - return cached response
        if data.get("status") == "completed":
            logger.info(f"Returning cached response for idempotency key: {idempotency_key}")
            return data.get("response")
        
        # Unknown status
        logger.warning(f"Unknown idempotency status: {data.get('status')}")
        return None
    
    async def mark_processing(self, idempotency_key: str, namespace: str = "order"):
        """
        Mark idempotency key as processing
        
        Args:
            idempotency_key: Client-provided idempotency key
            namespace: Namespace for grouping related operations
        """
        cache_key = self._make_cache_key(idempotency_key, namespace)
        
        data = {
            "status": "processing",
            "timestamp": None  # Will be set by Redis
        }
        
        # Store with short TTL (processing should complete quickly)
        await self.redis_cache.set(
            cache_key,
            json.dumps(data),
            ttl=int(self.PROCESSING_TTL.total_seconds())
        )
        
        logger.info(f"Marked idempotency key as processing: {idempotency_key}")
    
    async def store_response(
        self,
        idempotency_key: str,
        response: dict,
        namespace: str = "order",
        ttl: Optional[timedelta] = None
    ):
        """
        Store completed response for idempotency key
        
        Args:
            idempotency_key: Client-provided idempotency key
            response: Response data to cache
            namespace: Namespace for grouping related operations
            ttl: Time to live for cached response (default: 24 hours)
        """
        cache_key = self._make_cache_key(idempotency_key, namespace)
        
        data = {
            "status": "completed",
            "response": response,
            "timestamp": None  # Will be set by Redis
        }
        
        # Store with long TTL
        ttl_seconds = int((ttl or self.DEFAULT_TTL).total_seconds())
        await self.redis_cache.set(
            cache_key,
            json.dumps(data),
            ttl=ttl_seconds
        )
        
        logger.info(f"Stored response for idempotency key: {idempotency_key} (TTL: {ttl_seconds}s)")
    
    async def delete_key(self, idempotency_key: str, namespace: str = "order"):
        """
        Delete idempotency key (for error handling or manual cleanup)
        
        Args:
            idempotency_key: Client-provided idempotency key
            namespace: Namespace for grouping related operations
        """
        cache_key = self._make_cache_key(idempotency_key, namespace)
        await self.redis_cache.delete(cache_key)
        logger.info(f"Deleted idempotency key: {idempotency_key}")
    
    async def clear_processing(self, idempotency_key: str, namespace: str = "order"):
        """
        Clear processing marker (for error handling)
        
        This should be called if request processing fails, to allow retry
        
        Args:
            idempotency_key: Client-provided idempotency key
            namespace: Namespace for grouping related operations
        """
        await self.delete_key(idempotency_key, namespace)
        logger.info(f"Cleared processing marker for idempotency key: {idempotency_key}")


def generate_idempotency_key(request_data: dict, prefix: str = "auto") -> str:
    """
    Generate idempotency key from request data (server-side fallback)
    
    Args:
        request_data: Request data to hash
        prefix: Prefix for generated key
        
    Returns:
        Generated idempotency key
    """
    # Serialize request data deterministically
    data_str = json.dumps(request_data, sort_keys=True)
    
    # Hash to create unique key
    hash_value = hashlib.sha256(data_str.encode()).hexdigest()
    
    return f"{prefix}:{hash_value[:32]}"
