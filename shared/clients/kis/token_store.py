"""
Redis-based KIS Token Store

Provides cross-service KIS API token caching via Redis.
All services (Backend, Crawler, TradingBot) share a single token
to avoid KIS VTS rate-limiting (1 token issuance per minute).

Uses a Redis distributed lock to prevent concurrent token requests.
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from shared.core.timezone import KST

logger = logging.getLogger(__name__)

# Redis key constants
_TOKEN_KEY = "kis:access_token"
_TOKEN_LOCK_KEY = "kis:token_lock"
_LOCK_TTL = 90  # seconds -- covers 65s KIS VTS cooldown + margin
_TOKEN_META_KEY = "kis:token_meta"


async def _get_redis():
    """Lazy import to avoid circular dependency at module level."""
    from shared.core.redis_client import get_redis
    return await get_redis()


async def get_shared_token() -> Optional[Tuple[str, datetime]]:
    """
    Retrieve the shared KIS access token from Redis.

    Returns:
        (token, expiry_utc) tuple if a valid token exists, else None.
    """
    try:
        redis = await _get_redis()
        data = await redis.get(_TOKEN_META_KEY)
        if not data:
            return None

        meta = json.loads(data)
        token = meta.get("token")
        expiry_str = meta.get("expiry_utc")

        if not token or not expiry_str:
            return None

        expiry = datetime.fromisoformat(expiry_str)
        # Token invalid if expiring within 10 minutes
        if datetime.now(KST) >= (expiry - timedelta(minutes=10)):
            logger.debug("Shared token expired or expiring soon")
            return None

        return token, expiry
    except Exception as exc:
        logger.warning("Failed to read shared KIS token from Redis: %s", exc)
        return None


async def save_shared_token(token: str, expiry_utc: datetime) -> None:
    """
    Save a KIS access token to Redis for cross-service sharing.

    Args:
        token: The access token string.
        expiry_utc: Token expiry in UTC.
    """
    try:
        redis = await _get_redis()
        meta = json.dumps({
            "token": token,
            "expiry_utc": expiry_utc.isoformat(),
            "updated_at": datetime.now(KST).isoformat(),
        })
        # Set TTL slightly before actual expiry
        ttl = int((expiry_utc - datetime.now(KST)).total_seconds())
        ttl = max(ttl - 300, 60)  # min 60 seconds
        await redis.set(_TOKEN_META_KEY, meta, ex=ttl)
        logger.info("Shared KIS token saved to Redis (TTL=%ds)", ttl)
    except Exception as exc:
        logger.warning("Failed to save shared KIS token to Redis: %s", exc)


async def acquire_token_lock(timeout: float = 90.0) -> bool:
    """
    Acquire a distributed lock for token issuance.
    Only one service should request a new token at a time.

    Args:
        timeout: Max seconds to wait for the lock.

    Returns:
        True if lock acquired, False on timeout.
    """
    try:
        redis = await _get_redis()
        # Try SET NX (only if key doesn't exist)
        acquired = await redis.set(
            _TOKEN_LOCK_KEY, "1", ex=_LOCK_TTL, nx=True
        )
        if acquired:
            return True

        # Lock is held by another service -- wait for it to release
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            await asyncio.sleep(2.0)
            # Check if token appeared (other service completed)
            result = await get_shared_token()
            if result is not None:
                return False  # Token is now available, no need for lock
            # Retry acquiring
            acquired = await redis.set(
                _TOKEN_LOCK_KEY, "1", ex=_LOCK_TTL, nx=True
            )
            if acquired:
                return True

        logger.warning("Timed out waiting for KIS token lock")
        return False
    except Exception as exc:
        logger.warning("Failed to acquire KIS token lock: %s", exc)
        return True  # Fail-open: allow the caller to proceed


async def release_token_lock() -> None:
    """Release the distributed token issuance lock."""
    try:
        redis = await _get_redis()
        await redis.delete(_TOKEN_LOCK_KEY)
    except Exception as exc:
        logger.warning("Failed to release KIS token lock: %s", exc)
