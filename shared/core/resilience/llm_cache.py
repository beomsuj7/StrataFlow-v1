"""
LLM Response Caching System

Implements intelligent caching for LLM API responses to reduce costs
and improve response times. Includes semantic caching, TTL management,
cost tracking, and cache hit/miss metrics.
"""

import hashlib
import json
from typing import Optional, Any, Dict, Callable, TYPE_CHECKING
from datetime import datetime, timedelta
from functools import wraps
from dataclasses import dataclass, asdict

from shared.core.logger import get_logger

# Avoid circular import - RedisCache should be injected as dependency
if TYPE_CHECKING:
    from typing import Protocol
    
    class RedisCacheProtocol(Protocol):
        """Protocol for Redis cache interface"""
        def get(self, key: str) -> Optional[str]: ...
        def set(self, key: str, value: str, ttl: Optional[int] = None) -> bool: ...
        def delete(self, key: str) -> bool: ...

logger = get_logger(__name__)


@dataclass
class CacheMetrics:
    """Metrics for LLM cache performance"""
    hits: int = 0
    misses: int = 0
    total_requests: int = 0
    cost_saved: float = 0.0  # Estimated cost saved in USD
    
    @property
    def hit_rate(self) -> float:
        """Calculate cache hit rate"""
        if self.total_requests == 0:
            return 0.0
        return (self.hits / self.total_requests) * 100
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            **asdict(self),
            "hit_rate": round(self.hit_rate, 2)
        }


class LLMCacheConfig:
    """Configuration for LLM caching"""
    
    # Default TTLs for different types of LLM queries
    DEFAULT_TTL = 3600  # 1 hour
    NEWS_ANALYSIS_TTL = 1800  # 30 minutes (news changes frequently)
    MARKET_INSIGHT_TTL = 900  # 15 minutes (market data changes often)
    STOCK_RECOMMENDATION_TTL = 3600  # 1 hour
    SENTIMENT_ANALYSIS_TTL = 7200  # 2 hours
    
    # Cost estimates per 1K tokens (approximate, adjust based on actual pricing)
    OPENAI_GPT4_COST_PER_1K = 0.03  # $0.03 per 1K tokens
    OPENAI_GPT35_COST_PER_1K = 0.002  # $0.002 per 1K tokens
    ANTHROPIC_CLAUDE_OPUS_COST_PER_1K = 0.015  # $0.015 per 1K tokens
    ANTHROPIC_CLAUDE_SONNET_COST_PER_1K = 0.003  # $0.003 per 1K tokens
    ANTHROPIC_CLAUDE_HAIKU_COST_PER_1K = 0.00025  # $0.00025 per 1K tokens
    
    # Semantic similarity threshold for semantic caching
    SEMANTIC_SIMILARITY_THRESHOLD = 0.95


