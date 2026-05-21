"""
Technical Indicator Library
============================

Pure Python/NumPy implementation of technical indicators.
Optimized with optional Numba JIT compilation.

Features:
- TA-Lib independent (no C dependencies)
- NumPy vectorized operations
- Numba JIT acceleration (when installed)
- All core indicators: SMA, EMA, RSI, MACD, Bollinger Bands, ATR, ADX

Usage::

    from shared.indicators import calculate_sma, calculate_rsi

    sma = calculate_sma(close_prices, period=20)
    rsi = calculate_rsi(close_prices, period=14)
"""

# Numba availability flag
from ._numba import NUMBA_AVAILABLE

# Moving Averages
from .moving_averages import calculate_sma, calculate_ema, calculate_wma

# Oscillators
from .oscillators import calculate_rsi, calculate_stochastic

# MACD
from .macd import calculate_macd

# Volatility
from .volatility import calculate_bollinger_bands, calculate_atr

# Trend
from .trend import calculate_adx

# Volume
from .volume import calculate_obv

# Other
from .other import calculate_cci

# Batch
from ._batch import calculate_all_indicators

__all__ = [
    "NUMBA_AVAILABLE",
    # Moving Averages
    "calculate_sma",
    "calculate_ema",
    "calculate_wma",
    # Oscillators
    "calculate_rsi",
    "calculate_stochastic",
    # MACD
    "calculate_macd",
    # Volatility
    "calculate_bollinger_bands",
    "calculate_atr",
    # Trend
    "calculate_adx",
    # Volume
    "calculate_obv",
    # Other
    "calculate_cci",
    # Batch
    "calculate_all_indicators",
]
