"""
Unit tests for Outbox Event -> WebSocket dispatch pipeline.

Tests:
- Domain routing: ``route_outbox_event()`` maps event types -> rooms
- ``OutboxEventEnvelope`` immutability
- ``OutboxEventDispatcher`` lifecycle (start / stop / double-start)
- ``_EVENT_ROOM_MAP`` completeness against ``EventType``
"""
from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from app.domain.entities.ws_connection import (
    OutboxEventEnvelope,
    route_outbox_event,
    _EVENT_ROOM_MAP,
)


# ------------------------------------------------------------------
# Domain: OutboxEventEnvelope VO
# ------------------------------------------------------------------

class TestOutboxEventEnvelope:
    """Frozen VO immutability and construction."""

    def test_create_envelope(self):
        env = OutboxEventEnvelope(room="orders", message={"type": "order_created"})
        assert env.room == "orders"
        assert env.message == {"type": "order_created"}

    def test_envelope_is_frozen(self):
        env = OutboxEventEnvelope(room="orders", message={})
        with pytest.raises(AttributeError):
            env.room = "positions"  # type: ignore[misc]


# ------------------------------------------------------------------
# Domain: route_outbox_event() pure function
# ------------------------------------------------------------------

class TestRouteOutboxEvent:
    """Tests the pure-function routing from outbox event types to WS rooms."""

    # -- Mapped event types --

    def test_route_alert_triggered(self):
        env = route_outbox_event(
            event_type="alert.triggered",
            payload={"alert_id": "a1", "symbol": "005930"},
            event_id="evt-001",
        )
        assert env is not None
        assert env.room == "system_alerts"
        assert env.message["type"] == "alert_triggered"
        assert env.message["event_id"] == "evt-001"
        assert env.message["data"]["alert_id"] == "a1"

    def test_route_order_placed(self):
        env = route_outbox_event(
            event_type="order.placed",
            payload={"order_id": "o1"},
            event_id="evt-002",
        )
        assert env is not None
        assert env.room == "orders"
        assert env.message["type"] == "order_created"

    def test_route_order_filled(self):
        env = route_outbox_event(
            event_type="order.filled",
            payload={"order_id": "o1"},
            event_id="evt-003",
        )
        assert env is not None
        assert env.room == "orders"
        assert env.message["type"] == "order_filled"

    def test_route_order_cancelled(self):
        env = route_outbox_event(
            event_type="order.cancelled",
            payload={},
            event_id="evt-004",
        )
        assert env is not None
        assert env.room == "orders"
        assert env.message["type"] == "order_cancelled"

    def test_route_position_opened(self):
        env = route_outbox_event(
            event_type="position.opened",
            payload={"symbol": "000660"},
            event_id="evt-005",
        )
        assert env is not None
        assert env.room == "positions"
        assert env.message["type"] == "position_opened"

    def test_route_position_closed(self):
        env = route_outbox_event(
            event_type="position.closed",
            payload={},
            event_id="evt-006",
        )
        assert env is not None
        assert env.room == "positions"
        assert env.message["type"] == "position_closed"

    def test_route_signal_generated(self):
        env = route_outbox_event(
            event_type="signal.generated",
            payload={"signal": "BUY"},
            event_id="evt-007",
        )
        assert env is not None
        assert env.room == "system_alerts"
        assert env.message["type"] == "signal_generated"

    def test_route_trade_executed(self):
        env = route_outbox_event(
            event_type="trade.executed",
            payload={"trade_id": "t1"},
            event_id="evt-008",
        )
        assert env is not None
        assert env.room == "orders"
        assert env.message["type"] == "trade_executed"

    def test_route_balance_updated(self):
        env = route_outbox_event(
            event_type="balance.updated",
            payload={"balance": "100000"},
            event_id="evt-009",
        )
        assert env is not None
        assert env.room == "positions"
        assert env.message["type"] == "balance_updated"

    # -- Unmapped event type --

    def test_route_unknown_returns_none(self):
        env = route_outbox_event(
            event_type="unknown.event",
            payload={},
            event_id="evt-999",
        )
        assert env is None

    # -- Timestamp propagation --

    def test_timestamp_propagated(self):
        env = route_outbox_event(
            event_type="alert.triggered",
            payload={"alert_id": "a1"},
            event_id="evt-010",
            created_at="2026-02-24T10:00:00+00:00",
        )
        assert env is not None
        assert env.message["timestamp"] == "2026-02-24T10:00:00+00:00"

    def test_timestamp_none_when_omitted(self):
        env = route_outbox_event(
            event_type="order.placed",
            payload={},
            event_id="evt-011",
        )
        assert env is not None
        assert env.message["timestamp"] is None


# ------------------------------------------------------------------
# Map completeness -- all EventType values should be mapped
# ------------------------------------------------------------------

class TestEventRoomMapCompleteness:
    """Ensure the routing map covers all defined outbox EventType values."""

    def test_all_event_types_mapped(self):
        from app.infrastructure.database.outbox import EventType

        for et in EventType:
            assert et.value in _EVENT_ROOM_MAP, (
                f"EventType.{et.name} ({et.value}) is not mapped in _EVENT_ROOM_MAP"
            )

    def test_all_mapped_rooms_are_valid(self):
        valid_rooms = {"orders", "positions", "system_alerts", "market_data"}
        for event_type, (room, _) in _EVENT_ROOM_MAP.items():
            assert room in valid_rooms, (
                f"Event type '{event_type}' maps to invalid room '{room}'"
            )


# ------------------------------------------------------------------
# OutboxEventDispatcher lifecycle (unit-level, no DB)
# ------------------------------------------------------------------

class TestOutboxEventDispatcherLifecycle:
    """Test dispatcher construction and property defaults."""

    def test_default_state(self):
        from app.worker.outbox_event_dispatcher import OutboxEventDispatcher

        d = OutboxEventDispatcher()
        assert d.is_running is False
        assert d.events_dispatched == 0

    def test_custom_params(self):
        from app.worker.outbox_event_dispatcher import OutboxEventDispatcher

        d = OutboxEventDispatcher(poll_interval=5.0, batch_size=100)
        assert d._poll_interval == 5.0
        assert d._batch_size == 100

    def test_stop_when_not_started_is_noop(self):
        """stop() on a never-started dispatcher should not raise."""
        import asyncio
        from app.worker.outbox_event_dispatcher import OutboxEventDispatcher

        d = OutboxEventDispatcher()
        asyncio.new_event_loop().run_until_complete(d.stop())  # should be safe


# ------------------------------------------------------------------
# Singleton helpers
# ------------------------------------------------------------------

class TestSingletonHelpers:
    """Ensure get/start/stop helpers work without side-effects at import time."""

    def test_get_outbox_dispatcher_returns_instance(self):
        from app.worker.outbox_event_dispatcher import (
            get_outbox_dispatcher,
            OutboxEventDispatcher,
            _dispatcher_instance,
        )

        # Reset singleton for isolation
        import app.worker.outbox_event_dispatcher as mod
        old = mod._dispatcher_instance
        mod._dispatcher_instance = None
        try:
            d = get_outbox_dispatcher()
            assert isinstance(d, OutboxEventDispatcher)
            # calling again returns same instance
            assert get_outbox_dispatcher() is d
        finally:
            mod._dispatcher_instance = old
