"""
Moving Average Indicators
=========================

SMA, EMA, WMA -- the building blocks used by many other indicators.
"""

import numpy as np
import pandas as pd

__all__ = ["calculate_sma", "calculate_ema", "calculate_wma"]


def calculate_sma(prices: np.ndarray, period: int) -> np.ndarray:
    """
    Simple Moving Average

    Args:
        prices: Price array
        period: Period

    Returns:
        SMA array (first period-1 values are NaN)
    """
    if len(prices) < period:
        return np.full(len(prices), np.nan)

    # Use convolution for efficiency
    weights = np.ones(period) / period
    sma = np.convolve(prices, weights, mode="valid")

    # Prepend NaN for alignment
    result = np.full(len(prices), np.nan)
    result[period - 1 :] = sma

    return result


def calculate_ema(prices: np.ndarray, period: int) -> np.ndarray:
    """
    Exponential Moving Average

    Args:
        prices: Price array
        period: Period

    Returns:
        EMA array
    """
    if len(prices) == 0:
        return np.array([])

    # Use pandas for EMA calculation (efficient)
    series = pd.Series(prices)
    ema = series.ewm(span=period, adjust=False).mean().values

    return ema


def calculate_wma(prices: np.ndarray, period: int) -> np.ndarray:
    """
    Weighted Moving Average

    Args:
        prices: Price array
        period: Period

    Returns:
        WMA array
    """
    if len(prices) < period:
        return np.full(len(prices), np.nan)

    # Weights: 1, 2, 3, ..., period
    weights = np.arange(1, period + 1)
    weights_sum = weights.sum()

    wma = np.full(len(prices), np.nan)

    for i in range(period - 1, len(prices)):
        wma[i] = np.dot(prices[i - period + 1 : i + 1], weights) / weights_sum

    return wma
