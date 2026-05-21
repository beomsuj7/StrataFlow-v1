"""
KIS OpenAPI HTTP Client
Async HTTP client with resilience patterns

Uses httpx.AsyncClient for connection pooling, HTTP/2 support, and a
uniform sync/async API across the project.
"""
import asyncio
from typing import Optional, Dict, Any
from enum import Enum
import httpx

from shared.core.config import settings
from shared.core.logger import get_logger, PerformanceLogger
from shared.core.exceptions import (
    KISAPIError,
    RateLimitError,
    APITimeoutError,
    AuthenticationError
)
from shared.core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from shared.core.resilience.retry import retry_with_backoff
from shared.clients.kis.auth import get_auth_manager

logger = get_logger(__name__)


class HTTPMethod(str, Enum):
    """HTTP methods"""
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"


class KISAPIClient:
    """
    Async HTTP client for KIS OpenAPI
    
    Features:
    - Automatic authentication
    - Circuit breaker for resilience
    - Retry with exponential backoff
    - Rate limiting (429 handling)
    - Request/response logging
    - Connection pooling
    
    Usage:
        async with KISAPIClient() as client:
            response = await client.request("GET", "/endpoint")
    """
    
    def __init__(self):
        self._client: Optional[httpx.AsyncClient] = None
        self._auth_manager = get_auth_manager()
        self._circuit_breaker = CircuitBreaker(
            name="kis_api",
            config=CircuitBreakerConfig(
                failure_threshold=settings.circuit_breaker_failure_threshold,
                recovery_timeout=settings.circuit_breaker_recovery_timeout,
            )
        )
        self._base_url = settings.kis_base_url
    
    async def __aenter__(self):
        """Context manager entry"""
        await self.connect()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        await self.close()
        return False
    
    async def connect(self) -> None:
        """Initialize HTTP client and authenticate"""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(10.0),
                limits=httpx.Limits(
                    max_connections=100,
                    max_keepalive_connections=30,
                ),
            )
            
            # Initialize authentication
            await self._auth_manager.initialize()
            
            if self._auth_manager.is_token_valid():
                logger.info("KIS API client connected (authenticated)", base_url=self._base_url)
            else:
                logger.warning(
                    "KIS API HTTP client created but authentication failed -- "
                    "requests will retry token acquisition on demand",
                    base_url=self._base_url,
                )
    
    async def close(self) -> None:
        """Close HTTP client"""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            logger.info("KIS API client closed")
    
    @retry_with_backoff(
        max_attempts=5,
        backoff_factor=2.0,
        min_wait=1.0,
        max_wait=30.0,
        exceptions=(httpx.HTTPError, asyncio.TimeoutError, RateLimitError, AuthenticationError)
    )
    async def request(
        self,
        method: str,
        endpoint: str,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        """
        Execute HTTP request with resilience patterns
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint path
            headers: Additional headers
            params: Query parameters
            json_data: JSON request body
            timeout: Request timeout in seconds
        
        Returns:
            Response data as dictionary
        
        Raises:
            KISAPIError: On API errors
            RateLimitError: On rate limit (429)
            APITimeoutError: On timeout
            AuthenticationError: On auth failure (401)
        """
        if not self._client or self._client.is_closed:
            await self.connect()

        # Global rate limiter -- shared across all services via Redis
        # Orders (POST with json_data) skip rate limiting to avoid price slippage
        is_order = method.upper() == "POST" and json_data is not None
        if not is_order:
            from shared.core.resilience.rate_limiter import get_kis_rate_limiter
            rate_limiter = get_kis_rate_limiter()
            if not await rate_limiter.acquire_or_wait(max_wait=3.0):
                logger.warning("KIS rate limiter exhausted -- request may be throttled")

        # Prepare headers
        request_headers = await self._auth_manager.get_auth_headers()
        if headers:
            request_headers.update(headers)
        
        # Set content-type for JSON requests
        if json_data:
            request_headers["content-type"] = "application/json"
        
        # Log request
        logger.debug(
            "KIS API request",
            method=method,
            endpoint=endpoint,
            params=params,
            has_body=json_data is not None
        )
        
        # Execute request with circuit breaker
        try:
            with PerformanceLogger(logger, f"KIS API {method} {endpoint}"):
                async with self._circuit_breaker:
                    response = await self._client.request(
                        method=method,
                        url=endpoint,
                        headers=request_headers,
                        params=params,
                        json=json_data,
                        timeout=timeout,
                    )
                    return self._handle_response(response, endpoint)
        
        except httpx.TimeoutException:
            logger.error("KIS API timeout", endpoint=endpoint, timeout=timeout)
            raise APITimeoutError(timeout or 30.0, context={"endpoint": endpoint})
        
        except httpx.HTTPError as e:
            logger.error("KIS API client error", endpoint=endpoint, error=str(e))
            raise KISAPIError(str(e), context={"endpoint": endpoint})
    
    def _handle_response(
        self,
        response: httpx.Response,
        endpoint: str
    ) -> Dict[str, Any]:
        """
        Handle HTTP response and extract data
        
        Args:
            response: httpx response object
            endpoint: API endpoint (for logging)
        
        Returns:
            Response data
        
        Raises:
            RateLimitError: On 429 status
            AuthenticationError: On 401 status
            KISAPIError: On other errors
        """
        status = response.status_code
        
        # Handle rate limiting
        if status == 429:
            retry_after = response.headers.get("Retry-After")
            logger.warning(
                "Rate limit exceeded",
                endpoint=endpoint,
                retry_after=retry_after
            )
            raise RateLimitError(
                retry_after=int(retry_after) if retry_after else None,
                context={"endpoint": endpoint}
            )
        
        # Handle authentication errors
        if status == 401:
            logger.warning("Authentication failed, invalidating token", endpoint=endpoint)
            self._auth_manager.invalidate_token()
            raise AuthenticationError(
                "Authentication failed",
                context={"endpoint": endpoint, "status": status}
            )
        
        # Parse response body
        try:
            data = response.json()
        except Exception as e:
            text = response.text
            logger.error(
                "Failed to parse JSON response",
                endpoint=endpoint,
                status=status,
                text=text[:500]
            )
            raise KISAPIError(
                f"Invalid JSON response: {e}",
                status_code=status,
                context={"endpoint": endpoint, "response_text": text[:500]}
            )
        
        # Detect KIS in-body errors (status may be 200 or 500)
        rt_cd = data.get("rt_cd")
        msg1 = data.get("msg1", "")
        msg_cd = data.get("msg_cd", "")

        # In-body rate limit: rt_cd="1" + "초당 거래건수"
        if rt_cd == "1" and "초당 거래건수" in msg1:
            logger.warning(
                "KIS API rate limit (in-body)",
                endpoint=endpoint,
                msg1=msg1,
            )
            raise RateLimitError(
                retry_after=1,
                context={"endpoint": endpoint, "msg1": msg1},
            )

        # In-body token expiry: msg_cd starting with "EGW" (e.g. EGW00123)
        if rt_cd == "1" and msg_cd.startswith("EGW"):
            logger.warning(
                "KIS API token expired (in-body)",
                endpoint=endpoint,
                msg_cd=msg_cd,
                msg1=msg1,
            )
            self._auth_manager.invalidate_token()
            raise AuthenticationError(
                f"KIS token expired: {msg_cd} - {msg1}",
                context={"endpoint": endpoint, "msg_cd": msg_cd},
            )

        # Check for API-level errors
        if status >= 400:
            error_message = data.get("msg1", data.get("message", "Unknown error"))
            error_code = data.get("rt_cd", data.get("code"))
            
            logger.error(
                "KIS API error response",
                endpoint=endpoint,
                status=status,
                error_code=error_code,
                error_message=error_message
            )
            
            raise KISAPIError(
                error_message,
                status_code=status,
                context={
                    "endpoint": endpoint,
                    "error_code": error_code,
                    "response": data
                }
            )
        
        # Log successful response
        logger.debug(
            "KIS API response",
            endpoint=endpoint,
            status=status,
            rt_cd=data.get("rt_cd")
        )
        
        return data
    
    async def get(
        self,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        """Execute GET request"""
        return await self.request("GET", endpoint, headers, params, None, timeout)
    
    async def post(
        self,
        endpoint: str,
        json_data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        """Execute POST request"""
        return await self.request("POST", endpoint, headers, None, json_data, timeout)


# Global client instance
_client: Optional[KISAPIClient] = None


async def get_client() -> KISAPIClient:
    """Get or create global KIS API client"""
    global _client
    
    if _client is None:
        _client = KISAPIClient()
        await _client.connect()
    
    return _client


async def close_client() -> None:
    """Close global KIS API client"""
    global _client
    
    if _client is not None:
        await _client.close()
        _client = None
