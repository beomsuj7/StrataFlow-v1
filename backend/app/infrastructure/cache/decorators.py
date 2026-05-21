"""
Cache Decorator - Apply caching to any async function with Stampede Protection
"""
import functools
import hashlib
import json
import time
import random
import asyncio
from typing import Callable, Any, Optional

from shared.core.logger import get_logger
from app.infrastructure.cache.cache import get_cache, CacheTTL

logger = get_logger(__name__)


def cache_result(
    key_prefix: str,
    ttl: Optional[int] = CacheTTL.MEDIUM,
    key_builder: Optional[Callable[..., str]] = None,
    stampede_protection: bool = True
):
    """
    Decorator to cache function results with Cache Stampede Protection
    
    Cache Stampede Problem:
    - When cache expires, multiple concurrent requests hit the backend
    - Results in redundant DB queries and potential overload
    
    Protection Strategy:
    1. Probabilistic Early Expiration (PER):
       - Refresh cache before expiration with probability: β × log(t_remaining / δ)
       - Earlier refresh = lower chance of multiple requests at expiration time
    
    2. Distributed Lock:
       - If cache miss, first request acquires lock and fetches data
       - Other requests wait briefly for the first to populate cache
       - Prevents thundering herd to backend
    
    Args:
        key_prefix: Prefix for cache key
        ttl: Time to live in seconds
        key_builder: Custom function to build cache key from args
        stampede_protection: Enable stampede protection (default: True)
        
    Usage:
        @cache_result("stock:quote", ttl=30, stampede_protection=True)
        async def get_quote(symbol: str):
            return fetch_quote(symbol)  # Only 1 request hits backend on cache miss
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            # Build cache key
            if key_builder:
                cache_key = key_builder(*args, **kwargs)
            else:
                # Default: hash args and kwargs
                key_parts = [key_prefix]
                if args:
                    # Skip 'self'/'cls' arguments (instance/class methods)
                    # whose str() includes memory address, making cache useless
                    filtered_args = args
                    if len(args) > 0 and hasattr(args[0], '__dict__') and not isinstance(args[0], (str, int, float, bytes, bool, list, dict, tuple)):
                        filtered_args = args[1:]
                    key_parts.extend(str(arg) for arg in filtered_args)
                if kwargs:
                    key_parts.append(
                        hashlib.md5(
                            json.dumps(kwargs, sort_keys=True, default=str).encode()
                        ).hexdigest()
                    )
                cache_key = ":".join(key_parts)
            
            lock_key = f"lock:{cache_key}"
            
            # Try to get from cache
            cache = await get_cache()
            cached = await cache.get(cache_key)
            
            if cached is not None:
                logger.debug(f"Cache hit for {func.__name__}", key=cache_key)
                
                # Probabilistic Early Expiration (PER) for stampede protection
                if stampede_protection and ttl and ttl > 0:
                    ttl_remaining = await cache.get_ttl(cache_key)
                    
                    if ttl_remaining and ttl_remaining > 0:
                        # Calculate refresh probability: β × log(t_remaining / δ)
                        # β = 1 (scaling factor), δ = 1 (grace period)
                        # Higher remaining TTL = lower probability
                        refresh_probability = max(0, min(1, 1.0 * (1 - ttl_remaining / ttl)))
                        
                        if random.random() < refresh_probability:
                            # Probabilistic early refresh (background task)
                            logger.debug(
                                "Probabilistic early expiration triggered",
                                key=cache_key,
                                ttl_remaining=ttl_remaining,
                                probability=refresh_probability
                            )
                            
                            # Try to acquire lock for background refresh
                            lock_acquired = await _try_acquire_lock(lock_key, timeout=1)
                            
                            if lock_acquired:
                                # Refresh in background (don't block current request)
                                asyncio.create_task(_refresh_cache(
                                    func, args, kwargs, cache_key, ttl, lock_key
                                ))
                
                return cached
            
            # Cache miss - use stampede protection
            if stampede_protection:
                # Try to acquire lock
                lock_acquired = await _try_acquire_lock(lock_key, timeout=10)
                
                if lock_acquired:
                    try:
                        # First request: fetch data and populate cache
                        logger.debug("Lock acquired, fetching data", key=cache_key)
                        result = await func(*args, **kwargs)
                        
                        if result is not None:
                            await cache.set(cache_key, result, ttl=ttl)
                            logger.debug("Cached result", key=cache_key, ttl=ttl)
                        
                        return result
                        
                    finally:
                        # Release lock
                        await _release_lock(lock_key)
                
                else:
                    # Waiting for another request to populate cache
                    logger.debug("Lock not acquired, waiting for cache", key=cache_key)
                    
                    # Wait briefly for first request to populate cache
                    max_wait = 5  # seconds
                    wait_interval = 0.1  # seconds
                    waited = 0
                    
                    while waited < max_wait:
                        await asyncio.sleep(wait_interval)
                        waited += wait_interval
                        
                        # Check if cache was populated
                        cached = await cache.get(cache_key)
                        if cached is not None:
                            logger.debug("Cache populated by another request", key=cache_key)
                            return cached
                    
                    # Timeout: fetch data anyway (fallback)
                    logger.warning("Cache wait timeout, fetching directly", key=cache_key)
                    return await func(*args, **kwargs)
            
            # No stampede protection: standard cache miss
            result = await func(*args, **kwargs)
            
            if result is not None:
                await cache.set(cache_key, result, ttl=ttl)
                logger.debug("Cached result", key=cache_key, ttl=ttl)
            
            return result
        
        return wrapper
    return decorator


async def _try_acquire_lock(lock_key: str, timeout: int = 10) -> bool:
    """
    Try to acquire distributed lock using Redis
    
    Args:
        lock_key: Lock identifier
        timeout: Lock expiration in seconds
        
    Returns:
        True if lock acquired, False otherwise
    """
    try:
        # SET NX: Set if Not eXists (atomic operation)
        cache = await get_cache()
        result = await cache.client.set(
            lock_key,
            "1",
            ex=timeout,
            nx=True
        )
        return result is not None
    except Exception as e:
        logger.error("Failed to acquire lock", lock_key=lock_key, error=str(e))
        return False


async def _release_lock(lock_key: str):
    """Release distributed lock"""
    try:
        cache = await get_cache()
        await cache.delete(lock_key)
    except Exception as e:
        logger.error("Failed to release lock", lock_key=lock_key, error=str(e))


async def _refresh_cache(
    func: Callable,
    args: tuple,
    kwargs: dict,
    cache_key: str,
    ttl: int,
    lock_key: str
):
    """
    Background task to refresh cache early
    
    Args:
        func: Function to execute
        args: Function positional arguments
        kwargs: Function keyword arguments
        cache_key: Cache key to update
        ttl: TTL for refreshed cache
        lock_key: Lock key to release after refresh
    """
    try:
        result = await func(*args, **kwargs)
        
        cache = await get_cache()
        if result is not None:
            await cache.set(cache_key, result, ttl=ttl)
            logger.debug("Cache refreshed (early expiration)", key=cache_key)
            
    except Exception as e:
        logger.error("Failed to refresh cache", key=cache_key, error=str(e))
        
    finally:
        await _release_lock(lock_key)


def invalidate_cache(key_or_pattern: str):
    """
    Decorator to invalidate cache after function execution
    
    Usage:
        @invalidate_cache("stock:quote:*")
        async def update_stock_price(symbol: str, price: float):
            ...
    """
    def decorator(func: Callable):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            result = await func(*args, **kwargs)
            
            # Invalidate cache
            cache = await get_cache()
            if "*" in key_or_pattern:
                deleted = await cache.delete_pattern(key_or_pattern)
                logger.debug(f"Invalidated cache pattern: {key_or_pattern}", deleted=deleted)
            else:
                await cache.delete(key_or_pattern)
                logger.debug(f"Invalidated cache key: {key_or_pattern}")
            
            return result
        
        return wrapper
    return decorator
