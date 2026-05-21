"""
Remote Configuration

Update trading bot parameters via UI without restart.

Allows hot-reloading of:
- Trading thresholds
- Risk parameters
- Feature flags
- API rate limits
- Market hours

Configuration stored in Redis for fast access.
Changes take effect immediately without bot restart.

Example:
    config = DynamicConfig()
    
    # Get value
    stop_loss = await config.get("risk.stop_loss_pct", default=0.05)
    
    # Update value
    await config.set("risk.stop_loss_pct", 0.03)
    
    # Subscribe to changes
    await config.subscribe("risk.*", callback)
"""

import asyncio
import json
from typing import Any, Optional, Dict, Callable, List
from datetime import datetime, timedelta, timezone
from redis.asyncio import Redis

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class DynamicConfig:
    """
    Dynamic configuration manager
    
    Stores configuration in Redis for hot-reloading
    """
    
    def __init__(
        self,
        redis: Redis,
        namespace: str = "config",
        cache_ttl: int = 300  # 5 minutes
    ):
        """
        Initialize config manager
        
        Args:
            redis: Redis client
            namespace: Key namespace prefix
            cache_ttl: Cache TTL in seconds
        """
        self.redis = redis
        self.namespace = namespace
        self.cache_ttl = cache_ttl
        self._cache: Dict[str, Any] = {}
        self._cache_times: Dict[str, datetime] = {}
        self._subscribers: Dict[str, List[Callable]] = {}
        self._watch_task: Optional[asyncio.Task] = None
    
    def _make_key(self, key: str) -> str:
        """Make Redis key with namespace"""
        return f"{self.namespace}:{key}"
    
    async def get(
        self,
        key: str,
        default: Any = None,
        use_cache: bool = True
    ) -> Any:
        """
        Get configuration value
        
        Args:
            key: Configuration key (dot-separated path)
            default: Default value if not found
            use_cache: Use local cache
        
        Returns:
            Configuration value
        """
        # Check cache
        if use_cache and key in self._cache:
            cache_time = self._cache_times.get(key)
            
            if cache_time and (datetime.now(KST) - cache_time).seconds < self.cache_ttl:
                return self._cache[key]
        
        # Fetch from Redis
        redis_key = self._make_key(key)
        value = await self.redis.get(redis_key)
        
        if value is None:
            return default
        
        # Deserialize
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = value.decode('utf-8') if isinstance(value, bytes) else value
        
        # Update cache
        self._cache[key] = parsed
        self._cache_times[key] = datetime.now(KST)
        
        return parsed
    
    async def set(
        self,
        key: str,
        value: Any,
        ttl: Optional[int] = None
    ) -> bool:
        """
        Set configuration value
        
        Args:
            key: Configuration key
            value: Value to set
            ttl: Optional TTL in seconds
        
        Returns:
            Success status
        """
        redis_key = self._make_key(key)
        
        # Serialize
        if isinstance(value, (dict, list)):
            serialized = json.dumps(value)
        else:
            serialized = str(value)
        
        # Set in Redis
        if ttl:
            await self.redis.setex(redis_key, ttl, serialized)
        else:
            await self.redis.set(redis_key, serialized)
        
        # Update cache
        self._cache[key] = value
        self._cache_times[key] = datetime.now(KST)
        
        # Notify subscribers
        await self._notify_subscribers(key, value)
        
        logger.info(f"Config updated: {key} = {value}")
        
        return True
    
    async def delete(self, key: str) -> bool:
        """
        Delete configuration value
        
        Args:
            key: Configuration key
        
        Returns:
            Success status
        """
        redis_key = self._make_key(key)
        result = await self.redis.delete(redis_key)
        
        # Remove from cache
        self._cache.pop(key, None)
        self._cache_times.pop(key, None)
        
        return result > 0
    
    async def get_all(self, prefix: str = "") -> Dict[str, Any]:
        """
        Get all configuration values with prefix
        
        Args:
            prefix: Key prefix filter
        
        Returns:
            Dictionary of key-value pairs
        """
        pattern = self._make_key(f"{prefix}*")
        keys = []
        
        async for key in self.redis.scan_iter(match=pattern):
            keys.append(key.decode('utf-8') if isinstance(key, bytes) else key)
        
        result = {}
        
        for redis_key in keys:
            # Remove namespace prefix
            key = redis_key.replace(f"{self.namespace}:", "", 1)
            value = await self.get(key, use_cache=False)
            result[key] = value
        
        return result
    
    async def reload(self, key: Optional[str] = None):
        """
        Reload configuration from Redis
        
        Args:
            key: Optional specific key to reload
        """
        if key:
            # Reload single key
            self._cache.pop(key, None)
            await self.get(key, use_cache=False)
            logger.info(f"Reloaded config: {key}")
        else:
            # Reload all
            self._cache.clear()
            self._cache_times.clear()
            logger.info("Reloaded all config")
    
    async def subscribe(
        self,
        pattern: str,
        callback: Callable[[str, Any], None]
    ):
        """
        Subscribe to configuration changes
        
        Args:
            pattern: Key pattern (supports * wildcard)
            callback: Callback function(key, value)
        """
        if pattern not in self._subscribers:
            self._subscribers[pattern] = []
        
        self._subscribers[pattern].append(callback)
        
        logger.info(f"Subscribed to config changes: {pattern}")
    
    async def _notify_subscribers(self, key: str, value: Any):
        """Notify subscribers of config change"""
        import fnmatch
        
        for pattern, callbacks in self._subscribers.items():
            if fnmatch.fnmatch(key, pattern):
                for callback in callbacks:
                    try:
                        if asyncio.iscoroutinefunction(callback):
                            await callback(key, value)
                        else:
                            callback(key, value)
                    except Exception as e:
                        logger.error(f"Error in subscriber callback: {e}")
    
    async def start_watching(self, interval: int = 10):
        """
        Start watching for config changes
        
        Args:
            interval: Check interval in seconds
        """
        if self._watch_task and not self._watch_task.done():
            return
        
        self._watch_task = asyncio.create_task(self._watch_loop(interval))
        logger.info(f"Started config watcher (interval: {interval}s)")
    
    async def stop_watching(self):
        """Stop watching for config changes"""
        if self._watch_task and not self._watch_task.done():
            self._watch_task.cancel()
            try:
                await self._watch_task
            except asyncio.CancelledError:
                pass
            
            logger.info("Stopped config watcher")
    
    async def _watch_loop(self, interval: int):
        """Background task to watch for changes"""
        while True:
            try:
                await asyncio.sleep(interval)
                
                # Check for changes in cached keys
                for key in list(self._cache.keys()):
                    old_value = self._cache.get(key)
                    new_value = await self.get(key, use_cache=False)
                    
                    if new_value != old_value:
                        logger.info(f"Config changed: {key} = {new_value}")
                        await self._notify_subscribers(key, new_value)
            
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in config watch loop: {e}")


