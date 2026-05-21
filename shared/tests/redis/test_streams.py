"""
Tests for Redis Streams Manager
"""

import pytest
import json
from datetime import datetime
from unittest.mock import AsyncMock, Mock
from redis.asyncio import Redis

from shared.clients.redis.streams import (
    StreamMessageStatus,
    StreamMessage,
    ConsumerGroupInfo,
    StreamInfo,
    RedisStreamsManager,
    PredefinedStreams,
    create_streams_manager,
)


# ========================================
# Fixtures
# ========================================

@pytest.fixture
def mock_redis():
    """Mock Redis client"""
    redis = AsyncMock(spec=Redis)
    redis.xadd = AsyncMock(return_value=b"1705300000000-0")
    redis.xread = AsyncMock(return_value=[])
    redis.xreadgroup = AsyncMock(return_value=[])
    redis.xgroup_create = AsyncMock(return_value=True)
    redis.xack = AsyncMock(return_value=1)
    redis.xpending_range = AsyncMock(return_value=[])
    redis.xclaim = AsyncMock(return_value=[])
    redis.xtrim = AsyncMock(return_value=10)
    redis.xdel = AsyncMock(return_value=1)
    redis.xinfo_stream = AsyncMock(return_value={})
    redis.xinfo_groups = AsyncMock(return_value=[])
    redis.xgroup_destroy = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=1)
    return redis


@pytest.fixture
def streams_manager(mock_redis):
    """RedisStreamsManager instance"""
    return RedisStreamsManager(mock_redis)


# ========================================
# StreamMessageStatus Tests
# ========================================

def test_stream_message_status_enum():
    """StreamMessageStatus enum values"""
    assert StreamMessageStatus.PENDING.value == "pending"
    assert StreamMessageStatus.PROCESSING.value == "processing"
    assert StreamMessageStatus.COMPLETED.value == "completed"
    assert StreamMessageStatus.FAILED.value == "failed"


# ========================================
# StreamMessage Tests
# ========================================

def test_stream_message_initialization():
    """StreamMessage initialization"""
    message = StreamMessage(
        message_id="1705300000000-0",
        data={"price": 50000, "volume": 100},
        stream="tick_data",
    )
    
    assert message.message_id == "1705300000000-0"
    assert message.data["price"] == 50000
    assert message.stream == "tick_data"
    assert message.status == StreamMessageStatus.PENDING


def test_stream_message_to_dict():
    """StreamMessage to_dict conversion"""
    message = StreamMessage(
        message_id="1705300000000-0",
        data={"price": 50000},
        stream="test",
        consumer_group="group1",
        consumer="consumer1",
        timestamp=datetime(2024, 1, 15, 10, 0, 0),
    )
    
    result = message.to_dict()
    
    assert "data" in result
    assert "status" in result
    assert "consumer_group" in result
    assert result["consumer_group"] == "group1"


def test_stream_message_from_redis_entry():
    """StreamMessage from_redis_entry"""
    redis_data = {
        b"data": b'{"price": 50000}',
        b"status": b"pending",
        b"timestamp": b"2024-01-15T10:00:00",
    }
    
    message = StreamMessage.from_redis_entry(
        "1705300000000-0",
        redis_data,
        "test_stream",
    )
    
    assert message.message_id == "1705300000000-0"
    assert message.data["price"] == 50000
    assert message.stream == "test_stream"


# ========================================
# RedisStreamsManager Tests
# ========================================

@pytest.mark.asyncio
async def test_streams_manager_initialization(mock_redis):
    """RedisStreamsManager initialization"""
    manager = RedisStreamsManager(mock_redis)
    
    assert manager.redis == mock_redis


@pytest.mark.asyncio
async def test_create_stream_success(streams_manager, mock_redis):
    """Create stream successfully"""
    mock_redis.xadd.return_value = b"1705300000000-0"
    
    result = await streams_manager.create_stream("test_stream")
    
    assert result is True
    assert mock_redis.xadd.called


