"""
KIS API Response Cache -- Redis-backed
=======================================

Caches KIS API GET responses in Redis to avoid redundant calls.
Reduces KIS API call volume by 80-90% for repeated queries.

Usage in routers::

    from shared.core.resilience.kis_response_cache import cached_kis_call

    # In _call() helper:
    result = await cached_kis_call(func, cache_ttl=60, **kw)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any, Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)

# Default TTLs by data category (seconds)
TTL_REALTIME = 5        # 현재가, 호가 (needs near real-time)
TTL_INTRADAY = 30       # 체결, 투자자 (changes frequently during market hours)
TTL_STANDARD = 60       # 대부분의 시세/순위 데이터
TTL_FINANCIAL = 300     # 재무비율, 배당, 신용 (changes infrequently)
TTL_STATIC = 3600       # 종목정보, 기업개요 (rarely changes)


def _make_cache_key(func_name: str, kw: dict) -> str:
    """Build deterministic Redis key from function name + params."""
    # Sort params for consistent hashing
    sorted_items = sorted(
        ((k, str(v)) for k, v in kw.items() if v is not None and v != ""),
        key=lambda x: x[0],
    )
    param_str = "|".join(f"{k}={v}" for k, v in sorted_items)
    param_hash = hashlib.md5(param_str.encode()).hexdigest()[:12]
    return f"kis_cache:{func_name}:{param_hash}"


async def _get_redis():
    """Get Redis client, returns None if unavailable."""
    try:
        from shared.core.redis_client import get_redis
        return await get_redis()
    except Exception:
        return None


async def cached_kis_call(func, cache_ttl: int = TTL_STANDARD, **kw) -> Any:
    """
    Execute a KIS API function with Redis response caching.

    Args:
        func: The KIS API function to call (sync, will be wrapped in to_thread)
        cache_ttl: Cache TTL in seconds (0 = no cache)
        **kw: Arguments to pass to the function

    Returns:
        List of dicts (DataFrame.to_dict("records")) or empty list
    """
    func_name = getattr(func, "__name__", str(func))

    # Try cache first
    if cache_ttl > 0:
        redis = await _get_redis()
        if redis is not None:
            cache_key = _make_cache_key(func_name, kw)
            try:
                cached = await redis.get(cache_key)
                if cached is not None:
                    logger.debug("KIS cache HIT: %s", func_name)
                    return json.loads(cached)
            except Exception as exc:
                logger.debug("KIS cache read error: %s", exc)

    # Cache miss -- call KIS API
    result = await asyncio.wait_for(
        asyncio.to_thread(func, **kw), timeout=15.0,
    )

    # Normalize result to list of dicts
    if isinstance(result, tuple):
        import pandas as pd
        df = next((item for item in result if isinstance(item, pd.DataFrame) and not item.empty), None)
        if df is None:
            df = next((item for item in result if isinstance(item, pd.DataFrame)), None)
    else:
        df = result

    if df is not None and hasattr(df, "empty") and not df.empty:
        rows = df.to_dict(orient="records")
    else:
        rows = []

    # Store in cache
    if cache_ttl > 0 and rows:
        redis = await _get_redis()
        if redis is not None:
            cache_key = _make_cache_key(func_name, kw)
            try:
                await redis.setex(cache_key, cache_ttl, json.dumps(rows, default=str))
                logger.debug("KIS cache SET: %s (ttl=%ds, rows=%d)", func_name, cache_ttl, len(rows))
            except Exception as exc:
                logger.debug("KIS cache write error: %s", exc)

    return rows


async def cached_kis_call_one(func, cache_ttl: int = TTL_STANDARD, **kw) -> dict:
    """Same as cached_kis_call but returns first row or empty dict."""
    rows = await cached_kis_call(func, cache_ttl=cache_ttl, **kw)
    return rows[0] if rows else {}
