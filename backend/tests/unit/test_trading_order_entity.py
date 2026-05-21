"""
Unit Tests -- Trading Order Entity (VOs + Pure Functions)

Tests: is_order_modifiable, is_order_cancellable, check_price_deviation,
       build_order_response_data, VO immutability, constants
"""
from __future__ import annotations

import dataclasses
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.order import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from shared.core.timezone import KST
from app.domain.entities.trading_order import (
    CANCEL_BROKER_ORDER_TYPE,
    CANCELLABLE_STATUSES,
    MAX_PRICE_DEVIATION_PERCENT,
    MODIFIABLE_STATUSES,
    CircuitBreakerCheck,
    OrderResponseData,
    PriceDeviationCheck,
    build_order_response_data,
    check_price_deviation,
    find_open_circuit_breaker,
    is_order_cancellable,
    is_order_modifiable,
)


# -- Helpers ----------------------------------------------------

def _make_order(**overrides) -> Order:
    """Factory for an Order with sensible defaults."""
    defaults = dict(
        id=uuid4(),
        account_id="acc-001",
        symbol="005930",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=10,
        price=Decimal("70000"),
        filled_quantity=0,
        status=OrderStatus.PENDING,
        broker_order_id="BRK-001",
        rejection_reason=None,
        strategy_id=None,
        average_fill_price=None,
        created_at=datetime(2025, 1, 1, tzinfo=KST),
        updated_at=datetime(2025, 1, 1, tzinfo=KST),
    )
    defaults.update(overrides)
    return Order(**defaults)


# ===============================================================
# Constants
# ===============================================================

class TestConstants:
    def test_modifiable_statuses(self):
        assert OrderStatus.PENDING in MODIFIABLE_STATUSES
        assert OrderStatus.SUBMITTED in MODIFIABLE_STATUSES
        assert OrderStatus.ACCEPTED not in MODIFIABLE_STATUSES
        assert OrderStatus.FILLED not in MODIFIABLE_STATUSES
        assert OrderStatus.CANCELLED not in MODIFIABLE_STATUSES

    def test_cancellable_statuses(self):
        assert OrderStatus.PENDING in CANCELLABLE_STATUSES
        assert OrderStatus.SUBMITTED in CANCELLABLE_STATUSES
        assert OrderStatus.ACCEPTED in CANCELLABLE_STATUSES
        assert OrderStatus.FILLED not in CANCELLABLE_STATUSES
        assert OrderStatus.CANCELLED not in CANCELLABLE_STATUSES

    def test_max_price_deviation(self):
        assert MAX_PRICE_DEVIATION_PERCENT == Decimal("10.0")

    def test_cancel_broker_order_type(self):
        assert CANCEL_BROKER_ORDER_TYPE == "00"

    def test_frozensets_are_immutable(self):
        with pytest.raises(AttributeError):
            MODIFIABLE_STATUSES.add(OrderStatus.FILLED)  # type: ignore[attr-defined]
        with pytest.raises(AttributeError):
            CANCELLABLE_STATUSES.add(OrderStatus.FILLED)  # type: ignore[attr-defined]


# ===============================================================
# is_order_modifiable
# ===============================================================

class TestIsOrderModifiable:
    def test_pending(self):
        assert is_order_modifiable(OrderStatus.PENDING) is True

    def test_submitted(self):
        assert is_order_modifiable(OrderStatus.SUBMITTED) is True

    def test_accepted_not_modifiable(self):
        assert is_order_modifiable(OrderStatus.ACCEPTED) is False

    def test_filled_not_modifiable(self):
        assert is_order_modifiable(OrderStatus.FILLED) is False

    def test_cancelled_not_modifiable(self):
        assert is_order_modifiable(OrderStatus.CANCELLED) is False

    def test_rejected_not_modifiable(self):
        assert is_order_modifiable(OrderStatus.REJECTED) is False

    def test_partially_filled_not_modifiable(self):
        assert is_order_modifiable(OrderStatus.PARTIALLY_FILLED) is False

    def test_expired_not_modifiable(self):
        assert is_order_modifiable(OrderStatus.EXPIRED) is False


# ===============================================================
# is_order_cancellable
# ===============================================================

