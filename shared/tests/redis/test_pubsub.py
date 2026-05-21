"""
Tests for Redis Pub/Sub Manager with Topic Segmentation
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, Mock, patch
from redis.asyncio import Redis

from shared.clients.redis.pubsub import (
    ChannelCategory,
    ChannelPattern,
    Message,
    MessagePriority,
    RedisPubSubManager,
    SubscriptionStats,
    create_pubsub_manager,
    PredefinedChannels,
)


# ========================================
# Fixtures
# ========================================

@pytest.fixture
def mock_redis():
    """Mock Redis client"""
    redis = AsyncMock(spec=Redis)
    redis.publish = AsyncMock(return_value=1)

    # Create pubsub mock with proper async generator for listen()
    async def _empty_listen():
        """Async generator that returns immediately (no messages)."""
        return
        yield  # type: ignore[misc]  # makes this an async generator

    mock_pubsub = AsyncMock()
    mock_pubsub.listen = _empty_listen

    redis.pubsub = Mock(return_value=mock_pubsub)
    redis.pubsub_channels = AsyncMock(return_value=[])
    redis.pubsub_numsub = AsyncMock(return_value=[(b"channel", 0)])
    redis.pipeline = Mock()
    return redis


@pytest.fixture
def pubsub_manager(mock_redis):
    """RedisPubSubManager 인스턴스"""
    return RedisPubSubManager(mock_redis)


@pytest.fixture
def sample_pattern():
    """샘플 채널 패턴"""
    return ChannelPattern(
        category=ChannelCategory.MARKET_DATA,
        subtopic="tick",
        identifier="005930"
    )


# ========================================
# ChannelCategory Tests
# ========================================

def test_channel_category_enum():
    """ChannelCategory enum 값 확인"""
    assert ChannelCategory.MARKET_DATA.value == "market_data"
    assert ChannelCategory.TRADE_SIGNAL.value == "trade_signal"
    assert ChannelCategory.ORDER_UPDATE.value == "order_update"
    assert ChannelCategory.PORTFOLIO.value == "portfolio"
    assert ChannelCategory.SYSTEM.value == "system"
    assert ChannelCategory.ALERT.value == "alert"


# ========================================
# MessagePriority Tests
# ========================================

def test_message_priority_enum():
    """MessagePriority enum 값 확인"""
    assert MessagePriority.LOW.value == 0
    assert MessagePriority.NORMAL.value == 1
    assert MessagePriority.HIGH.value == 2
    assert MessagePriority.CRITICAL.value == 3


# ========================================
# ChannelPattern Tests
# ========================================

def test_channel_pattern_initialization():
    """ChannelPattern 초기화"""
    pattern = ChannelPattern(
        category=ChannelCategory.MARKET_DATA,
        subtopic="tick",
        identifier="005930"
    )
    
    assert pattern.category == ChannelCategory.MARKET_DATA
    assert pattern.subtopic == "tick"
    assert pattern.identifier == "005930"


def test_channel_pattern_to_channel_name():
    """ChannelPattern 채널 이름 생성"""
    pattern = ChannelPattern(
        category=ChannelCategory.MARKET_DATA,
        subtopic="tick",
        identifier="005930"
    )
    
    assert pattern.to_channel_name() == "market_data.tick.005930"


def test_channel_pattern_to_channel_name_no_identifier():
    """ChannelPattern 채널 이름 (식별자 없음)"""
    pattern = ChannelPattern(
        category=ChannelCategory.TRADE_SIGNAL,
        subtopic="buy"
    )
    
    assert pattern.to_channel_name() == "trade_signal.buy"


def test_channel_pattern_to_channel_name_category_only():
    """ChannelPattern 채널 이름 (카테고리만)"""
    pattern = ChannelPattern(category=ChannelCategory.SYSTEM)
    
    assert pattern.to_channel_name() == "system"


def test_channel_pattern_to_pattern():
    """ChannelPattern 패턴 매칭 문자열"""
    pattern = ChannelPattern(
        category=ChannelCategory.MARKET_DATA,
        subtopic="tick"
    )
    
    assert pattern.to_pattern() == "market_data.tick.*"


def test_channel_pattern_to_pattern_with_identifier():
    """ChannelPattern 패턴 (식별자 포함)"""
    pattern = ChannelPattern(
        category=ChannelCategory.MARKET_DATA,
        subtopic="tick",
        identifier="005930"
    )
    
    assert pattern.to_pattern() == "market_data.tick.005930"


# ========================================
# Message Tests
# ========================================

def test_message_initialization():
    """Message 초기화"""
    message = Message(
        channel="market_data.tick.005930",
        data={"price": 50000, "volume": 100},
        priority=MessagePriority.HIGH
    )
    
    assert message.channel == "market_data.tick.005930"
    assert message.data["price"] == 50000
    assert message.priority == MessagePriority.HIGH
    assert message.timestamp is not None


def test_message_to_json():
    """Message JSON 직렬화"""
    now = datetime(2024, 1, 15, 10, 30, 0)
    message = Message(
        channel="test.channel",
        data={"value": 123},
        timestamp=now,
        priority=MessagePriority.CRITICAL,
        correlation_id="corr-123"
    )
    
    json_str = message.to_json()
    
    assert "test.channel" in json_str
    assert "value" in json_str
    assert "123" in json_str
    assert "corr-123" in json_str


def test_message_from_json():
    """Message JSON 역직렬화"""
    json_str = '''
    {
        "channel": "market_data.tick.005930",
        "data": {"price": 50000},
        "timestamp": "2024-01-15T10:30:00",
        "priority": 2,
        "correlation_id": "test-id"
    }
    '''
    
    message = Message.from_json(json_str)
    
    assert message.channel == "market_data.tick.005930"
    assert message.data["price"] == 50000
    assert message.priority == MessagePriority.HIGH
    assert message.correlation_id == "test-id"


def test_message_from_json_minimal():
    """Message JSON 역직렬화 (최소 필드)"""
    json_str = '''
    {
        "channel": "test",
        "data": {},
        "timestamp": "2024-01-15T10:00:00"
    }
    '''
    
    message = Message.from_json(json_str)
    
    assert message.channel == "test"
    assert message.priority == MessagePriority.NORMAL


# ========================================
# SubscriptionStats Tests
# ========================================

def test_subscription_stats_initialization():
    """SubscriptionStats 초기화"""
    stats = SubscriptionStats(channel_pattern="market_data.tick.*")
    
    assert stats.channel_pattern == "market_data.tick.*"
    assert stats.messages_received == 0
    assert stats.messages_processed == 0
    assert stats.messages_failed == 0


def test_subscription_stats_get_success_rate():
    """SubscriptionStats 성공률 계산"""
    stats = SubscriptionStats(
        channel_pattern="test",
        messages_received=100,
        messages_processed=95,
        messages_failed=5
    )
    
    assert stats.get_success_rate() == 0.95


def test_subscription_stats_get_success_rate_no_messages():
    """SubscriptionStats 성공률 (메시지 없음)"""
    stats = SubscriptionStats(channel_pattern="test")
    
    assert stats.get_success_rate() == 0.0


# ========================================
# RedisPubSubManager Tests
# ========================================

@pytest.mark.asyncio
async def test_pubsub_manager_initialization(mock_redis):
    """RedisPubSubManager 초기화"""
    manager = RedisPubSubManager(mock_redis)
    
    assert manager.redis == mock_redis
    assert manager._subscriptions == {}
    assert manager._handlers == {}
    assert manager._stats == {}


@pytest.mark.asyncio
async def test_publish_success(pubsub_manager, mock_redis, sample_pattern):
    """메시지 발행 성공"""
    data = {"price": 50000, "volume": 100}
    
    subscribers = await pubsub_manager.publish(sample_pattern, data)
    
    assert subscribers == 1
    assert mock_redis.publish.called


@pytest.mark.asyncio
async def test_publish_with_priority(pubsub_manager, mock_redis, sample_pattern):
    """우선순위 포함 메시지 발행"""
    data = {"alert": "high_volume"}
    
    subscribers = await pubsub_manager.publish(
        sample_pattern,
        data,
        priority=MessagePriority.CRITICAL,
        correlation_id="alert-123"
    )
    
    assert subscribers == 1


@pytest.mark.asyncio
async def test_publish_exception(pubsub_manager, mock_redis, sample_pattern):
    """메시지 발행 실패"""
    mock_redis.publish.side_effect = Exception("Publish failed")
    
    subscribers = await pubsub_manager.publish(sample_pattern, {})
    
    assert subscribers == 0


@pytest.mark.asyncio
async def test_subscribe_success(pubsub_manager, sample_pattern):
    """채널 구독 성공"""
    handler = Mock()
    
    result = await pubsub_manager.subscribe(sample_pattern, handler)
    
    assert result is True
    assert "market_data.tick.005930" in pubsub_manager._handlers
    assert "market_data.tick.005930" in pubsub_manager._stats


@pytest.mark.asyncio
async def test_subscribe_with_pattern_matching(pubsub_manager):
    """패턴 매칭 구독"""
    pattern = ChannelPattern(ChannelCategory.MARKET_DATA, "tick")
    handler = Mock()
    
    result = await pubsub_manager.subscribe(pattern, handler, use_pattern_matching=True)
    
    assert result is True
    assert "market_data.tick.*" in pubsub_manager._handlers


@pytest.mark.asyncio
async def test_subscribe_multiple_handlers(pubsub_manager, sample_pattern):
    """여러 핸들러 구독"""
    handler1 = Mock()
    handler2 = Mock()
    
    await pubsub_manager.subscribe(sample_pattern, handler1)
    await pubsub_manager.subscribe(sample_pattern, handler2)
    
    handlers = pubsub_manager._handlers["market_data.tick.005930"]
    assert len(handlers) == 2


@pytest.mark.asyncio
async def test_unsubscribe_success(pubsub_manager, sample_pattern):
    """구독 취소 성공"""
    handler = Mock()
    await pubsub_manager.subscribe(sample_pattern, handler)
    
    # 태스크를 취소 가능한 상태로 만들기
    channel_key = sample_pattern.to_channel_name()
    if channel_key in pubsub_manager._subscriptions:
        task = pubsub_manager._subscriptions[channel_key]
        task.cancel()
    
    result = await pubsub_manager.unsubscribe(sample_pattern)
    
    assert result is True


@pytest.mark.asyncio
async def test_publish_batch_success(pubsub_manager, mock_redis):
    """배치 메시지 발행"""
    # Pipeline mock 설정
    pipeline_mock = AsyncMock()
    pipeline_mock.publish = Mock()
    pipeline_mock.execute = AsyncMock(return_value=[1, 2, 3])
    pipeline_mock.__aenter__ = AsyncMock(return_value=pipeline_mock)
    pipeline_mock.__aexit__ = AsyncMock(return_value=None)
    mock_redis.pipeline.return_value = pipeline_mock
    
    messages = [
        (ChannelPattern(ChannelCategory.MARKET_DATA, "tick", "005930"), {"price": 50000}),
        (ChannelPattern(ChannelCategory.MARKET_DATA, "tick", "000660"), {"price": 100000}),
        (ChannelPattern(ChannelCategory.MARKET_DATA, "tick", "035720"), {"price": 30000}),
    ]
    
    total = await pubsub_manager.publish_batch(messages)
    
    assert total == 6  # 1+2+3


@pytest.mark.asyncio
async def test_get_active_channels_success(pubsub_manager, mock_redis):
    """활성 채널 목록 조회"""
    mock_redis.pubsub_channels.return_value = [
        b"market_data.tick.005930",
        b"trade_signal.buy.momentum"
    ]
    
    channels = await pubsub_manager.get_active_channels()
    
    assert len(channels) == 2
    assert "market_data.tick.005930" in channels


@pytest.mark.asyncio
async def test_get_channel_subscribers(pubsub_manager, mock_redis, sample_pattern):
    """채널 구독자 수 조회"""
    mock_redis.pubsub_numsub.return_value = [(b"market_data.tick.005930", 5)]
    
    count = await pubsub_manager.get_channel_subscribers(sample_pattern)
    
    assert count == 5


@pytest.mark.asyncio
async def test_get_subscription_stats(pubsub_manager, sample_pattern):
    """구독 통계 조회"""
    handler = Mock()
    await pubsub_manager.subscribe(sample_pattern, handler)
    
    stats = await pubsub_manager.get_subscription_stats(sample_pattern)
    
    assert stats is not None
    assert stats.channel_pattern == "market_data.tick.005930"


@pytest.mark.asyncio
async def test_get_all_stats(pubsub_manager):
    """모든 구독 통계 조회"""
    pattern1 = ChannelPattern(ChannelCategory.MARKET_DATA, "tick", "005930")
    pattern2 = ChannelPattern(ChannelCategory.TRADE_SIGNAL, "buy", "momentum")
    
    await pubsub_manager.subscribe(pattern1, Mock())
    await pubsub_manager.subscribe(pattern2, Mock())
    
    all_stats = await pubsub_manager.get_all_stats()
    
    assert len(all_stats) == 2


@pytest.mark.asyncio
async def test_start_and_stop(pubsub_manager):
    """Pub/Sub 관리자 시작 및 정지"""
    await pubsub_manager.start()
    assert pubsub_manager._running is True
    
    await pubsub_manager.stop()
    assert pubsub_manager._running is False


# ========================================
# PredefinedChannels Tests
# ========================================

def test_predefined_channels_tick_data():
    """사전 정의된 틱 데이터 채널"""
    pattern = PredefinedChannels.tick_data("005930")
    
    assert pattern.category == ChannelCategory.MARKET_DATA
    assert pattern.subtopic == "tick"
    assert pattern.identifier == "005930"
    assert pattern.to_channel_name() == "market_data.tick.005930"


def test_predefined_channels_orderbook():
    """사전 정의된 호가 채널"""
    pattern = PredefinedChannels.orderbook("000660")
    
    assert pattern.to_channel_name() == "market_data.orderbook.000660"


def test_predefined_channels_signal_buy():
    """사전 정의된 매수 신호 채널"""
    pattern = PredefinedChannels.signal_buy("momentum")
    
    assert pattern.to_channel_name() == "trade_signal.buy.momentum"


def test_predefined_channels_signal_sell():
    """사전 정의된 매도 신호 채널"""
    pattern = PredefinedChannels.signal_sell("mean_reversion")
    
    assert pattern.to_channel_name() == "trade_signal.sell.mean_reversion"


def test_predefined_channels_order_filled():
    """사전 정의된 주문 체결 채널"""
    pattern = PredefinedChannels.ORDER_FILLED
    
    assert pattern.to_channel_name() == "order_update.filled"


def test_predefined_channels_portfolio_update():
    """사전 정의된 포트폴리오 업데이트 채널"""
    pattern = PredefinedChannels.PORTFOLIO_UPDATE
    
    assert pattern.to_channel_name() == "portfolio.update"


def test_predefined_channels_system_heartbeat():
    """사전 정의된 시스템 하트비트 채널"""
    pattern = PredefinedChannels.SYSTEM_HEARTBEAT
    
    assert pattern.to_channel_name() == "system.heartbeat"


def test_predefined_channels_alert_price():
    """사전 정의된 가격 알림 채널"""
    pattern = PredefinedChannels.ALERT_PRICE
    
    assert pattern.to_channel_name() == "alert.price"


def test_predefined_channels_all_patterns():
    """모든 사전 정의된 패턴"""
    assert PredefinedChannels.TICK_DATA_ALL.to_pattern() == "market_data.tick.*"
    assert PredefinedChannels.ORDERBOOK_ALL.to_pattern() == "market_data.orderbook.*"
    assert PredefinedChannels.SIGNAL_BUY_ALL.to_pattern() == "trade_signal.buy.*"
    assert PredefinedChannels.SIGNAL_SELL_ALL.to_pattern() == "trade_signal.sell.*"


# ========================================
# Factory Tests
# ========================================

def test_create_pubsub_manager(mock_redis):
    """팩토리 함수 테스트"""
    manager = create_pubsub_manager(mock_redis)
    
    assert isinstance(manager, RedisPubSubManager)
    assert manager.redis == mock_redis


# ========================================
# Integration Tests
# ========================================

@pytest.mark.asyncio
async def test_publish_subscribe_flow(pubsub_manager, mock_redis, sample_pattern):
    """발행-구독 통합 플로우"""
    received_messages = []
    
    def handler(message: Message):
        received_messages.append(message)
    
    # 구독
    await pubsub_manager.subscribe(sample_pattern, handler)
    
    # 발행
    data = {"price": 50000, "volume": 100}
    await pubsub_manager.publish(sample_pattern, data, priority=MessagePriority.HIGH)
    
    # 통계 확인
    stats = await pubsub_manager.get_subscription_stats(sample_pattern)
    assert stats is not None


@pytest.mark.asyncio
async def test_multiple_channels_subscription(pubsub_manager):
    """여러 채널 동시 구독"""
    patterns = [
        ChannelPattern(ChannelCategory.MARKET_DATA, "tick", "005930"),
        ChannelPattern(ChannelCategory.MARKET_DATA, "tick", "000660"),
        ChannelPattern(ChannelCategory.TRADE_SIGNAL, "buy", "momentum"),
    ]
    
    for pattern in patterns:
        await pubsub_manager.subscribe(pattern, Mock())
    
    all_stats = await pubsub_manager.get_all_stats()
    assert len(all_stats) == 3


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_channel_pattern_empty_subtopic():
    """빈 서브토픽"""
    pattern = ChannelPattern(
        category=ChannelCategory.SYSTEM,
        subtopic="",
        identifier="server1"
    )
    
    name = pattern.to_channel_name()
    assert name == "system.server1"


@pytest.mark.asyncio
async def test_message_large_data():
    """큰 데이터 메시지"""
    large_data = {"data": "x" * 10000}
    message = Message(channel="test", data=large_data)
    
    json_str = message.to_json()
    restored = Message.from_json(json_str)
    
    assert len(restored.data["data"]) == 10000


@pytest.mark.asyncio
async def test_subscription_stats_all_failed():
    """모든 메시지 실패"""
    stats = SubscriptionStats(
        channel_pattern="test",
        messages_received=10,
        messages_processed=0,
        messages_failed=10
    )
    
    assert stats.get_success_rate() == 0.0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
