"""
Centralized Error Handling Module
Global exception handlers for standardized error responses

Key Features:
- Hide stack traces in production (security)
- Structured error responses
- Detailed logging for debugging
- HTTP status code standardization
- Custom error tracking

Usage in main.py:
    from app.core.errors import register_error_handlers    
    register_error_handlers(app)
"""
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError, HTTPException
from pydantic import ValidationError
import httpx
from sqlalchemy.exc import InterfaceError as SAInterfaceError, SQLAlchemyError

from shared.core.config import settings
from shared.core.logger import get_logger
from shared.core.exceptions import (
    TradingPlatformError,
    AuthenticationError,
    TokenExpiredError,
    NotFoundError,
    RateLimitError,
    CircuitBreakerOpenError
)
from app.api.schemas import ErrorResponse
from app.core.json import ORJSONResponse

logger = get_logger(__name__)


# =====================================
# Error Response Builders
# =====================================

def build_error_response(
    error_code: str,
    message: str,
    status_code: int,
    details: dict = None,
    hide_details: bool = False
) -> ORJSONResponse:
    """
    Build standardized error response
    
    Args:
        error_code: Error code for client identification
        message: Human-readable error message
        status_code: HTTP status code
        details: Additional context (hidden in production if hide_details=True)
        hide_details: Whether to hide details in production
    
    Returns:
        ORJSONResponse with standardized error format (supports datetime serialization)
    """
    # Hide sensitive details in production
    if hide_details and settings.environment == "production":
        details = None
    
    return ORJSONResponse(
        status_code=status_code,
        content=ErrorResponse(
            error_code=error_code,
            message=message,
            details=details or {}
        ).model_dump()
    )


# =====================================
# Exception Handlers
# =====================================

async def trading_platform_error_handler(request: Request, exc: TradingPlatformError) -> ORJSONResponse:
    """
    Handle custom platform exceptions
    
    Logs full context but hides stack traces from clients
    """
    # Rate-limit / quota errors are expected in normal operation
    _rate_limit_keywords = ("초과", "rate limit", "quota", "throttl")
    is_rate_limit = any(kw in str(exc).lower() for kw in _rate_limit_keywords)
    log_fn = logger.warning if is_rate_limit else logger.error
    log_fn(
        "Platform error",
        error_code=exc.error_code,
        message=str(exc),
        context=exc.context,
        path=request.url.path,
        method=request.method,
        user_agent=request.headers.get("user-agent")
    )
    
    # Map specific error types to HTTP status codes
    status_code = _get_status_code_for_error(exc)
    
    return build_error_response(
        error_code=exc.error_code,
        message=str(exc),
        status_code=status_code,
        details=exc.context,
        hide_details=False  # Our errors are safe to show
    )


async def authentication_error_handler(request: Request, exc: AuthenticationError) -> ORJSONResponse:
    """Handle authentication failures (401)"""
    log_fn = logger.debug if "expired" in str(exc).lower() else logger.warning
    log_fn(
        "Authentication failed",
        error=str(exc),
        path=request.url.path,
        ip=request.client.host if request.client else "unknown"
    )
    
    return build_error_response(
        error_code="AUTHENTICATION_FAILED",
        message=str(exc),
        status_code=status.HTTP_401_UNAUTHORIZED
    )


async def not_found_error_handler(request: Request, exc: NotFoundError) -> ORJSONResponse:
    """Handle resource not found (404)"""
    logger.info(
        "Resource not found",
        error=str(exc),
        path=request.url.path
    )
    
    return build_error_response(
        error_code="NOT_FOUND",
        message=str(exc),
        status_code=status.HTTP_404_NOT_FOUND
    )


async def rate_limit_error_handler(request: Request, exc: RateLimitError) -> ORJSONResponse:
    """Handle rate limiting (429)"""
    logger.warning(
        "Rate limit exceeded",
        path=request.url.path,
        ip=request.client.host if request.client else "unknown"
    )
    
    return build_error_response(
        error_code="RATE_LIMIT_EXCEEDED",
        message="Too many requests. Please slow down.",
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        details={"retry_after": 60}  # seconds
    )


