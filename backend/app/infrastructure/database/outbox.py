"""
Transactional Outbox Pattern Implementation

Ensures atomic database updates and message publishing by writing events
to an outbox table within the same transaction. A separate worker processes
the outbox and publishes events to message brokers.

Features:
- Atomic writes (DB + Event)
- At-least-once delivery guarantee
- Support for multiple event types
- Replay capability
- Dead letter handling
"""

import json
import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)

from shared.core.logger import get_logger

logger = get_logger(__name__)
from enum import Enum
from sqlalchemy import Column, String, DateTime, Text, Boolean, Integer, Index, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, and_
from shared.database.models.base import Base
from shared.core.redis_client import RedisClient


class EventStatus(str, Enum):
    """Event processing status"""
    PENDING = "pending"
    PROCESSING = "processing"
    PUBLISHED = "published"
    FAILED = "failed"
    DLQ = "dlq"  # Dead Letter Queue


class EventType(str, Enum):
    """Supported event types"""
    ORDER_PLACED = "order.placed"
    ORDER_FILLED = "order.filled"
    ORDER_CANCELLED = "order.cancelled"
    POSITION_OPENED = "position.opened"
    POSITION_CLOSED = "position.closed"
    SIGNAL_GENERATED = "signal.generated"
    ALERT_TRIGGERED = "alert.triggered"
    TRADE_EXECUTED = "trade.executed"
    BALANCE_UPDATED = "balance.updated"


class OutboxEvent(Base):
    """
    Transactional outbox table for reliable event publishing
    """
    __tablename__ = "outbox_events"

    id = Column(String(100), primary_key=True)
    event_type = Column(String(50), nullable=False, index=True)
    aggregate_id = Column(String(100), nullable=False, index=True)  # e.g., order_id, symbol
    aggregate_type = Column(String(50), nullable=False)  # e.g., Order, Trade
    payload = Column(Text, nullable=False)  # JSON payload
    
    status = Column(String(20), nullable=False, default=EventStatus.PENDING, index=True)
    
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now_kst, server_default=func.now())
    processed_at = Column(DateTime(timezone=True), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    
    retry_count = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=3)
    last_error = Column(Text, nullable=True)
    
    # For idempotency
    idempotency_key = Column(String(100), nullable=True, unique=True)

    __table_args__ = (
        Index('ix_outbox_status_created', 'status', 'created_at'),
        Index('ix_outbox_aggregate', 'aggregate_type', 'aggregate_id'),
    )


