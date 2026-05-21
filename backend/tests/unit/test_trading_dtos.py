"""
Unit Tests -- Application Trading DTOs
=======================================
"""
from __future__ import annotations

import pytest
from dataclasses import FrozenInstanceError
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from app.application.dtos.trading import (
    BalanceDTO,
    CancelOrderDTO,
    OrderResultDTO,
    OrderSummaryDTO,
    PlaceOrderDTO,
    PositionDTO,
    PositionListDTO,
    PriceQuoteDTO,
    TradeExecutionResultDTO,
)

pytestmark = pytest.mark.unit


# =============================================================================
# PlaceOrderDTO
# =============================================================================

class TestPlaceOrderDTO:

    def test_create_with_required_fields(self):
        dto = PlaceOrderDTO(
            symbol="005930",
            side="BUY",
            quantity=10,
            order_type="LIMIT",
            price=Decimal("52300"),
            account_id="ACC001",
        )
        assert dto.symbol == "005930"
        assert dto.side == "BUY"
        assert dto.quantity == 10
        assert dto.order_type == "LIMIT"
        assert dto.price == Decimal("52300")
        assert dto.account_id == "ACC001"

    def test_optional_fields_default_none(self):
        dto = PlaceOrderDTO(
            symbol="005930",
            side="BUY",
            quantity=10,
            order_type="MARKET",
        )
        assert dto.price is None
        assert dto.strategy_id is None
        assert dto.account_id is None

    def test_frozen_immutable(self):
        dto = PlaceOrderDTO(
            symbol="005930", side="BUY", quantity=10, order_type="LIMIT"
        )
        with pytest.raises(FrozenInstanceError):
            dto.symbol = "000660"

    def test_sell_side(self):
        dto = PlaceOrderDTO(
            symbol="000660", side="SELL", quantity=5, order_type="LIMIT",
            price=Decimal("100000"),
        )
        assert dto.side == "SELL"


# =============================================================================
# OrderResultDTO
# =============================================================================

class TestOrderResultDTO:

    def test_success_result(self):
        dto = OrderResultDTO(
            success=True,
            order_id="ORD-001",
            symbol="005930",
            side="BUY",
            quantity=10,
            filled_quantity=10,
            price=Decimal("52300"),
            average_fill_price=Decimal("52300"),
            status="FILLED",
            commission=Decimal("78.45"),
        )
        assert dto.success is True
        assert dto.status == "FILLED"
        assert dto.filled_quantity == 10

    def test_failure_result(self):
        dto = OrderResultDTO(
            success=False,
            rejection_reason="Insufficient funds",
            status="REJECTED",
        )
        assert dto.success is False
        assert dto.rejection_reason == "Insufficient funds"

    def test_defaults(self):
        dto = OrderResultDTO(success=True)
        assert dto.order_id is None
        assert dto.quantity == 0
        assert dto.filled_quantity == 0
        assert dto.commission == Decimal("0")
        assert dto.status == "UNKNOWN"
        assert dto.raw == {}

    def test_frozen_immutable(self):
        dto = OrderResultDTO(success=True)
        with pytest.raises(FrozenInstanceError):
            dto.success = False


# =============================================================================
# CancelOrderDTO
# =============================================================================

class TestCancelOrderDTO:

    def test_create(self):
        dto = CancelOrderDTO(order_id="ORD-001")
        assert dto.order_id == "ORD-001"
        assert dto.branch == ""
        assert dto.quantity == 0  # 0 = cancel full

    def test_partial_cancel(self):
        dto = CancelOrderDTO(order_id="ORD-002", quantity=5)
        assert dto.quantity == 5

    def test_frozen(self):
        dto = CancelOrderDTO(order_id="ORD-001")
        with pytest.raises(FrozenInstanceError):
            dto.order_id = "ORD-002"


# =============================================================================
# BalanceDTO
# =============================================================================

