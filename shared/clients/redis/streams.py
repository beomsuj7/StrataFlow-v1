"""
Redis Streams Manager
Message streaming with Consumer Groups for durability
"""

from enum import Enum
from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json

from redis.asyncio import Redis
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class StreamMessageStatus(str, Enum):
    """Stream message processing status"""
    
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class StreamMessage:
    """Stream message"""
    
    # Message ID (Redis generated timestamp-sequence)
    message_id: str
    
    # Message data
    data: Dict[str, Any]
    
    # Stream name
    stream: str
    
    # Consumer group
    consumer_group: Optional[str] = None
    
    # Consumer name
    consumer: Optional[str] = None
    
    # Delivery count
    delivery_count: int = 0
    
    # Status
    status: StreamMessageStatus = StreamMessageStatus.PENDING
    
    # Timestamp
    timestamp: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, str]:
        """Convert to Redis stream entry format"""
        result = {
            "data": json.dumps(self.data),
            "status": self.status.value,
        }
        
        if self.consumer_group:
            result["consumer_group"] = self.consumer_group
        if self.consumer:
            result["consumer"] = self.consumer
        if self.timestamp:
            result["timestamp"] = self.timestamp.isoformat()
        
        return result
    
    @classmethod
    def from_redis_entry(
        cls,
        message_id: str,
        data: Dict[bytes, bytes],
        stream: str,
    ) -> "StreamMessage":
        """Create from Redis stream entry"""
        # Decode bytes to strings
        decoded_data = {
            k.decode() if isinstance(k, bytes) else k: 
            v.decode() if isinstance(v, bytes) else v
            for k, v in data.items()
        }
        
        # Parse data field
        message_data = json.loads(decoded_data.get("data", "{}"))
        
        # Parse timestamp
        timestamp = None
        if "timestamp" in decoded_data:
            timestamp = datetime.fromisoformat(decoded_data["timestamp"])
        
        return cls(
            message_id=message_id,
            data=message_data,
            stream=stream,
            consumer_group=decoded_data.get("consumer_group"),
            consumer=decoded_data.get("consumer"),
            status=StreamMessageStatus(decoded_data.get("status", "pending")),
            timestamp=timestamp,
        )


@dataclass
class ConsumerGroupInfo:
    """Consumer group information"""
    
    name: str
    consumers: int
    pending: int
    last_delivered_id: str


@dataclass
class StreamInfo:
    """Stream information"""
    
    name: str
    length: int
    first_entry_id: Optional[str] = None
    last_entry_id: Optional[str] = None
    groups: List[ConsumerGroupInfo] = field(default_factory=list)


