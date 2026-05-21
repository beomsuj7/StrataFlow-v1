"""
Account Domain Entity

Represents a trading account with balance and positions.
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
class Account:
    """
    Domain entity representing a trading account.
    
    Pure business logic without infrastructure dependencies.
    """
    # Required fields first
    account_number: str
    
    # Identity
    id: UUID = field(default_factory=uuid4)
    
    # Owner
    user_id: Optional[int] = None
    
    # Balances
    initial_balance: Decimal = Decimal("0")
    cash_balance: Decimal = Decimal("0")
    available_cash: Decimal = Decimal("0")
    
    # Account info
    account_type: str = "STOCK"  # STOCK, FUTURES, etc.
    account_name: Optional[str] = None
    broker: str = "KIS"
    
    # Status
    is_active: bool = True
    is_real_account: bool = False  # False = virtual/paper trading
    
    # Timestamps
    created_at: datetime = field(default_factory=_now_kst)
    updated_at: datetime = field(default_factory=_now_kst)
    
    def __post_init__(self):
        """Validate account after initialization"""
        self.validate()
    
    def validate(self):
        """Validate account business rules"""
        if self.initial_balance < 0:
            raise ValueError("Initial balance cannot be negative")
        
        if self.cash_balance < 0:
            raise ValueError("Cash balance cannot be negative")
        
        if self.available_cash < 0:
            raise ValueError("Available cash cannot be negative")
        
        if self.available_cash > self.cash_balance:
            raise ValueError("Available cash cannot exceed total cash balance")
    
    def deduct_cash(self, amount: Decimal):
        """
        Deduct cash from account (for buying securities).
        
        Args:
            amount: Amount to deduct
            
        Raises:
            ValueError: If insufficient funds
        """
        if amount <= 0:
            raise ValueError("Deduction amount must be positive")
        
        if amount > self.available_cash:
            raise ValueError(
                f"Insufficient funds: available={self.available_cash}, required={amount}"
            )
        
        self.cash_balance -= amount
        self.available_cash -= amount
        self.updated_at = _now_kst()
    
    def add_cash(self, amount: Decimal):
        """
        Add cash to account (for selling securities or deposits).
        
        Args:
            amount: Amount to add
        """
        if amount <= 0:
            raise ValueError("Addition amount must be positive")
        
        self.cash_balance += amount
        self.available_cash += amount
        self.updated_at = _now_kst()
    
    def reserve_cash(self, amount: Decimal):
        """
        Reserve cash for pending orders (reduces available_cash).
        
        Args:
            amount: Amount to reserve
        """
        if amount <= 0:
            raise ValueError("Reservation amount must be positive")
        
        if amount > self.available_cash:
            raise ValueError(
                f"Insufficient available funds: available={self.available_cash}, required={amount}"
            )
        
        self.available_cash -= amount
        self.updated_at = _now_kst()
    
    def release_reserved_cash(self, amount: Decimal):
        """
        Release reserved cash (cancelled order).
        
        Args:
            amount: Amount to release
        """
        if amount <= 0:
            raise ValueError("Release amount must be positive")
        
        self.available_cash += amount
        
        # Ensure we don't exceed total cash
        if self.available_cash > self.cash_balance:
            self.available_cash = self.cash_balance
        
        self.updated_at = _now_kst()
    
    @property
    def reserved_cash(self) -> Decimal:
        """Calculate reserved cash (pending orders)"""
        return self.cash_balance - self.available_cash
    
    @property
    def cash_utilization_percentage(self) -> Decimal:
        """Calculate percentage of cash being used"""
        if self.cash_balance == 0:
            return Decimal("0")
        
        used = self.cash_balance - self.available_cash
        return (used / self.cash_balance) * Decimal("100")
    
    def __repr__(self) -> str:
        return (
            f"Account(id={self.id}, number={self.account_number}, "
            f"balance={self.cash_balance}, available={self.available_cash}, "
            f"real={self.is_real_account})"
        )
