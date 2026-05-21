"""
Meta-Strategy: Market Regime-Based Strategy Orchestrator

Dynamically selects and weights sub-strategies based on the current
market regime (Bull / Sideways / Bear).

Architecture:
  MarketRegimeDetector → RegimeScore → MetaStrategy → Sub-strategy selection
                                                    → Dynamic allocation

Each regime maps to:
  - Active sub-strategies (e.g., BULL → Momentum + Breakout)
  - Capital allocation weights
  - Risk parameters (position sizing, stop-loss tightness)
  - Maximum position count
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np

from shared.core.logger import get_logger
from .market_regime import MarketRegime, MarketRegimeDetector, RegimeConfig, RegimeScore

logger = get_logger(__name__)


class SubStrategyType(str, Enum):
    """Available sub-strategy types."""

    BS_CUSTOM = "bs_custom"  # Trend Power Breakout (momentum/breakout)
    MA_CROSS = "ma_cross"  # Moving Average Crossover
    RSI_BOLLINGER = "rsi_bollinger"  # RSI + Bollinger mean reversion
    VWAP = "vwap"  # VWAP deviation
    ATR_TRAILING = "atr_trailing"  # ATR trailing stop (position mgmt)


@dataclass
class RegimeStrategyMapping:
    """Configuration for a single regime's strategy assignment."""

    # Which sub-strategies to activate
    active_strategies: List[SubStrategyType]

    # Capital allocation per strategy (must sum to <= 1.0)
    allocation_weights: Dict[SubStrategyType, float]

    # Risk overrides for this regime
    max_positions: int = 10
    risk_pct_per_trade: float = 0.04
    stop_loss_multiplier: float = 1.0  # Multiplier on base stop-loss
    max_allocation_per_stock: float = 0.20
    cash_reserve_pct: float = 0.0  # % of capital held as cash

    # Description for UI
    description: str = ""


@dataclass
class MetaStrategyConfig:
    """Full configuration for the Meta-Strategy system."""

    # Regime detection config
    regime_config: RegimeConfig = field(default_factory=RegimeConfig)

    # Per-regime strategy mappings
    bull_mapping: RegimeStrategyMapping = field(
        default_factory=lambda: RegimeStrategyMapping(
            active_strategies=[SubStrategyType.BS_CUSTOM, SubStrategyType.MA_CROSS],
            allocation_weights={
                SubStrategyType.BS_CUSTOM: 0.6,
                SubStrategyType.MA_CROSS: 0.4,
            },
            max_positions=10,
            risk_pct_per_trade=0.04,
            stop_loss_multiplier=1.5,  # Wider stops in bull
            max_allocation_per_stock=0.20,
            cash_reserve_pct=0.10,
            description="상승장: 모멘텀/돌파 전략 위주, 트레일링 스탑 넉넉하게",
        )
    )

    sideways_mapping: RegimeStrategyMapping = field(
        default_factory=lambda: RegimeStrategyMapping(
            active_strategies=[SubStrategyType.RSI_BOLLINGER, SubStrategyType.VWAP],
            allocation_weights={
                SubStrategyType.RSI_BOLLINGER: 0.5,
                SubStrategyType.VWAP: 0.5,
            },
            max_positions=5,
            risk_pct_per_trade=0.02,
            stop_loss_multiplier=0.8,  # Tighter stops
            max_allocation_per_stock=0.15,
            cash_reserve_pct=0.30,
            description="횡보장: 평균회귀 전략 위주, 목표수익 짧게, 현금 비중 높게",
        )
    )

    bear_mapping: RegimeStrategyMapping = field(
        default_factory=lambda: RegimeStrategyMapping(
            active_strategies=[SubStrategyType.RSI_BOLLINGER],
            allocation_weights={
                SubStrategyType.RSI_BOLLINGER: 1.0,
            },
            max_positions=3,
            risk_pct_per_trade=0.01,
            stop_loss_multiplier=0.5,  # Very tight stops
            max_allocation_per_stock=0.10,
            cash_reserve_pct=0.70,
            description="하락장: 방어 모드, 최소 거래, 현금 70% 유지, 타이트 손절",
        )
    )

    # Transition settings
    transition_blend_days: int = 3  # Days to blend between regime changes
    enable_blending: bool = True  # Gradually shift allocation during transitions

    # Overall settings
    initial_capital: float = 10_000_000
    rebalance_interval_hours: int = 24  # How often to re-evaluate regime


