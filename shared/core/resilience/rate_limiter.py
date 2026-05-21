"""
Global Rate Limiter -- Redis Token Bucket
==========================================

Provides cross-service rate limiting via Redis.  All instances of
Backend, Crawler, and TradingBot share the same token bucket so the
combined request rate never exceeds broker API limits.

Design:
    - Token Bucket algorithm implemented with a Redis Lua script for
      atomicity (no race conditions between microservices).
    - ``acquire()`` returns ``True`` if a token was available, ``False``
      otherwise (non-blocking by default).
    - ``acquire_or_wait()`` blocks (with ``asyncio.sleep``) until a token
      is available.

Usage::

    from shared.core.resilience.rate_limiter import GlobalRateLimiter

    limiter = GlobalRateLimiter(
        name="kis_api",
        max_tokens=10,
        refill_per_sec=10.0,
    )

    if await limiter.acquire():
        response = await client.request(...)
"""
from __future__ import annotations

import asyncio
import time
from typing import Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)

# Lua script for atomic token bucket operation:
# KEYS[1] = bucket key (e.g., "rate_limit:kis_api")
# ARGV[1] = max_tokens
# ARGV[2] = refill_per_sec
# ARGV[3] = current epoch time (float, as string)
# ARGV[4] = tokens to consume (usually 1)
#
# Returns 1 if token acquired, 0 otherwise.
_LUA_ACQUIRE = """
local key = KEYS[1]
local max_tokens = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local consume = tonumber(ARGV[4])

local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(bucket[1])
local last_refill = tonumber(bucket[2])

if tokens == nil then
    tokens = max_tokens
    last_refill = now
end

-- Refill tokens based on time elapsed
local elapsed = now - last_refill
local refilled = elapsed * refill_rate
tokens = math.min(max_tokens, tokens + refilled)
last_refill = now

-- Try to consume
if tokens >= consume then
    tokens = tokens - consume
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', last_refill)
    redis.call('EXPIRE', key, 300)
    return 1
else
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', last_refill)
    redis.call('EXPIRE', key, 300)
    return 0
end
"""


class GlobalRateLimiter:
    """
    Redis-backed global rate limiter using Token Bucket.

    Args:
        name: Limiter name (used as Redis key suffix).
        max_tokens: Maximum burst size.
        refill_per_sec: Tokens refilled per second.
        redis_client: ``redis.asyncio.Redis`` instance.
            Obtained lazily via ``get_redis()`` if not provided.
    """

    def __init__(
        self,
        name: str,
        max_tokens: int = 10,
        refill_per_sec: float = 10.0,
        redis_client=None,
    ) -> None:
        self.name = name
        self.max_tokens = max_tokens
        self.refill_per_sec = refill_per_sec
        self._redis = redis_client
        self._script_sha: Optional[str] = None
        self._key = f"rate_limit:{name}"

    async def _get_redis(self):
        # If the event loop changed (e.g. after asyncio.run() in sync context),
        # the cached Redis client is stale. Reset it proactively to avoid
        # "Event loop is closed" errors.
        if self._redis is not None:
            try:
                loop = asyncio.get_running_loop()
                # Check if the connection pool's loop matches the current one
                conn = self._redis.connection_pool
                if hasattr(conn, '_loop') and conn._loop is not None and conn._loop != loop:
                    self._redis = None
                    self._script_sha = None
            except RuntimeError:
                self._redis = None
                self._script_sha = None

        if self._redis is None:
            from shared.core.redis_client import get_redis
            self._redis = await get_redis()
        return self._redis

    async def _ensure_script(self):
        """Load the Lua script if not already loaded."""
        if self._script_sha is None:
            redis = await self._get_redis()
            self._script_sha = await redis.script_load(_LUA_ACQUIRE)

    async def acquire(self, tokens: int = 1) -> bool:
        """
        Try to acquire *tokens* from the bucket (non-blocking).

        Returns:
            ``True`` if tokens were acquired, ``False`` if the bucket is empty.
        """
        try:
            redis = await self._get_redis()
            await self._ensure_script()

            result = await redis.evalsha(
                self._script_sha,
                1,
                self._key,
                str(self.max_tokens),
                str(self.refill_per_sec),
                str(time.time()),
                str(tokens),
            )
            return bool(result)
        except RuntimeError as exc:
            # Event loop closed or changed -- reset cached Redis/script
            logger.warning("Rate limiter '%s' loop error: %s -- resetting client", self.name, exc)
            self._redis = None
            self._script_sha = None
            return True  # fail-open
        except Exception as exc:
            logger.warning("Rate limiter '%s' Redis error: %s -- allowing request", self.name, exc)
            return True  # fail-open

    async def acquire_or_wait(self, tokens: int = 1, max_wait: float = 5.0) -> bool:
        """
        Block until a token is available, up to *max_wait* seconds.

        Returns:
            ``True`` if acquired within the timeout, ``False`` if timed out.
        """
        start = time.monotonic()
        while (time.monotonic() - start) < max_wait:
            if await self.acquire(tokens):
                return True
            # Sleep a fraction of the expected refill time
            wait = min(0.1, 1.0 / self.refill_per_sec)
            await asyncio.sleep(wait)
        return False

    async def get_status(self) -> dict:
        """Return current bucket status for monitoring."""
        try:
            redis = await self._get_redis()
            raw = await redis.hmget(self._key, "tokens", "last_refill")
            return {
                "name": self.name,
                "tokens": float(raw[0]) if raw[0] else self.max_tokens,
                "max_tokens": self.max_tokens,
                "refill_per_sec": self.refill_per_sec,
                "last_refill": float(raw[1]) if raw[1] else None,
            }
        except Exception:
            return {"name": self.name, "error": "Redis unavailable"}


# ---------------------------------------------------------------------------
# Pre-configured limiters for broker APIs
# ---------------------------------------------------------------------------

_kis_limiter: Optional[GlobalRateLimiter] = None
_ls_limiter: Optional[GlobalRateLimiter] = None


def get_kis_rate_limiter() -> GlobalRateLimiter:
    """KIS API: max 1 token, 0.8/sec refill (KIS paper ~1 req/sec limit, shared across 3 services)."""
    global _kis_limiter
    if _kis_limiter is None:
        _kis_limiter = GlobalRateLimiter("kis_api", max_tokens=1, refill_per_sec=0.8)
    return _kis_limiter


def get_ls_rate_limiter() -> GlobalRateLimiter:
    """LS API: max 5 tokens, 5/sec refill."""
    global _ls_limiter
    if _ls_limiter is None:
        _ls_limiter = GlobalRateLimiter("ls_api", max_tokens=5, refill_per_sec=5.0)
    return _ls_limiter