class TestIsOrderCancellable:
    def test_pending(self):
        assert is_order_cancellable(OrderStatus.PENDING) is True

    def test_submitted(self):
        assert is_order_cancellable(OrderStatus.SUBMITTED) is True

    def test_accepted(self):
        assert is_order_cancellable(OrderStatus.ACCEPTED) is True

    def test_filled_not_cancellable(self):
        assert is_order_cancellable(OrderStatus.FILLED) is False

    def test_cancelled_not_cancellable(self):
        assert is_order_cancellable(OrderStatus.CANCELLED) is False

    def test_rejected_not_cancellable(self):
        assert is_order_cancellable(OrderStatus.REJECTED) is False

    def test_partially_filled_cancellable(self):
        """AP-30: PARTIALLY_FILLED orders ARE cancellable (Cycle 04 fix)."""
        assert is_order_cancellable(OrderStatus.PARTIALLY_FILLED) is True

    def test_expired_not_cancellable(self):
        assert is_order_cancellable(OrderStatus.EXPIRED) is False


# ===============================================================
# check_price_deviation
# ===============================================================

class TestCheckPriceDeviation:
    def test_buy_within_limit(self):
        result = check_price_deviation(Decimal("105"), Decimal("100"), "BUY")
        assert result.is_valid is True
        assert result.deviation_percent == 5.0
        assert result.error_code == ""

    def test_buy_exceeds_limit(self):
        result = check_price_deviation(Decimal("115"), Decimal("100"), "BUY")
        assert result.is_valid is False
        assert result.deviation_percent == 15.0
        assert result.error_code == "PRICE_TOO_HIGH"
        assert "115" in result.message

    def test_buy_exactly_at_limit(self):
        result = check_price_deviation(Decimal("110"), Decimal("100"), "BUY")
        assert result.is_valid is True
        assert result.deviation_percent == 10.0

    def test_sell_within_limit(self):
        result = check_price_deviation(Decimal("95"), Decimal("100"), "SELL")
        assert result.is_valid is True

    def test_sell_exceeds_limit(self):
        result = check_price_deviation(Decimal("85"), Decimal("100"), "SELL")
        assert result.is_valid is False
        assert result.deviation_percent == 15.0
        assert result.error_code == "PRICE_TOO_LOW"
        assert "85" in result.message

    def test_sell_exactly_at_limit(self):
        result = check_price_deviation(Decimal("90"), Decimal("100"), "SELL")
        assert result.is_valid is True

    def test_zero_market_price_always_valid(self):
        result = check_price_deviation(Decimal("100"), Decimal("0"), "BUY")
        assert result.is_valid is True
        assert result.deviation_percent == 0.0

    def test_negative_market_price_always_valid(self):
        result = check_price_deviation(Decimal("100"), Decimal("-10"), "BUY")
        assert result.is_valid is True

    def test_buy_below_market(self):
        """BUY below market is always valid (good deal)."""
        result = check_price_deviation(Decimal("80"), Decimal("100"), "BUY")
        assert result.is_valid is True

    def test_sell_above_market(self):
        """SELL above market is always valid (good deal)."""
        result = check_price_deviation(Decimal("120"), Decimal("100"), "SELL")
        assert result.is_valid is True

    def test_custom_max_deviation(self):
        result = check_price_deviation(
            Decimal("106"), Decimal("100"), "BUY", max_deviation=Decimal("5.0"),
        )
        assert result.is_valid is False
        assert result.error_code == "PRICE_TOO_HIGH"

    def test_exact_same_price(self):
        result = check_price_deviation(Decimal("100"), Decimal("100"), "BUY")
        assert result.is_valid is True
        assert result.deviation_percent == 0.0


# ===============================================================
# build_order_response_data
# ===============================================================

class TestBuildOrderResponseData:
    def test_basic_conversion(self):
        order = _make_order()
        data = build_order_response_data(order)
        assert isinstance(data, OrderResponseData)
        assert data.symbol == "005930"
        assert data.side == "BUY"
        assert data.order_type == "LIMIT"
        assert data.quantity == 10
        assert data.filled_quantity == 0
        assert data.price == Decimal("70000")
        assert data.status == "PENDING"

    def test_id_to_string(self):
        oid = uuid4()
        order = _make_order(id=oid)
        data = build_order_response_data(order)
        assert data.id == str(oid)

    def test_account_id_to_string(self):
        order = _make_order(account_id="acc-123")
        data = build_order_response_data(order)
        assert data.account_id == "acc-123"

    def test_none_id(self):
        order = _make_order()
        order.id = None
        data = build_order_response_data(order)
        assert data.id == ""

    def test_strategy_id_to_string(self):
        order = _make_order(strategy_id="strat-1")
        data = build_order_response_data(order)
        assert data.strategy_id == "strat-1"

    def test_strategy_id_none(self):
        order = _make_order(strategy_id=None)
        data = build_order_response_data(order)
        assert data.strategy_id is None

    def test_filled_quantity_none_defaults_zero(self):
        order = _make_order()
        order.filled_quantity = None
        data = build_order_response_data(order)
        assert data.filled_quantity == 0

    def test_timestamps(self):
        ts = datetime(2025, 6, 1, 12, 0, tzinfo=KST)
        order = _make_order(created_at=ts, updated_at=ts)
        data = build_order_response_data(order)
        assert data.created_at == ts
        assert data.updated_at == ts

    def test_broker_order_id_preserved(self):
        order = _make_order(broker_order_id="BRK-999")
        data = build_order_response_data(order)
        assert data.broker_order_id == "BRK-999"

    def test_rejection_reason_preserved(self):
        order = _make_order(rejection_reason="Insufficient funds")
        data = build_order_response_data(order)
        assert data.rejection_reason == "Insufficient funds"


