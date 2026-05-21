"""
Outbox Event Dispatcher Worker

Consumes pending events from the ``outbox_events`` DB table and broadcasts
them to the appropriate WebSocket rooms.  This closes the gap between
the Transactional Outbox (DB-based at-least-once guarantee) and the
real-time WebSocket push to connected clients.

Architecture:
    DB ``outbox_events`` (PENDING) -> **this worker** -> Redis Pub/Sub -> WebSocket clients

The dispatcher re-uses the existing ``WebSocketManager.broadcast_to_room()``
which publishes to Redis Pub/Sub ``trading:websocket:{room}`` channels.
All server instances subscribed to those channels will forward messages to
their local WebSocket clients automatically.

Lifecycle:
    Registered as a startup/shutdown hook in ``BackendLifecycle``.
"""

import asyncio
import json
from datetime import datetime, timezone
from typing import Optional
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)

from shared.core.logger import get_logger

logger = get_logger(__name__)


class OutboxEventDispatcher:
    """Polls the outbox table and routes events to WebSocket rooms.

    This worker:
    1. Fetches ``PENDING`` events from ``outbox_events`` table.
    2. Marks each as ``PROCESSING``.
    3. Routes via the domain-pure ``route_outbox_event()`` to determine
       the target WebSocket room and message shape.
    4. Broadcasts through ``WebSocketManager.broadcast_to_room()``.
    5. Marks as ``PUBLISHED`` on success, or increments retry / DLQ on failure.
    """

    def __init__(self, poll_interval: float = 2.0, batch_size: int = 50) -> None:
        self._poll_interval = poll_interval
        self._batch_size = batch_size
        self._is_running = False
        self._should_stop = False
        self._worker_task: Optional[asyncio.Task] = None
        self._events_dispatched: int = 0

    @property
    def is_running(self) -> bool:
        return self._is_running

    @property
    def events_dispatched(self) -> int:
        return self._events_dispatched

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Start the dispatcher background loop."""
        if self._is_running:
            logger.warning("OutboxEventDispatcher is already running")
            return

        self._should_stop = False
        self._worker_task = asyncio.create_task(self._run())
        logger.info("OutboxEventDispatcher started", poll_interval=self._poll_interval)

    async def stop(self) -> None:
        """Gracefully stop the dispatcher."""
        if not self._is_running and (self._worker_task is None or self._worker_task.done()):
            return

        self._should_stop = True

        if self._worker_task and not self._worker_task.done():
            try:
                await asyncio.wait_for(self._worker_task, timeout=10.0)
            except asyncio.TimeoutError:
                self._worker_task.cancel()
                try:
                    await self._worker_task
                except asyncio.CancelledError:
                    pass

        self._is_running = False
        logger.info(
            "OutboxEventDispatcher stopped",
            total_dispatched=self._events_dispatched,
        )

    # ------------------------------------------------------------------
    # Core loop
    # ------------------------------------------------------------------

    async def _run(self) -> None:
        """Poll DB and dispatch events until stop is requested."""
        self._is_running = True

        try:
            while not self._should_stop:
                try:
                    dispatched = await self._dispatch_batch()
                    if dispatched > 0:
                        logger.info(
                            "Outbox events dispatched",
                            batch_count=dispatched,
                            total=self._events_dispatched,
                        )
                except Exception as e:
                    logger.error("OutboxEventDispatcher batch error", error=str(e), exc_info=True)

                await asyncio.sleep(self._poll_interval)
        except asyncio.CancelledError:
            logger.info("OutboxEventDispatcher cancelled")
        finally:
            self._is_running = False

    async def _dispatch_batch(self) -> int:
        """Fetch one batch of pending events and dispatch them.

        Returns the number of events successfully dispatched.
        """
        from shared.database.session import get_session
        from app.infrastructure.database.outbox import OutboxEvent, EventStatus
        from sqlalchemy import select, and_
        from datetime import timedelta

        dispatched = 0

        async with get_session() as session:
            cutoff = _now_kst() - timedelta(seconds=300)

            stmt = (
                select(OutboxEvent)
                .where(
                    and_(
                        OutboxEvent.status.in_([EventStatus.PENDING, EventStatus.FAILED]),
                        OutboxEvent.retry_count < OutboxEvent.max_retries,
                        OutboxEvent.created_at >= cutoff,
                    )
                )
                .order_by(OutboxEvent.created_at)
                .limit(self._batch_size)
            )

            result = await session.execute(stmt)
            events = result.scalars().all()

            if not events:
                return 0

            for event in events:
                try:
                    event.status = EventStatus.PROCESSING  # type: ignore[assignment]
                    await session.flush()

                    await self._dispatch_single(event)

                    event.status = EventStatus.PUBLISHED  # type: ignore[assignment]
                    event.published_at = _now_kst()
                    event.processed_at = _now_kst()
                    dispatched += 1
                    self._events_dispatched += 1

                except Exception as e:
                    logger.error(
                        "Failed to dispatch outbox event",
                        event_id=event.id,
                        error=str(e),
                    )
                    event.retry_count += 1
                    event.last_error = str(e)

                    if event.retry_count >= event.max_retries:
                        event.status = EventStatus.DLQ  # type: ignore[assignment]
                        logger.warning(
                            "Outbox event moved to DLQ",
                            event_id=event.id,
                            retries=event.retry_count,
                        )
                    else:
                        event.status = EventStatus.FAILED  # type: ignore[assignment]

            await session.commit()

        return dispatched

    async def _dispatch_single(self, event: "OutboxEvent") -> None:  # type: ignore[name-defined]
        """Route one outbox event to its WebSocket room + Telegram."""
        from app.domain.entities.ws_connection import route_outbox_event
        from app.infrastructure.messaging import get_websocket_manager

        payload = json.loads(event.payload) if isinstance(event.payload, str) else event.payload
        created_at = event.created_at.isoformat() if event.created_at else None

        envelope = route_outbox_event(
            event_type=event.event_type,
            payload=payload,
            event_id=event.id,
            created_at=created_at,
        )

        if envelope is not None:
            ws_mgr = get_websocket_manager()
            await ws_mgr.broadcast_to_room(envelope.room, envelope.message)

            logger.debug(
                "Event dispatched to WebSocket room",
                event_id=event.id,
                room=envelope.room,
                msg_type=envelope.message.get("type"),
            )

        # Send Telegram notification for important event types
        await self._send_telegram_if_enabled(event.event_type, payload)

    # ------------------------------------------------------------------
    # Telegram notification
    # ------------------------------------------------------------------

    _TELEGRAM_EVENT_TYPES = {
        "alert.triggered",
        "order.filled",
        "order.cancelled",
        "signal.generated",
        "position.closed",
    }

    async def _send_telegram_if_enabled(
        self, event_type: str, payload: dict
    ) -> None:
        """Send a Telegram message for important trading events."""
        if event_type not in self._TELEGRAM_EVENT_TYPES:
            return

        try:
            from shared.core.config import settings

            if not getattr(settings, "notification_enabled", False):
                return
            bot_token = getattr(settings, "telegram_bot_token", None)
            chat_id = getattr(settings, "telegram_chat_id", None)
            if not bot_token or not chat_id:
                return

            from shared.clients.notification import NotificationClient

            msg = self._format_telegram_message(event_type, payload)
            client = NotificationClient(
                telegram_bot_token=bot_token,
                telegram_chat_id=chat_id,
                timeout_seconds=getattr(settings, "notification_timeout_seconds", 10),
                max_retries=getattr(settings, "notification_max_retries", 2),
            )
            async with client:
                result = await client.send_telegram(msg)
                if result.success:
                    logger.info("Telegram notification sent", event_type=event_type)
                else:
                    logger.warning(
                        "Telegram notification failed",
                        event_type=event_type,
                        error=result.error,
                    )
        except Exception as e:
            logger.warning("Telegram dispatch error: %s", str(e))

    @staticmethod
    def _format_telegram_message(event_type: str, payload: dict) -> str:
        """Build a human-readable Telegram message for the event."""
        if event_type == "alert.triggered":
            symbol = payload.get("symbol", "?")
            condition = payload.get("condition", "")
            target = payload.get("target_price", "")
            triggered = payload.get("triggered_price", "")
            return (
                f"\U0001F514 <b>가격 알림</b>\n"
                f"종목: <code>{symbol}</code>\n"
                f"조건: {condition}\n"
                f"목표가: {target}\n"
                f"체결가: {triggered}"
            )
        if event_type == "order.filled":
            symbol = payload.get("symbol", "?")
            side = payload.get("side", "")
            qty = payload.get("quantity", "")
            price = payload.get("price", "")
            return (
                f"\u2705 <b>주문 체결</b>\n"
                f"종목: <code>{symbol}</code>\n"
                f"{side} {qty}주 @ {price}"
            )
        if event_type == "order.cancelled":
            symbol = payload.get("symbol", "?")
            return f"\u274C <b>주문 취소</b>\n종목: <code>{symbol}</code>"
        if event_type == "signal.generated":
            symbol = payload.get("symbol", "?")
            signal = payload.get("signal", payload.get("action", ""))
            return (
                f"\U0001F4E1 <b>매매 신호</b>\n"
                f"종목: <code>{symbol}</code>\n"
                f"신호: {signal}"
            )
        if event_type == "position.closed":
            symbol = payload.get("symbol", "?")
            pnl = payload.get("realized_pnl", payload.get("pnl", ""))
            return (
                f"\U0001F4B0 <b>포지션 청산</b>\n"
                f"종목: <code>{symbol}</code>\n"
                f"실현 손익: {pnl}"
            )
        return f"\U0001F4AC <b>{event_type}</b>\n{json.dumps(payload, ensure_ascii=False)[:300]}"


# ============================================================================
# Singleton & Lifecycle helpers
# ============================================================================

_dispatcher_instance: Optional[OutboxEventDispatcher] = None


def get_outbox_dispatcher() -> OutboxEventDispatcher:
    """Return the singleton OutboxEventDispatcher."""
    global _dispatcher_instance
    if _dispatcher_instance is None:
        _dispatcher_instance = OutboxEventDispatcher()
    return _dispatcher_instance


async def start_outbox_dispatcher() -> None:
    """App startup hook -- start the outbox event dispatcher."""
    dispatcher = get_outbox_dispatcher()
    await dispatcher.start()


async def stop_outbox_dispatcher() -> None:
    """App shutdown hook -- stop the outbox event dispatcher."""
    dispatcher = get_outbox_dispatcher()
    await dispatcher.stop()
