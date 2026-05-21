"""
Core Exception Hierarchy
Custom exceptions for the trading platform with error codes and context
"""
from decimal import Decimal
from typing import Any, Dict, Optional


__all__ = [
    # Base
    "TradingPlatformError",
    # Configuration
    "ConfigurationError", "MissingConfigError", "InvalidConfigError",
    # Domain
    "DomainError", "ValidationError", "OrderValidationError", 
    "InsufficientFundsError", "PositionNotFoundError", "InvalidOrderStateError",
    "RiskLimitExceededError", "MaxPositionsExceededError",
    # API
    "APIError", "KISAPIError", "AuthenticationError", "TokenExpiredError",
    "RateLimitError", "APITimeoutError",
    # Database
    "DatabaseError", "DBConnectionError", "QueryError", "RecordNotFoundError",
    "NotFoundError", "DuplicateRecordError",
    # Cache
    "CacheError", "CacheConnectionError",
    # Market Data
    "MarketDataError",
    # System
    "PlatformSystemError", "CircuitBreakerOpenError", "ServiceUnavailableError",
]


class TradingPlatformError(Exception):
    """
    Base exception for all platform errors
    
    All custom exceptions should inherit from this class.
    Includes error code and context for better error handling and logging.
    """
    
    def __init__(
        self,
        message: str,
        error_code: str,
        context: Optional[Dict[str, Any]] = None
    ):
        self.message = message
        self.error_code = error_code
        self.context = context or {}
        super().__init__(message)
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize exception to dictionary for API responses"""
        return {
            "error": self.__class__.__name__,
            "message": self.message,
            "error_code": self.error_code,
            "context": self.context
        }
    
    def __repr__(self) -> str:
        return f"{self.__class__.__name__}(code={self.error_code}, message={self.message})"


# =============================================================================
# Configuration Errors
# =============================================================================

class ConfigurationError(TradingPlatformError):
    """Configuration-related errors"""
    
    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, "CONFIG_ERROR", context)


class MissingConfigError(ConfigurationError):
    """Required configuration is missing"""
    
    def __init__(self, config_key: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx["config_key"] = config_key
        super().__init__(
            f"Required configuration '{config_key}' is missing",
            ctx
        )


class InvalidConfigError(ConfigurationError):
    """Configuration value is invalid"""
    
    def __init__(self, config_key: str, reason: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"config_key": config_key, "reason": reason})
        super().__init__(
            f"Invalid configuration '{config_key}': {reason}",
            ctx
        )


# =============================================================================
# Domain Errors (Business Logic)
# =============================================================================

class DomainError(TradingPlatformError):
    """Domain/business logic errors"""
    
    def __init__(self, message: str, error_code: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, error_code, context)


class ValidationError(DomainError):
    """General validation error"""
    
    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, "VALIDATION_ERROR", context)


class OrderValidationError(DomainError):
    """Order validation failed"""
    
    def __init__(self, message: str, context: Optional[Dict[str, Any]] = None):
        super().__init__(message, "ORDER_VALIDATION_ERROR", context)


class InsufficientFundsError(DomainError):
    """Insufficient funds for order"""
    
    def __init__(self, required: Decimal, available: Decimal, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"required": required, "available": available})
        super().__init__(
            f"Insufficient funds: need {required:,.0f}원, available {available:,.0f}원",
            "INSUFFICIENT_FUNDS",
            ctx
        )


class PositionNotFoundError(DomainError):
    """Position not found"""
    
    def __init__(self, position_id: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx["position_id"] = position_id
        super().__init__(
            f"Position not found: {position_id}",
            "POSITION_NOT_FOUND",
            ctx
        )


class InvalidOrderStateError(DomainError):
    """Order is in invalid state for the requested operation"""
    
    def __init__(self, order_id: str, current_state: str, operation: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"order_id": order_id, "current_state": current_state, "operation": operation})
        super().__init__(
            f"Cannot {operation} order {order_id} in state {current_state}",
            "INVALID_ORDER_STATE",
            ctx
        )


class RiskLimitExceededError(DomainError):
    """Risk limit exceeded"""
    
    def __init__(self, limit_type: str, current: float, limit: float, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"limit_type": limit_type, "current": current, "limit": limit})
        super().__init__(
            f"Risk limit exceeded: {limit_type} = {current}, limit = {limit}",
            "RISK_LIMIT_EXCEEDED",
            ctx
        )


class MaxPositionsExceededError(DomainError):
    """Maximum number of positions exceeded"""
    
    def __init__(self, current: int, max_allowed: int, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"current": current, "max_allowed": max_allowed})
        super().__init__(
            f"Maximum positions exceeded: {current}/{max_allowed}",
            "MAX_POSITIONS_EXCEEDED",
            ctx
        )


# =============================================================================
# External API Errors
# =============================================================================

class APIError(TradingPlatformError):
    """External API errors"""
    
    def __init__(self, message: str, error_code: str = "API_ERROR", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, error_code, context)


class KISAPIError(APIError):
    """KIS OpenAPI specific errors"""
    
    def __init__(self, message: str, status_code: Optional[int] = None, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        if status_code:
            ctx["status_code"] = status_code
        super().__init__(message, "KIS_API_ERROR", ctx)


class AuthenticationError(APIError):
    """Authentication failed"""
    
    def __init__(self, message: str = "Authentication failed", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, "AUTH_ERROR", context)


class TokenExpiredError(AuthenticationError):
    """Access token expired"""
    
    def __init__(self, context: Optional[Dict[str, Any]] = None):
        super().__init__("Access token expired", context)


class RateLimitError(APIError):
    """API rate limit exceeded"""
    
    def __init__(self, retry_after: Optional[int] = None, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        if retry_after:
            ctx["retry_after"] = retry_after
        super().__init__(
            f"Rate limit exceeded. Retry after {retry_after} seconds" if retry_after else "Rate limit exceeded",
            "RATE_LIMIT_ERROR",
            ctx
        )


class APITimeoutError(APIError):
    """API request timeout"""
    
    def __init__(self, timeout: float, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx["timeout"] = timeout
        super().__init__(
            f"API request timeout after {timeout} seconds",
            "API_TIMEOUT",
            ctx
        )


# =============================================================================
# Database Errors
# =============================================================================

class DatabaseError(TradingPlatformError):
    """Database-related errors"""
    
    def __init__(self, message: str, error_code: str = "DATABASE_ERROR", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, error_code, context)


class DBConnectionError(DatabaseError):
    """Database connection error"""
    
    def __init__(self, message: str = "Database connection failed", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, "DB_CONNECTION_ERROR", context)


# Backward compatibility alias (deprecated, will be removed)
ConnectionError = DBConnectionError


class QueryError(DatabaseError):
    """Database query error"""
    
    def __init__(self, message: str, query: Optional[str] = None, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        if query:
            ctx["query"] = query
        super().__init__(message, "DB_QUERY_ERROR", ctx)


class RecordNotFoundError(DatabaseError):
    """Database record not found"""
    
    def __init__(self, entity: str, identifier: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"entity": entity, "identifier": identifier})
        super().__init__(
            f"{entity} not found: {identifier}",
            "RECORD_NOT_FOUND",
            ctx
        )


# Alias for backward compatibility
NotFoundError = RecordNotFoundError


class DuplicateRecordError(DatabaseError):
    """Duplicate record in database"""
    
    def __init__(self, entity: str, identifier: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"entity": entity, "identifier": identifier})
        super().__init__(
            f"Duplicate {entity}: {identifier}",
            "DUPLICATE_RECORD",
            ctx
        )


# =============================================================================
# Cache Errors
# =============================================================================

class CacheError(TradingPlatformError):
    """Cache-related errors"""
    
    def __init__(self, message: str, error_code: str = "CACHE_ERROR", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, error_code, context)


class CacheConnectionError(CacheError):
    """Cache connection error"""
    
    def __init__(self, message: str = "Cache connection failed", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, "CACHE_CONNECTION_ERROR", context)


# =============================================================================
# Strategy Errors
# =============================================================================

class StrategyError(TradingPlatformError):
    """Trading strategy errors"""
    
    def __init__(self, message: str, error_code: str = "STRATEGY_ERROR", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, error_code, context)


class StrategyInitializationError(StrategyError):
    """Strategy initialization failed"""
    
    def __init__(self, strategy_name: str, reason: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"strategy_name": strategy_name, "reason": reason})
        super().__init__(
            f"Strategy '{strategy_name}' initialization failed: {reason}",
            "STRATEGY_INIT_ERROR",
            ctx
        )


class StrategyExecutionError(StrategyError):
    """Strategy execution failed"""
    
    def __init__(self, strategy_name: str, reason: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx.update({"strategy_name": strategy_name, "reason": reason})
        super().__init__(
            f"Strategy '{strategy_name}' execution failed: {reason}",
            "STRATEGY_EXEC_ERROR",
            ctx
        )


# =============================================================================
# Data Errors
# =============================================================================

class DataError(TradingPlatformError):
    """Data-related errors"""
    
    def __init__(self, message: str, error_code: str = "DATA_ERROR", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, error_code, context)


class DataValidationError(DataError):
    """Data validation failed"""
    
    def __init__(self, message: str, field: Optional[str] = None, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        if field:
            ctx["field"] = field
        super().__init__(message, "DATA_VALIDATION_ERROR", ctx)


class MarketDataError(DataError):
    """Market data error"""
    
    def __init__(self, message: str, symbol: Optional[str] = None, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        if symbol:
            ctx["symbol"] = symbol
        super().__init__(message, "MARKET_DATA_ERROR", ctx)


# =============================================================================
# System Errors
# =============================================================================

class PlatformSystemError(TradingPlatformError):
    """System-level errors"""
    
    def __init__(self, message: str, error_code: str = "SYSTEM_ERROR", context: Optional[Dict[str, Any]] = None):
        super().__init__(message, error_code, context)


# Backward compatibility alias (deprecated, will be removed)
SystemError = PlatformSystemError


class CircuitBreakerOpenError(PlatformSystemError):
    """Circuit breaker is open"""
    
    def __init__(self, service: str, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx["service"] = service
        super().__init__(
            f"Circuit breaker open for {service}",
            "CIRCUIT_BREAKER_OPEN",
            ctx
        )


class ServiceUnavailableError(PlatformSystemError):
    """Service is unavailable"""
    
    def __init__(self, service: str, reason: Optional[str] = None, context: Optional[Dict[str, Any]] = None):
        ctx = context or {}
        ctx["service"] = service
        if reason:
            ctx["reason"] = reason
        message = f"Service '{service}' is unavailable"
        if reason:
            message += f": {reason}"
        super().__init__(message, "SERVICE_UNAVAILABLE", ctx)


class BrokerUnavailableError(ServiceUnavailableError):
    """Raised when the broker API cannot be reached during validation."""

    def __init__(self, reason: Optional[str] = None, context: Optional[Dict[str, Any]] = None):
        super().__init__(service="broker", reason=reason, context=context)