# ===============================================================
# VO Immutability
# ===============================================================

class TestVOImmutability:
    def test_price_deviation_check_frozen(self):
        vo = PriceDeviationCheck(True, 5.0, "", "")
        with pytest.raises(dataclasses.FrozenInstanceError):
            vo.is_valid = False  # type: ignore[misc]

    def test_order_response_data_frozen(self):
        vo = OrderResponseData(
            id="1", account_id="a", symbol="005930", side="BUY",
            order_type="LIMIT", quantity=1, filled_quantity=0,
            price=None, average_fill_price=None, status="PENDING",
            broker_order_id=None, rejection_reason=None,
            strategy_id=None, created_at=None, updated_at=None,
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            vo.quantity = 99  # type: ignore[misc]

    def test_circuit_breaker_check_frozen(self):
        vo = CircuitBreakerCheck("kis_api", False, 0, "CLOSED")
        with pytest.raises(dataclasses.FrozenInstanceError):
            vo.is_open = True  # type: ignore[misc]


# ===============================================================
# find_open_circuit_breaker
# ===============================================================

class TestFindOpenCircuitBreaker:
    def test_all_closed(self):
        checks = [
            CircuitBreakerCheck("kis_api", False, 0, "CLOSED"),
            CircuitBreakerCheck("trading", False, 0, "CLOSED"),
        ]
        assert find_open_circuit_breaker(checks) is None

    def test_first_open_returned(self):
        checks = [
            CircuitBreakerCheck("kis_api", True, 5, "OPEN"),
            CircuitBreakerCheck("trading", False, 0, "CLOSED"),
        ]
        result = find_open_circuit_breaker(checks)
        assert result is not None
        assert result.service_name == "kis_api"
        assert result.failure_count == 5

    def test_second_open_returned(self):
        checks = [
            CircuitBreakerCheck("kis_api", False, 0, "CLOSED"),
            CircuitBreakerCheck("trading", True, 3, "OPEN"),
        ]
        result = find_open_circuit_breaker(checks)
        assert result is not None
        assert result.service_name == "trading"

    def test_empty_list(self):
        assert find_open_circuit_breaker([]) is None

    def test_all_open_returns_first(self):
        checks = [
            CircuitBreakerCheck("a", True, 1, "OPEN"),
            CircuitBreakerCheck("b", True, 2, "OPEN"),
        ]
        result = find_open_circuit_breaker(checks)
        assert result is not None
        assert result.service_name == "a"


# ===============================================================
# SL/TP -- Stop-Loss & Take-Profit Propagation
# ===============================================================

class TestStopLossTakeProfitResponseData:
    """Verify SL/TP are carried from Order entity -> OrderResponseData."""

    def test_stop_loss_propagated(self):
        order = _make_order(stop_loss=Decimal("68000"))
        data = build_order_response_data(order)
        assert data.stop_loss == Decimal("68000")

    def test_take_profit_propagated(self):
        order = _make_order(take_profit=Decimal("72000"))
        data = build_order_response_data(order)
        assert data.take_profit == Decimal("72000")

    def test_both_propagated(self):
        order = _make_order(stop_loss=Decimal("68000"), take_profit=Decimal("72000"))
        data = build_order_response_data(order)
        assert data.stop_loss == Decimal("68000")
        assert data.take_profit == Decimal("72000")

    def test_none_by_default(self):
        order = _make_order()
        data = build_order_response_data(order)
        assert data.stop_loss is None
        assert data.take_profit is None

    def test_frozen_with_sl_tp(self):
        order = _make_order(stop_loss=Decimal("68000"))
        data = build_order_response_data(order)
        with pytest.raises(dataclasses.FrozenInstanceError):
            data.stop_loss = Decimal("0")  # type: ignore[misc]