@pytest.mark.asyncio
async def test_create_stream_with_maxlen(streams_manager, mock_redis):
    """Create stream with maximum length"""
    mock_redis.xadd.return_value = b"1705300000000-0"
    
    result = await streams_manager.create_stream("test_stream", maxlen=1000)
    
    assert result is True


@pytest.mark.asyncio
async def test_add_message_success(streams_manager, mock_redis):
    """Add message to stream"""
    mock_redis.xadd.return_value = b"1705300000000-0"
    
    message_id = await streams_manager.add_message(
        "test_stream",
        {"price": 50000, "volume": 100},
    )
    
    assert message_id == b"1705300000000-0"


@pytest.mark.asyncio
async def test_add_message_with_maxlen(streams_manager, mock_redis):
    """Add message with maxlen"""
    mock_redis.xadd.return_value = b"1705300000000-0"
    
    message_id = await streams_manager.add_message(
        "test_stream",
        {"price": 50000},
        maxlen=1000,
    )
    
    assert message_id is not None


@pytest.mark.asyncio
async def test_add_message_exception(streams_manager, mock_redis):
    """Add message with exception"""
    mock_redis.xadd.side_effect = Exception("XADD failed")
    
    message_id = await streams_manager.add_message("test", {})
    
    assert message_id is None


@pytest.mark.asyncio
async def test_create_consumer_group_success(streams_manager, mock_redis):
    """Create consumer group"""
    result = await streams_manager.create_consumer_group(
        "test_stream",
        "test_group",
    )
    
    assert result is True
    assert mock_redis.xgroup_create.called


@pytest.mark.asyncio
async def test_create_consumer_group_already_exists(streams_manager, mock_redis):
    """Create consumer group that already exists"""
    mock_redis.xgroup_create.side_effect = Exception("BUSYGROUP")
    
    result = await streams_manager.create_consumer_group("test", "group")
    
    assert result is True


@pytest.mark.asyncio
async def test_read_messages_success(streams_manager, mock_redis):
    """Read messages from stream"""
    mock_redis.xread.return_value = [
        (b"test_stream", [
            (b"1705300000000-0", {b"data": b'{"price": 50000}', b"status": b"pending"}),
        ])
    ]
    
    messages = await streams_manager.read_messages("test_stream", count=10)
    
    assert len(messages) == 1
    assert messages[0].data["price"] == 50000


@pytest.mark.asyncio
async def test_read_messages_empty(streams_manager, mock_redis):
    """Read messages from empty stream"""
    mock_redis.xread.return_value = []
    
    messages = await streams_manager.read_messages("test_stream")
    
    assert len(messages) == 0


@pytest.mark.asyncio
async def test_read_group_messages_success(streams_manager, mock_redis):
    """Read messages using consumer group"""
    mock_redis.xreadgroup.return_value = [
        (b"test_stream", [
            (b"1705300000000-0", {b"data": b'{"price": 50000}', b"status": b"pending"}),
        ])
    ]
    
    messages = await streams_manager.read_group_messages(
        "test_stream",
        "test_group",
        "consumer1",
        count=10,
    )
    
    assert len(messages) == 1
    assert messages[0].consumer_group == "test_group"
    assert messages[0].consumer == "consumer1"


@pytest.mark.asyncio
async def test_read_group_messages_with_block(streams_manager, mock_redis):
    """Read messages with blocking"""
    mock_redis.xreadgroup.return_value = []
    
    messages = await streams_manager.read_group_messages(
        "test_stream",
        "group",
        "consumer",
        count=10,
        block=5000,
    )
    
    assert len(messages) == 0


