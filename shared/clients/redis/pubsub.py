"""
Redis Pub/Sub Channel Management with Topic Segmentation

이 모듈은 Redis Pub/Sub 채널을 세분화하여 효율적인 메시지 라우팅을 제공합니다.
계층적 토픽 구조를 통해 특정 데이터만 선택적으로 구독할 수 있습니다.
"""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set
from redis.asyncio import Redis
import redis.asyncio as aioredis

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class ChannelCategory(Enum):
    """채널 카테고리"""
    MARKET_DATA = "market_data"
    TRADE_SIGNAL = "trade_signal"
    ORDER_UPDATE = "order_update"
    PORTFOLIO = "portfolio"
    SYSTEM = "system"
    ALERT = "alert"


class MessagePriority(Enum):
    """메시지 우선순위"""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class ChannelPattern:
    """채널 패턴"""
    category: ChannelCategory
    subtopic: Optional[str] = None
    identifier: Optional[str] = None
    
    def to_channel_name(self) -> str:
        """채널 이름 생성 (예: market_data.tick.005930)"""
        parts = [self.category.value]
        if self.subtopic:
            parts.append(self.subtopic)
        if self.identifier:
            parts.append(self.identifier)
        return ".".join(parts)
    
    def to_pattern(self) -> str:
        """패턴 매칭용 문자열 생성 (예: market_data.tick.*)"""
        parts = [self.category.value]
        if self.subtopic:
            parts.append(self.subtopic)
        if self.identifier:
            parts.append(self.identifier)
        else:
            parts.append("*")
        return ".".join(parts)


@dataclass
class Message:
    """Pub/Sub 메시지"""
    channel: str
    data: Dict[str, Any]
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))
    priority: MessagePriority = MessagePriority.NORMAL
    correlation_id: Optional[str] = None
    
    def to_json(self) -> str:
        """JSON 직렬화"""
        payload = {
            "channel": self.channel,
            "data": self.data,
            "timestamp": self.timestamp.isoformat(),
            "priority": self.priority.value,
            "correlation_id": self.correlation_id
        }
        return json.dumps(payload)
    
    @classmethod
    def from_json(cls, json_str: str) -> "Message":
        """JSON 역직렬화"""
        payload = json.loads(json_str)
        return cls(
            channel=payload["channel"],
            data=payload["data"],
            timestamp=datetime.fromisoformat(payload["timestamp"]),
            priority=MessagePriority(payload.get("priority", MessagePriority.NORMAL.value)),
            correlation_id=payload.get("correlation_id")
        )


@dataclass
class SubscriptionStats:
    """구독 통계"""
    channel_pattern: str
    messages_received: int = 0
    messages_processed: int = 0
    messages_failed: int = 0
    last_message_time: Optional[datetime] = None
    subscription_time: datetime = field(default_factory=lambda: datetime.now(KST))
    
    def get_success_rate(self) -> float:
        """처리 성공률"""
        if self.messages_received == 0:
            return 0.0
        return self.messages_processed / self.messages_received