@dataclass
class MetaStrategyState:
    """Runtime state of the meta-strategy."""

    current_regime: MarketRegime = MarketRegime.SIDEWAYS
    previous_regime: Optional[MarketRegime] = None
    regime_score: float = 0.0
    regime_confidence: float = 0.0
    transition_progress: float = 1.0  # 0.0 = just switched, 1.0 = fully transitioned
    days_in_current_regime: int = 0

    # Current effective allocation
    effective_allocations: Dict[str, float] = field(default_factory=dict)
    effective_max_positions: int = 10
    effective_risk_pct: float = 0.04
    effective_cash_reserve: float = 0.0


class MetaStrategy:
    """
    Market regime-based strategy orchestrator.

    Detects the current market regime and dynamically activates/weights
    sub-strategies accordingly.

    Usage:
        config = MetaStrategyConfig()
        meta = MetaStrategy(config)
        state = meta.evaluate(close, high, low)
        # state.effective_allocations → which strategies to run and at what weight
    """

    def __init__(self, config: Optional[MetaStrategyConfig] = None):
        self.config = config or MetaStrategyConfig()
        self.detector = MarketRegimeDetector(self.config.regime_config)
        self.state = MetaStrategyState()
        self._days_since_switch = 0

    def evaluate(
        self,
        close: np.ndarray,
        high: np.ndarray,
        low: np.ndarray,
    ) -> MetaStrategyState:
        """
        Evaluate market regime and compute effective strategy allocations.

        Args:
            close: Close prices array (oldest→newest)
            high: High prices array
            low: Low prices array

        Returns:
            MetaStrategyState with current allocations and risk parameters
        """
        # 1. Detect regime
        regime_result: RegimeScore = self.detector.detect(close, high, low)

        # 2. Track regime transitions
        prev_regime = self.state.current_regime
        new_regime = regime_result.regime

        if new_regime != prev_regime:
            self.state.previous_regime = prev_regime
            self.state.current_regime = new_regime
            self.state.days_in_current_regime = 0
            self._days_since_switch = 0
            logger.info(
                "Regime changed: %s → %s (score=%.1f, confidence=%.2f)",
                prev_regime.value,
                new_regime.value,
                regime_result.score,
                regime_result.confidence,
            )
        else:
            self.state.days_in_current_regime += 1
            self._days_since_switch += 1

        self.state.regime_score = regime_result.score
        self.state.regime_confidence = regime_result.confidence

        # 3. Compute effective allocations (with optional blending)
        current_mapping = self._get_mapping(new_regime)

        if (
            self.config.enable_blending
            and self.state.previous_regime is not None
            and self._days_since_switch < self.config.transition_blend_days
        ):
            # Blend between previous and current regime
            prev_mapping = self._get_mapping(self.state.previous_regime)
            blend_ratio = self._days_since_switch / self.config.transition_blend_days
            self.state.transition_progress = blend_ratio
            self._apply_blended_allocations(prev_mapping, current_mapping, blend_ratio)
        else:
            self.state.transition_progress = 1.0
            self._apply_allocations(current_mapping)

        return self.state

    def get_active_strategies(self) -> Dict[str, float]:
        """Return currently active strategies with their allocation weights."""
        return dict(self.state.effective_allocations)

    def get_risk_params(self) -> Dict[str, Any]:
        """Return current effective risk parameters."""
        return {
            "max_positions": self.state.effective_max_positions,
            "risk_pct_per_trade": self.state.effective_risk_pct,
            "cash_reserve_pct": self.state.effective_cash_reserve,
            "regime": self.state.current_regime.value,
            "regime_score": self.state.regime_score,
            "regime_confidence": self.state.regime_confidence,
        }

    def _get_mapping(self, regime: MarketRegime) -> RegimeStrategyMapping:
        if regime == MarketRegime.BULL:
            return self.config.bull_mapping
        elif regime == MarketRegime.BEAR:
            return self.config.bear_mapping
        else:
            return self.config.sideways_mapping

    def _apply_allocations(self, mapping: RegimeStrategyMapping) -> None:
        self.state.effective_allocations = {
            s.value: w for s, w in mapping.allocation_weights.items()
        }
        self.state.effective_max_positions = mapping.max_positions
        self.state.effective_risk_pct = mapping.risk_pct_per_trade
        self.state.effective_cash_reserve = mapping.cash_reserve_pct

    def _apply_blended_allocations(
        self,
        prev: RegimeStrategyMapping,
        curr: RegimeStrategyMapping,
        blend_ratio: float,
    ) -> None:
        """Linearly interpolate between two regime mappings."""
        all_strategies = set()
        for s in prev.allocation_weights:
            all_strategies.add(s)
        for s in curr.allocation_weights:
            all_strategies.add(s)

        blended: Dict[str, float] = {}
        for s in all_strategies:
            prev_w = prev.allocation_weights.get(s, 0.0)
            curr_w = curr.allocation_weights.get(s, 0.0)
            blended[s.value] = prev_w * (1 - blend_ratio) + curr_w * blend_ratio

        # Remove near-zero allocations
        self.state.effective_allocations = {
            k: round(v, 4) for k, v in blended.items() if v > 0.001
        }

        # Blend risk params
        self.state.effective_max_positions = round(
            prev.max_positions * (1 - blend_ratio) + curr.max_positions * blend_ratio
        )
        self.state.effective_risk_pct = round(
            prev.risk_pct_per_trade * (1 - blend_ratio)
            + curr.risk_pct_per_trade * blend_ratio,
            4,
        )
        self.state.effective_cash_reserve = round(
            prev.cash_reserve_pct * (1 - blend_ratio)
            + curr.cash_reserve_pct * blend_ratio,
            4,
        )

    @classmethod
    def from_parameters(cls, params: Dict[str, Any]) -> "MetaStrategy":
        """
        Create MetaStrategy from a flat parameter dict (API/frontend).

        Expected keys:
          regime_*: RegimeConfig fields
          bull_*: Bull mapping fields
          sideways_*: Sideways mapping fields
          bear_*: Bear mapping fields
          transition_*: Transition settings
        """
        rc = RegimeConfig(
            ma_short_period=params.get("regime_ma_short_period", 20),
            ma_mid_period=params.get("regime_ma_mid_period", 60),
            ma_long_period=params.get("regime_ma_long_period", 200),
            adx_period=params.get("regime_adx_period", 14),
            adx_strong_trend=params.get("regime_adx_strong_trend", 25.0),
            adx_no_trend=params.get("regime_adx_no_trend", 20.0),
            bull_threshold=params.get("regime_bull_threshold", 30.0),
            bear_threshold=params.get("regime_bear_threshold", -30.0),
            confirmation_days=params.get("regime_confirmation_days", 3),
        )

        def _parse_mapping(
            prefix: str, defaults: RegimeStrategyMapping
        ) -> RegimeStrategyMapping:
            strategies_str = params.get(f"{prefix}_strategies", None)
            if strategies_str and isinstance(strategies_str, str):
                active = [
                    SubStrategyType(s.strip())
                    for s in strategies_str.split(",")
                    if s.strip()
                ]
            elif strategies_str and isinstance(strategies_str, list):
                active = [SubStrategyType(s) for s in strategies_str]
            else:
                active = defaults.active_strategies

            # Parse allocation weights
            weights: Dict[SubStrategyType, float] = {}
            for s in active:
                key = f"{prefix}_weight_{s.value}"
                weights[s] = params.get(key, defaults.allocation_weights.get(s, 0.0))

            return RegimeStrategyMapping(
                active_strategies=active,
                allocation_weights=weights,
                max_positions=params.get(
                    f"{prefix}_max_positions", defaults.max_positions
                ),
                risk_pct_per_trade=params.get(
                    f"{prefix}_risk_pct", defaults.risk_pct_per_trade
                ),
                stop_loss_multiplier=params.get(
                    f"{prefix}_sl_multiplier", defaults.stop_loss_multiplier
                ),
                max_allocation_per_stock=params.get(
                    f"{prefix}_max_alloc", defaults.max_allocation_per_stock
                ),
                cash_reserve_pct=params.get(
                    f"{prefix}_cash_reserve", defaults.cash_reserve_pct
                ),
                description=defaults.description,
            )

        config = MetaStrategyConfig(regime_config=rc)
        config.bull_mapping = _parse_mapping("bull", config.bull_mapping)
        config.sideways_mapping = _parse_mapping("sideways", config.sideways_mapping)
        config.bear_mapping = _parse_mapping("bear", config.bear_mapping)
        config.transition_blend_days = params.get("transition_blend_days", 3)
        config.enable_blending = params.get("transition_enable_blending", True)
        config.initial_capital = params.get("initial_capital", 10_000_000)
        config.rebalance_interval_hours = params.get("rebalance_interval_hours", 24)

        return cls(config)
