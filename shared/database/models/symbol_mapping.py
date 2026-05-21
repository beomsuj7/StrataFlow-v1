"""
Symbol Mapping Database Model

Stores mappings between different stock identifier formats
"""

from sqlalchemy import Column, String, DateTime, Index, Boolean
from sqlalchemy.sql import func
from shared.database.models.base import Base


class SymbolMapping(Base):
    """
    Symbol mapping table for stock identifiers
    
    Supports multiple identifier formats:
    - Standard code (6-digit KOSPI/KOSDAQ)
    - Ticker name (Korean)
    - ISIN code
    - Short code (English)
    - Exchange symbol combinations
    """
    
    __tablename__ = "symbol_mappings"
    
    # Primary identifiers
    standard_code = Column(String(6), primary_key=True, comment="6-digit standard code")
    ticker_name = Column(String(50), nullable=False, comment="Korean ticker name")
    isin_code = Column(String(12), unique=True, nullable=True, comment="ISIN code")
    short_code = Column(String(20), nullable=True, comment="English short code")
    
    # Exchange information
    exchange = Column(String(10), nullable=False, default="KRX", comment="Exchange: KRX, KOSPI, KOSDAQ")
    market_type = Column(String(20), nullable=True, comment="Market type: KOSPI, KOSDAQ, KONEX")

    # External ID mappings
    dart_corp_code = Column(String(8), nullable=True, index=True, comment="DART 8-digit corp code")

    # Metadata
    is_active = Column(Boolean, default=True, comment="Is currently trading")
    listing_date = Column(DateTime(timezone=True), nullable=True, comment="Listing date")
    delisting_date = Column(DateTime(timezone=True), nullable=True, comment="Delisting date if applicable")
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    synced_at = Column(DateTime(timezone=True), nullable=True, comment="Last KRX sync timestamp")
    
    # Indexes for fast lookups
    __table_args__ = (
        Index('idx_ticker_name', 'ticker_name'),
        Index('idx_isin_code', 'isin_code'),
        Index('idx_short_code', 'short_code'),
        Index('idx_exchange_market', 'exchange', 'market_type'),
        Index('idx_is_active', 'is_active'),
    )
    
    def __repr__(self):
        return f"<SymbolMapping({self.standard_code} - {self.ticker_name})>"
