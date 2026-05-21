"""
Core Configuration Package
Unified configuration management for the trading platform
"""
from shared.core.config import (
    Settings,
    settings,
    OrderSide,
    OrderType,
    OrderStatus,
    PositionSide,
    AssetClass,
    MarketCode,
    TimeInForce,
    MARKET_HOURS,
    COMMISSION_RATES,
    TAX_RATES,
    SLIPPAGE_ESTIMATES,
    API_RATE_LIMITS,
)
from shared.core.logger import get_logger, setup_logging
from shared.core.exceptions import (
    TradingPlatformError,
    ConfigurationError,
    DomainError,
)

__all__ = [
    # Settings
    "Settings",
    "settings",
    # Enums
    "OrderSide",
    "OrderType",
    "OrderStatus",
    "PositionSide",
    "AssetClass",
    "MarketCode",
    "TimeInForce",
    # Constants
    "MARKET_HOURS",
    "COMMISSION_RATES",
    "TAX_RATES",
    "SLIPPAGE_ESTIMATES",
    "API_RATE_LIMITS",
    # Logging
    "get_logger",
    "setup_logging",
    # Exceptions
    "TradingPlatformError",
    "ConfigurationError",
    "DomainError",
]
