"""
Database Enumerations

All enum types used across database models.
"""
import enum


class OrderTypeDB(str, enum.Enum):
    """Order type enumeration for database"""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderSideDB(str, enum.Enum):
    """Order side enumeration for database"""
    BUY = "BUY"
    SELL = "SELL"


class OrderStatusDB(str, enum.Enum):
    """Order status enumeration for database"""
    CREATED = "CREATED"
    SUBMITTED = "SUBMITTED"
    ACCEPTED = "ACCEPTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class StrategyStatusDB(str, enum.Enum):
    """Strategy status enumeration for database"""
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    ARCHIVED = "ARCHIVED"


class StrategyTypeDB(str, enum.Enum):
    """Strategy type enumeration for database"""
    MOMENTUM = "MOMENTUM"
    MEAN_REVERSION = "MEAN_REVERSION"
    BREAKOUT = "BREAKOUT"
    ARBITRAGE = "ARBITRAGE"
    PAIRS_TRADING = "PAIRS_TRADING"
    NEWS_BASED = "NEWS_BASED"
    AI_DRIVEN = "AI_DRIVEN"
    META_STRATEGY = "META_STRATEGY"
    CUSTOM = "CUSTOM"


class MarketStatusDB(str, enum.Enum):
    """Market status enumeration for database"""
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PRE_MARKET = "PRE_MARKET"
    AFTER_HOURS = "AFTER_HOURS"
    HALTED = "HALTED"


class StockTypeDB(str, enum.Enum):
    """Stock type enumeration for database"""
    COMMON = "COMMON"
    PREFERRED = "PREFERRED"
    ETF = "ETF"
    INDEX = "INDEX"


class CorporateActionTypeDB(str, enum.Enum):
    """Corporate action type enumeration for database"""
    SPLIT = "SPLIT"  # Stock split (e.g., 1 -> 2 shares)
    REVERSE_SPLIT = "REVERSE_SPLIT"  # Reverse split (e.g., 2 -> 1 share)
    DIVIDEND = "DIVIDEND"  # Cash dividend
    STOCK_DIVIDEND = "STOCK_DIVIDEND"  # Stock dividend
    RIGHTS_ISSUE = "RIGHTS_ISSUE"  # Paid capital increase
    BONUS_ISSUE = "BONUS_ISSUE"  # Free capital increase
