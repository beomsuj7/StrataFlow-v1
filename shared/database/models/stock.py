"""
Stock Domain Models

Stock, CorporateAction, and StockFinancials models.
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
    BigInteger,
    String,
    DateTime,
    Boolean,
    ForeignKey,
    Text,
    NUMERIC,
    Index,
    UniqueConstraint,
    func,
)

from .base import Base
from .enums import StockTypeDB, MarketStatusDB, CorporateActionTypeDB


class StockModel(Base):
    """Stock ORM model - maps to Stock domain entity"""
    __tablename__ = "stocks"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, nullable=False)
    
    # Basic info
    symbol = Column(String(20), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    stock_type = Column(String(20), default=StockTypeDB.COMMON.value, nullable=False)
    market = Column(String(20), default="KOSPI", nullable=False)
    currency = Column(String(3), default="KRW", nullable=False)
    
    # Price data
    current_price = Column(NUMERIC(12, 2))
    open_price = Column(NUMERIC(12, 2))
    high_price = Column(NUMERIC(12, 2))
    low_price = Column(NUMERIC(12, 2))
    close_price = Column(NUMERIC(12, 2))
    previous_close = Column(NUMERIC(12, 2))
    
    # Volume
    volume = Column(BigInteger)
    average_volume = Column(BigInteger)
    
    # Market cap and fundamentals
    market_cap = Column(NUMERIC(20, 2))
    shares_outstanding = Column(BigInteger)
    
    # Trading info
    lot_size = Column(Integer, default=1, nullable=False)
    tick_size = Column(NUMERIC(12, 2), default=Decimal('1.00'), nullable=False)
    is_tradable = Column(Boolean, default=True, nullable=False)
    
    # Status
    market_status = Column(String(20), default=MarketStatusDB.CLOSED.value, nullable=False)
    is_halted = Column(Boolean, default=False, nullable=False)
    halt_reason = Column(Text)
    
    # Timestamps
    last_trade_time = Column(DateTime(timezone=True))
    last_updated = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    
    __table_args__ = (
        Index('idx_stock_market', 'market'),
        Index('idx_stock_tradable', 'is_tradable'),
        Index('idx_stock_status', 'market_status'),
    )


class CorporateActionModel(Base):
    """Corporate Action ORM model - tracks splits, dividends, etc."""
    __tablename__ = "corporate_actions"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, nullable=False)
    
    # Reference to stock
    symbol = Column(String(20), ForeignKey("stocks.symbol"), nullable=False, index=True)
    
    # Action details
    action_type = Column(String(30), nullable=False)  # CorporateActionTypeDB values
    ex_date = Column(DateTime(timezone=True), nullable=False)  # Ex-dividend date or split effective date
    record_date = Column(DateTime(timezone=True))  # Record date for eligibility
    payment_date = Column(DateTime(timezone=True))  # Payment date for dividends
    
    # Split details (for SPLIT and REVERSE_SPLIT)
    split_ratio = Column(NUMERIC(10, 6))  # e.g., 2.0 for 1->2 split, 0.5 for 2->1 reverse split
    
    # Dividend details (for DIVIDEND and STOCK_DIVIDEND)
    dividend_amount = Column(NUMERIC(12, 2))  # Cash amount per share
    dividend_currency = Column(String(3), default="KRW")  # Currency of dividend
    stock_dividend_ratio = Column(NUMERIC(10, 6))  # For stock dividends (e.g., 0.1 for 10%)
    
    # Rights/Bonus issue details
    rights_ratio = Column(NUMERIC(10, 6))  # Rights issue ratio
    subscription_price = Column(NUMERIC(12, 2))  # Subscription price for rights
    bonus_ratio = Column(NUMERIC(10, 6))  # Bonus issue ratio
    
    # Adjustment tracking
    is_processed = Column(Boolean, default=False, nullable=False)  # Has data been adjusted?
    adjustment_factor = Column(NUMERIC(12, 8))  # Price adjustment factor (calculated)
    
    # Metadata
    source = Column(String(100))  # Data source (e.g., 'KRX', 'DART', 'KIS')
    notes = Column(Text)  # Additional notes
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now_kst, onupdate=_now_kst, server_default=func.now())
    
    __table_args__ = (
        Index('idx_corpaction_symbol_exdate', 'symbol', 'ex_date'),
        Index('idx_corpaction_type_exdate', 'action_type', 'ex_date'),
        Index('idx_corpaction_processed', 'is_processed'),
    )


class StockFinancialsModel(Base):
    """
    Stock Financial Data (Quarterly/Annual)
    
    Stores financial statements data:
    - Revenue, Operating Income, Net Income
    - EPS, ROE, Debt Ratio
    - Cash Flow metrics
    
    Target: Developing.md - API Strategy & Implementation Task #1
    """
    __tablename__ = "stock_financials"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    
    # Stock identification
    symbol = Column(String(20), ForeignKey("stocks.symbol", ondelete="CASCADE"), index=True, nullable=False)
    company_name = Column(String(255))
    
    # Reporting period
    fiscal_year = Column(Integer, index=True, nullable=False)
    fiscal_quarter = Column(Integer, nullable=True)  # 1-4 for quarterly, NULL for annual
    report_date = Column(DateTime(timezone=True), index=True, nullable=False)
    filing_date = Column(DateTime(timezone=True))  # When the report was filed
    report_type = Column(String(20), nullable=False)  # 'QUARTERLY' or 'ANNUAL'
    
    # Currency
    currency = Column(String(3), default="KRW")  # Default: Korean Won
    
    # Income Statement (단위: 백만원 or specified currency)
    revenue = Column(NUMERIC(20, 2))  # Total Revenue / Sales
    operating_income = Column(NUMERIC(20, 2))  # Operating Profit
    net_income = Column(NUMERIC(20, 2))  # Net Profit
    ebitda = Column(NUMERIC(20, 2))  # Earnings Before Interest, Taxes, Depreciation, Amortization
    gross_profit = Column(NUMERIC(20, 2))  # Revenue - COGS
    
    # Per-Share Metrics
    eps = Column(NUMERIC(12, 4))  # Earnings Per Share
    eps_diluted = Column(NUMERIC(12, 4))  # Diluted EPS
    shares_outstanding = Column(NUMERIC(20, 0))  # Total shares outstanding
    
    # Balance Sheet
    total_assets = Column(NUMERIC(20, 2))
    total_liabilities = Column(NUMERIC(20, 2))
    total_equity = Column(NUMERIC(20, 2))  # Shareholders' Equity
    cash_and_equivalents = Column(NUMERIC(20, 2))
    total_debt = Column(NUMERIC(20, 2))  # Short-term + Long-term debt
    
    # Cash Flow Statement
    operating_cash_flow = Column(NUMERIC(20, 2))
    investing_cash_flow = Column(NUMERIC(20, 2))
    financing_cash_flow = Column(NUMERIC(20, 2))
    free_cash_flow = Column(NUMERIC(20, 2))  # Operating CF - CapEx
    capital_expenditure = Column(NUMERIC(20, 2))  # CapEx
    
    # Financial Ratios (pre-calculated for performance)
    roe = Column(NUMERIC(10, 4))  # Return on Equity (%)
    roa = Column(NUMERIC(10, 4))  # Return on Assets (%)
    debt_to_equity_ratio = Column(NUMERIC(10, 4))  # Debt / Equity
    current_ratio = Column(NUMERIC(10, 4))  # Current Assets / Current Liabilities
    quick_ratio = Column(NUMERIC(10, 4))  # (Current Assets - Inventory) / Current Liabilities
    operating_margin = Column(NUMERIC(10, 4))  # Operating Income / Revenue (%)
    net_profit_margin = Column(NUMERIC(10, 4))  # Net Income / Revenue (%)
    
    # Growth Rates (YoY for quarterly, YoY for annual)
    revenue_growth_yoy = Column(NUMERIC(10, 4))  # Year-over-year revenue growth (%)
    net_income_growth_yoy = Column(NUMERIC(10, 4))  # YoY net income growth (%)
    eps_growth_yoy = Column(NUMERIC(10, 4))  # YoY EPS growth (%)
    
    # Additional metadata
    source = Column(String(100))  # Data source (e.g., 'DART', 'KIS', 'Yahoo Finance')
    is_audited = Column(Boolean, default=False)  # Audited financial statement?
    is_consolidated = Column(Boolean, default=True)  # Consolidated vs. standalone
    
    # Quality flags
    is_restated = Column(Boolean, default=False)  # Financials were restated?
    notes = Column(Text)  # Additional notes or disclaimers
    
    # Timestamps
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now_kst, onupdate=_now_kst, server_default=func.now())
    
    __table_args__ = (
        Index('idx_financials_symbol_year', 'symbol', 'fiscal_year', 'fiscal_quarter'),
        Index('idx_financials_report_date', 'symbol', 'report_date'),
        Index('idx_financials_report_type', 'report_type', 'fiscal_year'),
        UniqueConstraint('symbol', 'fiscal_year', 'fiscal_quarter', 'report_type',
                         name='uq_stock_financials_period'),
    )