class RedisPubSubManager:
    """Redis Pub/Sub 관리자 (세분화된 채널 지원)"""
    
    def __init__(self, redis_client: Redis):
        self.redis = redis_client
        self._subscriptions: Dict[str, asyncio.Task] = {}
        self._handlers: Dict[str, List[Callable]] = {}
        self._stats: Dict[str, SubscriptionStats] = {}
        self._running = False
        
    async def publish(
        self,
        pattern: ChannelPattern,
        data: Dict[str, Any],
        priority: MessagePriority = MessagePriority.NORMAL,
        correlation_id: Optional[str] = None
    ) -> int:
        """
        메시지 발행
        
        Args:
            pattern: 채널 패턴
            data: 메시지 데이터
            priority: 우선순위
            correlation_id: 상관 ID (추적용)
            
        Returns:
            구독자 수
        """
        try:
            channel = pattern.to_channel_name()
            message = Message(
                channel=channel,
                data=data,
                priority=priority,
                correlation_id=correlation_id
            )
            
            subscribers = await self.redis.publish(channel, message.to_json())
            
            logger.debug(
                f"Published to {channel}: {len(str(data))} bytes, "
                f"{subscribers} subscribers, priority={priority.name}"
            )
            
            return subscribers
            
        except Exception as e:
            logger.error(f"Failed to publish to {pattern.to_channel_name()}: {e}")
            return 0
    
    async def subscribe(
        self,
        pattern: ChannelPattern,
        handler: Callable[[Message], None],
        use_pattern_matching: bool = False
    ) -> bool:
        """
        채널 구독
        
        Args:
            pattern: 채널 패턴
            handler: 메시지 핸들러
            use_pattern_matching: 패턴 매칭 사용 여부 (*, ? 와일드카드)
            
        Returns:
            성공 여부
        """
        try:
            if use_pattern_matching:
                channel_key = pattern.to_pattern()
            else:
                channel_key = pattern.to_channel_name()
            
            # 핸들러 등록
            if channel_key not in self._handlers:
                self._handlers[channel_key] = []
            self._handlers[channel_key].append(handler)
            
            # 통계 초기화
            if channel_key not in self._stats:
                self._stats[channel_key] = SubscriptionStats(channel_pattern=channel_key)
            
            # 구독 태스크가 없으면 생성
            if channel_key not in self._subscriptions:
                task = asyncio.create_task(
                    self._subscription_loop(channel_key, use_pattern_matching)
                )
                self._subscriptions[channel_key] = task
            
            logger.info(f"Subscribed to {channel_key} (pattern={use_pattern_matching})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to subscribe to {channel_key}: {e}")
            return False
    
    async def unsubscribe(self, pattern: ChannelPattern, use_pattern_matching: bool = False) -> bool:
        """
        구독 취소
        
        Args:
            pattern: 채널 패턴
            use_pattern_matching: 패턴 매칭 사용 여부
            
        Returns:
            성공 여부
        """
        try:
            if use_pattern_matching:
                channel_key = pattern.to_pattern()
            else:
                channel_key = pattern.to_channel_name()
            
            # 구독 태스크 취소
            if channel_key in self._subscriptions:
                task = self._subscriptions[channel_key]
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                del self._subscriptions[channel_key]
            
            # 핸들러 제거
            if channel_key in self._handlers:
                del self._handlers[channel_key]
            
            logger.info(f"Unsubscribed from {channel_key}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to unsubscribe from {channel_key}: {e}")
            return False
    
    async def publish_batch(
        self,
        messages: List[tuple[ChannelPattern, Dict[str, Any]]]
    ) -> int:
        """
        배치 메시지 발행
        
        Args:
            messages: (패턴, 데이터) 튜플 리스트
            
        Returns:
            총 구독자 수
        """
        total_subscribers = 0
        
        async with self.redis.pipeline() as pipe:
            for pattern, data in messages:
                channel = pattern.to_channel_name()
                message = Message(channel=channel, data=data)
                pipe.publish(channel, message.to_json())
            
            results = await pipe.execute()
            total_subscribers = sum(results)
        
        logger.debug(f"Published batch: {len(messages)} messages, {total_subscribers} total subscribers")
        return total_subscribers
    
    async def get_active_channels(self) -> List[str]:
        """활성 채널 목록 조회"""
        try:
            # PUBSUB CHANNELS 명령으로 활성 채널 조회
            channels = await self.redis.pubsub_channels()
            return [ch.decode() if isinstance(ch, bytes) else ch for ch in channels]
        except Exception as e:
            logger.error(f"Failed to get active channels: {e}")
            return []
    
    async def get_channel_subscribers(self, pattern: ChannelPattern) -> int:
        """채널 구독자 수 조회"""
        try:
            channel = pattern.to_channel_name()
            # PUBSUB NUMSUB 명령으로 구독자 수 조회
            result = await self.redis.pubsub_numsub(channel)
            if result and len(result) > 0:
                return result[0][1]
            return 0
        except Exception as e:
            logger.error(f"Failed to get subscriber count: {e}")
            return 0
    
    async def get_subscription_stats(self, pattern: ChannelPattern) -> Optional[SubscriptionStats]:
        """구독 통계 조회"""
        channel_key = pattern.to_channel_name()
        return self._stats.get(channel_key)
    
    async def get_all_stats(self) -> Dict[str, SubscriptionStats]:
        """모든 구독 통계 조회"""
        return self._stats.copy()
    
    async def start(self) -> None:
        """Pub/Sub 관리자 시작"""
        self._running = True
        logger.info("RedisPubSubManager started")
    
    async def stop(self) -> None:
        """Pub/Sub 관리자 정지"""
        self._running = False
        
        # 모든 구독 취소
        for channel_key in list(self._subscriptions.keys()):
            task = self._subscriptions[channel_key]
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        
        self._subscriptions.clear()
        self._handlers.clear()
        
        logger.info("RedisPubSubManager stopped")
    
    async def _subscription_loop(self, channel_key: str, use_pattern: bool) -> None:
        """구독 루프 (내부용)"""
        pubsub = self.redis.pubsub()
        
        try:
            if use_pattern:
                await pubsub.psubscribe(channel_key)
            else:
                await pubsub.subscribe(channel_key)
            
            logger.info(f"Subscription loop started for {channel_key}")
            
            async for raw_message in pubsub.listen():
                if not self._running:
                    break
                
                if raw_message["type"] in ["message", "pmessage"]:
                    await self._handle_message(channel_key, raw_message)
        
        except asyncio.CancelledError:
            logger.info(f"Subscription loop cancelled for {channel_key}")
        except Exception as e:
            logger.error(f"Subscription loop error for {channel_key}: {e}")
        finally:
            await pubsub.unsubscribe()
            await pubsub.close()
    
    async def _handle_message(self, channel_key: str, raw_message: Dict) -> None:
        """메시지 처리 (내부용)"""
        try:
            # 통계 업데이트
            stats = self._stats.get(channel_key)
            if stats:
                stats.messages_received += 1
                stats.last_message_time = datetime.now(KST)
            
            # 메시지 파싱
            message_data = raw_message["data"]
            if isinstance(message_data, bytes):
                message_data = message_data.decode()
            
            message = Message.from_json(message_data)
            
            # 핸들러 실행
            handlers = self._handlers.get(channel_key, [])
            for handler in handlers:
                try:
                    if asyncio.iscoroutinefunction(handler):
                        await handler(message)
                    else:
                        handler(message)
                    
                    if stats:
                        stats.messages_processed += 1
                        
                except Exception as handler_error:
                    logger.error(f"Handler error for {channel_key}: {handler_error}")
                    if stats:
                        stats.messages_failed += 1
        
        except Exception as e:
            logger.error(f"Failed to handle message for {channel_key}: {e}")


