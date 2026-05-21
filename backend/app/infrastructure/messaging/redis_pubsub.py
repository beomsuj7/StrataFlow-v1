"""
Redis Pub/Sub Manager for WebSocket Broadcasting
Enables scalable WebSocket message distribution across multiple FastAPI instances
"""
import asyncio
import json
from typing import Callable, Dict, Any, Set, Optional
from redis import asyncio as aioredis
from redis.asyncio.client import Redis, PubSub

from shared.core.config import settings
from shared.core.logger import get_logger
from shared.core.exceptions import TradingPlatformError

logger = get_logger(__name__)


class RedisPubSubManager:
    """
    Manages Redis Pub/Sub for broadcasting WebSocket messages across multiple server instances
    
    Architecture:
    - Multiple FastAPI instances can run behind a load balancer
    - When one instance needs to broadcast a message, it publishes to Redis
    - All instances subscribe to Redis and forward messages to their connected WebSocket clients
    - This enables horizontal scaling without losing real-time updates
    
    Usage:
        manager = RedisPubSubManager()
        await manager.connect()
        
        # Subscribe to channel
        await manager.subscribe("market_updates", callback=handle_market_update)
        
        # Publish message
        await manager.publish("market_updates", {"symbol": "005930", "price": 75000})
        
        # Cleanup
        await manager.disconnect()
    """
    
    def __init__(
        self,
        redis_url: Optional[str] = None,
        prefix: str = "trading:"
    ):
        """
        Initialize Redis Pub/Sub manager
        
        Args:
            redis_url: Redis connection URL (default from settings)
            prefix: Channel name prefix for namespace isolation
        """
        self.redis_url = redis_url or getattr(settings, 'redis_url', 'redis://localhost:6379')
        self.prefix = prefix
        
        self.redis_client: Optional[Redis] = None
        self.pubsub: Optional[PubSub] = None
        
        # Callbacks: {channel: [callback_function, ...]}
        self.callbacks: Dict[str, list[Callable]] = {}
        
        # Subscribed channels
        self.subscribed_channels: Set[str] = set()
        
        # Background task for listening
        self.listener_task: Optional[asyncio.Task] = None
        
        self._is_connected = False
    
    @property
    def is_connected(self) -> bool:
        """Check if manager is connected to Redis"""
        return self._is_connected
    
    async def connect(self) -> None:
        """
        Connect to Redis and start Pub/Sub listener
        
        Raises:
            TradingPlatformError: If connection fails
        """
        if self._is_connected:
            logger.warning("RedisPubSubManager already connected")
            return
        
        try:
            # Create Redis client
            self.redis_client = await aioredis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True
            )
            
            # Create pubsub instance
            self.pubsub = self.redis_client.pubsub()
            
            # Test connection
            await self.redis_client.ping()
            
            self._is_connected = True
            
            logger.info(
                "Redis Pub/Sub connected",
                redis_url=self.redis_url,
                prefix=self.prefix
            )
        
        except Exception as e:
            logger.error(f"Failed to connect to Redis Pub/Sub: {e}")
            raise TradingPlatformError(f"Redis Pub/Sub connection failed: {e}", "REDIS_CONNECTION_ERROR")
    
    async def disconnect(self) -> None:
        """Disconnect from Redis and cleanup resources"""
        if not self._is_connected:
            return
        
        try:
            # Stop listener task
            if self.listener_task and not self.listener_task.done():
                self.listener_task.cancel()
                try:
                    await self.listener_task
                except asyncio.CancelledError:
                    pass
            
            # Unsubscribe from all channels
            if self.pubsub:
                await self.pubsub.unsubscribe()
                await self.pubsub.close()
            
            # Close Redis connection
            if self.redis_client:
                await self.redis_client.close()
            
            self._is_connected = False
            self.subscribed_channels.clear()
            
            logger.info("Redis Pub/Sub disconnected")
        
        except Exception as e:
            logger.error(f"Error during Redis Pub/Sub disconnection: {e}")
    
    def _get_channel_name(self, channel: str) -> str:
        """Get full channel name with prefix"""
        return f"{self.prefix}{channel}"
    
    async def subscribe(
        self,
        channel: str,
        callback: Callable[[str, Dict[str, Any]], None]
    ) -> None:
        """
        Subscribe to a channel with callback
        
        Args:
            channel: Channel name (will be prefixed)
            callback: Async function to call when message received
                     Signature: async def callback(channel: str, message: dict)
        
        Example:
            async def handle_market_update(channel: str, message: dict):
                print(f"Received on {channel}: {message}")
            
            await manager.subscribe("market_updates", handle_market_update)
        """
        if not self._is_connected:
            raise TradingPlatformError("Not connected to Redis. Call connect() first.", "REDIS_NOT_CONNECTED")
        
        full_channel = self._get_channel_name(channel)
        
        # Store callback (append to list, supports multiple subscribers per channel)
        if full_channel not in self.callbacks:
            self.callbacks[full_channel] = []
        self.callbacks[full_channel].append(callback)
        
        # Subscribe to Redis channel (only if not already subscribed)
        if full_channel not in self.subscribed_channels:
            await self.pubsub.subscribe(full_channel)
            self.subscribed_channels.add(full_channel)
        
        # Start listener if not already running
        if self.listener_task is None or self.listener_task.done():
            self.listener_task = asyncio.create_task(self._listen())
        
        logger.info(f"Subscribed to channel: {full_channel}")
    
    async def unsubscribe(self, channel: str, callback: Callable = None) -> None:
        """
        Unsubscribe from a channel. If callback is provided, only remove that
        specific callback; otherwise remove all callbacks and unsubscribe.
        
        Args:
            channel: Channel name to unsubscribe from
            callback: Optional specific callback to remove
        """
        if not self._is_connected:
            return
        
        full_channel = self._get_channel_name(channel)
        
        if full_channel not in self.subscribed_channels:
            return
        
        if callback is not None and full_channel in self.callbacks:
            try:
                self.callbacks[full_channel].remove(callback)
            except ValueError:
                pass
            # Only fully unsubscribe if no callbacks remain
            if not self.callbacks[full_channel]:
                self.callbacks.pop(full_channel, None)
                await self.pubsub.unsubscribe(full_channel)
                self.subscribed_channels.discard(full_channel)
                logger.info(f"Unsubscribed from channel: {full_channel} (no callbacks left)")
            else:
                logger.info(f"Removed callback from channel: {full_channel} ({len(self.callbacks[full_channel])} remaining)")
        else:
            await self.pubsub.unsubscribe(full_channel)
            self.subscribed_channels.discard(full_channel)
            self.callbacks.pop(full_channel, None)
            logger.info(f"Unsubscribed from channel: {full_channel}")
    
    async def publish(
        self,
        channel: str,
        message: Dict[str, Any]
    ) -> int:
        """
        Publish message to a channel
        
        Args:
            channel: Channel name (will be prefixed)
            message: Message dict to publish (will be JSON serialized)
        
        Returns:
            Number of subscribers that received the message
        
        Example:
            await manager.publish("market_updates", {
                "symbol": "005930",
                "price": 75000,
                "timestamp": "2024-02-04T15:30:00"
            })
        """
        if not self._is_connected:
            try:
                await self.connect()
            except Exception:
                raise TradingPlatformError("Not connected to Redis. Call connect() first.", "REDIS_NOT_CONNECTED")
        
        full_channel = self._get_channel_name(channel)
        
        try:
            # Serialize message to JSON
            message_json = json.dumps(message)
            
            # Publish to Redis
            subscribers_count = await self.redis_client.publish(full_channel, message_json)
            
            logger.debug(
                f"Published to {full_channel}",
                subscribers=subscribers_count,
                message_size=len(message_json)
            )
            
            return subscribers_count
        
        except Exception as e:
            logger.error(f"Failed to publish message to {full_channel}: {e}")
            raise TradingPlatformError(f"Publish failed: {e}", "REDIS_PUBLISH_ERROR")
    
    async def _listen(self) -> None:
        """
        Background task that listens for messages on subscribed channels
        
        This runs continuously and dispatches messages to registered callbacks.
        """
        logger.info("Redis Pub/Sub listener started")
        
        try:
            async for message in self.pubsub.listen():
                if message["type"] == "message":
                    channel = message["channel"]
                    data = message["data"]
                    
                    # Find callbacks for this channel
                    callbacks = self.callbacks.get(channel, [])
                    
                    if callbacks:
                        try:
                            # Deserialize JSON message once
                            message_dict = json.loads(data) if isinstance(data, str) else data
                        except json.JSONDecodeError as e:
                            logger.error(f"Invalid JSON in message from {channel}: {e}")
                            continue
                        
                        for cb in callbacks:
                            try:
                                await cb(channel, message_dict)
                            except Exception as e:
                                logger.error(
                                    f"Error in callback for channel {channel}: {e}",
                                    exc_info=True
                                )
                    else:
                        logger.warning(f"No callback registered for channel: {channel}")
        
        except asyncio.CancelledError:
            logger.info("Redis Pub/Sub listener cancelled")
            raise
        
        except Exception as e:
            logger.error(f"Redis Pub/Sub listener error: {e}", exc_info=True)
            # Attempt reconnection
            await self._reconnect()
    
    async def _reconnect(self) -> None:
        """Attempt to reconnect to Redis after connection loss"""
        logger.warning("Attempting to reconnect to Redis Pub/Sub...")
        
        max_retries = 5
        retry_delay = 2  # seconds
        
        # Save subscriptions before disconnect clears them
        saved_channels = set(self.subscribed_channels)
        saved_callbacks = dict(self.callbacks)
        
        for attempt in range(1, max_retries + 1):
            try:
                await self.disconnect()
                await asyncio.sleep(retry_delay)
                await self.connect()
                
                # Re-subscribe to all previously active channels
                for channel in saved_channels:
                    cbs = saved_callbacks.get(channel, [])
                    for cb in cbs:
                        await self.subscribe(channel.replace(self.prefix, ""), cb)
                
                logger.info("Redis Pub/Sub reconnected successfully")
                return
            
            except Exception as e:
                logger.error(f"Reconnection attempt {attempt}/{max_retries} failed: {e}")
                if attempt < max_retries:
                    await asyncio.sleep(retry_delay * attempt)
        
        logger.critical("Failed to reconnect to Redis Pub/Sub after max retries")


# ============================================================================
# SINGLETON INSTANCE
# ============================================================================

_pubsub_manager: Optional[RedisPubSubManager] = None


def get_pubsub_manager() -> RedisPubSubManager:
    """
    Get singleton Redis Pub/Sub manager instance
    
    Returns:
        RedisPubSubManager instance
    """
    global _pubsub_manager
    
    if _pubsub_manager is None:
        _pubsub_manager = RedisPubSubManager()
    
    return _pubsub_manager


async def startup_pubsub():
    """Initialize and connect Redis Pub/Sub on application startup"""
    manager = get_pubsub_manager()
    await manager.connect()
    logger.info("Redis Pub/Sub startup complete")


async def shutdown_pubsub():
    """Disconnect Redis Pub/Sub on application shutdown"""
    manager = get_pubsub_manager()
    await manager.disconnect()
    logger.info("Redis Pub/Sub shutdown complete")
