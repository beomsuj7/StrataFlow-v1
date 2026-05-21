"""
Position Price Updater Worker

Subscribes to the Redis "market_data" channel and periodically updates
all open positions' current_price and unrealized_pnl in the DB.

Also implements a DB-level stop-loss monitor: if any position's loss
exceeds the configurable threshold, it flags the position for action.

Architecture:
    KIS WebSocket -> Redis Pub/Sub ("market_data") -> **this worker** -> DB update
"""
import asyncio
from decimal import Decimal, InvalidOperation
from typing import Dict, Optional

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)

# How often to flush price updates to DB (seconds)
_FLUSH_INTERVAL_SECONDS = 30.0

# Hard stop-loss percentage for DB-level monitoring
_HARD_STOP_LOSS_PCT = Decimal("-10")


class PositionPriceUpdater:
    """백그라운드 워커: 실시간 시세로 positions 테이블 current_price 갱신.

    라이프사이클:
        updater = PositionPriceUpdater()
        await updater.start()   # startup hook
        ...
        await updater.stop()    # shutdown hook
    """

    def __init__(self) -> None:
        self._is_running = False
        self._should_stop = False
        self._worker_task: Optional[asyncio.Task] = None
        self._flush_task: Optional[asyncio.Task] = None
        # Buffer: symbol -> latest price
        self._price_buffer: Dict[str, Decimal] = {}

    @property
    def is_running(self) -> bool:
        return self._is_running

    async def start(self) -> None:
        """Start the worker."""
        if self._is_running:
            return
        self._should_stop = False
        self._is_running = True
        self._worker_task = asyncio.create_task(self._run())
        self._flush_task = asyncio.create_task(self._flush_loop())
        logger.info("PositionPriceUpdater started")

    async def stop(self) -> None:
        """Gracefully stop the worker."""
        self._should_stop = True
        for task in (self._worker_task, self._flush_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
        self._is_running = False
        logger.info("PositionPriceUpdater stopped")

    # ------------------------------------------------------------------
    # Redis subscription: accumulate latest prices
    # ------------------------------------------------------------------

    async def _run(self) -> None:
        """Subscribe to market_data channel via PubSub manager."""
        self._is_running = True
        try:
            from app.infrastructure.messaging import get_pubsub_manager

            pubsub_manager = get_pubsub_manager()
            if not pubsub_manager.is_connected:
                await pubsub_manager.connect()

            async def _on_market_data(channel: str, message: dict) -> None:
                """Redis Pub/Sub callback — buffer the latest price."""
                try:
                    symbol = message.get("symbol", "")
                    raw_price = message.get("price")
                    if symbol and raw_price is not None:
                        self._price_buffer[symbol] = Decimal(str(raw_price))
                except (InvalidOperation, KeyError, TypeError):
                    pass

            await pubsub_manager.subscribe("market_data", _on_market_data)
            logger.info("PositionPriceUpdater subscribed to 'market_data' channel")

            while not self._should_stop:
                await asyncio.sleep(1.0)

            await pubsub_manager.unsubscribe("market_data")
        except Exception as exc:
            logger.error("PositionPriceUpdater fatal error: %s", exc, exc_info=True)
        finally:
            self._is_running = False

    # ------------------------------------------------------------------
    # Periodic flush: update DB positions with latest prices
    # ------------------------------------------------------------------

    async def _flush_loop(self) -> None:
        """Periodically flush buffered prices to DB and check stop-loss."""
        try:
            while not self._should_stop:
                await asyncio.sleep(_FLUSH_INTERVAL_SECONDS)
                if self._price_buffer:
                    await self._update_positions()
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error("PositionPriceUpdater flush loop error: %s", exc)

    async def _update_positions(self) -> None:
        """Update all open positions' current_price and unrealized_pnl."""
        prices = dict(self._price_buffer)  # snapshot

        try:
            from shared.database.session import get_session_factory
            from sqlalchemy import text as sa_text

            session_factory = get_session_factory()
            async with session_factory() as session:
                # Get all open positions
                result = await session.execute(sa_text("""
                    SELECT id, symbol, quantity, average_price
                    FROM positions
                    WHERE closed_at IS NULL AND quantity > 0
                """))
                rows = result.fetchall()

                if not rows:
                    return

                updated = 0
                stop_loss_alerts = []

                for row in rows:
                    pos_id, symbol, quantity, avg_price = row
                    current_price = prices.get(symbol)
                    if current_price is None or avg_price is None or avg_price == 0:
                        continue

                    avg_price_dec = Decimal(str(avg_price))
                    unrealized_pnl = (current_price - avg_price_dec) * quantity
                    roi_pct = ((current_price - avg_price_dec) / avg_price_dec) * 100

                    # Update DB
                    await session.execute(sa_text("""
                        UPDATE positions
                        SET current_price = :price,
                            unrealized_pnl = :pnl,
                            last_updated = NOW()
                        WHERE id = :id
                    """), {
                        "price": float(current_price),
                        "pnl": float(unrealized_pnl),
                        "id": pos_id,
                    })
                    updated += 1

                    # Check stop-loss
                    if roi_pct <= _HARD_STOP_LOSS_PCT:
                        stop_loss_alerts.append({
                            "symbol": symbol,
                            "roi_pct": float(roi_pct),
                            "current_price": float(current_price),
                            "avg_price": float(avg_price_dec),
                        })

                await session.commit()

                if updated:
                    logger.debug(
                        "Updated %d position prices (%d symbols in buffer)",
                        updated, len(prices),
                    )

                # Log stop-loss warnings
                for alert in stop_loss_alerts:
                    logger.warning(
                        "STOP_LOSS_BREACH: %s at %.1f%% (avg=%s, cur=%s)",
                        alert["symbol"], alert["roi_pct"],
                        alert["avg_price"], alert["current_price"],
                    )

                # Publish stop-loss alerts via Redis for frontend/bot consumption
                if stop_loss_alerts:
                    await self._publish_stop_loss_alerts(stop_loss_alerts)

        except Exception as exc:
            logger.error("Failed to update position prices: %s", exc)

    async def _publish_stop_loss_alerts(self, alerts: list) -> None:
        """Publish stop-loss breach alerts via Redis."""
        try:
            from app.infrastructure.messaging import get_pubsub_manager

            pubsub_manager = get_pubsub_manager()
            if not pubsub_manager.is_connected:
                return

            for alert in alerts:
                message = {
                    "type": "STOP_LOSS_BREACH",
                    "symbol": alert["symbol"],
                    "roi_pct": alert["roi_pct"],
                    "current_price": alert["current_price"],
                    "avg_price": alert["avg_price"],
                }
                await pubsub_manager.publish("position_alerts", message)
        except Exception as exc:
            logger.debug("Failed to publish stop-loss alerts: %s", exc)


# ------------------------------------------------------------------
# Module-level singleton & lifecycle helpers
# ------------------------------------------------------------------

_updater: Optional[PositionPriceUpdater] = None


async def start_position_price_updater() -> None:
    """Start the singleton PositionPriceUpdater."""
    global _updater
    if _updater is None:
        _updater = PositionPriceUpdater()
    await _updater.start()


async def stop_position_price_updater() -> None:
    """Stop the singleton PositionPriceUpdater."""
    global _updater
    if _updater is not None:
        await _updater.stop()
        _updater = None
