"""
Trading Domain Models

Account, Order, OrderFill, Position models for trading operations.
"""
from datetime import datetime
from decimal import Decimal
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime for TIMESTAMPTZ columns."""
    return datetime.now(KST)


from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    ForeignKey,
    Text,
    NUMERIC,
    Index,
    func,
)
from sqlalchemy.orm import relationship

from .base import Base
from .enums import OrderTypeDB, OrderSideDB, OrderStatusDB


class AccountModel(Base):
    """Account ORM model - maps to Account domain entity"""
    __tablename__ = "accounts"
    
    # Primary key - use UUID in domain, int in DB for performance
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, nullable=False)
    
    # Foreign key to user
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    
    account_number = Column(String(50), unique=True, index=True, nullable=False)
    account_name = Column(String(100))
    account_type = Column(String(20), default="STOCK", nullable=False)
    broker = Column(String(50), default="KIS", nullable=False)
    
    # Balances with high precision (20 digits total, 8 after decimal)
    initial_balance = Column(NUMERIC(20, 8), default=Decimal('0.00000000'), nullable=False)
    cash_balance = Column(NUMERIC(20, 8), default=Decimal('0.00000000'), nullable=False)
    available_cash = Column(NUMERIC(20, 8), default=Decimal('0.00000000'), nullable=False)
    total_equity = Column(NUMERIC(20, 8), default=Decimal('0.00000000'), nullable=False)
    realized_pnl = Column(NUMERIC(20, 8), default=Decimal('0.00000000'), nullable=False)
    unrealized_pnl = Column(NUMERIC(20, 8), default=Decimal('0.00000000'), nullable=False)
    
    # Status
    is_active = Column(Boolean, default=True, nullable=False)
    is_real_account = Column(Boolean, default=False, nullable=False)  # Real vs paper trading
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now_kst, onupdate=_now_kst, server_default=func.now(), nullable=False)
    user = relationship("UserModel", back_populates="accounts")
    orders = relationship("OrderModel", back_populates="account", cascade="all, delete-orphan")
    positions = relationship("PositionModel", back_populates="account", cascade="all, delete-orphan")
    strategies = relationship("StrategyModel", back_populates="account")
    balance_history = relationship("BalanceHistoryModel", back_populates="account", cascade="all, delete-orphan")
    balance_snapshots = relationship("BalanceSnapshotModel", back_populates="account", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index('idx_account_active', 'is_active'),
        Index('idx_account_broker', 'broker'),
        Index('idx_account_user', 'user_id'),
    )


class OrderModel(Base):
    """Order ORM model - maps to Order domain entity"""
    __tablename__ = "orders"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    
    # Order details
    symbol = Column(String(20), index=True, nullable=False)
    order_type = Column(String(20), nullable=False)  # OrderTypeDB values
    order_side = Column(String(10), nullable=False)  # OrderSideDB values
    
    # Quantities
    quantity = Column(Integer, nullable=False)
    filled_quantity = Column(Integer, default=0, nullable=False)
    
    # Prices (12 digits total, 2 after decimal for stocks)
    price = Column(NUMERIC(12, 2))  # Null for market orders
    stop_price = Column(NUMERIC(12, 2))  # For stop orders
    average_fill_price = Column(NUMERIC(12, 2))  # Average executed price
    
    # Risk management
    stop_loss = Column(NUMERIC(12, 2))   # Protective stop-loss price
    take_profit = Column(NUMERIC(12, 2)) # Take-profit target price
    
    # Fees
    commission = Column(NUMERIC(12, 2), default=Decimal('0.00'))
    tax = Column(NUMERIC(12, 2), default=Decimal('0.00'))
    
    # Status and external references
    status = Column(String(20), default=OrderStatusDB.CREATED.value, nullable=False)
    external_order_id = Column(String(100))  # KIS API order ID
    order_branch = Column(String(10))  # KIS order branch code (KRX_FWDG_ORD_ORGNO) - required for cancellation
    error_message = Column(Text)
    
    # Strategy association
    strategy_id = Column(Integer, ForeignKey("strategies.id"))
    
    # AI Trade Rationale (Developing.md - API Strategy & Implementation Task #3)
    trade_rationale = Column(Text, nullable=True)  # LLM-generated explanation for the trade
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    submitted_at = Column(DateTime(timezone=True))
    accepted_at = Column(DateTime(timezone=True))
    filled_at = Column(DateTime(timezone=True))
    cancelled_at = Column(DateTime(timezone=True))
    updated_at = Column(DateTime(timezone=True), default=_now_kst, onupdate=_now_kst, server_default=func.now(), nullable=False)
    
    # Relationships
    account = relationship("AccountModel", back_populates="orders")
    strategy = relationship("StrategyModel", back_populates="orders")
    fills = relationship("OrderFillModel", back_populates="order", cascade="all, delete-orphan")
    
    __table_args__ = (
        Index('idx_order_account_symbol', 'account_id', 'symbol'),
        Index('idx_order_status', 'status'),
        Index('idx_order_created', 'created_at'),
        Index('idx_order_external', 'external_order_id'),
        Index('idx_order_filled_at', 'filled_at'),
    )


class OrderFillModel(Base):
    """Order fill (execution) records"""
    __tablename__ = "order_fills"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False)
    
    # Fill details
    fill_quantity = Column(Integer, nullable=False)
    fill_price = Column(NUMERIC(12, 2), nullable=False)
    commission = Column(NUMERIC(12, 2), default=Decimal('0.00'))
    tax = Column(NUMERIC(12, 2), default=Decimal('0.00'))
    
    # External reference
    external_fill_id = Column(String(100))
    
    # Timestamp
    filled_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    
    # Relationship
    order = relationship("OrderModel", back_populates="fills")
    
    __table_args__ = (
        Index('idx_fill_order', 'order_id'),
        Index('idx_fill_time', 'filled_at'),
    )


class PositionModel(Base):
    """Position ORM model - maps to Position domain entity"""
    __tablename__ = "positions"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, nullable=False)
    account_id = Column(Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    
    # Position details
    symbol = Column(String(20), index=True, nullable=False)
    quantity = Column(Integer, nullable=False)  # Can be negative for short positions
    average_price = Column(NUMERIC(12, 2), nullable=False)
    
    # Current market data
    current_price = Column(NUMERIC(12, 2))
    last_updated = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    
    # P&L tracking
    unrealized_pnl = Column(NUMERIC(20, 8), default=Decimal('0.00000000'))
    realized_pnl = Column(NUMERIC(20, 8), default=Decimal('0.00000000'))
    total_commission = Column(NUMERIC(12, 2), default=Decimal('0.00'))
    total_tax = Column(NUMERIC(12, 2), default=Decimal('0.00'))
    
    # Position lifecycle
    opened_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    closed_at = Column(DateTime(timezone=True))
    
    # Metadata
    strategy_name = Column(String(100))
    notes = Column(Text)
    
    # Relationship
    account = relationship("AccountModel", back_populates="positions")
    
    __table_args__ = (
        Index('idx_position_account_symbol', 'account_id', 'symbol'),
        Index('idx_position_open', 'closed_at'),  # NULL = open positions
    )


class BalanceHistoryModel(Base):
    """Balance history ORM model - audit trail for account balance changes"""
    __tablename__ = "balance_history"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    
    # Balance tracking
    old_balance = Column(NUMERIC(20, 8), nullable=False)
    new_balance = Column(NUMERIC(20, 8), nullable=False)
    delta = Column(NUMERIC(20, 8), nullable=False)
    
    # Current snapshot
    cash_balance = Column(NUMERIC(20, 8), nullable=False)
    available_cash = Column(NUMERIC(20, 8), nullable=False)
    equity = Column(NUMERIC(20, 8))  # Total equity including positions
    
    # Audit trail
    reason = Column(String(255), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"))
    
    # Timestamp
    timestamp = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), index=True, nullable=False)
    
    # Relationship
    account = relationship("AccountModel", back_populates="balance_history")
    
    __table_args__ = (
        Index('idx_balance_account_time', 'account_id', 'timestamp'),
    )


class BalanceSnapshotModel(Base):
    """Balance snapshot ORM model - periodic point-in-time snapshots of account state"""
    __tablename__ = "balance_snapshots"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    account_id = Column(Integer, ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    
    # Snapshot data
    balance = Column(NUMERIC(20, 8), nullable=False)
    equity = Column(NUMERIC(20, 8), nullable=False)
    positions_value = Column(NUMERIC(20, 8), nullable=False)
    realized_pnl = Column(NUMERIC(20, 8), nullable=False)
    unrealized_pnl = Column(NUMERIC(20, 8), nullable=False)
    
    # Timestamp
    timestamp = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), index=True, nullable=False)
    
    # Relationship
    account = relationship("AccountModel", back_populates="balance_snapshots")
    
    __table_args__ = (
        Index('idx_snapshot_account_time', 'account_id', 'timestamp'),
    )
