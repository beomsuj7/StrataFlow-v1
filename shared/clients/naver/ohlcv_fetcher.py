"""
Naver Finance OHLCV Fetcher
=============================

Fetches historical OHLCV (Open/High/Low/Close/Volume) candle data
from Naver Finance chart API as a fallback when KIS/LS APIs fail.

No authentication required. Supports daily, weekly, and monthly timeframes.

URL pattern:
    https://fchart.stock.naver.com/siseJson.nhn?symbol={symbol}&requestType=1
    &startTime={start}&endTime={end}&timeframe={day|week|month}
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import httpx

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)

_NAVER_SISE_URL = "https://fchart.stock.naver.com/siseJson.nhn"
_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
_ROW_RE = re.compile(
    r'\["(\d{8})",\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)'
)

# Naver timeframe mapping
_TF_MAP = {"D": "day", "W": "week", "M": "month"}
# Days to fetch per timeframe
_DAYS_MAP = {"D": 365, "W": 730, "M": 1825}


def fetch_naver_ohlcv(
    symbol: str,
    timeframe: str = "D",
    days: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Fetch OHLCV candles from Naver Finance chart API (synchronous).

    Args:
        symbol: 6-digit stock code (e.g. '005930').
        timeframe: 'D' (daily), 'W' (weekly), 'M' (monthly).
        days: Lookback days. Defaults to 365/730/1825 by timeframe.

    Returns:
        List of dicts with keys: date, open, high, low, close, volume.
        Empty list on failure.
    """
    if days is None:
        days = _DAYS_MAP.get(timeframe, 365)

    end_dt = datetime.now(KST)
    start_dt = end_dt - timedelta(days=days)
    naver_tf = _TF_MAP.get(timeframe, "day")

    params = {
        "symbol": symbol,
        "requestType": "1",
        "startTime": start_dt.strftime("%Y%m%d"),
        "endTime": end_dt.strftime("%Y%m%d"),
        "timeframe": naver_tf,
    }
    try:
        r = httpx.get(
            _NAVER_SISE_URL,
            params=params,
            timeout=10.0,
            headers={"User-Agent": _USER_AGENT},
        )
        r.raise_for_status()

        candles: List[Dict[str, Any]] = []
        for m in _ROW_RE.finditer(r.text):
            candles.append({
                "date": m.group(1),
                "open": int(m.group(2)),
                "high": int(m.group(3)),
                "low": int(m.group(4)),
                "close": int(m.group(5)),
                "volume": int(m.group(6)),
            })

        if candles:
            logger.debug(
                "Naver OHLCV: %d candles for %s (%s)",
                len(candles), symbol, timeframe,
            )
        return candles
    except Exception as exc:
        logger.warning("Naver OHLCV fetch failed for %s: %s", symbol, exc)
        return []


async def fetch_naver_ohlcv_async(
    symbol: str,
    timeframe: str = "D",
    days: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Async version of fetch_naver_ohlcv.

    Args:
        symbol: 6-digit stock code.
        timeframe: 'D', 'W', or 'M'.
        days: Lookback days.

    Returns:
        List of OHLCV dicts. Empty list on failure.
    """
    if days is None:
        days = _DAYS_MAP.get(timeframe, 365)

    end_dt = datetime.now(KST)
    start_dt = end_dt - timedelta(days=days)
    naver_tf = _TF_MAP.get(timeframe, "day")

    params = {
        "symbol": symbol,
        "requestType": "1",
        "startTime": start_dt.strftime("%Y%m%d"),
        "endTime": end_dt.strftime("%Y%m%d"),
        "timeframe": naver_tf,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.get(
                _NAVER_SISE_URL,
                params=params,
                headers={"User-Agent": _USER_AGENT},
            )
            r.raise_for_status()

        candles: List[Dict[str, Any]] = []
        for m in _ROW_RE.finditer(r.text):
            candles.append({
                "date": m.group(1),
                "open": int(m.group(2)),
                "high": int(m.group(3)),
                "low": int(m.group(4)),
                "close": int(m.group(5)),
                "volume": int(m.group(6)),
            })

        if candles:
            logger.debug(
                "Naver OHLCV async: %d candles for %s (%s)",
                len(candles), symbol, timeframe,
            )
        return candles
    except Exception as exc:
        logger.warning("Naver OHLCV async fetch failed for %s: %s", symbol, exc)
        return []
