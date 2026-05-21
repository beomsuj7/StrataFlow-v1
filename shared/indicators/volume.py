"""
Volume Indicators
=================

OBV (On-Balance Volume).
"""

import numpy as np
import pandas as pd

__all__ = ["calculate_obv"]


def calculate_obv(close: np.ndarray, volume: np.ndarray) -> np.ndarray:
    """
    On-Balance Volume

    Args:
        close: Close prices
        volume: Volume

    Returns:
        OBV array
    """
    df = pd.DataFrame({"close": close, "volume": volume})

    direction = np.sign(df["close"].diff())
    direction.iloc[0] = 0  # First bar has no prior close to compare
    df["obv"] = (direction * df["volume"]).cumsum()

    return df["obv"].values
