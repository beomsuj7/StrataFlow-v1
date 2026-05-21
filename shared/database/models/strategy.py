"""
Strategy Domain Models

Strategy configuration and execution models.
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
    JSON,
    func,
)
from sqlalchemy.orm import relationship

from .base import Base
from .enums import StrategyStatusDB, StrategyTypeDB


class StrategyModel(Base):
    """Strategy ORM model - automated trading strategy configuration"""
    __tablename__ = "strategies"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, nullable=False)
    
    # Strategy identification
    name = Column(String(200), unique=True, index=True, nullable=False)
    description = Column(Text)
    strategy_type = Column(String(30), default=StrategyTypeDB.CUSTOM.value, nullable=False)
    
    # Owner
    account_id = Column(Integer, ForeignKey("accounts.id"), nullable=False, index=True)
    
    # Status and control
    status = Column(String(20), default=StrategyStatusDB.DRAFT.value, nullable=False)
    is_enabled = Column(Boolean, default=False, nullable=False)
    is_paper_trading = Column(Boolean, default=True, nullable=False)
    
    # Configuration (JSON for flexibility)
    parameters = Column(JSON)  # Strategy parameters (indicators, thresholds, etc.)
    entry_rules = Column(JSON)  # Entry signal rules
    exit_rules = Column(JSON)  # Exit signal rules
    risk_management = Column(JSON)  # Risk management rules (stop_loss, take_profit, max_drawdown, etc.)
    
    # Universe (stocks to trade)
    symbols = Column(JSON)  # List of symbols this strategy trades
    universe_filter = Column(JSON)  # Dynamic universe filter criteria
    
    # Performance metrics
    total_pnl = Column(NUMERIC(20, 2), default=Decimal('0.00'))  # Total profit/loss
    total_return_pct = Column(NUMERIC(10, 4), default=Decimal('0.0000'))  # Total return (%)
    win_rate = Column(NUMERIC(10, 4))  # Percentage of winning trades
    sharpe_ratio = Column(NUMERIC(10, 4))  # Risk-adjusted return
    max_drawdown = Column(NUMERIC(10, 4))  # Maximum drawdown (%)
    
    # Trade statistics
    total_trades = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    
    # Timestamps
    last_run_at = Column(DateTime(timezone=True))  # Last execution time
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now_kst, onupdate=_now_kst, server_default=func.now())
    
    # Relationships
    account = relationship("AccountModel", back_populates="strategies")
    orders = relationship("OrderModel", back_populates="strategy")
    
    __table_args__ = (
        Index('idx_strategy_account', 'account_id'),
        Index('idx_strategy_status', 'status'),
        Index('idx_strategy_enabled', 'is_enabled'),
    )