def create_pubsub_manager(redis_client: Redis) -> RedisPubSubManager:
    """Pub/Sub 관리자 팩토리 함수"""
    return RedisPubSubManager(redis_client)


# 사전 정의된 채널 패턴
class PredefinedChannels:
    """사전 정의된 채널 패턴"""
    
    # Market Data
    TICK_DATA_ALL = ChannelPattern(ChannelCategory.MARKET_DATA, "tick", "*")
    ORDERBOOK_ALL = ChannelPattern(ChannelCategory.MARKET_DATA, "orderbook", "*")
    TRADE_ALL = ChannelPattern(ChannelCategory.MARKET_DATA, "trade", "*")
    
    @staticmethod
    def tick_data(symbol: str) -> ChannelPattern:
        """특정 종목의 틱 데이터 채널"""
        return ChannelPattern(ChannelCategory.MARKET_DATA, "tick", symbol)
    
    @staticmethod
    def orderbook(symbol: str) -> ChannelPattern:
        """특정 종목의 호가 데이터 채널"""
        return ChannelPattern(ChannelCategory.MARKET_DATA, "orderbook", symbol)
    
    # Trade Signals
    SIGNAL_BUY_ALL = ChannelPattern(ChannelCategory.TRADE_SIGNAL, "buy", "*")
    SIGNAL_SELL_ALL = ChannelPattern(ChannelCategory.TRADE_SIGNAL, "sell", "*")
    
    @staticmethod
    def signal_buy(strategy: str) -> ChannelPattern:
        """특정 전략의 매수 신호 채널"""
        return ChannelPattern(ChannelCategory.TRADE_SIGNAL, "buy", strategy)
    
    @staticmethod
    def signal_sell(strategy: str) -> ChannelPattern:
        """특정 전략의 매도 신호 채널"""
        return ChannelPattern(ChannelCategory.TRADE_SIGNAL, "sell", strategy)
    
    # Order Updates
    ORDER_FILLED = ChannelPattern(ChannelCategory.ORDER_UPDATE, "filled")
    ORDER_CANCELLED = ChannelPattern(ChannelCategory.ORDER_UPDATE, "cancelled")
    ORDER_REJECTED = ChannelPattern(ChannelCategory.ORDER_UPDATE, "rejected")
    
    # Portfolio
    PORTFOLIO_UPDATE = ChannelPattern(ChannelCategory.PORTFOLIO, "update")
    PORTFOLIO_PNL = ChannelPattern(ChannelCategory.PORTFOLIO, "pnl")
    
    # System
    SYSTEM_HEARTBEAT = ChannelPattern(ChannelCategory.SYSTEM, "heartbeat")
    SYSTEM_ERROR = ChannelPattern(ChannelCategory.SYSTEM, "error")
    
    # Alerts
    ALERT_PRICE = ChannelPattern(ChannelCategory.ALERT, "price")
    ALERT_VOLUME = ChannelPattern(ChannelCategory.ALERT, "volume")
    ALERT_RISK = ChannelPattern(ChannelCategory.ALERT, "risk")
