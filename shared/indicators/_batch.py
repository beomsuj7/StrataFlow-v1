"""
Batch indicator calculation -- calls every public indicator at once.
"""

import numpy as np

from .moving_averages import calculate_sma, calculate_ema
from .oscillators import calculate_rsi, calculate_stochastic
from .macd import calculate_macd
from .volatility import calculate_bollinger_bands, calculate_atr
from .trend import calculate_adx
from .volume import calculate_obv
from .other import calculate_cci

__all__ = ["calculate_all_indicators"]


def calculate_all_indicators(
    open_prices: np.ndarray,
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    volume: np.ndarray,
) -> dict:
    """
    Calculate all indicators at once.

    Args:
        open_prices: Open prices
        high: High prices
        low: Low prices
        close: Close prices
        volume: Volume

    Returns:
        Dict with all indicator values
    """
    # Compute once, reuse
    macd_line, macd_signal, macd_hist = calculate_macd(close)
    bb_upper, bb_middle, bb_lower = calculate_bollinger_bands(close)
    adx_val, plus_di, minus_di = calculate_adx(high, low, close, 14)
    stoch_k, stoch_d = calculate_stochastic(high, low, close)

    return {
        # Moving Averages
        "sma_20": calculate_sma(close, 20),
        "sma_50": calculate_sma(close, 50),
        "sma_200": calculate_sma(close, 200),
        "ema_12": calculate_ema(close, 12),
        "ema_26": calculate_ema(close, 26),
        # Momentum
        "rsi_14": calculate_rsi(close, 14),
        # MACD
        "macd": macd_line,
        "macd_signal": macd_signal,
        "macd_histogram": macd_hist,
        # Bollinger Bands
        "bb_upper": bb_upper,
        "bb_middle": bb_middle,
        "bb_lower": bb_lower,
        # Volatility
        "atr_14": calculate_atr(high, low, close, 14),
        # Trend
        "adx_14": adx_val,
        "plus_di": plus_di,
        "minus_di": minus_di,
        # Stochastic
        "stoch_k": stoch_k,
        "stoch_d": stoch_d,
        # Volume
        "obv": calculate_obv(close, volume),
        # Other
        "cci_20": calculate_cci(high, low, close, 20),
    }