# Default configuration values
DEFAULT_CONFIG = {
    # Risk management
    "risk.stop_loss_pct": 0.05,  # 5% stop loss
    "risk.take_profit_pct": 0.10,  # 10% take profit
    "risk.max_position_size": 0.20,  # 20% of portfolio
    "risk.max_positions": 10,
    "risk.daily_loss_limit": 0.03,  # 3% daily loss limit
    
    # Trading parameters
    "trading.enabled": True,
    "trading.paper_mode": False,
    "trading.min_order_value": 50000,  # 50K KRW
    "trading.slippage_tolerance": 0.002,  # 0.2%
    "trading.order_timeout": 60,  # seconds
    
    # Market hours (KST)
    "market.pre_open": "08:00",
    "market.open": "09:00",
    "market.close": "15:30",
    "market.post_close": "18:00",
    
    # Features
    "features.auto_rebalance": True,
    "features.tax_loss_harvesting": True,
    "features.fractional_shares": False,
    
    # Rate limits
    "api.rate_limit_per_second": 10,
    "api.rate_limit_per_minute": 100,
    "api.max_concurrent_requests": 5,
    
    # Notifications
    "notifications.enabled": True,
    "notifications.slack_webhook": "",
    "notifications.email": "",
}


async def initialize_defaults(config: DynamicConfig):
    """
    Initialize default configuration values
    
    Args:
        config: DynamicConfig instance
    """
    for key, value in DEFAULT_CONFIG.items():
        existing = await config.get(key)
        
        if existing is None:
            await config.set(key, value)
            logger.info(f"Initialized default config: {key} = {value}")