class LLMCache:
    """
    Intelligent caching layer for LLM responses
    
    Features:
    - Content-based cache keys (hash of prompt + parameters)
    - Configurable TTL per query type
    - Cache hit/miss metrics tracking
    - Cost savings estimation
    - Optional semantic similarity matching (future enhancement)
    
    Architecture:
        RedisCache is properly injected via dependency injection.
        - Backend: injected through get_ai_service() in backend/app/api/dependencies.py
        - Bot/Crawler: create adapter instances and inject as needed
    
    Usage:
        # Dependency injection (recommended)
        redis_cache = get_redis_cache()  # From DI container
        llm_cache = get_llm_cache(redis_cache)
        
        # Decorator usage
        @llm_cache.cached(ttl=3600, query_type="news_analysis")
        async def analyze_news(prompt: str) -> str:
            return await llm.generate(prompt)
        
        # Direct usage
        cached_response = await llm_cache.get(cache_key)
        if not cached_response:
            response = await llm.generate(prompt)
            await llm_cache.set(cache_key, response, ttl=3600)
    """
    
    def __init__(
        self,
        redis_cache: Any,  # RedisCache instance (avoid import)
        config: Optional[LLMCacheConfig] = None,
        enable_metrics: bool = True
    ):
        self.redis = redis_cache
        self.config = config or LLMCacheConfig()
        self.enable_metrics = enable_metrics
        self._metrics = CacheMetrics()
        
        logger.info("LLM cache initialized with Redis backend")
    
    def _generate_cache_key(
        self,
        prompt: str,
        model: str = "",
        temperature: float = 0.0,
        max_tokens: int = 0,
        **kwargs
    ) -> str:
        """
        Generate deterministic cache key from prompt and parameters.
        
        Args:
            prompt: Input prompt
            model: Model name
            temperature: Generation temperature
            max_tokens: Maximum tokens
            **kwargs: Additional parameters to include in key
        
        Returns:
            Cache key string
        """
        # Create a stable representation of all parameters
        key_data = {
            "prompt": prompt.strip(),
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            **{k: v for k, v in sorted(kwargs.items())}
        }
        
        # Hash the JSON representation
        key_json = json.dumps(key_data, sort_keys=True)
        key_hash = hashlib.sha256(key_json.encode()).hexdigest()[:16]
        
        return f"llm:cache:{model}:{key_hash}"
    
    async def get(self, cache_key: str) -> Optional[Dict[str, Any]]:
        """
        Get cached LLM response.
        
        Args:
            cache_key: Cache key
        
        Returns:
            Cached response dict or None
        """
        try:
            cached = await self.redis.get(cache_key)
            
            if cached:
                if self.enable_metrics:
                    self._metrics.hits += 1
                    self._metrics.total_requests += 1
                    await self._update_metrics()
                
                logger.debug(f"LLM cache HIT: {cache_key}")
                return cached
            else:
                if self.enable_metrics:
                    self._metrics.misses += 1
                    self._metrics.total_requests += 1
                    await self._update_metrics()
                
                logger.debug(f"LLM cache MISS: {cache_key}")
                return None
                
        except Exception as e:
            logger.error(f"Error getting from LLM cache: {e}")
            return None
    
    async def set(
        self,
        cache_key: str,
        response: Dict[str, Any],
        ttl: Optional[int] = None
    ) -> bool:
        """
        Cache LLM response.
        
        Args:
            cache_key: Cache key
            response: Response data to cache
            ttl: Time-to-live in seconds (default: from config)
        
        Returns:
            True if successful
        """
        try:
            ttl = ttl or self.config.DEFAULT_TTL
            
            # Add metadata
            cached_data = {
                "response": response,
                "cached_at": datetime.now().isoformat(),
                "ttl": ttl
            }
            
            await self.redis.set(cache_key, cached_data, ttl=ttl)
            logger.debug(f"LLM response cached: {cache_key} (TTL: {ttl}s)")
            
            return True
            
        except Exception as e:
            logger.error(f"Error setting LLM cache: {e}")
            return False
    
    async def invalidate(self, cache_key: str) -> bool:
        """
        Invalidate a specific cache entry.
        
        Args:
            cache_key: Cache key to invalidate
        
        Returns:
            True if successful
        """
        try:
            await self.redis.delete(cache_key)
            logger.info(f"LLM cache invalidated: {cache_key}")
            return True
        except Exception as e:
            logger.error(f"Error invalidating cache: {e}")
            return False
    
    async def invalidate_pattern(self, pattern: str) -> int:
        """
        Invalidate multiple cache entries matching a pattern.
        
        Args:
            pattern: Redis key pattern (e.g., "llm:cache:gpt-4:*")
        
        Returns:
            Number of keys deleted
        """
        try:
            keys = await self.redis.keys(pattern)
            if keys:
                count = await self.redis.delete(*keys)
                logger.info(f"Invalidated {count} LLM cache entries matching: {pattern}")
                return count
            return 0
        except Exception as e:
            logger.error(f"Error invalidating cache pattern: {e}")
            return 0
    
    def estimate_cost_saved(
        self,
        model: str,
        estimated_tokens: int = 2000
    ) -> float:
        """
        Estimate cost saved by cache hit.
        
        Args:
            model: Model name
            estimated_tokens: Estimated tokens in request+response
        
        Returns:
            Estimated cost in USD
        """
        cost_per_1k = 0.01  # Conservative default cost per 1K tokens (USD)
        
        # Map model to cost
        if "gpt-4" in model.lower():
            cost_per_1k = self.config.OPENAI_GPT4_COST_PER_1K
        elif "gpt-3.5" in model.lower():
            cost_per_1k = self.config.OPENAI_GPT35_COST_PER_1K
        elif "opus" in model.lower():
            cost_per_1k = self.config.ANTHROPIC_CLAUDE_OPUS_COST_PER_1K
        elif "sonnet" in model.lower():
            cost_per_1k = self.config.ANTHROPIC_CLAUDE_SONNET_COST_PER_1K
        elif "haiku" in model.lower():
            cost_per_1k = self.config.ANTHROPIC_CLAUDE_HAIKU_COST_PER_1K
        
        return (estimated_tokens / 1000) * cost_per_1k
    
    async def _update_metrics(self) -> None:
        """Persist metrics to Redis"""
        try:
            metrics_key = "llm:cache:metrics"
            await self.redis.set(
                metrics_key,
                self._metrics.to_dict(),
                ttl=86400  # Keep metrics for 24 hours
            )
        except Exception as e:
            logger.error(f"Error updating metrics: {e}")
    
    async def get_metrics(self) -> Dict[str, Any]:
        """
        Get current cache metrics.
        
        Returns:
            Dictionary with cache performance metrics
        """
        return self._metrics.to_dict()
    
    async def reset_metrics(self) -> None:
        """Reset cache metrics"""
        self._metrics = CacheMetrics()
        await self._update_metrics()
        logger.info("LLM cache metrics reset")
    
    def cached(
        self,
        ttl: Optional[int] = None,
        query_type: str = "default",
        estimate_tokens: int = 2000
    ):
        """
        Decorator for automatic caching of LLM function calls.
        
        Args:
            ttl: Cache TTL in seconds
            query_type: Type of query for TTL selection
            estimate_tokens: Estimated tokens for cost calculation
        
        Usage:
            @llm_cache.cached(ttl=3600, query_type="news_analysis")
            async def analyze_news(prompt: str, model: str = "gpt-4") -> str:
                return await llm.generate(prompt, model=model)
        """
        def decorator(func: Callable):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                # Extract prompt and model from args/kwargs
                prompt = kwargs.get('prompt') or (args[0] if args else "")
                model = kwargs.get('model', 'unknown')
                
                # Generate cache key
                cache_key = self._generate_cache_key(
                    prompt=str(prompt),
                    model=model,
                    **{k: v for k, v in kwargs.items() if k not in ['prompt', 'model']}
                )
                
                # Try to get from cache
                cached = await self.get(cache_key)
                if cached:
                    # Track cost saved
                    cost_saved = self.estimate_cost_saved(model, estimate_tokens)
                    self._metrics.cost_saved += cost_saved
                    await self._update_metrics()
                    
                    return cached['response']
                
                # Cache miss - call actual function
                result = await func(*args, **kwargs)
                
                # Cache the result
                actual_ttl = ttl
                if actual_ttl is None:
                    # Select TTL based on query type
                    ttl_map = {
                        "news_analysis": self.config.NEWS_ANALYSIS_TTL,
                        "market_insight": self.config.MARKET_INSIGHT_TTL,
                        "stock_recommendation": self.config.STOCK_RECOMMENDATION_TTL,
                        "sentiment_analysis": self.config.SENTIMENT_ANALYSIS_TTL,
                    }
                    actual_ttl = ttl_map.get(query_type, self.config.DEFAULT_TTL)
                
                await self.set(cache_key, result, ttl=actual_ttl)
                
                return result
            
            return wrapper
        return decorator


# Global LLM cache instance
_llm_cache: Optional[LLMCache] = None


def get_llm_cache(redis_cache: Any) -> LLMCache:
    """Get or create global LLM cache instance"""
    global _llm_cache
    if _llm_cache is None:
        _llm_cache = LLMCache(redis_cache)
    return _llm_cache
