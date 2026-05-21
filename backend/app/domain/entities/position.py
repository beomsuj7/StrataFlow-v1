"""
Position Domain Entity

Represents an open position in a security.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


@dataclass
class Position:
    """
    Domain entity representing an open position.
    
    Pure business logic without infrastructure dependencies.
    """
    # Required fields first
    account_id: UUID
    symbol: str
    quantity: int
    average_price: Decimal
    
    # Identity
    id: UUID = field(default_factory=uuid4)
    
    # Current values
    current_price: Optional[Decimal] = None
    last_updated: datetime = field(default_factory=_now_kst)
    
    # Timestamps
    opened_at: datetime = field(default_factory=_now_kst)
    closed_at: Optional[datetime] = None
    
    # Metadata
    strategy_name: Optional[str] = None
    notes: Optional[str] = None
    
    def __post_init__(self):
        """Validate position after initialization"""
        self.validate()
    
    def validate(self):
        """Validate position business rules"""
        if self.quantity == 0 and self.closed_at is None:
            raise ValueError("Position quantity cannot be zero")
        
        if self.average_price <= 0:
            raise ValueError("Average price must be positive")
        
        if self.current_price is not None and self.current_price < 0:
            raise ValueError("Current price cannot be negative")
    
    @property
    def is_long(self) -> bool:
        """Check if position is long"""
        return self.quantity > 0
    
    @property
    def is_short(self) -> bool:
        """Check if position is short"""
        return self.quantity < 0
    
    @property
    def absolute_quantity(self) -> int:
        """Get absolute quantity (ignoring sign)"""
        return abs(self.quantity)
    
    @property
    def cost_basis(self) -> Decimal:
        """Calculate total cost basis"""
        return self.average_price * abs(self.quantity)
    
    @property
    def current_value(self) -> Optional[Decimal]:
        """Calculate current market value"""
        if self.current_price is None:
            return None
        return self.current_price * abs(self.quantity)
    
    @property
    def unrealized_pnl(self) -> Optional[Decimal]:
        """Calculate unrealized profit/loss"""
        if self.current_price is None:
            return None
        
        if self.is_long:
            return (self.current_price - self.average_price) * self.quantity
        else:
            # For short positions, profit when price goes down
            return (self.average_price - self.current_price) * abs(self.quantity)
    
    @property
    def unrealized_pnl_percentage(self) -> Optional[Decimal]:
        """Calculate unrealized P&L as percentage"""
        if self.current_price is None:
            return None
        
        if self.average_price == 0:
            return Decimal("0")
        
        if self.is_long:
            return ((self.current_price - self.average_price) / self.average_price) * Decimal("100")
        else:
            return ((self.average_price - self.current_price) / self.average_price) * Decimal("100")
    
    def update_price(self, new_price: Decimal):
        """Update current market price"""
        if new_price < 0:
            raise ValueError("Price cannot be negative")
        
        self.current_price = new_price
        self.last_updated = _now_kst()
    
    def increase_position(self, quantity: int, price: Decimal):
        """
        Increase position size (add to existing position).
        
        Args:
            quantity: Additional quantity
            price: Price of additional shares
        """
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        
        if price <= 0:
            raise ValueError("Price must be positive")
        
        # Update average price
        total_cost = (self.average_price * abs(self.quantity)) + (price * quantity)
        new_quantity = abs(self.quantity) + quantity
        
        if self.is_long:
            self.quantity += quantity
        else:
            # For short positions
            self.quantity -= quantity
        
        self.average_price = total_cost / new_quantity
        self.last_updated = _now_kst()
    
    def reduce_position(self, quantity: int) -> Decimal:
        """
        Reduce position size (partial close).
        
        Args:
            quantity: Quantity to reduce
            
        Returns:
            Realized P&L from the reduction
        """
        if quantity <= 0:
            raise ValueError("Quantity must be positive")
        
        if quantity > abs(self.quantity):
            raise ValueError("Cannot reduce position by more than current quantity")
        
        # Calculate realized P&L
        realized_pnl = Decimal("0")
        if self.current_price is not None:
            if self.is_long:
                realized_pnl = (self.current_price - self.average_price) * quantity
            else:
                realized_pnl = (self.average_price - self.current_price) * quantity
        
        # Update quantity
        if self.is_long:
            self.quantity -= quantity
        else:
            self.quantity += quantity
        
        self.last_updated = _now_kst()
        
        return realized_pnl
    
    def close(self) -> Decimal:
        """
        Close the entire position.
        
        Returns:
            Realized P&L from closing
        """
        realized_pnl = self.reduce_position(abs(self.quantity))
        self.closed_at = _now_kst()
        return realized_pnl
    
    def __repr__(self) -> str:
        return (
            f"Position(symbol={self.symbol}, quantity={self.quantity}, "
            f"avg_price={self.average_price}, current_price={self.current_price}, "
            f"pnl={self.unrealized_pnl})"
        )