async def circuit_breaker_error_handler(request: Request, exc: CircuitBreakerOpenError) -> ORJSONResponse:
    """Handle circuit breaker open state (503)"""
    logger.warning(
        "Circuit breaker open",
        error=str(exc),
        path=request.url.path
    )
    
    return build_error_response(
        error_code="SERVICE_UNAVAILABLE",
        message="Service temporarily unavailable. Please try again later.",
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE
    )


async def http_exception_handler(request: Request, exc: HTTPException) -> ORJSONResponse:
    """
    Handle FastAPI HTTPException
    
    Standardizes responses from route handlers.
    Supports both string and dict detail payloads.
    """
    logger.info(
        "HTTP exception",
        status_code=exc.status_code,
        detail=exc.detail,
        path=request.url.path
    )
    
    detail = exc.detail
    if isinstance(detail, dict):
        return build_error_response(
            error_code=detail.get("error_code", f"HTTP_{exc.status_code}"),
            message=detail.get("message", str(detail)),
            status_code=exc.status_code,
            details=detail.get("context") or detail.get("details"),
        )
    
    return build_error_response(
        error_code=f"HTTP_{exc.status_code}",
        message=str(detail) if detail else f"HTTP {exc.status_code}",
        status_code=exc.status_code
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> ORJSONResponse:
    """
    Handle Pydantic validation errors (422)
    
    Provides detailed field-level validation errors
    """
    errors = exc.errors()
    
    logger.warning(
        "Validation error",
        errors=errors,
        path=request.url.path,
        method=request.method
    )
    
    # Format validation errors for client
    formatted_errors = [
        {
            "field": ".".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error["type"]
        }
        for error in errors
    ]
    
    return build_error_response(
        error_code="VALIDATION_ERROR",
        message="Request validation failed",
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        details={"errors": formatted_errors}
    )


async def value_error_handler(request: Request, exc: ValueError) -> ORJSONResponse:
    """Handle ValueError as bad request (400)"""
    logger.warning(
        "Value error",
        error=str(exc),
        path=request.url.path
    )
    
    return build_error_response(
        error_code="INVALID_VALUE",
        message=str(exc),
        status_code=status.HTTP_400_BAD_REQUEST
    )


async def database_error_handler(request: Request, exc: SQLAlchemyError) -> ORJSONResponse:
    """
    Handle database errors (503 for connection issues, 500 for others).

    InterfaceError (connection lost) -> 503 with concise log (no full traceback).
    Other SQLAlchemy errors -> 500 with warning-level log.
    """
    if isinstance(exc, SAInterfaceError):
        logger.warning(
            "DB connection lost",
            path=request.url.path,
            method=request.method,
            error=str(exc).split("\n")[0],
        )
        return build_error_response(
            error_code="SERVICE_UNAVAILABLE",
            message="Database temporarily unavailable. Please retry.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    logger.error(
        "Database error",
        path=request.url.path,
        error_type=type(exc).__name__,
        error=str(exc).split("\n")[0],
    )
    return build_error_response(
        error_code="DATABASE_ERROR",
        message="A database error occurred.",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )


async def generic_exception_handler(request: Request, exc: Exception) -> ORJSONResponse:
    """
    Handle unexpected exceptions (500)
    
    **Critical Security Feature:**
    - NEVER exposes stack traces in production
    - Logs full error details server-side
    - Returns generic message to clients
    """
    # Log full exception details with stack trace
    logger.error(
        "Unhandled exception",
        error=str(exc),
        error_type=type(exc).__name__,
        path=request.url.path,
        method=request.method,
        user_agent=request.headers.get("user-agent"),
        exc_info=True  # Include full stack trace in logs
    )
    
    # SECURITY: Never expose internal errors in production
    if settings.environment == "production":
        message = "An internal server error occurred. Please contact support if the issue persists."
        details = None
    else:
        # Development: Show more details for debugging
        message = f"{type(exc).__name__}: {str(exc)}"
        details = {
            "type": type(exc).__name__,
            "module": type(exc).__module__
        }
    
    return build_error_response(
        error_code="INTERNAL_SERVER_ERROR",
        message=message,
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        details=details,
        hide_details=True
    )


async def external_service_error_handler(request: Request, exc: httpx.HTTPError) -> ORJSONResponse:
    """
    Handle external HTTP service errors (503).

    Covers httpx.ConnectError, httpx.TimeoutException, httpx.HTTPStatusError
    and all other httpx.HTTPError subtypes raised by service clients
    (e.g. CrawlerAPIClient).

    **Security:** Never exposes raw httpx error messages in production.
    """
    logger.error(
        "External service error",
        error=str(exc),
        error_type=type(exc).__name__,
        path=request.url.path,
        method=request.method,
        exc_info=True,
    )

    if settings.environment == "production":
        message = "외부 서비스에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요."
    else:
        message = f"외부 서비스 오류: {type(exc).__name__}: {str(exc)}"

    return build_error_response(
        error_code="EXTERNAL_SERVICE_UNAVAILABLE",
        message=message,
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    )


# =====================================
# Helper Functions
# =====================================

def _get_status_code_for_error(exc: TradingPlatformError) -> int:
    """
    Map custom exceptions to HTTP status codes
    
    Args:
        exc: TradingPlatformError instance
    
    Returns:
        Appropriate HTTP status code
    """
    # Map error types to status codes
    error_type = type(exc).__name__
    
    status_map = {
        "AuthenticationError": status.HTTP_401_UNAUTHORIZED,
        "TokenExpiredError": status.HTTP_401_UNAUTHORIZED,
        "ValidationError": status.HTTP_400_BAD_REQUEST,
        "OrderValidationError": status.HTTP_400_BAD_REQUEST,
        "DataValidationError": status.HTTP_400_BAD_REQUEST,
        "NotFoundError": status.HTTP_404_NOT_FOUND,
        "RecordNotFoundError": status.HTTP_404_NOT_FOUND,
        "PositionNotFoundError": status.HTTP_404_NOT_FOUND,
        "RateLimitError": status.HTTP_429_TOO_MANY_REQUESTS,
        "CircuitBreakerOpenError": status.HTTP_503_SERVICE_UNAVAILABLE,
        "ServiceUnavailableError": status.HTTP_503_SERVICE_UNAVAILABLE,
        "MarketDataError": status.HTTP_503_SERVICE_UNAVAILABLE,
        "StrategyError": status.HTTP_500_INTERNAL_SERVER_ERROR,
        "StrategyExecutionError": status.HTTP_500_INTERNAL_SERVER_ERROR,
        "DuplicateRecordError": status.HTTP_409_CONFLICT,
        "InsufficientFundsError": status.HTTP_402_PAYMENT_REQUIRED,
        "RiskLimitExceededError": status.HTTP_403_FORBIDDEN,
        "KISAPIError": status.HTTP_503_SERVICE_UNAVAILABLE,
        "APITimeoutError": status.HTTP_504_GATEWAY_TIMEOUT,
        "BrokerUnavailableError": status.HTTP_503_SERVICE_UNAVAILABLE,
    }
    
    return status_map.get(error_type, status.HTTP_500_INTERNAL_SERVER_ERROR)


# =====================================
# Registration Function
# =====================================

def register_error_handlers(app: FastAPI) -> None:
    """
    Register all error handlers with FastAPI app
    
    Args:
        app: FastAPI application instance
    
    Usage:
        app = FastAPI()
        register_error_handlers(app)
    """
    # Custom platform errors (most specific first)
    app.add_exception_handler(AuthenticationError, authentication_error_handler)
    app.add_exception_handler(TokenExpiredError, authentication_error_handler)
    app.add_exception_handler(NotFoundError, not_found_error_handler)
    app.add_exception_handler(RateLimitError, rate_limit_error_handler)
    app.add_exception_handler(CircuitBreakerOpenError, circuit_breaker_error_handler)
    app.add_exception_handler(TradingPlatformError, trading_platform_error_handler)
    
    # FastAPI built-in exceptions
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    
    # Python built-in exceptions
    app.add_exception_handler(ValueError, value_error_handler)
    
    # External service errors (httpx)
    app.add_exception_handler(httpx.HTTPError, external_service_error_handler)

    # Database errors (connection lost -> 503, other DB errors -> 500)
    app.add_exception_handler(SQLAlchemyError, database_error_handler)

    # Catch-all (must be last)
    app.add_exception_handler(Exception, generic_exception_handler)
    
    logger.info("Global error handlers registered", handler_count=10)


__all__ = [
    "register_error_handlers",
    "build_error_response"
]
