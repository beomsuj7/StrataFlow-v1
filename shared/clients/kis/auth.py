"""
Authentication module for KIS Trading Bot

Provides async/sync token management for the KIS OpenAPI.
Tokens are fetched from ``/oauth2/tokenP`` using *client_credentials*
grant and cached until 5 minutes before expiry.
"""
import asyncio
import logging
from typing import Dict, Optional
from datetime import datetime, timedelta, timezone

import httpx
from shared.core.timezone import KST

logger = logging.getLogger(__name__)

from shared.core.config import settings
from shared.core.exceptions import AuthenticationError


class AuthManager:
    """
    Async-first auth manager for the KIS OpenAPI.

    Used by :class:`KISAPIClient` (async) and still exposes sync helpers
    (``get_access_token``, ``get_headers``) for legacy callers.
    """

    # KIS token endpoint path
    _TOKEN_PATH = "/oauth2/tokenP"

    def __init__(self):
        self.access_token: Optional[str] = None
        self.token_expiry: Optional[datetime] = None
        # Dedicated HTTP client for token requests only (avoids circular
        # dependency with KISAPIClient).
        self._http: Optional[httpx.AsyncClient] = None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _ensure_http(self) -> httpx.AsyncClient:
        """Lazily create a lightweight ``httpx.AsyncClient`` for token requests."""
        if self._http is None or self._http.is_closed:
            self._http = httpx.AsyncClient(
                base_url=settings.kis_base_url,
                timeout=httpx.Timeout(5.0),
            )
        return self._http

    def _run_async(self, coro):
        """Run an async coroutine from a synchronous context (thread-safe)."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(asyncio.run, coro)
                return future.result(timeout=30)
        else:
            return asyncio.run(coro)

    # ------------------------------------------------------------------
    # Async API  (used by KISAPIClient)
    # ------------------------------------------------------------------

    async def initialize(self) -> None:
        """
        Pre-fetch an access token so subsequent requests don't block.

        Called by ``KISAPIClient.connect()``.  Checks Redis first so
        multiple services can share a single KIS token.
        """
        try:
            if not self.is_token_valid():
                # Try Redis shared token first
                loaded = await self._load_from_redis()
                if not loaded:
                    await self._async_refresh_token()
        except Exception as exc:
            logger.debug("Token pre-fetch skipped, will retry on first request: %s", exc)

    async def get_auth_headers(self) -> Dict[str, str]:
        """
        Return headers containing a valid Bearer token.

        Automatically refreshes the token when it is missing or expired.
        Checks Redis shared token before issuing a new one.
        """
        if not self.is_token_valid():
            loaded = await self._load_from_redis()
            if not loaded:
                await self._async_refresh_token()

        return {
            "authorization": f"Bearer {self.access_token}",
            "appkey": settings.kis_active_app_key,
            "appsecret": settings.kis_active_app_secret,
            "content-type": "application/json; charset=utf-8",
        }

    def invalidate_token(self) -> None:
        """
        Clear the cached token so the next request triggers a refresh.

        Called by ``KISAPIClient`` on 401 responses or EGW errors.
        Also removes the token from Redis so other services don't reuse
        a revoked token.
        """
        logger.info("Access token invalidated -- will refresh on next request")
        self.access_token = None
        self.token_expiry = None

        # Also delete from Redis to prevent reloading the same stale token
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self._delete_redis_token())
        except RuntimeError:
            # No event loop -- best-effort skip
            pass

    async def _delete_redis_token(self) -> None:
        """Remove the shared token from Redis so a fresh one will be issued."""
        try:
            from shared.clients.kis.token_store import _get_redis, _TOKEN_META_KEY
            redis = await _get_redis()
            await redis.delete(_TOKEN_META_KEY)
            logger.info("Deleted stale KIS token from Redis")
        except Exception as exc:
            logger.warning("Failed to delete KIS token from Redis: %s", exc)

    async def _async_refresh_token(self) -> str:
        """
        Request a new access token from the KIS ``/oauth2/tokenP`` endpoint.

        Uses a Redis distributed lock so only one service at a time issues
        a new token.  Other services wait and then read the shared token.

        Retries on 403 (rate-limit) up to 3 times with 65-second backoff,
        which is the KIS virtual-trading token issuance cooldown.

        Returns:
            The new access token string.

        Raises:
            AuthenticationError: If the token request fails after all retries.
        """
        # --- Distributed lock: only one service issues a token at a time ---
        from shared.clients.kis.token_store import (
            acquire_token_lock,
            release_token_lock,
            get_shared_token,
            save_shared_token,
        )
        try:
            got_lock = await acquire_token_lock(timeout=90)
            if not got_lock:
                # Another service issued the token while we waited
                loaded = await self._load_from_redis()
                if loaded:
                    return self.access_token
                # Fallback: proceed anyway
        except Exception:
            got_lock = True  # fail-open

        try:
            # Double-check: maybe another service just saved a token
            result = await get_shared_token()
            if result is not None:
                self.access_token, self.token_expiry = result
                logger.info("Loaded shared token from Redis (after lock)")
                return self.access_token

            return await self._do_token_request()
        finally:
            if got_lock:
                await release_token_lock()

    async def _do_token_request(self) -> str:
        """Actually perform the HTTP request to KIS token endpoint."""
        import os
        from shared.clients.kis.token_store import save_shared_token

        # --- Startup stagger ---
        _auth_delay = int(os.environ.get("KIS_AUTH_DELAY", "0"))
        if _auth_delay > 0:
            logger.info("KIS auth stagger: waiting %ds…", _auth_delay)
            await asyncio.sleep(_auth_delay)
            os.environ["KIS_AUTH_DELAY"] = "0"

        client = await self._ensure_http()

        body = {
            "grant_type": "client_credentials",
            "appkey": settings.kis_active_app_key,
            "appsecret": settings.kis_active_app_secret,
        }

        max_retries = 3
        for attempt in range(1, max_retries + 1):
            try:
                response = await client.post(self._TOKEN_PATH, json=body)
                response.raise_for_status()
                data = response.json()
                break  # success
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 403 and attempt < max_retries:
                    # KIS virtual-trading rate limit: 1 token per minute
                    logger.warning(
                        "KIS token request rate-limited (403). "
                        "Waiting 65s before retry... (attempt %d/%d)",
                        attempt, max_retries,
                    )
                    await asyncio.sleep(65)
                    continue
                raise AuthenticationError(f"Failed to refresh access token: {exc}") from exc
            except httpx.HTTPError as exc:
                raise AuthenticationError(f"Failed to refresh access token: {type(exc).__name__}: {exc}") from exc

        token = data.get("access_token")
        if not token:
            raise AuthenticationError(f"Token response missing 'access_token': {data}")

        # Parse expiry -- KIS returns ``access_token_token_expired`` as a
        # datetime string like ``"2025-02-20 12:34:56"`` in KST (UTC+9).
        expired_str = data.get("access_token_token_expired", "")
        if expired_str:
            try:
                # KIS returns KST (UTC+9)
                expiry_local = datetime.strptime(expired_str, "%Y-%m-%d %H:%M:%S").replace(tzinfo=KST)
                self.token_expiry = expiry_local
            except (ValueError, TypeError):
                # Fallback: assume 24-hour validity
                self.token_expiry = datetime.now(KST) + timedelta(hours=24)
        else:
            self.token_expiry = datetime.now(KST) + timedelta(hours=24)

        self.access_token = token
        logger.info("Access token refreshed successfully. Expires at: %s", self.token_expiry)

        # Save to Redis for cross-service sharing
        try:
            await save_shared_token(token, self.token_expiry)
        except Exception as exc:
            logger.warning("Failed to share token via Redis: %s", exc)

        return token

    async def _load_from_redis(self) -> bool:
        """
        Try loading a shared token from Redis.

        Returns:
            True if a valid token was loaded.
        """
        try:
            from shared.clients.kis.token_store import get_shared_token
            result = await get_shared_token()
            if result is not None:
                self.access_token, self.token_expiry = result
                logger.info("Loaded shared KIS token from Redis")
                return True
        except Exception as exc:
            logger.debug("Redis shared token load failed: %s", exc)
        return False

    # ------------------------------------------------------------------
    # Sync API  (legacy callers)
    # ------------------------------------------------------------------

    def is_token_valid(self) -> bool:
        """
        Check whether the cached token is still valid.

        Returns ``False`` when no token exists or it will expire within
        10 minutes.
        """
        if not self.access_token or not self.token_expiry:
            return False
        return datetime.now(KST) < (self.token_expiry - timedelta(minutes=10))

    def get_access_token(self) -> str:
        """
        Get a valid access token, refreshing if necessary (sync wrapper).
        """
        if not self.is_token_valid():
            return self.refresh_token()
        return self.access_token

    def refresh_token(self) -> str:
        """
        Synchronous wrapper around :meth:`_async_refresh_token`.
        """
        return self._run_async(self._async_refresh_token())

    def get_headers(self) -> Dict[str, str]:
        """
        Get common headers for API requests including authorization (sync).
        """
        token = self.get_access_token()
        return {
            "authorization": f"Bearer {token}",
            "appkey": settings.kis_app_key,
            "appsecret": settings.kis_app_secret,
            "content-type": "application/json; charset=utf-8",
        }


# Global auth manager instance
auth_manager = AuthManager()

# Aliases for compatibility
KISAuthManager = AuthManager


def get_auth_manager() -> AuthManager:
    """Get the global auth manager instance."""
    return auth_manager

