"""
Market Data Domain Models

Market data time series and yield curve models.
"""
from datetime import datetime
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime for TIMESTAMPTZ columns."""
    return datetime.now(KST)


from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    DateTime,
    NUMERIC,
    Index,
    func,
)

from .base import Base


class MarketDataModel(Base):
    """Market Data OHLCV time series (Stocks, Indices, ETFs)"""
    __tablename__ = "market_data"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    
    # Symbol and timeframe
    symbol = Column(String(20), index=True, nullable=False)
    timestamp = Column(DateTime(timezone=True), index=True, nullable=False)
    timeframe = Column(String(10), nullable=False)  # '1m', '5m', '1h', '1d', etc.
    
    # OHLCV data
    open = Column(NUMERIC(12, 2), nullable=False)
    high = Column(NUMERIC(12, 2), nullable=False)
    low = Column(NUMERIC(12, 2), nullable=False)
    close = Column(NUMERIC(12, 2), nullable=False)
    volume = Column(BigInteger, nullable=False)
    
    # Additional metrics
    vwap = Column(NUMERIC(12, 2))  # Volume-Weighted Average Price
    trades = Column(Integer)  # Number of trades
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    
    __table_args__ = (
        Index('idx_market_data_symbol_timeframe_timestamp', 'symbol', 'timeframe', 'timestamp', unique=True),
        Index('idx_market_data_timestamp', 'timestamp'),
    )


class YieldCurveModel(Base):
    """Yield Curve / Interest Rates (KRW)"""
    __tablename__ = "yield_curves"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    
    # Date
    date = Column(DateTime(timezone=True), index=True, nullable=False)
    
    # Interest rates by tenor (basis points or percentage)
    tenor_1m = Column(NUMERIC(10, 4))  # 1 month
    tenor_3m = Column(NUMERIC(10, 4))  # 3 months
    tenor_6m = Column(NUMERIC(10, 4))  # 6 months
    tenor_1y = Column(NUMERIC(10, 4))  # 1 year
    tenor_2y = Column(NUMERIC(10, 4))  # 2 years
    tenor_3y = Column(NUMERIC(10, 4))  # 3 years
    tenor_5y = Column(NUMERIC(10, 4))  # 5 years
    tenor_10y = Column(NUMERIC(10, 4))  # 10 years
    tenor_20y = Column(NUMERIC(10, 4))  # 20 years
    tenor_30y = Column(NUMERIC(10, 4))  # 30 years
    
    # Metadata
    source = Column(String(100))  # Data source (e.g., 'BOK', 'KRX')
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    
    __table_args__ = (
        Index('idx_yield_curve_date', 'date', unique=True),
    )