class TransactionalOutbox:
    """
    Transactional Outbox implementation
    
    Usage:
        async with session.begin():
            # Your business logic
            order = create_order(...)
            session.add(order)
            
            # Write to outbox in same transaction
            await outbox.add_event(
                session=session,
                event_type=EventType.ORDER_PLACED,
                aggregate_id=order.id,
                aggregate_type="Order",
                payload={"order_id": order.id, "symbol": order.symbol}
            )
    """
    
    def __init__(self, redis_client: RedisClient):
        self.redis = redis_client
        self.redis_stream = "outbox:events"
    
    async def add_event(
        self,
        session: AsyncSession,
        event_type: EventType,
        aggregate_id: str,
        aggregate_type: str,
        payload: Dict[str, Any],
        idempotency_key: Optional[str] = None,
        max_retries: int = 3
    ) -> OutboxEvent:
        """
        Add event to outbox within a transaction
        
        Args:
            session: Active SQLAlchemy async session
            event_type: Type of event
            aggregate_id: ID of the aggregate (e.g., order_id)
            aggregate_type: Type of aggregate (e.g., "Order")
            payload: Event data
            idempotency_key: Optional key for idempotent processing
            max_retries: Maximum retry attempts
        
        Returns:
            Created OutboxEvent
        """
        event = OutboxEvent(
            id=f"{event_type.value}:{aggregate_id}:{uuid.uuid4().hex}",
            event_type=event_type.value,
            aggregate_id=aggregate_id,
            aggregate_type=aggregate_type,
            payload=json.dumps(payload),
            status=EventStatus.PENDING,
            idempotency_key=idempotency_key,
            max_retries=max_retries,
        )
        
        session.add(event)
        await session.flush()  # Get the ID
        
        logger.info(f"Added outbox event: {event.id} ({event_type.value})")
        return event
    
    async def process_pending_events(
        self,
        session: AsyncSession,
        batch_size: int = 100,
        max_age_seconds: int = 300
    ) -> int:
        """
        Process pending events and publish to Redis streams
        
        Args:
            session: Database session
            batch_size: Number of events to process per batch
            max_age_seconds: Maximum age of events to process (avoid stuck events)
        
        Returns:
            Number of events processed
        """
        # Fetch pending events
        cutoff_time = _now_kst() - timedelta(seconds=max_age_seconds)
        
        stmt = (
            select(OutboxEvent)
            .where(
                and_(
                    OutboxEvent.status.in_([EventStatus.PENDING, EventStatus.FAILED]),
                    OutboxEvent.retry_count < OutboxEvent.max_retries,
                    OutboxEvent.created_at >= cutoff_time
                )
            )
            .order_by(OutboxEvent.created_at)
            .limit(batch_size)
        )
        
        result = await session.execute(stmt)
        events = result.scalars().all()
        
        if not events:
            return 0
        
        processed_count = 0

        # Batch mark all events as PROCESSING in a single flush
        for event in events:
            event.status = EventStatus.PROCESSING
        await session.flush()
        
        for event in events:
            try:
                # Publish to Redis stream
                await self._publish_to_stream(event)
                
                # Mark as published
                event.status = EventStatus.PUBLISHED
                event.published_at = _now_kst()
                event.processed_at = _now_kst()
                
                processed_count += 1
                logger.info("Published event %s to Redis stream", event.id)
                
            except Exception as e:
                logger.error("Failed to publish event %s: %s", event.id, e)
                
                event.retry_count += 1
                event.last_error = str(e)
                
                # Move to DLQ if max retries exceeded
                if event.retry_count >= event.max_retries:
                    event.status = EventStatus.DLQ
                    await self._move_to_dlq(event)
                    logger.warning("Event %s moved to DLQ after %d retries", event.id, event.retry_count)
                else:
                    event.status = EventStatus.FAILED
        
        await session.commit()
        return processed_count
    
    async def _publish_to_stream(self, event: OutboxEvent) -> None:
        """
        Publish event to Redis stream
        
        Args:
            event: OutboxEvent to publish
        """
        message = {
            "event_id": event.id,
            "event_type": event.event_type,
            "aggregate_id": event.aggregate_id,
            "aggregate_type": event.aggregate_type,
            "payload": event.payload,
            "created_at": event.created_at.isoformat(),
        }
        
        # Publish to Redis Stream (use raw client for xadd support)
        raw = self.redis.client if hasattr(self.redis, 'client') else self.redis
        await raw.xadd(
            self.redis_stream,
            message,
            maxlen=10000  # Keep last 10k events
        )
    
    async def _move_to_dlq(self, event: OutboxEvent) -> None:
        """
        Move failed event to Dead Letter Queue
        
        Args:
            event: Failed event
        """
        dlq_key = f"outbox:dlq:{event.event_type}"
        
        dlq_entry = {
            "event_id": event.id,
            "event_type": event.event_type,
            "payload": event.payload,
            "retry_count": event.retry_count,
            "last_error": event.last_error or "",
            "created_at": event.created_at.isoformat(),
        }
        
        raw = self.redis.client if hasattr(self.redis, 'client') else self.redis
        await raw.lpush(dlq_key, json.dumps(dlq_entry))
    
    async def retry_failed_events(
        self,
        session: AsyncSession,
        event_ids: Optional[List[str]] = None
    ) -> int:
        """
        Retry failed events (reset retry count)
        
        Args:
            session: Database session
            event_ids: Optional list of specific event IDs to retry (all if None)
        
        Returns:
            Number of events reset for retry
        """
        if event_ids:
            stmt = (
                update(OutboxEvent)
                .where(
                    and_(
                        OutboxEvent.id.in_(event_ids),
                        OutboxEvent.status == EventStatus.FAILED
                    )
                )
                .values(
                    status=EventStatus.PENDING,
                    retry_count=0,
                    last_error=None
                )
            )
        else:
            stmt = (
                update(OutboxEvent)
                .where(OutboxEvent.status == EventStatus.FAILED)
                .values(
                    status=EventStatus.PENDING,
                    retry_count=0,
                    last_error=None
                )
            )
        
        result = await session.execute(stmt)
        await session.commit()
        
        count = result.rowcount
        logger.info(f"Reset {count} failed events for retry")
        return count
    
    async def get_dlq_events(self, event_type: Optional[EventType] = None) -> List[Dict[str, Any]]:
        """
        Retrieve events from Dead Letter Queue
        
        Args:
            event_type: Optional filter by event type
        
        Returns:
            List of DLQ events
        """
        raw = self.redis.client if hasattr(self.redis, 'client') else self.redis
        if event_type:
            dlq_key = f"outbox:dlq:{event_type.value}"
            entries = await raw.lrange(dlq_key, 0, -1)
        else:
            # Get all DLQ keys
            keys = await raw.keys("outbox:dlq:*")
            entries = []
            for key in keys:
                entries.extend(await raw.lrange(key, 0, -1))
        
        return [json.loads(entry) for entry in entries]
    
    async def clear_old_published_events(
        self,
        session: AsyncSession,
        days: int = 7
    ) -> int:
        """
        Clean up old published events
        
        Args:
            session: Database session
            days: Delete events older than this many days
        
        Returns:
            Number of events deleted
        """
        cutoff_date = _now_kst() - timedelta(days=days)
        
        stmt = (
            OutboxEvent.__table__.delete()
            .where(
                and_(
                    OutboxEvent.status == EventStatus.PUBLISHED,
                    OutboxEvent.published_at < cutoff_date
                )
            )
        )
        
        result = await session.execute(stmt)
        await session.commit()
        
        count = result.rowcount
        logger.info(f"Deleted {count} old published events (older than {days} days)")
        return count


async def outbox_worker(outbox: TransactionalOutbox, session_factory, interval_seconds: int = 5):
    """
    Background worker to process outbox events
    
    Usage:
        asyncio.create_task(outbox_worker(outbox, session_factory))
    
    Args:
        outbox: TransactionalOutbox instance
        session_factory: AsyncSessionMaker
        interval_seconds: Polling interval
    """
    logger.info("Outbox worker started")
    
    while True:
        try:
            async with session_factory() as session:
                processed = await outbox.process_pending_events(session)
                
                if processed > 0:
                    logger.info(f"Outbox worker processed {processed} events")
        
        except Exception as e:
            logger.error(f"Outbox worker error: {e}")
        
        await asyncio.sleep(interval_seconds)
