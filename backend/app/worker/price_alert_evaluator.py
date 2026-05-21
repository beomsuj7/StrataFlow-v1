"""
Price Alert Evaluator Worker

Subscribes to the Redis "market_data" channel and evaluates incoming price
ticks against all active user-defined price alerts.  When a condition is met
the alert entity is triggered, persisted, and an ALERT_TRIGGERED outbox event
is emitted so downstream consumers (WebSocket, notifications) can react.

Architecture:
    KIS WebSocket -> Redis Pub/Sub ("market_data") -> **this worker** -> DB + Outbox
"""
import asyncio
from decimal import Decimal, InvalidOperation
from typing import Dict, Optional, Tuple

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)

# Batch window: accumulate ticks for this duration before evaluating
_BATCH_INTERVAL_SECONDS = 1.0


class PriceAlertEvaluator:
    """실시간 시세를 수신하여 가격 알림을 평가하는 백그라운드 워커.

    라이프사이클:
        evaluator = PriceAlertEvaluator()
        await evaluator.start()   # startup hook
        ...
        await evaluator.stop()    # shutdown hook

    최적화: 틱마다 DB 세션을 생성하지 않고, 최신 가격을 버퍼에 누적한 뒤
    _BATCH_INTERVAL_SECONDS 마다 단일 세션으로 일괄 평가한다.
    """

    def __init__(self) -> None:
        self._is_running = False
        self._should_stop = False
        self._worker_task: Optional[asyncio.Task] = None
        self._flush_task: Optional[asyncio.Task] = None
        # Buffer: symbol -> latest price (only the most recent tick matters)
        self._price_buffer: Dict[str, Decimal] = {}

    @property
    def is_running(self) -> bool:
        return self._is_running

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Redis Pub/Sub 구독을 시작하고 평가 루프를 기동한다."""
        if self._is_running:
            logger.warning("PriceAlertEvaluator is already running")
            return

        self._should_stop = False
        self._worker_task = asyncio.create_task(self._run())
        self._flush_task = asyncio.create_task(self._flush_loop())
        logger.info("PriceAlertEvaluator started")

    async def stop(self) -> None:
        """평가 루프를 안전하게 종료한다."""
        if not self._is_running and (self._worker_task is None or self._worker_task.done()):
            return

        self._should_stop = True

        for task in (self._worker_task, self._flush_task):
            if task and not task.done():
                try:
                    await asyncio.wait_for(task, timeout=10.0)
                except asyncio.TimeoutError:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass

        self._is_running = False
        logger.info("PriceAlertEvaluator stopped")

    # ------------------------------------------------------------------
    # Core loop
    # ------------------------------------------------------------------

    async def _run(self) -> None:
        """Redis 'market_data' 채널을 구독하고 수신 메시지마다 알림을 평가한다."""
        self._is_running = True

        try:
            from app.infrastructure.messaging import get_pubsub_manager

            pubsub_manager = get_pubsub_manager()
            if not pubsub_manager.is_connected:
                await pubsub_manager.connect()

            async def _on_market_data(channel: str, message: dict) -> None:
                """Redis Pub/Sub 콜백 -- 시세 메시지 수신 시 알림을 평가한다."""
                await self._handle_tick_data(message)

            await pubsub_manager.subscribe("market_data", _on_market_data)
            logger.info("PriceAlertEvaluator subscribed to 'market_data' channel")

            # Keep the worker alive until stop is requested
            while not self._should_stop:
                await asyncio.sleep(1.0)

            # Unsubscribe on shutdown
            await pubsub_manager.unsubscribe("market_data")

        except Exception as e:
            logger.error("PriceAlertEvaluator fatal error", error=str(e), exc_info=True)
        finally:
            self._is_running = False

    # ------------------------------------------------------------------
    # Tick handler -- buffer only, no DB access
    # ------------------------------------------------------------------

    async def _handle_tick_data(self, data: dict) -> None:
        """파싱된 시세 딕셔너리로부터 종목/가격을 추출하고 버퍼에 저장한다."""
        try:
            symbol: str = data.get("symbol", "")
            raw_price = data.get("price")

            if not symbol or raw_price is None:
                return

            try:
                current_price = Decimal(str(raw_price))
            except (InvalidOperation, ValueError):
                return

            # Buffer latest price -- overwrites previous tick for same symbol
            self._price_buffer[symbol] = current_price

        except Exception as e:
            logger.error("Tick 처리 실패", error=str(e), exc_info=True)

    # ------------------------------------------------------------------
    # Periodic flush -- evaluate buffered symbols in a single DB session
    # ------------------------------------------------------------------

    async def _flush_loop(self) -> None:
        """주기적으로 버퍼를 비우고 DB 세션 하나로 일괄 평가한다."""
        while not self._should_stop:
            await asyncio.sleep(_BATCH_INTERVAL_SECONDS)
            if not self._price_buffer:
                continue

            # Snapshot & clear buffer atomically
            batch = self._price_buffer.copy()
            self._price_buffer.clear()

            await self._evaluate_batch(batch)

    async def _evaluate_batch(self, batch: Dict[str, Decimal]) -> None:
        """단일 DB 세션으로 여러 종목의 알림을 일괄 평가한다."""
        try:
            from shared.database.session import get_session

            async with get_session() as session:
                from app.infrastructure.database.repositories.price_alert_repository import (
                    PriceAlertRepository,
                )
                from app.application.services.price_alert_service import PriceAlertService

                repo = PriceAlertRepository(session)
                service = PriceAlertService(repo)

                all_triggered = []
                for symbol, current_price in batch.items():
                    try:
                        triggered = await service.evaluate_price(symbol, current_price)
                        if triggered:
                            all_triggered.extend(triggered)
                    except Exception as e:
                        logger.error(
                            "알림 평가 실패",
                            symbol=symbol,
                            error=str(e),
                        )

                if all_triggered:
                    logger.info(
                        "알림 트리거 완료",
                        triggered_count=len(all_triggered),
                        alert_ids=[a.id for a in all_triggered],
                    )
                    await self._publish_triggered_events(session, all_triggered)

        except Exception as e:
            logger.error(
                "알림 일괄 평가 DB 오류",
                batch_size=len(batch),
                error=str(e),
                exc_info=True,
            )

    async def _publish_triggered_events(self, session, triggered_alerts) -> None:
        """트리거된 알림에 대해 Outbox 이벤트를 발행한다."""
        try:
            from app.infrastructure.database.outbox import TransactionalOutbox, EventType
            from shared.core.redis_client import get_redis, RedisClient

            raw_redis = await get_redis()
            redis_client = RedisClient(raw_redis)
            outbox = TransactionalOutbox(redis_client)

            for alert in triggered_alerts:
                await outbox.add_event(
                    session=session,
                    event_type=EventType.ALERT_TRIGGERED,
                    aggregate_id=str(alert.id),
                    aggregate_type="PriceAlert",
                    payload={
                        "alert_id": alert.id,
                        "user_id": alert.user_id,
                        "symbol": alert.symbol,
                        "condition": alert.condition.value,
                        "target_price": str(alert.target_price),
                        "triggered_price": str(alert.triggered_price),
                        "triggered_at": alert.triggered_at.isoformat() if alert.triggered_at else None,
                    },
                )
            await session.commit()
        except Exception as e:
            # Non-fatal -- alert is already triggered & persisted
            logger.warning("Outbox 이벤트 발행 실패 (알림은 이미 트리거됨)", error=str(e))


# ============================================================================
# Singleton & Lifecycle helpers
# ============================================================================

_evaluator_instance: Optional[PriceAlertEvaluator] = None


def get_price_alert_evaluator() -> PriceAlertEvaluator:
    """싱글톤 PriceAlertEvaluator 인스턴스를 반환한다."""
    global _evaluator_instance
    if _evaluator_instance is None:
        _evaluator_instance = PriceAlertEvaluator()
    return _evaluator_instance


async def start_price_alert_evaluator() -> None:
    """앱 startup 시 호출 -- 알림 평가 워커를 기동한다."""
    evaluator = get_price_alert_evaluator()
    await evaluator.start()


async def stop_price_alert_evaluator() -> None:
    """앱 shutdown 시 호출 -- 알림 평가 워커를 종료한다."""
    evaluator = get_price_alert_evaluator()
    await evaluator.stop()