class TestBalanceDTO:

    def test_defaults(self):
        dto = BalanceDTO()
        assert dto.total_equity == Decimal("0")
        assert dto.cash_balance == Decimal("0")
        assert dto.available_cash == Decimal("0")
        assert dto.stock_value == Decimal("0")
        assert dto.unrealized_pnl == Decimal("0")
        assert dto.currency == "KRW"
        assert dto.raw == {}

    def test_with_values(self):
        dto = BalanceDTO(
            total_equity=Decimal("10000000"),
            cash_balance=Decimal("5000000"),
            available_cash=Decimal("4500000"),
            stock_value=Decimal("5000000"),
            unrealized_pnl=Decimal("250000"),
        )
        assert dto.total_equity == Decimal("10000000")
        assert dto.stock_value == Decimal("5000000")

    def test_frozen(self):
        dto = BalanceDTO()
        with pytest.raises(FrozenInstanceError):
            dto.cash_balance = Decimal("999")


# =============================================================================
# PriceQuoteDTO
# =============================================================================

class TestPriceQuoteDTO:

    def test_create(self):
        now = datetime.now()
        dto = PriceQuoteDTO(
            symbol="005930",
            current_price=Decimal("52300"),
            change=Decimal("300"),
            change_pct=Decimal("0.58"),
            volume=1500000,
            timestamp=now,
        )
        assert dto.symbol == "005930"
        assert dto.current_price == Decimal("52300")
        assert dto.change == Decimal("300")
        assert dto.volume == 1500000
        assert dto.timestamp == now

    def test_defaults(self):
        dto = PriceQuoteDTO(symbol="000660")
        assert dto.current_price == Decimal("0")
        assert dto.change == Decimal("0")
        assert dto.volume == 0
        assert dto.timestamp is None

    def test_frozen(self):
        dto = PriceQuoteDTO(symbol="005930")
        with pytest.raises(FrozenInstanceError):
            dto.symbol = "000660"


# =============================================================================
# PositionDTO & PositionListDTO
# =============================================================================

class TestPositionDTO:

    def test_create_with_values(self):
        uid = uuid4()
        dto = PositionDTO(
            id=uid,
            account_id="ACC001",
            symbol="005930",
            quantity=100,
            average_price=Decimal("50000"),
            current_price=Decimal("55000"),
            cost_basis=Decimal("5000000"),
            current_value=Decimal("5500000"),
            unrealized_pnl=Decimal("500000"),
            unrealized_pnl_pct=Decimal("10"),
        )
        assert dto.id == uid
        assert dto.symbol == "005930"
        assert dto.unrealized_pnl == Decimal("500000")

    def test_defaults(self):
        dto = PositionDTO()
        assert dto.id is None
        assert dto.symbol == ""
        assert dto.quantity == 0
        assert dto.average_price == Decimal("0")

    def test_frozen(self):
        dto = PositionDTO(symbol="005930")
        with pytest.raises(FrozenInstanceError):
            dto.quantity = 999


class TestPositionListDTO:

    def test_empty(self):
        dto = PositionListDTO()
        assert dto.positions == []
        assert dto.total_value == Decimal("0")
        assert dto.total_unrealized_pnl == Decimal("0")

    def test_with_positions(self):
        p1 = PositionDTO(symbol="005930", quantity=10)
        p2 = PositionDTO(symbol="000660", quantity=20)
        dto = PositionListDTO(
            positions=[p1, p2],
            total_value=Decimal("10000000"),
            total_unrealized_pnl=Decimal("500000"),
        )
        assert len(dto.positions) == 2
        assert dto.total_value == Decimal("10000000")


# =============================================================================
# TradeExecutionResultDTO
# =============================================================================

class TestTradeExecutionResultDTO:

    def test_success(self):
        dto = TradeExecutionResultDTO(
            success=True,
            order_id="ORD-001",
            symbol="005930",
            side="BUY",
            filled_quantity=10,
            average_price=Decimal("52300"),
            commission=Decimal("78.45"),
            tax=Decimal("0"),
            total_cost=Decimal("523078.45"),
        )
        assert dto.success is True
        assert dto.tax == Decimal("0")

    def test_defaults(self):
        dto = TradeExecutionResultDTO(success=False)
        assert dto.symbol == ""
        assert dto.side == ""
        assert dto.filled_quantity == 0
        assert dto.commission == Decimal("0")

    def test_frozen(self):
        dto = TradeExecutionResultDTO(success=True)
        with pytest.raises(FrozenInstanceError):
            dto.success = False
