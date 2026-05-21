"""
RSI + Bollinger Band Combined Strategy
=======================================

Generates BUY/SELL/HOLD signals by combining two complementary indicators:

**Buy conditions (all must be true):**
  1. RSI < oversold threshold (default 30) -- momentum is weak/oversold
  2. Close price ≤ lower Bollinger Band -- price is at statistical low

**Sell conditions (all must be true):**
  1. RSI > overbought threshold (default 70) -- momentum is strong/overbought
  2. Close price ≥ upper Bollinger Band -- price is at statistical high

Both conditions must agree to avoid false single-indicator signals.

Usage:
    from tradingbot.app.strategies.rsi_bollinger_strategy import (
        RSIBollingerStrategy, RSIBollingerConfig, SignalType,
    )

    strategy = RSIBollingerStrategy()  # or pass custom config
    signal = strategy.evaluate(close_prices)
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Optional, Dict, Any

import numpy as np

from shared.indicators import calculate_rsi, calculate_bollinger_bands
from shared.core.logger import get_logger

logger = get_logger(__name__)


# -- Types ------------------------------------------------------

class SignalType(str, Enum):
    """Strategy output signal."""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class RSIBollingerConfig:
    """Strategy hyperparameters."""

    # RSI
    rsi_period: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0

    # Bollinger Bands
    bb_period: int = 20
    bb_std_dev: float = 2.0

    # Minimum data points required before generating signals
    warmup_bars: int = 30


@dataclass
class RSIBollingerSignal:
    """Detailed signal output with indicator values."""
    signal: SignalType
    rsi: float
    upper_band: Decimal
    middle_band: Decimal
    lower_band: Decimal
    close: Decimal
    reason: str
    
    def __post_init__(self):
        for field_name in ("upper_band", "middle_band", "lower_band", "close"):
            val = getattr(self, field_name)
            if not isinstance(val, Decimal):
                setattr(self, field_name, Decimal(str(val)))


# -- Strategy ---------------------------------------------------

class RSIBollingerStrategy:
    """
    Combined RSI + Bollinger Band mean-reversion strategy.

    Params are injected via ``RSIBollingerConfig``.
    """

    def __init__(self, config: Optional[RSIBollingerConfig] = None) -> None:
        self.config = config or RSIBollingerConfig()

    # -- Core evaluation ----------------------------------------

    def evaluate(self, close_prices: np.ndarray) -> RSIBollingerSignal:
        """
        Evaluate the latest bar and return a signal.

        Args:
            close_prices: 1-D numpy array of close prices (oldest first).
                          Must have at least ``config.warmup_bars`` elements.

        Returns:
            RSIBollingerSignal with the final-bar assessment.

        Raises:
            ValueError: if insufficient data.
        """
        min_len = self.config.warmup_bars
        if len(close_prices) < min_len:
            raise ValueError(
                f"Need at least {min_len} bars, got {len(close_prices)}"
            )

        rsi_arr = calculate_rsi(close_prices, period=self.config.rsi_period)
        upper, middle, lower = calculate_bollinger_bands(
            close_prices,
            period=self.config.bb_period,
            std_dev=self.config.bb_std_dev,
        )

        # Latest bar values
        latest_rsi = float(rsi_arr[-1])
        latest_upper = float(upper[-1])
        latest_middle = float(middle[-1])
        latest_lower = float(lower[-1])
        latest_close = float(close_prices[-1])

        signal, reason = self._decide(
            latest_rsi, latest_close, latest_upper, latest_lower,
        )

        return RSIBollingerSignal(
            signal=signal,
            rsi=latest_rsi,
            upper_band=latest_upper,
            middle_band=latest_middle,
            lower_band=latest_lower,
            close=latest_close,
            reason=reason,
        )

    # -- Decision logic -----------------------------------------

    def _decide(
        self,
        rsi: float,
        close: float,
        upper: float,
        lower: float,
    ) -> tuple[SignalType, str]:
        cfg = self.config

        if rsi < cfg.rsi_oversold and close <= lower:
            return (
                SignalType.BUY,
                f"RSI({rsi:.1f}) < {cfg.rsi_oversold} AND close({close:,.0f}) <= lower BB({lower:,.0f})",
            )

        if rsi > cfg.rsi_overbought and close >= upper:
            return (
                SignalType.SELL,
                f"RSI({rsi:.1f}) > {cfg.rsi_overbought} AND close({close:,.0f}) >= upper BB({upper:,.0f})",
            )

        return (SignalType.HOLD, "No combined RSI+BB signal")

    # -- Helpers ------------------------------------------------

    def check_entry(
        self, close_prices: np.ndarray, **_kwargs: Any
    ) -> Dict[str, Any]:
        """Convenience wrapper matching common strategy interface."""
        sig = self.evaluate(close_prices)
        return {
            "signal": sig.signal.value,
            "entry": sig.signal == SignalType.BUY,
            "rsi": sig.rsi,
            "bb_lower": sig.lower_band,
            "bb_upper": sig.upper_band,
            "reason": sig.reason,
        }

    def check_exit(
        self, close_prices: np.ndarray, **_kwargs: Any
    ) -> Dict[str, Any]:
        """Convenience wrapper matching common strategy interface."""
        sig = self.evaluate(close_prices)
        return {
            "signal": sig.signal.value,
            "exit": sig.signal == SignalType.SELL,
            "rsi": sig.rsi,
            "bb_lower": sig.lower_band,
            "bb_upper": sig.upper_band,
            "reason": sig.reason,
        }
