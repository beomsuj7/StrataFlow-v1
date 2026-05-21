"""
LS Securities (LS증권) REST API Client
========================================

Async HTTP client for LS Securities OpenAPI with resilience patterns.
Provides stock price inquiry as a fallback when KIS API is unavailable.

LS OpenAPI docs: https://openapi.ls-sec.co.kr

Authentication flow:
    1. POST /oauth2/token with app_key + app_secret -> access_token
    2. Include ``Authorization: Bearer {token}`` header in all requests

Rate limits:
    - Real-time quotes: ~5 requests/sec
    - Token validity: 24 hours (auto-refresh)
"""
import asyncio
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta

import httpx

from shared.core.config import settings
from shared.core.logger import get_logger, PerformanceLogger
from shared.core.exceptions import (
    APIError,
    RateLimitError,
    APITimeoutError,
    AuthenticationError,
)
from shared.core.timezone import KST
from shared.core.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from shared.core.resilience.retry import retry_with_backoff

logger = get_logger(__name__)


class LSAPIClient:
    """
    Async HTTP client for LS Securities OpenAPI.

    Features:
        - OAuth2 token authentication (auto-refresh)
        - Circuit breaker for resilience
        - Retry with exponential backoff
        - Rate-limit (429) handling
        - Connection pooling via httpx

    Usage::

        async with LSAPIClient() as client:
            price = await client.get_stock_price("005930")
    """

    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None
        self._base_url: str = settings.ls_base_url
        self._app_key: str = settings.ls_app_key
        self._app_secret: str = settings.ls_app_secret

        # Auth state
        self._access_token: Optional[str] = None
        self._token_expires_at: Optional[datetime] = None

        # Circuit breaker
        self._circuit_breaker = CircuitBreaker(
            name="ls_api",
            config=CircuitBreakerConfig(
                failure_threshold=settings.circuit_breaker_failure_threshold,
                recovery_timeout=settings.circuit_breaker_recovery_timeout,
            ),
        )

    # ------------------------------------------------------------------
    # Context manager
    # ------------------------------------------------------------------

    async def __aenter__(self) -> "LSAPIClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        await self.close()
        return False

    async def connect(self) -> None:
        """Initialise HTTP client and obtain an access token."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(10.0),
                limits=httpx.Limits(
                    max_connections=50,
                    max_keepalive_connections=20,
                ),
            )

        # Authenticate if we don't have a valid token
        if not self._is_token_valid():
            await self._authenticate()

        logger.info("LS API client connected", base_url=self._base_url)

    async def close(self) -> None:
        """Close HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            logger.info("LS API client closed")

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    async def _authenticate(self) -> None:
        """Obtain / refresh OAuth2 access token."""
        if not self._app_key or not self._app_secret:
            raise AuthenticationError(
                "LS API credentials not configured (LS_APP_KEY / LS_APP_SECRET)",
                context={"provider": "ls"},
            )

        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=httpx.Timeout(10.0),
            )

        try:
            response = await self._client.post(
                "/oauth2/token",
                data={
                    "grant_type": "client_credentials",
                    "appkey": self._app_key,
                    "appsecretkey": self._app_secret,
                    "scope": "oob",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

            if response.status_code != 200:
                raise AuthenticationError(
                    f"LS OAuth2 token request failed: {response.status_code}",
                    context={"status": response.status_code, "body": response.text[:500]},
                )

            data = response.json()
            self._access_token = data.get("access_token")
            expires_in = int(data.get("expires_in", 86400))
            self._token_expires_at = datetime.now(KST) + timedelta(seconds=expires_in - 60)

            logger.info(
                "LS API authenticated",
                expires_in=expires_in,
                token_prefix=self._access_token[:8] + "..." if self._access_token else None,
            )

        except httpx.HTTPError as exc:
            raise AuthenticationError(
                f"LS OAuth2 network error: {exc}",
                context={"provider": "ls"},
            ) from exc

    def _is_token_valid(self) -> bool:
        """Check if the current access token is still valid."""
        if not self._access_token or not self._token_expires_at:
            return False
        return datetime.now(KST) < self._token_expires_at

    def _get_auth_headers(self) -> Dict[str, str]:
        """Return headers with Bearer token."""
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json; charset=utf-8",
        }

    # ------------------------------------------------------------------
    # Generic request method
    # ------------------------------------------------------------------

    @retry_with_backoff(
        max_attempts=2,
        backoff_factor=1.5,
        min_wait=0.5,
        max_wait=5.0,
        exceptions=(httpx.HTTPError, asyncio.TimeoutError),
    )
    async def request(
        self,
        method: str,
        endpoint: str,
        *,
        headers: Optional[Dict[str, str]] = None,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Execute an HTTP request with circuit-breaker protection."""
        if not self._client or self._client.is_closed:
            await self.connect()

        # Refresh token if needed
        if not self._is_token_valid():
            await self._authenticate()

        # Global rate limiter -- shared across all services via Redis
        from shared.core.resilience.rate_limiter import get_ls_rate_limiter
        rate_limiter = get_ls_rate_limiter()
        if not await rate_limiter.acquire_or_wait(max_wait=3.0):
            logger.warning("LS rate limiter exhausted -- request may be throttled")

        request_headers = self._get_auth_headers()
        if headers:
            request_headers.update(headers)

        try:
            with PerformanceLogger(logger, f"LS API {method} {endpoint}"):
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
            logger.error("LS API timeout", endpoint=endpoint)
            raise APITimeoutError(timeout or 10.0, context={"endpoint": endpoint, "provider": "ls"})

        except httpx.HTTPError as exc:
            logger.error("LS API client error", endpoint=endpoint, error=str(exc))
            raise APIError(str(exc), context={"endpoint": endpoint, "provider": "ls"})

    def _handle_response(self, response: httpx.Response, endpoint: str) -> Dict[str, Any]:
        """Parse and validate the HTTP response."""
        status = response.status_code

        if status == 429:
            retry_after = response.headers.get("Retry-After")
            logger.warning("LS rate limit exceeded", endpoint=endpoint, retry_after=retry_after)
            raise RateLimitError(
                retry_after=int(retry_after) if retry_after else None,
                context={"endpoint": endpoint, "provider": "ls"},
            )

        if status == 401:
            self._access_token = None
            self._token_expires_at = None
            raise AuthenticationError(
                "LS authentication failed -- token invalidated",
                context={"endpoint": endpoint, "provider": "ls"},
            )

        try:
            data = response.json()
        except Exception as exc:
            raise APIError(
                f"Invalid JSON from LS API: {exc}",
                context={"endpoint": endpoint, "status": status, "body": response.text[:500]},
            )

        if status >= 400:
            msg = data.get("rsp_msg", data.get("message", "Unknown LS API error"))
            # Detect token-related errors in response body (LS may return 400
            # with "유효하지 않은 token" instead of a proper 401)
            if "token" in msg.lower() or "유효하지" in msg or "만료" in msg:
                self._access_token = None
                self._token_expires_at = None
                raise AuthenticationError(
                    msg,
                    context={"endpoint": endpoint, "provider": "ls"},
                )
            raise APIError(
                msg,
                error_code=f"LS_API_{status}",
                context={"endpoint": endpoint, "provider": "ls", "status_code": status, "response": data},
            )

        # Check for token errors in successful responses (LS quirk)
        self._check_body_token_error(data, endpoint)

        return data

    def _check_body_token_error(self, data: Dict[str, Any], endpoint: str) -> None:
        """Check for token-related errors in LS API response body.

        LS API sometimes returns 200/400 with token errors in rsp_msg
        instead of a proper 401. Invalidate the cached token in such cases
        so the next request triggers re-authentication.
        """
        msg = data.get("rsp_msg", data.get("message", ""))
        if msg and ("token" in msg.lower() or "유효하지" in msg or "만료" in msg):
            logger.warning(
                "LS token error detected in response body -- invalidating",
                endpoint=endpoint,
                rsp_msg=msg,
            )
            self._access_token = None
            self._token_expires_at = None
            raise AuthenticationError(
                msg,
                context={"endpoint": endpoint, "provider": "ls"},
            )

    # ------------------------------------------------------------------
    # Generic TR code request helper
    # ------------------------------------------------------------------

    async def tr_request(
        self,
        tr_cd: str,
        path: str,
        in_block: Dict[str, Any],
        *,
        tr_cont: str = "N",
        tr_cont_key: str = "0",
    ) -> Dict[str, Any]:
        """
        Generic TR code request helper for LS OpenAPI.

        All LS OpenAPI data requests follow the same pattern:
            POST /{category}/{sub} with tr_cd header and {tr_cd}InBlock body.

        Args:
            tr_cd: TR code (e.g., ``"t1102"``, ``"o3101"``)
            path: API path (e.g., ``"/stock/market-data"``)
            in_block: Input parameters for ``{tr_cd}InBlock``
            tr_cont: Continuation flag (``"N"`` = first, ``"Y"`` = continue)
            tr_cont_key: Continuation key from previous response

        Returns:
            Full response dict containing ``{tr_cd}OutBlock`` etc.
        """
        return await self.request(
            "POST",
            path,
            headers={
                "tr_cd": tr_cd,
                "tr_cont": tr_cont,
                "tr_cont_key": tr_cont_key,
            },
            json_data={f"{tr_cd}InBlock": in_block},
        )

    # ------------------------------------------------------------------
    # Domain methods -- stock price
    # ------------------------------------------------------------------

    async def get_stock_price(self, symbol: str) -> Optional[float]:
        """
        Fetch current stock price from LS Securities API.

        Uses the ``/stock/market-data`` endpoint (t1102 equivalent).

        Args:
            symbol: 6-digit KRX stock code (e.g., ``"005930"``)

        Returns:
            Current price as float, or ``None`` if unavailable.
        """
        try:
            data = await self.request(
                "POST",
                "/stock/market-data",
                headers={"tr_cd": "t1102", "tr_cont": "N"},
                json_data={
                    "t1102InBlock": {
                        "shcode": symbol,
                    }
                },
            )

            out_block = data.get("t1102OutBlock", {})
            price_str = str(out_block.get("price", "0")).replace(",", "")
            price = float(price_str)

            if price > 0:
                logger.debug("LS API price for %s: %.0f", symbol, price)
                return price

            return None

        except (APIError, AuthenticationError, RateLimitError, APITimeoutError) as exc:
            logger.warning("LS price fetch failed for %s: %s", symbol, exc)
            return None

    # ------------------------------------------------------------------
    # Domain methods -- market rankings
    # ------------------------------------------------------------------

    async def get_fluctuation_rank(self, *, market: str = "kospi", count: int = 30, sort: str = "1") -> List[Dict[str, Any]]:
        """
        등락률 상위/하위 종목 (t1441 equivalent).

        Args:
            market: "kospi" or "kosdaq"
            count: Number of results (max 100)
            sort: "1"=상승률상위, "2"=하락률상위
        """
        try:
            data = await self.tr_request(
                tr_cd="t1441",
                path="/stock/high-item",
                in_block={
                    "gubun1": "0" if market == "kospi" else "1",
                    "gubun2": sort,
                    "jnilgubun": "0",
                    "sdiff": "0",
                    "ediff": "0",
                    "jc_num": count,
                },
            )
            return data.get("t1441OutBlock1", [])
        except Exception as exc:
            logger.warning("LS fluctuation rank failed: %s", exc)
            return []

    async def get_volume_rank(self, *, market: str = "kospi", count: int = 30) -> List[Dict[str, Any]]:
        """
        거래량 상위 종목 (t1452 equivalent).

        Args:
            market: "kospi" or "kosdaq"
            count: Number of results
        """
        try:
            data = await self.tr_request(
                tr_cd="t1452",
                path="/stock/high-item",
                in_block={
                    "gubun": "0" if market == "kospi" else "1",
                    "jnilgubun": "0",
                    "sdiff": 0,
                    "ediff": 0,
                    "jc_num": count,
                },
            )
            return data.get("t1452OutBlock1", [])
        except Exception as exc:
            logger.warning("LS volume rank failed: %s", exc)
            return []

    async def get_market_cap_rank(self, *, market: str = "kospi", count: int = 30) -> List[Dict[str, Any]]:
        """시가총액 상위 종목 (t1444 equivalent)."""
        try:
            data = await self.tr_request(
                tr_cd="t1444",
                path="/stock/high-item",
                in_block={
                    "gubun1": "0" if market == "kospi" else "1",
                    "rank_gubun": "0",
                    "jc_num": count,
                },
            )
            return data.get("t1444OutBlock1", [])
        except Exception as exc:
            logger.warning("LS market cap rank failed: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Domain methods -- orderbook & execution
    # ------------------------------------------------------------------

    async def get_orderbook(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        주식현재가 호가 (t1101).

        Returns the full orderbook with 10 levels of bid/ask.
        """
        try:
            data = await self.tr_request(
                tr_cd="t1101",
                path="/stock/market-data",
                in_block={"shcode": symbol},
            )
            return data.get("t1101OutBlock", None)
        except Exception as exc:
            logger.warning("LS orderbook failed for %s: %s", symbol, exc)
            return None

    async def get_executions(self, symbol: str, count: int = 30) -> List[Dict[str, Any]]:
        """
        주식 체결 내역 (t1301).

        Args:
            symbol: Stock code
            count: Number of execution records
        """
        try:
            data = await self.tr_request(
                tr_cd="t1301",
                path="/stock/market-data",
                in_block={
                    "shcode": symbol,
                    "cvolume": 0,
                    "starttime": "",
                    "endtime": "",
                },
            )
            return data.get("t1301OutBlock1", [])
        except Exception as exc:
            logger.warning("LS executions failed for %s: %s", symbol, exc)
            return []

    # ------------------------------------------------------------------
    # Domain methods -- investor trading
    # ------------------------------------------------------------------

    async def get_investor_trading(self, *, market: str = "kospi") -> Optional[Dict[str, Any]]:
        """
        투자자매매종합 (t1771) -- 개인/외국인/기관 매매동향.

        Args:
            market: "kospi" or "kosdaq"
        """
        try:
            data = await self.tr_request(
                tr_cd="t1771",
                path="/stock/exchange",
                in_block={
                    "gubun": "0" if market == "kospi" else "1",
                    "fromdt": "",
                    "todt": "",
                },
            )
            return data.get("t1771OutBlock", None)
        except Exception as exc:
            logger.warning("LS investor trading failed: %s", exc)
            return None

    async def get_foreign_trading_rank(self, *, count: int = 30) -> List[Dict[str, Any]]:
        """외국인매매종목 (t1775)."""
        try:
            data = await self.tr_request(
                tr_cd="t1775",
                path="/stock/exchange",
                in_block={
                    "gubun": "0",
                    "jongchk": str(count),
                    "from_date": "",
                    "to_date": "",
                },
            )
            return data.get("t1775OutBlock1", [])
        except Exception as exc:
            logger.warning("LS foreign trading rank failed: %s", exc)
            return []

    # ------------------------------------------------------------------
    # Domain methods -- program trading
    # ------------------------------------------------------------------

    async def get_program_trading(self) -> Optional[Dict[str, Any]]:
        """프로그램 순매수 추이 (t1764)."""
        try:
            data = await self.tr_request(
                tr_cd="t1764",
                path="/stock/exchange",
                in_block={
                    "shcode": "0",
                    "gubun1": "0",
                },
            )
            return data.get("t1764OutBlock", None)
        except Exception as exc:
            logger.warning("LS program trading failed: %s", exc)
            return None

    async def get(self, endpoint: str, **kwargs) -> Dict[str, Any]:
        """Shortcut for GET requests."""
        return await self.request("GET", endpoint, **kwargs)

    async def post(self, endpoint: str, **kwargs) -> Dict[str, Any]:
        """Shortcut for POST requests."""
        return await self.request("POST", endpoint, **kwargs)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_client: Optional[LSAPIClient] = None


async def get_ls_client() -> LSAPIClient:
    """Get or create the global LS API client.

    Detects a stale httpx connection (e.g. after ``asyncio.run()`` closed
    the previous event loop) and recreates the client automatically so that
    callers don't get 'Event loop is closed' errors.
    """
    global _client
    if _client is not None:
        # httpx.AsyncClient is bound to the loop it was created on.
        # If that loop was closed (e.g. asyncio.run() in ohlcv_sync),
        # the underlying transport is dead — recreate the client.
        try:
            if _client._client is not None and _client._client.is_closed:
                logger.info("LS API client stale (underlying connection closed) -- recreating")
                _client = None
        except Exception:
            _client = None
    if _client is None:
        _client = LSAPIClient()
        await _client.connect()
    return _client


async def close_ls_client() -> None:
    """Close the global LS API client."""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
