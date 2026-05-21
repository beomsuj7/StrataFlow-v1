"""
Application DTOs -- Typed Data Transfer Objects
===============================================

Framework-agnostic dataclasses for Router ↔ Service data transfer.
Decouples API schemas (FastAPI Pydantic models) from service internals.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID


# -----------------------------------------------------------------------------
# Order DTOs
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class PlaceOrderDTO:
    """Input DTO: Router -> TradingService for order placement."""
    symbol: str
    side: str  # "BUY" | "SELL"
    quantity: int
    order_type: str  # "MARKET" | "LIMIT"
    price: Optional[Decimal] = None
    strategy_id: Optional[str] = None
    account_id: Optional[str] = None


@dataclass(frozen=True)
class CancelOrderDTO:
    """Input DTO: Router -> TradingService for order cancellation."""
    order_id: str
    branch: str = ""
    quantity: int = 0  # 0 = cancel full


@dataclass(frozen=True)
class OrderResultDTO:
    """Output DTO: TradingService -> Router after order execution."""
    success: bool
    order_id: Optional[str] = None
    broker_order_id: Optional[str] = None
    symbol: Optional[str] = None
    side: Optional[str] = None
    quantity: int = 0
    filled_quantity: int = 0
    price: Optional[Decimal] = None
    average_fill_price: Optional[Decimal] = None
    status: str = "UNKNOWN"
    commission: Decimal = Decimal("0")
    rejection_reason: Optional[str] = None
    message: str = ""
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class OrderListDTO:
    """Output DTO: list of open/recent orders."""
    orders: List[OrderSummaryDTO] = field(default_factory=list)
    total: int = 0


@dataclass(frozen=True)
class OrderSummaryDTO:
    """Lightweight view of a single order."""
    order_id: str
    symbol: str
    side: str
    order_type: str
    quantity: int
    filled_quantity: int = 0
    price: Optional[Decimal] = None
    status: str = "UNKNOWN"
    created_at: Optional[datetime] = None


# -----------------------------------------------------------------------------
# Position DTOs
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class PositionDTO:
    """Output DTO: single position summary."""
    id: Optional[UUID] = None
    account_id: Optional[str] = None
    symbol: str = ""
    quantity: int = 0
    average_price: Decimal = Decimal("0")
    current_price: Optional[Decimal] = None
    cost_basis: Decimal = Decimal("0")
    current_value: Optional[Decimal] = None
    unrealized_pnl: Optional[Decimal] = None
    unrealized_pnl_pct: Optional[Decimal] = None
    strategy_name: Optional[str] = None
    opened_at: Optional[datetime] = None


@dataclass(frozen=True)
class PositionListDTO:
    """Output DTO: portfolio positions list."""
    positions: List[PositionDTO] = field(default_factory=list)
    total_value: Decimal = Decimal("0")
    total_unrealized_pnl: Decimal = Decimal("0")


# -----------------------------------------------------------------------------
# Balance / Account DTOs
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class BalanceDTO:
    """Output DTO: account balance summary."""
    total_equity: Decimal = Decimal("0")
    cash_balance: Decimal = Decimal("0")
    available_cash: Decimal = Decimal("0")
    stock_value: Decimal = Decimal("0")
    unrealized_pnl: Decimal = Decimal("0")
    currency: str = "KRW"
    raw: Dict[str, Any] = field(default_factory=dict)


# -----------------------------------------------------------------------------
# Trade Execution DTOs
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class TradeExecutionResultDTO:
    """Output DTO: result from buy/sell execution (combines order + fee info)."""
    success: bool
    order_id: Optional[str] = None
    broker_order_id: Optional[str] = None
    symbol: str = ""
    side: str = ""
    filled_quantity: int = 0
    average_price: Decimal = Decimal("0")
    commission: Decimal = Decimal("0")
    tax: Decimal = Decimal("0")
    total_cost: Decimal = Decimal("0")
    message: str = ""


# -----------------------------------------------------------------------------
# Price / Quote DTOs
# -----------------------------------------------------------------------------

@dataclass(frozen=True)
class PriceQuoteDTO:
    """Output DTO: current price inquiry result."""
    symbol: str
    current_price: Decimal = Decimal("0")
    change: Decimal = Decimal("0")
    change_pct: Decimal = Decimal("0")
    volume: int = 0
    timestamp: Optional[datetime] = None
    raw: Dict[str, Any] = field(default_factory=dict)
