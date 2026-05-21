"""
Market Regime Detector

Classifies the current market environment into one of three regimes:
  - BULL (상승장): Strong uptrend, positive momentum
  - SIDEWAYS (횡보장): No clear trend, range-bound
  - BEAR (하락장): Downtrend, negative momentum

Uses a composite score (-100 to +100) based on:
  1. MA Alignment (short/mid/long term moving averages)
  2. ADX (trend strength)
  3. ATR (volatility regime)
  4. Price vs MA200 (long-term trend)
  5. RSI momentum zone

The regime drives which sub-strategies are activated by the MetaStrategy.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional

import numpy as np

from shared.indicators import (
    calculate_adx,
    calculate_atr,
    calculate_ema,
    calculate_rsi,
    calculate_sma,
)
from shared.core.logger import get_logger

logger = get_logger(__name__)


class MarketRegime(str, Enum):
    BULL = "BULL"
    SIDEWAYS = "SIDEWAYS"
    BEAR = "BEAR"


@dataclass
class RegimeScore:
    """Composite regime classification result."""

    regime: MarketRegime
    score: float  # -100 (extreme bear) to +100 (extreme bull)
    confidence: float  # 0.0 ~ 1.0

    # Component scores
    ma_alignment_score: float = 0.0
    adx_score: float = 0.0
    volatility_score: float = 0.0
    price_vs_ma200_score: float = 0.0
    rsi_score: float = 0.0

    # Raw values for debugging
    adx_value: float = 0.0
    atr_value: float = 0.0
    rsi_value: float = 0.0
    ma_short: float = 0.0
    ma_mid: float = 0.0
    ma_long: float = 0.0


@dataclass
class RegimeConfig:
    """Configuration for regime detection thresholds."""

    # MA periods
    ma_short_period: int = 20
    ma_mid_period: int = 60
    ma_long_period: int = 200

    # ADX thresholds
    adx_period: int = 14
    adx_strong_trend: float = 25.0  # Above = strong trend
    adx_no_trend: float = 20.0  # Below = no trend (sideways)

    # Regime score thresholds
    bull_threshold: float = 30.0  # Score > threshold = BULL
    bear_threshold: float = -30.0  # Score < threshold = BEAR

    # Confirmation period (days of consistent signal before regime change)
    confirmation_days: int = 3

    # Component weights (must sum to ~1.0)
    weight_ma_alignment: float = 0.30
    weight_adx: float = 0.20
    weight_volatility: float = 0.15
    weight_price_vs_ma200: float = 0.20
    weight_rsi: float = 0.15

    # ATR lookback for volatility regime
    atr_period: int = 14
    atr_lookback: int = 60  # Compare current ATR to N-day average

    # RSI
    rsi_period: int = 14


class MarketRegimeDetector:
    """
    Classifies market regime using a composite scoring model.

    Usage:
        detector = MarketRegimeDetector()
        result = detector.detect(close_prices, high_prices, low_prices)
        print(result.regime, result.score, result.confidence)
    """

    def __init__(self, config: Optional[RegimeConfig] = None):
        self.config = config or RegimeConfig()
        self._regime_history: List[MarketRegime] = []

    def detect(
        self,
        close: np.ndarray,
        high: np.ndarray,
        low: np.ndarray,
    ) -> RegimeScore:
        """
        Classify the current market regime.

        Args:
            close: Close prices (oldest first, newest last)
            high: High prices
            low: Low prices

        Returns:
            RegimeScore with composite classification
        """
        c = self.config
        n = len(close)

        if n < c.ma_long_period + 10:
            logger.debug("Insufficient data for regime detection (%d bars)", n)
            return RegimeScore(
                regime=MarketRegime.SIDEWAYS,
                score=0.0,
                confidence=0.0,
            )

        # 1. MA Alignment Score (-100 to +100)
        ma_short = calculate_sma(close, c.ma_short_period)
        ma_mid = calculate_sma(close, c.ma_mid_period)
        ma_long = calculate_sma(close, c.ma_long_period)

        ma_s = float(ma_short[-1]) if len(ma_short) > 0 else 0
        ma_m = float(ma_mid[-1]) if len(ma_mid) > 0 else 0
        ma_l = float(ma_long[-1]) if len(ma_long) > 0 else 0

        ma_alignment_score = self._score_ma_alignment(ma_s, ma_m, ma_l)

        # 2. ADX Score (-100 to +100)
        adx_values = calculate_adx(high, low, close, c.adx_period)
        adx_val = float(adx_values[-1]) if len(adx_values) > 0 else 0
        adx_score = self._score_adx(adx_val, ma_alignment_score)

        # 3. Volatility Score (-100 to +100)
        atr_values = calculate_atr(high, low, close, c.atr_period)
        atr_val = float(atr_values[-1]) if len(atr_values) > 0 else 0
        vol_score = self._score_volatility(atr_values, close)

        # 4. Price vs MA200 Score (-100 to +100)
        current_price = float(close[-1])
        price_vs_ma200 = self._score_price_vs_ma200(current_price, ma_l)

        # 5. RSI Score (-100 to +100)
        rsi_values = calculate_rsi(close, c.rsi_period)
        rsi_val = float(rsi_values[-1]) if len(rsi_values) > 0 else 50
        rsi_score = self._score_rsi(rsi_val)

        # Composite weighted score
        composite = (
            ma_alignment_score * c.weight_ma_alignment
            + adx_score * c.weight_adx
            + vol_score * c.weight_volatility
            + price_vs_ma200 * c.weight_price_vs_ma200
            + rsi_score * c.weight_rsi
        )

        # Classify regime
        if composite > c.bull_threshold:
            raw_regime = MarketRegime.BULL
        elif composite < c.bear_threshold:
            raw_regime = MarketRegime.BEAR
        else:
            raw_regime = MarketRegime.SIDEWAYS

        # Apply confirmation filter
        regime = self._apply_confirmation(raw_regime)

        # Confidence: how far from threshold boundaries
        if regime == MarketRegime.BULL:
            confidence = min(1.0, (composite - c.bull_threshold) / 70.0)
        elif regime == MarketRegime.BEAR:
            confidence = min(1.0, (c.bear_threshold - composite) / 70.0)
        else:
            # Sideways confidence = how centered the score is
            distance_from_zero = abs(composite)
            max_distance = max(abs(c.bull_threshold), abs(c.bear_threshold))
            confidence = 1.0 - min(1.0, distance_from_zero / max_distance)

        confidence = max(0.0, confidence)

        return RegimeScore(
            regime=regime,
            score=round(composite, 2),
            confidence=round(confidence, 3),
            ma_alignment_score=round(ma_alignment_score, 2),
            adx_score=round(adx_score, 2),
            volatility_score=round(vol_score, 2),
            price_vs_ma200_score=round(price_vs_ma200, 2),
            rsi_score=round(rsi_score, 2),
            adx_value=round(adx_val, 2),
            atr_value=round(atr_val, 2),
            rsi_value=round(rsi_val, 2),
            ma_short=round(ma_s, 2),
            ma_mid=round(ma_m, 2),
            ma_long=round(ma_l, 2),
        )

    def _score_ma_alignment(self, short: float, mid: float, long: float) -> float:
        """
        Score MA alignment:
          +100: Perfect bull alignment (short > mid > long, widely spread)
          -100: Perfect bear alignment (short < mid < long, widely spread)
            0: Mixed/crossing
        """
        if long == 0:
            return 0.0

        # Normalize spreads relative to long MA
        sm_spread = (short - mid) / long * 100  # short vs mid
        ml_spread = (mid - long) / long * 100  # mid vs long

        if short > mid > long:
            # Bull alignment
            return min(100.0, (sm_spread + ml_spread) * 10)
        elif short < mid < long:
            # Bear alignment
            return max(-100.0, (sm_spread + ml_spread) * 10)
        else:
            # Mixed — partial score
            return (sm_spread + ml_spread) * 5

    def _score_adx(self, adx: float, ma_direction: float) -> float:
        """
        Score ADX contribution:
          High ADX + bullish MAs → positive
          High ADX + bearish MAs → negative
          Low ADX → close to 0 (sideways)
        """
        c = self.config
        if adx < c.adx_no_trend:
            # No trend → dampens score toward 0
            return 0.0
        elif adx >= c.adx_strong_trend:
            # Strong trend → amplify MA direction
            strength = min(1.0, (adx - c.adx_strong_trend) / 25.0)
            direction = 1.0 if ma_direction > 0 else -1.0
            return direction * strength * 100
        else:
            # Moderate trend
            t = (adx - c.adx_no_trend) / (c.adx_strong_trend - c.adx_no_trend)
            direction = 1.0 if ma_direction > 0 else -1.0
            return direction * t * 50

    def _score_volatility(self, atr_values: np.ndarray, close: np.ndarray) -> float:
        """
        Score volatility regime:
          Low & stable vol → slightly bullish/sideways
          Spiking vol → bearish (fear/crash)
          Moderate vol → neutral
        """
        if len(atr_values) < self.config.atr_lookback:
            return 0.0

        current_atr = float(atr_values[-1])
        avg_atr = float(np.mean(atr_values[-self.config.atr_lookback :]))

        if avg_atr == 0:
            return 0.0

        ratio = current_atr / avg_atr

        # Normalize ATR as % of price
        current_price = float(close[-1])
        if current_price > 0:
            atr_pct = current_atr / current_price * 100
        else:
            atr_pct = 0

        if ratio > 1.5:
            # Vol spike → bearish signal
            return max(-100.0, -50 * (ratio - 1.0))
        elif ratio < 0.7:
            # Low vol → slightly bullish (complacency)
            return 20.0
        else:
            return 0.0

    def _score_price_vs_ma200(self, price: float, ma200: float) -> float:
        """
        Score price relative to 200-day MA:
          Well above → bullish
          Well below → bearish
          Near → neutral
        """
        if ma200 == 0:
            return 0.0

        pct_diff = (price - ma200) / ma200 * 100

        # Clamp to -100..+100 with 20% = max score
        return max(-100.0, min(100.0, pct_diff * 5))

    def _score_rsi(self, rsi: float) -> float:
        """
        Score RSI momentum:
          RSI > 60 → bullish momentum
          RSI < 40 → bearish momentum
          40-60 → neutral
        """
        if rsi > 70:
            return min(100.0, (rsi - 50) * 3)  # Overbought but bullish
        elif rsi > 60:
            return (rsi - 50) * 5  # Bullish
        elif rsi < 30:
            return max(-100.0, (rsi - 50) * 3)  # Oversold, bearish momentum
        elif rsi < 40:
            return (rsi - 50) * 5  # Bearish
        else:
            return (rsi - 50) * 2  # Neutral zone

    def _apply_confirmation(self, raw_regime: MarketRegime) -> MarketRegime:
        """
        Apply confirmation filter: regime only changes after
        N consecutive days of the same signal.
        """
        self._regime_history.append(raw_regime)

        # Keep only recent history
        max_history = self.config.confirmation_days * 3
        if len(self._regime_history) > max_history:
            self._regime_history = self._regime_history[-max_history:]

        n = self.config.confirmation_days
        if len(self._regime_history) < n:
            return raw_regime

        recent = self._regime_history[-n:]
        if all(r == raw_regime for r in recent):
            return raw_regime

        # Not confirmed — return previous stable regime
        if len(self._regime_history) > n:
            return self._regime_history[-n - 1]
        return MarketRegime.SIDEWAYS

    def reset(self) -> None:
        """Clear regime history."""
        self._regime_history.clear()
