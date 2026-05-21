"""
Oscillator Indicators
=====================

Bounded momentum oscillators: RSI, Stochastic.
"""

from typing import Tuple

import numpy as np
import pandas as pd

from ._numba import jit, NUMBA_AVAILABLE

__all__ = ["calculate_rsi", "calculate_stochastic"]


# ------------------------------------------------------------------
# RSI
# ------------------------------------------------------------------

@jit(nopython=True)
def _calculate_rsi_numba(prices: np.ndarray, period: int) -> np.ndarray:
    """Numba-optimized RSI calculation"""
    n = len(prices)
    rsi = np.full(n, np.nan)

    if n < period + 1:
        return rsi

    # Calculate price changes
    deltas = np.diff(prices)

    # Separate gains and losses
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)

    # Initial average gain/loss (SMA)
    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])

    # Calculate first RSI
    if avg_loss == 0:
        rsi[period] = 100.0
    else:
        rs = avg_gain / avg_loss
        rsi[period] = 100.0 - (100.0 / (1.0 + rs))

    # Calculate subsequent RSI values (EMA smoothing)
    for i in range(period + 1, n):
        gain = gains[i - 1]
        loss = losses[i - 1]

        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period

        if avg_loss == 0:
            rsi[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi[i] = 100.0 - (100.0 / (1.0 + rs))

    return rsi


def calculate_rsi(prices: np.ndarray, period: int = 14) -> np.ndarray:
    """
    Relative Strength Index

    Args:
        prices: Price array
        period: Period (default 14)

    Returns:
        RSI array (0-100)
    """
    if NUMBA_AVAILABLE:
        return _calculate_rsi_numba(prices, period)

    # Fallback: pure-Python Wilder's smoothing (matches numba path exactly)
    n = len(prices)
    rsi = np.full(n, np.nan)

    if n < period + 1:
        return rsi

    deltas = np.diff(prices)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)

    # SMA seed over first `period` values (identical to numba)
    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))

    if avg_loss == 0:
        rsi[period] = 100.0
    else:
        rs = avg_gain / avg_loss
        rsi[period] = 100.0 - (100.0 / (1.0 + rs))

    # Wilder's smoothing: alpha = 1/period
    for i in range(period + 1, n):
        avg_gain = (avg_gain * (period - 1) + gains[i - 1]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i - 1]) / period

        if avg_loss == 0:
            rsi[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi[i] = 100.0 - (100.0 / (1.0 + rs))

    return rsi


# ------------------------------------------------------------------
# Stochastic Oscillator
# ------------------------------------------------------------------

def calculate_stochastic(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    k_period: int = 14,
    d_period: int = 3,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Stochastic Oscillator

    Args:
        high: High prices
        low: Low prices
        close: Close prices
        k_period: %K period (default 14)
        d_period: %D period (default 3)

    Returns:
        (%K, %D)
    """
    df = pd.DataFrame({"high": high, "low": low, "close": close})

    # %K = 100 * (Close - Lowest Low) / (Highest High - Lowest Low)
    lowest_low = df["low"].rolling(window=k_period).min()
    highest_high = df["high"].rolling(window=k_period).max()

    k = 100 * (df["close"] - lowest_low) / (highest_high - lowest_low)
    k = k.fillna(50.0)  # Flat market (highest_high == lowest_low) -> neutral value

    # %D = SMA of %K
    d = k.rolling(window=d_period).mean()

    return k.values, d.values