class RedisStreamsManager:
    """Redis Streams manager with Consumer Groups"""
    
    def __init__(self, redis_client: Redis):
        self.redis = redis_client
    
    async def create_stream(
        self,
        stream: str,
        maxlen: Optional[int] = None,
    ) -> bool:
        """
        Create a stream (streams are created automatically on first write)
        
        Args:
            stream: Stream name
            maxlen: Maximum length (optional, for capped streams)
            
        Returns:
            True if created successfully
        """
        try:
            # Add a dummy message to create stream
            message_id = await self.add_message(
                stream,
                {"_init": "true"},
                maxlen=maxlen,
            )
            
            if message_id:
                logger.info(f"Stream created: {stream}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to create stream {stream}: {e}")
            return False
    
    async def add_message(
        self,
        stream: str,
        data: Dict[str, Any],
        message_id: str = "*",
        maxlen: Optional[int] = None,
    ) -> Optional[str]:
        """
        Add message to stream
        
        Args:
            stream: Stream name
            data: Message data
            message_id: Message ID ("*" for auto-generated)
            maxlen: Maximum stream length (approximate)
            
        Returns:
            Generated message ID
        """
        try:
            # Create StreamMessage
            message = StreamMessage(
                message_id=message_id,
                data=data,
                stream=stream,
                timestamp=datetime.now(KST),
            )
            
            # Add to stream
            if maxlen:
                message_id = await self.redis.xadd(
                    stream,
                    message.to_dict(),
                    id=message_id,
                    maxlen=maxlen,
                    approximate=True,
                )
            else:
                message_id = await self.redis.xadd(
                    stream,
                    message.to_dict(),
                    id=message_id,
                )
            
            logger.debug(f"Message added to {stream}: {message_id}")
            return message_id
            
        except Exception as e:
            logger.error(f"Failed to add message to {stream}: {e}")
            return None
    
    async def create_consumer_group(
        self,
        stream: str,
        group: str,
        start_id: str = "$",
        mkstream: bool = True,
    ) -> bool:
        """
        Create consumer group
        
        Args:
            stream: Stream name
            group: Consumer group name
            start_id: Starting message ID ("0" for beginning, "$" for new messages)
            mkstream: Create stream if it doesn't exist
            
        Returns:
            True if created successfully
        """
        try:
            await self.redis.xgroup_create(
                stream,
                group,
                id=start_id,
                mkstream=mkstream,
            )
            
            logger.info(f"Consumer group created: {group} on {stream}")
            return True
            
        except Exception as e:
            # Group may already exist
            if "BUSYGROUP" in str(e):
                logger.debug(f"Consumer group {group} already exists")
                return True
            
            logger.error(f"Failed to create consumer group {group}: {e}")
            return False
    
    async def read_messages(
        self,
        stream: str,
        count: int = 10,
        start_id: str = "0",
    ) -> List[StreamMessage]:
        """
        Read messages from stream
        
        Args:
            stream: Stream name
            count: Maximum number of messages
            start_id: Starting message ID
            
        Returns:
            List of messages
        """
        try:
            # Read from stream
            results = await self.redis.xread(
                {stream: start_id},
                count=count,
            )
            
            messages = []
            for stream_name, stream_messages in results:
                for message_id, data in stream_messages:
                    message = StreamMessage.from_redis_entry(
                        message_id.decode() if isinstance(message_id, bytes) else message_id,
                        data,
                        stream_name.decode() if isinstance(stream_name, bytes) else stream_name,
                    )
                    messages.append(message)
            
            return messages
            
        except Exception as e:
            logger.error(f"Failed to read messages from {stream}: {e}")
            return []
    
    async def read_group_messages(
        self,
        stream: str,
        group: str,
        consumer: str,
        count: int = 10,
        block: Optional[int] = None,
    ) -> List[StreamMessage]:
        """
        Read messages from stream using consumer group
        
        Args:
            stream: Stream name
            group: Consumer group name
            consumer: Consumer name
            count: Maximum number of messages
            block: Block for N milliseconds (None for non-blocking)
            
        Returns:
            List of messages
        """
        try:
            # Read from stream with consumer group
            results = await self.redis.xreadgroup(
                group,
                consumer,
                {stream: ">"},
                count=count,
                block=block,
            )
            
            messages = []
            if results:
                for stream_name, stream_messages in results:
                    for message_id, data in stream_messages:
                        message = StreamMessage.from_redis_entry(
                            message_id.decode() if isinstance(message_id, bytes) else message_id,
                            data,
                            stream_name.decode() if isinstance(stream_name, bytes) else stream_name,
                        )
                        message.consumer_group = group
                        message.consumer = consumer
                        messages.append(message)
            
            return messages
            
        except Exception as e:
            logger.error(f"Failed to read group messages from {stream}: {e}")
            return []
    
    async def acknowledge_message(
        self,
        stream: str,
        group: str,
        message_id: str,
    ) -> bool:
        """
        Acknowledge message processing
        
        Args:
            stream: Stream name
            group: Consumer group name
            message_id: Message ID
            
        Returns:
            True if acknowledged
        """
        try:
            result = await self.redis.xack(stream, group, message_id)
            
            if result > 0:
                logger.debug(f"Message acknowledged: {message_id}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to acknowledge message {message_id}: {e}")
            return False
    
    async def get_pending_messages(
        self,
        stream: str,
        group: str,
        start: str = "-",
        end: str = "+",
        count: int = 10,
    ) -> List[Tuple[str, str, int, int]]:
        """
        Get pending messages (not acknowledged)
        
        Args:
            stream: Stream name
            group: Consumer group name
            start: Start ID ("-" for beginning)
            end: End ID ("+" for end)
            count: Maximum number of messages
            
        Returns:
            List of (message_id, consumer, idle_time, delivery_count)
        """
        try:
            results = await self.redis.xpending_range(
                stream,
                group,
                start,
                end,
                count,
            )
            
            pending = []
            for result in results:
                message_id = result["message_id"].decode() if isinstance(result["message_id"], bytes) else result["message_id"]
                consumer = result["consumer"].decode() if isinstance(result["consumer"], bytes) else result["consumer"]
                idle_time = result["time_since_delivered"]
                delivery_count = result["times_delivered"]
                
                pending.append((message_id, consumer, idle_time, delivery_count))
            
            return pending
            
        except Exception as e:
            logger.error(f"Failed to get pending messages: {e}")
            return []
    
    async def claim_pending_messages(
        self,
        stream: str,
        group: str,
        consumer: str,
        min_idle_time: int,
        message_ids: List[str],
    ) -> List[StreamMessage]:
        """
        Claim pending messages from another consumer
        
        Args:
            stream: Stream name
            group: Consumer group name
            consumer: New consumer name
            min_idle_time: Minimum idle time in milliseconds
            message_ids: List of message IDs to claim
            
        Returns:
            List of claimed messages
        """
        try:
            results = await self.redis.xclaim(
                stream,
                group,
                consumer,
                min_idle_time,
                message_ids,
            )
            
            messages = []
            for message_id, data in results:
                message = StreamMessage.from_redis_entry(
                    message_id.decode() if isinstance(message_id, bytes) else message_id,
                    data,
                    stream,
                )
                message.consumer_group = group
                message.consumer = consumer
                messages.append(message)
            
            logger.info(f"Claimed {len(messages)} messages for {consumer}")
            return messages
            
        except Exception as e:
            logger.error(f"Failed to claim messages: {e}")
            return []
    
    async def trim_stream(
        self,
        stream: str,
        maxlen: int,
        approximate: bool = True,
    ) -> int:
        """
        Trim stream to maximum length
        
        Args:
            stream: Stream name
            maxlen: Maximum length
            approximate: Use approximate trimming (faster)
            
        Returns:
            Number of messages deleted
        """
        try:
            result = await self.redis.xtrim(
                stream,
                maxlen=maxlen,
                approximate=approximate,
            )
            
            logger.info(f"Stream {stream} trimmed: {result} messages deleted")
            return result
            
        except Exception as e:
            logger.error(f"Failed to trim stream {stream}: {e}")
            return 0
    
    async def delete_message(
        self,
        stream: str,
        message_id: str,
    ) -> bool:
        """
        Delete specific message from stream
        
        Args:
            stream: Stream name
            message_id: Message ID
            
        Returns:
            True if deleted
        """
        try:
            result = await self.redis.xdel(stream, message_id)
            
            if result > 0:
                logger.debug(f"Message deleted: {message_id}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete message {message_id}: {e}")
            return False
    
    async def get_stream_info(self, stream: str) -> Optional[StreamInfo]:
        """
        Get stream information
        
        Args:
            stream: Stream name
            
        Returns:
            Stream information
        """
        try:
            info = await self.redis.xinfo_stream(stream)
            
            # Parse info
            stream_info = StreamInfo(
                name=stream,
                length=info.get("length", 0),
                first_entry_id=info.get("first-entry"),
                last_entry_id=info.get("last-entry"),
            )
            
            # Get consumer groups
            try:
                groups = await self.redis.xinfo_groups(stream)
                for group in groups:
                    group_info = ConsumerGroupInfo(
                        name=group["name"].decode() if isinstance(group["name"], bytes) else group["name"],
                        consumers=group["consumers"],
                        pending=group["pending"],
                        last_delivered_id=group["last-delivered-id"].decode() if isinstance(group["last-delivered-id"], bytes) else group["last-delivered-id"],
                    )
                    stream_info.groups.append(group_info)
            except Exception as exc:
                logger.debug("Could not fetch consumer groups for stream %s: %s", stream, exc)
            
            return stream_info
            
        except Exception as e:
            logger.error(f"Failed to get stream info for {stream}: {e}")
            return None
    
    async def delete_consumer_group(
        self,
        stream: str,
        group: str,
    ) -> bool:
        """
        Delete consumer group
        
        Args:
            stream: Stream name
            group: Consumer group name
            
        Returns:
            True if deleted
        """
        try:
            result = await self.redis.xgroup_destroy(stream, group)
            
            if result:
                logger.info(f"Consumer group deleted: {group}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete consumer group {group}: {e}")
            return False
    
    async def delete_stream(self, stream: str) -> bool:
        """
        Delete entire stream
        
        Args:
            stream: Stream name
            
        Returns:
            True if deleted
        """
        try:
            result = await self.redis.delete(stream)
            
            if result > 0:
                logger.info(f"Stream deleted: {stream}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete stream {stream}: {e}")
            return False


# ========================================
# Predefined Stream Configurations
# ========================================

class PredefinedStreams:
    """Predefined stream names for common use cases"""
    
    # Market data streams
    TICK_DATA = "stream:market_data:tick"
    ORDERBOOK = "stream:market_data:orderbook"
    TRADES = "stream:market_data:trades"
    
    # Trading signal streams
    BUY_SIGNALS = "stream:signals:buy"
    SELL_SIGNALS = "stream:signals:sell"
    
    # Order update streams
    ORDER_UPDATES = "stream:orders:updates"
    ORDER_FILLS = "stream:orders:fills"
    
    # System event streams
    SYSTEM_EVENTS = "stream:system:events"
    ERROR_LOGS = "stream:system:errors"
    
    # Default consumer groups
    DEFAULT_GROUP = "default-group"
    BACKTEST_GROUP = "backtest-group"
    LIVE_TRADING_GROUP = "live-trading-group"


def create_streams_manager(redis_client: Redis) -> RedisStreamsManager:
    """
    Factory function to create streams manager
    
    Args:
        redis_client: Redis async client
        
    Returns:
        RedisStreamsManager instance
    """
    return RedisStreamsManager(redis_client)
