"""
Middleware Package

Centralized middleware components for FastAPI application
"""

from .rate_limit_middleware import RateLimitMiddleware, create_rate_limit_middleware
from .request_logging_middleware import RequestResponseLoggingMiddleware, create_request_logging_middleware
from .compression_middleware import CompressionMiddleware, create_compression_middleware
from .admin_auth_middleware import AdminAuthMiddleware, create_admin_auth_middleware
from .apm import ElasticAPMMiddleware, get_apm_client, capture_error, get_trace_id

__all__ = [
    "RateLimitMiddleware",
    "create_rate_limit_middleware",
    "RequestResponseLoggingMiddleware",
    "create_request_logging_middleware",
    "CompressionMiddleware",
    "create_compression_middleware",
    "AdminAuthMiddleware",
    "create_admin_auth_middleware",
    "ElasticAPMMiddleware",
    "get_apm_client",
    "capture_error",
    "get_trace_id",
]