@pytest.mark.asyncio
async def test_acknowledge_message_success(streams_manager, mock_redis):
    """Acknowledge message"""
    mock_redis.xack.return_value = 1
    
    result = await streams_manager.acknowledge_message(
        "test_stream",
        "test_group",
        "1705300000000-0",
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_acknowledge_message_failure(streams_manager, mock_redis):
    """Acknowledge message failure"""
    mock_redis.xack.return_value = 0
    
    result = await streams_manager.acknowledge_message(
        "test_stream",
        "test_group",
        "1705300000000-0",
    )
    
    assert result is False


@pytest.mark.asyncio
async def test_get_pending_messages(streams_manager, mock_redis):
    """Get pending messages"""
    mock_redis.xpending_range.return_value = [
        {
            "message_id": b"1705300000000-0",
            "consumer": b"consumer1",
            "time_since_delivered": 5000,
            "times_delivered": 1,
        }
    ]
    
    pending = await streams_manager.get_pending_messages(
        "test_stream",
        "test_group",
    )
    
    assert len(pending) == 1
    assert pending[0][0] == "1705300000000-0"
    assert pending[0][3] == 1  # delivery_count


@pytest.mark.asyncio
async def test_claim_pending_messages(streams_manager, mock_redis):
    """Claim pending messages"""
    mock_redis.xclaim.return_value = [
        (b"1705300000000-0", {b"data": b'{"price": 50000}', b"status": b"pending"}),
    ]
    
    messages = await streams_manager.claim_pending_messages(
        "test_stream",
        "test_group",
        "consumer2",
        60000,
        ["1705300000000-0"],
    )
    
    assert len(messages) == 1
    assert messages[0].consumer == "consumer2"


@pytest.mark.asyncio
async def test_trim_stream(streams_manager, mock_redis):
    """Trim stream to maximum length"""
    mock_redis.xtrim.return_value = 15
    
    deleted = await streams_manager.trim_stream("test_stream", maxlen=1000)
    
    assert deleted == 15


@pytest.mark.asyncio
async def test_delete_message(streams_manager, mock_redis):
    """Delete specific message"""
    mock_redis.xdel.return_value = 1
    
    result = await streams_manager.delete_message(
        "test_stream",
        "1705300000000-0",
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_get_stream_info(streams_manager, mock_redis):
    """Get stream information"""
    mock_redis.xinfo_stream.return_value = {
        "length": 100,
        "first-entry": b"1705300000000-0",
        "last-entry": b"1705300100000-0",
    }
    
    mock_redis.xinfo_groups.return_value = [
        {
            "name": b"test_group",
            "consumers": 2,
            "pending": 5,
            "last-delivered-id": b"1705300050000-0",
        }
    ]
    
    info = await streams_manager.get_stream_info("test_stream")
    
    assert info is not None
    assert info.length == 100
    assert len(info.groups) == 1
    assert info.groups[0].name == "test_group"


@pytest.mark.asyncio
async def test_delete_consumer_group(streams_manager, mock_redis):
    """Delete consumer group"""
    mock_redis.xgroup_destroy.return_value = True
    
    result = await streams_manager.delete_consumer_group(
        "test_stream",
        "test_group",
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_delete_stream(streams_manager, mock_redis):
    """Delete entire stream"""
    mock_redis.delete.return_value = 1
    
    result = await streams_manager.delete_stream("test_stream")
    
    assert result is True


# ========================================
# Predefined Streams Tests
# ========================================

def test_predefined_streams():
    """Predefined stream names"""
    assert PredefinedStreams.TICK_DATA == "stream:market_data:tick"
    assert PredefinedStreams.BUY_SIGNALS == "stream:signals:buy"
    assert PredefinedStreams.ORDER_UPDATES == "stream:orders:updates"
    assert PredefinedStreams.SYSTEM_EVENTS == "stream:system:events"


def test_predefined_consumer_groups():
    """Predefined consumer group names"""
    assert PredefinedStreams.DEFAULT_GROUP == "default-group"
    assert PredefinedStreams.BACKTEST_GROUP == "backtest-group"
    assert PredefinedStreams.LIVE_TRADING_GROUP == "live-trading-group"


# ========================================
# Factory Tests
# ========================================

def test_create_streams_manager(mock_redis):
    """Factory function test"""
    manager = create_streams_manager(mock_redis)
    
    assert isinstance(manager, RedisStreamsManager)
    assert manager.redis == mock_redis


# ========================================
# Integration Tests
# ========================================

@pytest.mark.asyncio
async def test_full_stream_lifecycle(streams_manager, mock_redis):
    """Full stream lifecycle"""
    # Create stream
    mock_redis.xadd.return_value = b"1705300000000-0"
    result = await streams_manager.create_stream("test_stream")
    assert result is True
    
    # Create consumer group
    result = await streams_manager.create_consumer_group(
        "test_stream",
        "test_group",
    )
    assert result is True
    
    # Add message
    message_id = await streams_manager.add_message(
        "test_stream",
        {"price": 50000},
    )
    assert message_id is not None
    
    # Read with consumer group
    mock_redis.xreadgroup.return_value = [
        (b"test_stream", [
            (b"1705300000000-0", {b"data": b'{"price": 50000}', b"status": b"pending"}),
        ])
    ]
    messages = await streams_manager.read_group_messages(
        "test_stream",
        "test_group",
        "consumer1",
    )
    assert len(messages) == 1
    
    # Acknowledge
    mock_redis.xack.return_value = 1
    result = await streams_manager.acknowledge_message(
        "test_stream",
        "test_group",
        message_id,
    )
    assert result is True


@pytest.mark.asyncio
async def test_consumer_group_message_flow(streams_manager, mock_redis):
    """Consumer group message flow"""
    stream = "test_stream"
    group = "test_group"
    
    # Create group
    await streams_manager.create_consumer_group(stream, group)
    
    # Add multiple messages
    mock_redis.xadd.return_value = b"1705300000000-0"
    await streams_manager.add_message(stream, {"msg": 1})
    
    mock_redis.xadd.return_value = b"1705300000001-0"
    await streams_manager.add_message(stream, {"msg": 2})
    
    # Read messages
    mock_redis.xreadgroup.return_value = [
        (b"test_stream", [
            (b"1705300000000-0", {b"data": b'{"msg": 1}', b"status": b"pending"}),
            (b"1705300000001-0", {b"data": b'{"msg": 2}', b"status": b"pending"}),
        ])
    ]
    
    messages = await streams_manager.read_group_messages(
        stream,
        group,
        "consumer1",
        count=10,
    )
    
    assert len(messages) == 2


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_read_messages_exception(streams_manager, mock_redis):
    """Read messages with exception"""
    mock_redis.xread.side_effect = Exception("XREAD failed")
    
    messages = await streams_manager.read_messages("test_stream")
    
    assert len(messages) == 0


@pytest.mark.asyncio
async def test_stream_message_empty_data():
    """StreamMessage with empty data"""
    message = StreamMessage(
        message_id="1-0",
        data={},
        stream="test",
    )
    
    dict_data = message.to_dict()
    assert "data" in dict_data


@pytest.mark.asyncio
async def test_claim_no_messages(streams_manager, mock_redis):
    """Claim when no messages available"""
    mock_redis.xclaim.return_value = []
    
    messages = await streams_manager.claim_pending_messages(
        "test_stream",
        "group",
        "consumer",
        60000,
        ["1-0"],
    )
    
    assert len(messages) == 0


@pytest.mark.asyncio
async def test_get_stream_info_no_groups(streams_manager, mock_redis):
    """Get stream info when no groups exist"""
    mock_redis.xinfo_stream.return_value = {"length": 50}
    mock_redis.xinfo_groups.side_effect = Exception("No groups")
    
    info = await streams_manager.get_stream_info("test_stream")
    
    assert info is not None
    assert len(info.groups) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
