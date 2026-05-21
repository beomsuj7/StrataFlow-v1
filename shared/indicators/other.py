"""
Miscellaneous Indicators
========================

CCI (Commodity Channel Index).
"""

import numpy as np
import pandas as pd

from .moving_averages import calculate_sma

__all__ = ["calculate_cci"]


def calculate_cci(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 20,
) -> np.ndarray:
    """
    Commodity Channel Index

    Args:
        high: High prices
        low: Low prices
        close: Close prices
        period: Period (default 20)

    Returns:
        CCI array
    """
    # Typical Price
    tp = (high + low + close) / 3

    # SMA of Typical Price
    sma_tp = calculate_sma(tp, period)

    # Mean Deviation
    df = pd.DataFrame({"tp": tp, "sma_tp": sma_tp})
    df["mad"] = df["tp"].rolling(window=period).apply(lambda x: np.abs(x - x.mean()).mean())

    # CCI
    cci = (df["tp"] - df["sma_tp"]) / (0.015 * df["mad"])

    return cci.values
