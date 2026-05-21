"""
Trading Journal ORM Model

Stores structured trade journal entries for algorithmic trading systems.
Supports dual recording: DB persistence + file-based audit log.
"""
from datetime import datetime
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime for TIMESTAMPTZ columns."""
    return datetime.now(KST)


from sqlalchemy import (
    Column,
    String,
    Integer,
    DateTime,
    Text,
    JSON,
    Index,
    Numeric,
    func,
)

from .base import Base


class TradingJournalModel(Base):
    """Structured trade journal entry for post-trade analysis."""

    __tablename__ = "trading_journal"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entry_id = Column(String(64), unique=True, nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=_now_kst, server_default=func.now())

    # Instrument
    symbol = Column(String(20), nullable=False, index=True)
    side = Column(String(10), nullable=False)  # BUY / SELL
    quantity = Column(Integer, nullable=False)
    price = Column(Numeric(18, 4), nullable=False)

    # Strategy
    strategy = Column(String(128), nullable=False, index=True)
    trigger_strategy_name = Column(String(128))
    trigger_condition = Column(Text)
    trigger_indicator_values = Column(JSON)  # {"rsi": 25.3, "adx": 35.2}
    trigger_timestamp = Column(DateTime(timezone=True))

    # Execution
    status = Column(String(20), nullable=False, default="PENDING")
    executed_price = Column(Numeric(18, 4))
    commission = Column(Numeric(18, 4))
    tax = Column(Numeric(18, 4))

    # P&L
    realized_pnl = Column(Numeric(18, 4))
    pnl_percentage = Column(Numeric(18, 4))

    # Context
    notes = Column(Text)
    market_conditions = Column(JSON)  # snapshot of market state at trade time

    # Audit
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now_kst, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), default=_now_kst, onupdate=_now_kst, server_default=func.now())
    es_synced_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_trading_journal_symbol_ts", "symbol", "timestamp"),
        Index("ix_trading_journal_strategy_ts", "strategy", "timestamp"),
    )

    def __repr__(self) -> str:
        return (
            f"<TradingJournalModel(entry_id={self.entry_id!r}, "
            f"symbol={self.symbol!r}, side={self.side!r}, qty={self.quantity})>"
        )
