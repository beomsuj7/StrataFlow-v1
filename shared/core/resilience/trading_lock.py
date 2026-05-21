"""
Global Trading Lock -- Redis-based Distributed Lock
====================================================

Centralized lock that prevents **all** trading activity when the
market infrastructure is degraded (KIS API down, kill switch triggered,
or manual admin action).

Architecture:
    - Redis ``SETNX``-based distributed lock with auto-expiry (TTL 30 min)
    - Auto-renew heartbeat to prevent premature expiry during active lock
    - Enum-typed lock reasons for structured logging and UI display
    - Integrates with CircuitBreaker state transitions

Redis key layout:
    ``trading:lock``         -> JSON ``{"reason": "KIS_DOWN", "locked_at": "...", "locked_by": "..."}``
    ``trading:lock:ttl``     -> shadow key with 30-minute TTL

Usage::

    from shared.core.resilience.trading_lock import TradingLock

    lock = TradingLock()

    if await lock.is_locked():
        status = await lock.get_status()
        print(f"Trading locked: {status['reason']}")

    await lock.lock(TradingLockReason.KIS_DOWN, locked_by="circuit_breaker")
    await lock.unlock(unlocked_by="circuit_breaker")
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)

# Redis key constants
_LOCK_KEY = "trading:lock"
_LOCK_TTL_SECONDS = 300  # 5 minutes (was 30 min -- too long for rate-limit recovery)


class TradingLockReason(str, Enum):
    """Why trading is locked."""
    KIS_DOWN = "KIS_DOWN"
    LS_DOWN = "LS_DOWN"
    ALL_PROVIDERS_DOWN = "ALL_PROVIDERS_DOWN"
    KILL_SWITCH = "KILL_SWITCH"
    MANUAL_ADMIN = "MANUAL_ADMIN"
    MAINTENANCE = "MAINTENANCE"


class TradingLock:
    """
    Redis-based global trading lock.

    All TradingEngine instances across services check this lock
    before submitting any order.

    Args:
        redis_client: ``redis.asyncio.Redis`` instance.
            If ``None``, will be obtained lazily via ``get_redis()``.
    """

    def __init__(self, redis_client=None) -> None:
        self._redis = redis_client

    async def _get_redis(self):
        """Lazily get Redis client."""
        if self._redis is None:
            from shared.core.redis_client import get_redis
            self._redis = await get_redis()
        return self._redis

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def is_locked(self) -> bool:
        """Check whether trading is globally locked."""
        try:
            redis = await self._get_redis()
            return bool(await redis.exists(_LOCK_KEY))
        except Exception as exc:
            logger.error("TradingLock.is_locked() Redis error: %s -- defaulting to UNLOCKED", exc)
            return False  # fail-open: allow trading if Redis is unreachable

    async def lock(
        self,
        reason: TradingLockReason,
        *,
        locked_by: str = "system",
        ttl: int = _LOCK_TTL_SECONDS,
    ) -> bool:
        """
        Acquire the global trading lock.

        Args:
            reason: Why trading is being locked.
            locked_by: Identifier of the caller (``"circuit_breaker"``, ``"admin"``, …).
            ttl: Lock TTL in seconds (default 30 minutes).

        Returns:
            ``True`` if lock was newly acquired, ``False`` if already locked.
        """
        try:
            redis = await self._get_redis()
            payload = json.dumps({
                "reason": reason.value,
                "locked_at": datetime.now(KST).isoformat(),
                "locked_by": locked_by,
            })
            # SET with NX -> only set if key doesn't exist
            acquired = await redis.set(_LOCK_KEY, payload, nx=True, ex=ttl)

            if acquired:
                logger.warning(
                    "Trading LOCKED -- reason=%s, by=%s, ttl=%ds",
                    reason.value, locked_by, ttl,
                )
            else:
                logger.info(
                    "Trading lock already held (tried reason=%s, by=%s)",
                    reason.value, locked_by,
                )
            return bool(acquired)

        except Exception as exc:
            logger.error("TradingLock.lock() Redis error: %s", exc)
            return False

    async def unlock(self, *, unlocked_by: str = "system") -> bool:
        """
        Release the global trading lock.

        Args:
            unlocked_by: Identifier of the caller.

        Returns:
            ``True`` if the lock was released, ``False`` if it was already unlocked.
        """
        try:
            redis = await self._get_redis()
            deleted = await redis.delete(_LOCK_KEY)

            if deleted:
                logger.warning("Trading UNLOCKED -- by=%s", unlocked_by)
            else:
                logger.info("Trading lock was already unlocked (by=%s)", unlocked_by)
            return bool(deleted)

        except Exception as exc:
            logger.error("TradingLock.unlock() Redis error: %s", exc)
            return False

    async def get_status(self) -> Optional[Dict[str, Any]]:
        """
        Get the current lock status.

        Returns:
            Lock payload dict (``reason``, ``locked_at``, ``locked_by``) or ``None`` if unlocked.
        """
        try:
            redis = await self._get_redis()
            raw = await redis.get(_LOCK_KEY)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.error("TradingLock.get_status() Redis error: %s", exc)
            return None

    async def force_lock(
        self,
        reason: TradingLockReason,
        *,
        locked_by: str = "admin",
        ttl: int = _LOCK_TTL_SECONDS,
    ) -> bool:
        """
        Force-acquire the lock, overriding any existing lock.

        Returns:
            ``True`` on success.
        """
        try:
            redis = await self._get_redis()
            payload = json.dumps({
                "reason": reason.value,
                "locked_at": datetime.now(KST).isoformat(),
                "locked_by": locked_by,
            })
            await redis.set(_LOCK_KEY, payload, ex=ttl)
            logger.warning(
                "Trading FORCE-LOCKED -- reason=%s, by=%s, ttl=%ds",
                reason.value, locked_by, ttl,
            )
            return True
        except Exception as exc:
            logger.error("TradingLock.force_lock() Redis error: %s", exc)
            return False

    async def extend_ttl(self, ttl: int = _LOCK_TTL_SECONDS) -> bool:
        """Extend the lock TTL (heartbeat renewal)."""
        try:
            redis = await self._get_redis()
            return bool(await redis.expire(_LOCK_KEY, ttl))
        except Exception as exc:
            logger.error("TradingLock.extend_ttl() Redis error: %s", exc)
            return False
