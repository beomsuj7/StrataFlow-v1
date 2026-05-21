"""
Trading Constants
Immutable constants used throughout the application.

SINGLE SOURCE OF TRUTH for all fee/commission/tax rates.
All other modules MUST import from here. Do NOT define rates inline.
"""
from decimal import Decimal
from enum import Enum
from typing import Dict


class OrderSide(str, Enum):
    """Order side"""
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    """Order type"""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"
    STOP_LIMIT = "STOP_LIMIT"


class OrderStatus(str, Enum):
    """Order status"""
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class PositionSide(str, Enum):
    """Position side"""
    LONG = "LONG"
    SHORT = "SHORT"


class AssetClass(str, Enum):
    """Asset class"""
    STOCK = "STOCK"
    ETF = "ETF"
    FUTURES = "FUTURES"
    OPTIONS = "OPTIONS"
    BOND = "BOND"
    CURRENCY = "CURRENCY"


class MarketCode(str, Enum):
    """Market code"""
    KRX = "KRX"  # Korea Exchange
    KOSPI = "KOSPI"
    KOSDAQ = "KOSDAQ"
    NYSE = "NYSE"
    NASDAQ = "NASDAQ"


class TimeInForce(str, Enum):
    """Time in force"""
    DAY = "DAY"  # Good for day
    GTC = "GTC"  # Good till cancelled
    IOC = "IOC"  # Immediate or cancel
    FOK = "FOK"  # Fill or kill


# Trading Hours (in minutes from midnight)
MARKET_HOURS: Dict[str, Dict[str, int]] = {
    "KRX": {
        "open": 540,  # 09:00
        "close": 930,  # 15:30
    },
    "NYSE": {
        "open": 570,  # 09:30 EST
        "close": 960,  # 16:00 EST
    },
}

# =============================================================================
# KRX Fee & Tax Rates (2026 기준) -- SINGLE SOURCE OF TRUTH
# =============================================================================
# References:
#   - 한국거래소(KRX) 증권거래세법
#   - 키움증권 HTS/MTS 온라인 수수료 (기본 요금제)
#
# NOTE: Broker commission varies by broker/plan. Update these when rates change.
# All rates are fractions (not percentages). E.g., 0.0023 = 0.23%
# =============================================================================

class KRXFeeRates:
    """Canonical fee rates for Korean markets. All Decimal for financial precision."""
    
    # --- Securities Transaction Tax (증권거래세 + 농어촌특별세) ---
    # Applied only on SELL side
    KOSPI_TRANSACTION_TAX = Decimal("0.0018")     # 0.18% (2024~ reduced rate)
    KOSDAQ_TRANSACTION_TAX = Decimal("0.0023")    # 0.23%
    KONEX_TRANSACTION_TAX = Decimal("0.001")      # 0.10%
    ETF_TRANSACTION_TAX = Decimal("0")            # No tax
    FUTURES_TRANSACTION_TAX = Decimal("0")        # No tax

    # --- Agricultural Tax (농어촌특별세) ---
    # 15% of KOSPI transaction tax, included in the rates above for simplicity
    AGRICULTURAL_TAX_RATE_OF_TAX = Decimal("0.15")  # 15% of transaction tax
    
    # --- Broker Commission (위탁수수료) ---
    # Applied on both BUY and SELL
    ONLINE_STOCK_COMMISSION = Decimal("0.00015")  # 0.015% (typical online broker)
    OFFLINE_STOCK_COMMISSION = Decimal("0.003")   # 0.30% (traditional broker / backtest default)
    ETF_COMMISSION = Decimal("0.0015")            # 0.15%
    FUTURES_COMMISSION = Decimal("0.0003")        # 0.03%
    
    # --- Exchange Fee (거래소 수수료) ---
    EXCHANGE_FEE = Decimal("0.000015")            # 0.0015% (KRX)
    
    # --- Defaults for different contexts ---
    DEFAULT_COMMISSION_RATE = ONLINE_STOCK_COMMISSION  # 0.015% (actual trading)
    BACKTEST_COMMISSION_RATE = OFFLINE_STOCK_COMMISSION  # 0.30% (conservative backtest)


# Legacy compatibility aliases (Dict format, float -- deprecated, use KRXFeeRates instead)
COMMISSION_RATES: Dict[str, float] = {
    "KRX_STOCK": float(KRXFeeRates.OFFLINE_STOCK_COMMISSION),
    "KRX_ETF": float(KRXFeeRates.ETF_COMMISSION),
    "KRX_FUTURES": float(KRXFeeRates.FUTURES_COMMISSION),
    "NYSE_STOCK": 0.001,
}

TAX_RATES: Dict[str, float] = {
    "KRX_STOCK": float(KRXFeeRates.KOSDAQ_TRANSACTION_TAX),  # Generic KRX = KOSDAQ rate
    "KRX_ETF": 0.0,
    "KRX_FUTURES": 0.0,
}

# Slippage Estimates (as fraction)
SLIPPAGE_ESTIMATES: Dict[str, float] = {
    "MARKET": 0.0030,  # 0.3% for market orders
    "LIMIT": 0.0,      # No slippage for limit orders
}

# API Rate Limits (requests per minute)
API_RATE_LIMITS: Dict[str, int] = {
    "KIS_REST": 100,
    "KIS_WS": 40,
}

# Circuit Breaker Thresholds
CIRCUIT_BREAKER: Dict[str, float] = {
    "DAILY_LOSS_LIMIT": -0.05,  # -5% daily loss limit
    "POSITION_LOSS_LIMIT": -0.10,  # -10% per position loss limit
}

# Default Timeouts (in seconds)
TIMEOUTS: Dict[str, int] = {
    "HTTP_REQUEST": 30,
    "WS_CONNECT": 10,
    "WS_PING": 20,
    "DATABASE_QUERY": 30,
    "REDIS_COMMAND": 5,
}

# Cache TTL (in seconds)
CACHE_TTL: Dict[str, int] = {
    "MARKET_DATA": 60,  # 1 minute
    "ACCOUNT_INFO": 300,  # 5 minutes
    "ORDER_BOOK": 10,  # 10 seconds
    "PRICE_QUOTE": 5,  # 5 seconds
}

# Retry Configuration
RETRY_CONFIG: Dict[str, int] = {
    "MAX_ATTEMPTS": 3,
    "BACKOFF_FACTOR": 2,
    "MIN_WAIT": 2,
    "MAX_WAIT": 10,
}
