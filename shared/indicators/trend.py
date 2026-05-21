"""
Trend Indicators
================

ADX (Average Directional Index).
"""

from typing import Tuple

import numpy as np
import pandas as pd

from ._numba import jit, NUMBA_AVAILABLE
from .volatility import calculate_atr

__all__ = ["calculate_adx"]


@jit(nopython=True)
def _calculate_adx_numba(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Numba-optimized ADX calculation"""
    n = len(close)

    # Initialize arrays
    plus_dm = np.zeros(n)
    minus_dm = np.zeros(n)
    tr = np.zeros(n)

    # Calculate +DM, -DM, TR
    tr[0] = high[0] - low[0]

    for i in range(1, n):
        # True Range
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr[i] = max(hl, hc, lc)

        # Directional Movement
        up_move = high[i] - high[i - 1]
        down_move = low[i - 1] - low[i]

        if up_move > down_move and up_move > 0:
            plus_dm[i] = up_move
        else:
            plus_dm[i] = 0

        if down_move > up_move and down_move > 0:
            minus_dm[i] = down_move
        else:
            minus_dm[i] = 0

    # Smooth +DM, -DM, TR
    smooth_plus_dm = np.full(n, np.nan)
    smooth_minus_dm = np.full(n, np.nan)
    smooth_tr = np.full(n, np.nan)

    # Initial smoothing (sum of first period values)
    smooth_plus_dm[period] = np.sum(plus_dm[1 : period + 1])
    smooth_minus_dm[period] = np.sum(minus_dm[1 : period + 1])
    smooth_tr[period] = np.sum(tr[1 : period + 1])

    # Subsequent smoothing
    for i in range(period + 1, n):
        smooth_plus_dm[i] = smooth_plus_dm[i - 1] - (smooth_plus_dm[i - 1] / period) + plus_dm[i]
        smooth_minus_dm[i] = smooth_minus_dm[i - 1] - (smooth_minus_dm[i - 1] / period) + minus_dm[i]
        smooth_tr[i] = smooth_tr[i - 1] - (smooth_tr[i - 1] / period) + tr[i]

    # Calculate +DI and -DI
    plus_di = np.full(n, np.nan)
    minus_di = np.full(n, np.nan)

    for i in range(period, n):
        if smooth_tr[i] != 0:
            plus_di[i] = 100 * smooth_plus_dm[i] / smooth_tr[i]
            minus_di[i] = 100 * smooth_minus_dm[i] / smooth_tr[i]

    # Calculate DX
    dx = np.full(n, np.nan)

    for i in range(period, n):
        di_sum = plus_di[i] + minus_di[i]
        if di_sum != 0:
            dx[i] = 100 * abs(plus_di[i] - minus_di[i]) / di_sum

    # Calculate ADX (smoothed DX)
    adx = np.full(n, np.nan)

    # First ADX value (average of first period DX values)
    first_adx_idx = period * 2 - 1
    if first_adx_idx < n:
        adx[first_adx_idx] = np.mean(dx[period : first_adx_idx + 1])

        # Subsequent ADX values (EMA smoothing)
        for i in range(first_adx_idx + 1, n):
            adx[i] = (adx[i - 1] * (period - 1) + dx[i]) / period

    return adx, plus_di, minus_di


def calculate_adx(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Average Directional Index

    Args:
        high: High prices
        low: Low prices
        close: Close prices
        period: Period (default 14)

    Returns:
        (adx, plus_di, minus_di)
    """
    if NUMBA_AVAILABLE:
        return _calculate_adx_numba(high, low, close, period)

    # Fallback: pure-Python Wilder's smoothing (matches numba path exactly)
    n = len(close)

    # True Range
    tr = np.zeros(n)
    tr[0] = high[0] - low[0]
    for i in range(1, n):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr[i] = max(hl, hc, lc)

    # Directional Movement
    plus_dm = np.zeros(n)
    minus_dm = np.zeros(n)
    for i in range(1, n):
        up_move = high[i] - high[i - 1]
        down_move = low[i - 1] - low[i]
        if up_move > down_move and up_move > 0:
            plus_dm[i] = up_move
        if down_move > up_move and down_move > 0:
            minus_dm[i] = down_move

    # Wilder's smoothing (sum first period, then decay)
    adx_arr = np.full(n, np.nan)
    plus_di = np.full(n, np.nan)
    minus_di = np.full(n, np.nan)

    if n <= period:
        return adx_arr, plus_di, minus_di

    s_plus_dm = float(np.sum(plus_dm[1:period + 1]))
    s_minus_dm = float(np.sum(minus_dm[1:period + 1]))
    s_tr = float(np.sum(tr[1:period + 1]))

    if s_tr != 0:
        plus_di[period] = 100.0 * s_plus_dm / s_tr
        minus_di[period] = 100.0 * s_minus_dm / s_tr

    for i in range(period + 1, n):
        s_plus_dm = s_plus_dm - s_plus_dm / period + plus_dm[i]
        s_minus_dm = s_minus_dm - s_minus_dm / period + minus_dm[i]
        s_tr = s_tr - s_tr / period + tr[i]

        if s_tr != 0:
            plus_di[i] = 100.0 * s_plus_dm / s_tr
            minus_di[i] = 100.0 * s_minus_dm / s_tr

    # DX
    dx = np.full(n, np.nan)
    for i in range(period, n):
        if not np.isnan(plus_di[i]) and not np.isnan(minus_di[i]):
            di_sum = plus_di[i] + minus_di[i]
            if di_sum != 0:
                dx[i] = 100.0 * abs(plus_di[i] - minus_di[i]) / di_sum

    # ADX (SMA of first period DX values, then Wilder's)
    first_adx_idx = period * 2 - 1
    if first_adx_idx < n:
        adx_arr[first_adx_idx] = float(np.nanmean(dx[period:first_adx_idx + 1]))

        for i in range(first_adx_idx + 1, n):
            adx_arr[i] = (adx_arr[i - 1] * (period - 1) + dx[i]) / period

    return adx_arr, plus_di, minus_di
