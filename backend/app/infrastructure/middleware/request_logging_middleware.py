"""
Request/Response Logging Middleware

Logs all API requests and responses with microsecond precision timing
and sends structured logs to Elasticsearch for analysis and monitoring.

Features:
- Microsecond-precision timing
- Request/response body logging (with size limits)
- Correlation ID tracking
- User identification
- Elasticsearch integration
- Performance metrics
- Error tracking
"""

import time
import json
import traceback
from typing import Optional, Dict, Any, Callable, Awaitable
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from shared.core.logger import get_logger
from shared.core.config import settings
from shared.core.timezone import KST

logger = get_logger(__name__)


class RequestResponseLoggingMiddleware(BaseHTTPMiddleware):
    """
    Advanced request/response logging middleware
    
    Captures:
    - Request method, path, query params, headers
    - Request body (up to max size)
    - Response status, headers, body
    - Timing in microseconds
    - User information (if authenticated)
    - Error details (if any)
    
    Sends structured logs to Elasticsearch for analysis
    """
    
    # Configuration
    MAX_BODY_SIZE = 10000  # Maximum bytes to log (10KB)
    EXCLUDE_PATHS = ["/health", "/metrics", "/docs", "/redoc", "/openapi.json"]
    SENSITIVE_HEADERS = ["authorization", "x-api-key", "cookie"]
    SENSITIVE_FIELDS = ["password", "token", "secret", "api_key"]
    
    def __init__(self, app, enable_body_logging: bool = True):
        """
        Initialize logging middleware
        
        Args:
            app: FastAPI application
            enable_body_logging: Whether to log request/response bodies
        """
        super().__init__(app)
        self.enable_body_logging = enable_body_logging
    
    def _should_skip_logging(self, path: str) -> bool:
        """Check if path should skip detailed logging"""
        return any(path.startswith(excluded) for excluded in self.EXCLUDE_PATHS)
    
    def _sanitize_headers(self, headers: Dict[str, str]) -> Dict[str, str]:
        """Remove sensitive headers from logging"""
        sanitized = {}
        for key, value in headers.items():
            if key.lower() in self.SENSITIVE_HEADERS:
                sanitized[key] = "***REDACTED***"
            else:
                sanitized[key] = value
        return sanitized
    
    def _sanitize_body(self, body: Any) -> Any:
        """Remove sensitive fields from request/response body"""
        if isinstance(body, dict):
            sanitized = {}
            for key, value in body.items():
                if key.lower() in self.SENSITIVE_FIELDS:
                    sanitized[key] = "***REDACTED***"
                elif isinstance(value, dict):
                    sanitized[key] = self._sanitize_body(value)
                elif isinstance(value, list):
                    sanitized[key] = [self._sanitize_body(item) if isinstance(item, dict) else item for item in value]
                else:
                    sanitized[key] = value
            return sanitized
        return body
    
    async def _read_request_body(self, request: Request) -> Optional[str]:
        """
        Safely read request body
        
        Returns:
            Body as string or None if too large/error
        """
        if not self.enable_body_logging:
            return None
        
        try:
            body = await request.body()
            
            # Check size limit
            if len(body) > self.MAX_BODY_SIZE:
                return f"<body too large: {len(body)} bytes>"
            
            # Try to decode as JSON
            try:
                body_json = json.loads(body.decode("utf-8"))
                sanitized = self._sanitize_body(body_json)
                return json.dumps(sanitized)
            except (json.JSONDecodeError, UnicodeDecodeError):
                # Return truncated raw body
                return body.decode("utf-8", errors="ignore")[:self.MAX_BODY_SIZE]
        
        except Exception as e:
            logger.warning("Failed to read request body", error=str(e))
            return None
    
    def _extract_response_body(self, response: Response) -> Optional[str]:
        """
        Extract response body from response object
        
        Returns:
            Body as string or None
        """
        if not self.enable_body_logging:
            return None
        
        try:
            # Check if response has body
            if hasattr(response, "body"):
                body = response.body
                
                # Check size limit
                if len(body) > self.MAX_BODY_SIZE:
                    return f"<body too large: {len(body)} bytes>"
                
                # Try to decode as JSON
                try:
                    body_json = json.loads(body.decode("utf-8"))
                    sanitized = self._sanitize_body(body_json)
                    return json.dumps(sanitized)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    # Return truncated raw body
                    return body.decode("utf-8", errors="ignore")[:self.MAX_BODY_SIZE]
        
        except Exception as e:
            logger.warning("Failed to extract response body", error=str(e))
        
        return None
    
    def _get_user_info(self, request: Request) -> Dict[str, Any]:
        """Extract user information from request"""
        user_info = {
            "authenticated": False,
            "user_id": None,
            "username": None,
            "tier": "anonymous"
        }
        
        if hasattr(request.state, "user") and request.state.user:
            user = request.state.user
            user_info["authenticated"] = True
            user_info["user_id"] = getattr(user, "id", None) or getattr(user, "user_id", None)
            user_info["username"] = getattr(user, "username", None)
            
            if hasattr(user, "is_admin") and user.is_admin:
                user_info["tier"] = "admin"
            elif hasattr(user, "tier"):
                user_info["tier"] = user.tier
            else:
                user_info["tier"] = "authenticated"
        
        return user_info
    
    def _create_log_entry(
        self,
        request: Request,
        response: Optional[Response],
        duration_us: int,
        request_body: Optional[str],
        response_body: Optional[str],
        error: Optional[Exception] = None
    ) -> Dict[str, Any]:
        """
        Create structured log entry for Elasticsearch
        
        Args:
            request: FastAPI request object
            response: FastAPI response object (if available)
            duration_us: Request duration in microseconds
            request_body: Request body string
            response_body: Response body string
            error: Exception if request failed
        
        Returns:
            Structured log dictionary
        """
        # Get correlation ID
        correlation_id = request.headers.get("X-Correlation-ID", str(uuid4()))
        
        # Extract user info
        user_info = self._get_user_info(request)
        
        # Build log entry
        log_entry = {
            # Timestamp
            "@timestamp": datetime.now(KST).isoformat(),
            
            # Request identification
            "correlation_id": correlation_id,
            "request_id": str(uuid4()),
            
            # HTTP details
            "http": {
                "method": request.method,
                "path": request.url.path,
                "query_string": str(request.url.query) if request.url.query else None,
                "headers": self._sanitize_headers(dict(request.headers)),
                "body": request_body,
                "client_ip": request.client.host if request.client else None,
            },
            
            # User details
            "user": user_info,
            
            # Timing
            "timing": {
                "duration_us": duration_us,
                "duration_ms": round(duration_us / 1000.0, 2),
                "duration_s": round(duration_us / 1000000.0, 4),
            },
            
            # Application info
            "app": {
                "name": "kis-trading-platform",
                "service": "backend-api",
                "environment": getattr(settings, "environment", "production"),
                "version": "2.0.0",
            }
        }
        
        # Add response details if available
        if response:
            log_entry["response"] = {
                "status_code": response.status_code,
                "headers": self._sanitize_headers(dict(response.headers)),
                "body": response_body,
            }
        
        # Add error details if present
        if error:
            log_entry["error"] = {
                "type": type(error).__name__,
                "message": str(error),
                "traceback": traceback.format_exc(),
            }
            log_entry["success"] = False
        else:
            log_entry["success"] = True
        
        return log_entry
    
    async def _send_to_elasticsearch(self, log_entry: Dict[str, Any]) -> None:
        """
        Send log entry to Elasticsearch.
        
        Primary path: Structured JSON logging picked up by Filebeat -> Elasticsearch.
        Fallback path: Direct ES indexing if an elasticsearch-py AsyncElasticsearch
        client is available via dependency injection.
        """
        try:
            # Primary: emit structured JSON log (Filebeat collects these)
            logger.debug(
                "API Request Log",
                extra={"structured_log": log_entry}
            )
            
            # Secondary: direct Elasticsearch indexing when client is available
            try:
                from app.api.dependencies import dependency_manager
                es_client = getattr(dependency_manager, "_elasticsearch_client", None)
                if es_client is not None:
                    from datetime import datetime as _dt
                    index_name = f"api-logs-{_dt.now():%Y.%m.%d}"
                    await es_client.index(index=index_name, document=log_entry)
            except (ImportError, AttributeError):
                # No ES client configured -- Filebeat handles ingestion
                pass
        
        except Exception as e:
            logger.error("Failed to send log to Elasticsearch", error=str(e))
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """
        Process request with detailed logging
        """
        # Skip logging for excluded paths
        if self._should_skip_logging(request.url.path):
            return await call_next(request)
        
        # Start timing (microsecond precision)
        start_time = time.perf_counter()
        
        # Read request body
        request_body = await self._read_request_body(request)
        
        # Process request
        response = None
        error = None
        
        try:
            # Make request body available again for downstream processing
            # (reading body consumes it, so we need to make it available again)
            async def receive():
                return {"type": "http.request", "body": await request.body()}
            
            request._receive = receive
            
            # Call next middleware/endpoint
            response = await call_next(request)
            
            # Consume streaming body to prevent "response already started" RuntimeError.
            # BaseHTTPMiddleware returns a StreamingResponse; if an error occurs during
            # body iteration after headers are sent, Starlette cannot replace the response.
            resp_body = b""
            if hasattr(response, "body_iterator"):
                async for chunk in response.body_iterator:
                    resp_body += chunk
            elif hasattr(response, "body"):
                resp_body = response.body
            
            response = Response(
                content=resp_body,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.media_type,
            )
        
        except Exception as e:
            error = e
            logger.error(
                "Request processing error",
                path=request.url.path,
                error=str(e),
                traceback=traceback.format_exc()
            )
            raise
        
        finally:
            # Calculate duration in microseconds
            end_time = time.perf_counter()
            duration_us = int((end_time - start_time) * 1_000_000)
            
            # Extract response body
            response_body = self._extract_response_body(response) if response else None
            
            # Create log entry
            log_entry = self._create_log_entry(
                request=request,
                response=response,
                duration_us=duration_us,
                request_body=request_body,
                response_body=response_body,
                error=error
            )
            
            # Send to Elasticsearch (async, don't wait)
            await self._send_to_elasticsearch(log_entry)
            
            # Log summary to console
            status_code = response.status_code if response else "ERROR"
            logger.info(
                f"{request.method} {request.url.path} - {status_code} ({duration_us}us)",
                method=request.method,
                path=request.url.path,
                status_code=status_code,
                duration_us=duration_us,
                user_id=log_entry["user"]["user_id"]
            )
        
        return response


# Factory function
def create_request_logging_middleware(enable_body_logging: bool = True) -> RequestResponseLoggingMiddleware:
    """
    Create request/response logging middleware
    
    Args:
        enable_body_logging: Whether to log request/response bodies
    
    Returns:
        Configured middleware instance
    """
    return RequestResponseLoggingMiddleware(app=None, enable_body_logging=enable_body_logging)
