"""
Volatility Indicators
=====================

Bollinger Bands, ATR (Average True Range).
"""

from typing import Tuple

import numpy as np
import pandas as pd

from ._numba import jit, NUMBA_AVAILABLE
from .moving_averages import calculate_sma

__all__ = ["calculate_bollinger_bands", "calculate_atr"]


# ------------------------------------------------------------------
# Bollinger Bands
# ------------------------------------------------------------------

def calculate_bollinger_bands(
    prices: np.ndarray,
    period: int = 20,
    std_dev: float = 2.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Bollinger Bands

    Args:
        prices: Price array
        period: Period (default 20)
        std_dev: Standard deviation multiplier (default 2.0)

    Returns:
        (upper_band, middle_band, lower_band)
    """
    # Middle band (SMA)
    middle = calculate_sma(prices, period)

    # Calculate rolling standard deviation
    series = pd.Series(prices)
    std = series.rolling(window=period).std().values

    # Upper and lower bands
    upper = middle + (std_dev * std)
    lower = middle - (std_dev * std)

    return upper, middle, lower


# ------------------------------------------------------------------
# ATR (Average True Range)
# ------------------------------------------------------------------

@jit(nopython=True)
def _calculate_atr_numba(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int,
) -> np.ndarray:
    """Numba-optimized ATR calculation"""
    n = len(close)
    atr = np.full(n, np.nan)

    if n < period + 1:
        return atr

    # Calculate True Range
    tr = np.full(n, np.nan)
    tr[0] = high[0] - low[0]

    for i in range(1, n):
        hl = high[i] - low[i]
        hc = abs(high[i] - close[i - 1])
        lc = abs(low[i] - close[i - 1])
        tr[i] = max(hl, hc, lc)

    # Initial ATR (SMA of TR)
    atr[period] = np.mean(tr[1 : period + 1])

    # Subsequent ATR (EMA smoothing)
    for i in range(period + 1, n):
        atr[i] = (atr[i - 1] * (period - 1) + tr[i]) / period

    return atr


def calculate_atr(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
) -> np.ndarray:
    """
    Average True Range

    Args:
        high: High prices
        low: Low prices
        close: Close prices
        period: Period (default 14)

    Returns:
        ATR array
    """
    if NUMBA_AVAILABLE:
        return _calculate_atr_numba(high, low, close, period)

    # Fallback: pandas implementation
    df = pd.DataFrame({"high": high, "low": low, "close": close})

    # True Range
    df["hl"] = df["high"] - df["low"]
    df["hc"] = abs(df["high"] - df["close"].shift(1))
    df["lc"] = abs(df["low"] - df["close"].shift(1))
    df["tr"] = df[["hl", "hc", "lc"]].max(axis=1)

    # ATR (EMA of TR)
    atr = df["tr"].ewm(alpha=1.0/period, adjust=False).mean()

    return atr.values
