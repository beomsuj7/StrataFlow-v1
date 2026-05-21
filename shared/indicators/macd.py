"""
MACD -- Moving Average Convergence Divergence
=============================================
"""

from typing import Tuple

import numpy as np

from .moving_averages import calculate_ema

__all__ = ["calculate_macd"]


def calculate_macd(
    prices: np.ndarray,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    MACD (Moving Average Convergence Divergence)

    Args:
        prices: Price array
        fast_period: Fast EMA period (default 12)
        slow_period: Slow EMA period (default 26)
        signal_period: Signal line period (default 9)

    Returns:
        (macd, signal, histogram)
    """
    # Calculate EMAs
    ema_fast = calculate_ema(prices, fast_period)
    ema_slow = calculate_ema(prices, slow_period)

    # MACD line
    macd = ema_fast - ema_slow

    # Signal line (EMA of MACD)
    signal = calculate_ema(macd, signal_period)

    # Histogram
    histogram = macd - signal

    return macd, signal, histogram
