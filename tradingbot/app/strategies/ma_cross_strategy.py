"""
Moving Average Crossover Strategy (Golden / Death Cross)
=========================================================

Extracted from ``backend/app/application/services/backtest.py`` inline logic
into a reusable, independently-testable strategy module.

**Signals:**
  * **Golden Cross (BUY)** -- short-period SMA crosses *above* long-period SMA.
  * **Death Cross (SELL)** -- short-period SMA crosses *below* long-period SMA.

Supports SMA (default), EMA, or WMA via ``ma_type`` config.

Usage:
    from tradingbot.app.strategies.ma_cross_strategy import (
        MACrossStrategy, MACrossConfig, SignalType,
    )

    strategy = MACrossStrategy()  # defaults: short=5, long=20, SMA
    signal = strategy.evaluate(close_prices)
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Optional, Dict, Any, Literal

import numpy as np

from shared.indicators import calculate_sma, calculate_ema
from shared.core.logger import get_logger

logger = get_logger(__name__)


# -- Types ------------------------------------------------------

class SignalType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class MACrossConfig:
    """Strategy hyperparameters."""
    short_window: int = 5
    long_window: int = 20
    ma_type: Literal["SMA", "EMA"] = "SMA"

    # Minimum bars before signal generation (must be >= long_window + 1)
    warmup_bars: int = 0

    def __post_init__(self) -> None:
        if self.warmup_bars < self.long_window + 1:
            self.warmup_bars = self.long_window + 1


@dataclass
class MACrossSignal:
    """Detailed signal output."""
    signal: SignalType
    short_ma: float
    long_ma: float
    prev_short_ma: float
    prev_long_ma: float
    close: Decimal
    reason: str
    
    def __post_init__(self):
        if not isinstance(self.close, Decimal):
            self.close = Decimal(str(self.close))


# -- Strategy ---------------------------------------------------

class MACrossStrategy:
    """
    Golden / Death Cross strategy using configurable moving averages.
    """

    def __init__(self, config: Optional[MACrossConfig] = None) -> None:
        self.config = config or MACrossConfig()

    # -- Core ---------------------------------------------------

    def evaluate(self, close_prices: np.ndarray) -> MACrossSignal:
        """
        Evaluate the latest bar for a crossover signal.

        Args:
            close_prices: 1-D numpy array of close prices (oldest first).

        Returns:
            MACrossSignal

        Raises:
            ValueError: if insufficient data.
        """
        cfg = self.config
        min_len = cfg.warmup_bars
        if len(close_prices) < min_len:
            raise ValueError(
                f"Need at least {min_len} bars, got {len(close_prices)}"
            )

        ma_func = calculate_ema if cfg.ma_type == "EMA" else calculate_sma

        short_arr = ma_func(close_prices, period=cfg.short_window)
        long_arr = ma_func(close_prices, period=cfg.long_window)

        # Current and previous bar MA values
        short_ma = float(short_arr[-1])
        long_ma = float(long_arr[-1])
        prev_short_ma = float(short_arr[-2])
        prev_long_ma = float(long_arr[-2])
        latest_close = float(close_prices[-1])

        signal, reason = self._decide(
            short_ma, long_ma, prev_short_ma, prev_long_ma,
        )

        return MACrossSignal(
            signal=signal,
            short_ma=short_ma,
            long_ma=long_ma,
            prev_short_ma=prev_short_ma,
            prev_long_ma=prev_long_ma,
            close=latest_close,
            reason=reason,
        )

    # -- Decision logic -----------------------------------------

    def _decide(
        self,
        short_ma: float,
        long_ma: float,
        prev_short: float,
        prev_long: float,
    ) -> tuple[SignalType, str]:
        cfg = self.config

        # Golden Cross: short crosses above long
        if prev_short <= prev_long and short_ma > long_ma:
            return (
                SignalType.BUY,
                f"Golden Cross: {cfg.ma_type}({cfg.short_window})={short_ma:,.0f} "
                f"crossed above {cfg.ma_type}({cfg.long_window})={long_ma:,.0f}",
            )

        # Death Cross: short crosses below long
        if prev_short >= prev_long and short_ma < long_ma:
            return (
                SignalType.SELL,
                f"Death Cross: {cfg.ma_type}({cfg.short_window})={short_ma:,.0f} "
                f"crossed below {cfg.ma_type}({cfg.long_window})={long_ma:,.0f}",
            )

        return (SignalType.HOLD, "No crossover detected")

    # -- Common interface ---------------------------------------

    def check_entry(
        self, close_prices: np.ndarray, **_kwargs: Any
    ) -> Dict[str, Any]:
        sig = self.evaluate(close_prices)
        return {
            "signal": sig.signal.value,
            "entry": sig.signal == SignalType.BUY,
            "short_ma": sig.short_ma,
            "long_ma": sig.long_ma,
            "reason": sig.reason,
        }

    def check_exit(
        self, close_prices: np.ndarray, **_kwargs: Any
    ) -> Dict[str, Any]:
        sig = self.evaluate(close_prices)
        return {
            "signal": sig.signal.value,
            "exit": sig.signal == SignalType.SELL,
            "short_ma": sig.short_ma,
            "long_ma": sig.long_ma,
            "reason": sig.reason,
        }
