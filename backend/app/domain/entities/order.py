"""
Order Domain Entity

Pure business logic entity representing a trading order.
No external dependencies (database, API, etc.)
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class OrderType(str, Enum):
    """Order type enumeration"""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderSide(str, Enum):
    """Order side enumeration"""
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    """Order status enumeration"""
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    ACCEPTED = "ACCEPTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


@dataclass
class Order:
    """
    Domain entity representing a trading order.
    
    This is a pure business object with no infrastructure dependencies.
    """
    # Core attributes (required fields first)
    account_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: int
    
    # Identity
    id: UUID = field(default_factory=uuid4)
    
    # Optional attributes
    price: Optional[Decimal] = None  # None for MARKET orders
    stop_price: Optional[Decimal] = None  # For STOP orders
    limit_price: Optional[Decimal] = None  # For STOP_LIMIT orders
    
    # Risk management
    stop_loss: Optional[Decimal] = None   # Protective stop-loss price
    take_profit: Optional[Decimal] = None # Take-profit target price
    
    # Status
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: int = 0
    average_fill_price: Optional[Decimal] = None
    average_price: Optional[Decimal] = None  # Alias for compatibility
    
    # External identifiers
    broker_order_id: Optional[str] = None
    order_branch: Optional[str] = None  # Broker branch code (e.g., KRX_FWDG_ORD_ORGNO for KIS)
    client_order_id: Optional[str] = None
    
    # Timestamps
    created_at: datetime = field(default_factory=_now_kst)
    updated_at: datetime = field(default_factory=_now_kst)
    submitted_at: Optional[datetime] = None
    filled_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    
    # Strategy association
    strategy_id: Optional[str] = None
    
    # Metadata
    strategy_name: Optional[str] = None
    notes: Optional[str] = None
    commission: Optional[Decimal] = None
    rejection_reason: Optional[str] = None
    
    # Accounting: reserved cash amount for BUY orders (includes commission + slippage)
    # Used on cancel to release exactly what was reserved (prevent cash leak)
    reserved_cash_amount: Optional[Decimal] = None
    
    def __post_init__(self):
        """Validate order after initialization"""
        self.validate()
    
    def validate(self):
        """Validate order business rules"""
        if self.quantity <= 0:
            raise ValueError("Quantity must be positive")
        
        if self.order_type in (OrderType.LIMIT, OrderType.STOP_LIMIT):
            if self.price is None or self.price <= 0:
                raise ValueError(f"{self.order_type.value} order requires valid price")
        
        if self.order_type in (OrderType.STOP, OrderType.STOP_LIMIT):
            if self.stop_price is None or self.stop_price <= 0:
                raise ValueError(f"{self.order_type.value} order requires valid stop price")
        
        if self.filled_quantity < 0:
            raise ValueError("Filled quantity cannot be negative")
        
        if self.filled_quantity > self.quantity:
            raise ValueError("Filled quantity cannot exceed order quantity")
    
    def mark_as_submitted(self, broker_order_id: str, order_branch: Optional[str] = None):
        """Mark order as submitted to broker"""
        self.status = OrderStatus.SUBMITTED
        self.broker_order_id = broker_order_id
        self.order_branch = order_branch
        self.submitted_at = _now_kst()
    
    def mark_as_accepted(self):
        """Mark order as accepted by broker"""
        self.status = OrderStatus.ACCEPTED
    
    def partial_fill(self, quantity: int, price: Decimal):
        """Record partial fill"""
        if quantity <= 0:
            raise ValueError("Fill quantity must be positive")
        
        if self.filled_quantity + quantity > self.quantity:
            raise ValueError("Fill would exceed order quantity")
        
        # Update filled quantity
        old_filled = self.filled_quantity
        self.filled_quantity += quantity
        
        # Update average fill price
        if self.average_fill_price is None:
            self.average_fill_price = price
        else:
            total_value = (self.average_fill_price * old_filled) + (price * quantity)
            self.average_fill_price = total_value / self.filled_quantity
        
        # Update status
        if self.filled_quantity == self.quantity:
            self.status = OrderStatus.FILLED
            self.filled_at = _now_kst()
        else:
            self.status = OrderStatus.PARTIALLY_FILLED
    
    def complete_fill(self, price: Decimal):
        """Mark order as completely filled"""
        remaining = self.quantity - self.filled_quantity
        self.partial_fill(remaining, price)
    
    def cancel(self):
        """Cancel the order"""
        if self.status in (OrderStatus.FILLED, OrderStatus.CANCELLED):
            raise ValueError(f"Cannot cancel order in {self.status.value} status")
        
        self.status = OrderStatus.CANCELLED
        self.cancelled_at = _now_kst()
    
    def reject(self, reason: str):
        """Reject the order"""
        self.status = OrderStatus.REJECTED
        self.rejection_reason = reason
        self.notes = f"Rejected: {reason}"
    
    def mark_as_rejected(self, reason: str):
        """Mark order as rejected (alias for reject)"""
        self.reject(reason)
    
    @property
    def is_open(self) -> bool:
        """Check if order is still open (can be filled or cancelled)"""
        return self.status in (
            OrderStatus.PENDING,
            OrderStatus.SUBMITTED,
            OrderStatus.ACCEPTED,
            OrderStatus.PARTIALLY_FILLED
        )
    
    @property
    def is_filled(self) -> bool:
        """Check if order is completely filled"""
        return self.status == OrderStatus.FILLED
    
    @property
    def is_closed(self) -> bool:
        """Check if order is closed (filled, cancelled, or rejected)"""
        return self.status in (
            OrderStatus.FILLED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
            OrderStatus.EXPIRED
        )
    
    @property
    def remaining_quantity(self) -> int:
        """Calculate remaining unfilled quantity"""
        return self.quantity - self.filled_quantity
    
    @property
    def fill_percentage(self) -> Decimal:
        """Calculate fill percentage"""
        if self.quantity == 0:
            return Decimal("0")
        return (Decimal(self.filled_quantity) / Decimal(self.quantity)) * Decimal("100")
    
    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, symbol={self.symbol}, side={self.side.value}, "
            f"type={self.order_type.value}, quantity={self.quantity}, "
            f"status={self.status.value}, filled={self.filled_quantity})"
        )
