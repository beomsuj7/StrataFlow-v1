"""
RiskAssessor -- Consolidated Risk Evaluation
=============================================

Stateless risk-assessment functions used by Application Services,
Backtesting, and Opportunity Ranking.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Optional


class RiskLevel(str, Enum):
    """Granular risk classification."""
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    EXTREME = "EXTREME"


@dataclass(frozen=True)
class RiskRewardResult:
    """Outcome of a risk/reward analysis."""
    entry_price: Decimal
    stop_loss: Decimal
    take_profit: Decimal
    risk_amount: Decimal
    reward_amount: Decimal
    ratio: Decimal  # reward / risk


@dataclass(frozen=True)
class StopTakePair:
    """Simple stop-loss / take-profit pair."""
    stop_loss: Decimal
    take_profit: Decimal


# -- Position-level risk ------------------------------------------------------

def assess_position_risk(
    position_value: Decimal,
    portfolio_value: Decimal,
    *,
    high_pct: Decimal = Decimal("30"),
    medium_pct: Decimal = Decimal("15"),
) -> RiskLevel:
    """Classify position size relative to portfolio."""
    if portfolio_value <= 0:
        return RiskLevel.LOW
    pct = position_value / portfolio_value * 100
    if pct > high_pct:
        return RiskLevel.HIGH
    if pct > medium_pct:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def check_position_size_limit(
    position_value: Decimal,
    portfolio_value: Decimal,
    max_pct: Decimal = Decimal("30"),
) -> bool:
    """Return ``True`` if position is within the allowed size limit."""
    if portfolio_value <= 0:
        return True
    return (position_value / portfolio_value * 100) <= max_pct


# -- Opportunity-level risk ---------------------------------------------------

def assess_opportunity_risk(
    hype_score: float,
    rsi: float,
    price_change_pct: float,
    volume_ratio: float,
) -> RiskLevel:
    """Multi-factor risk classification for a trading opportunity.

    Mirrors the logic from ``OpportunityRanker.assess_risk_level()``.
    """
    extreme_signals = 0

    if hype_score > 90:
        extreme_signals += 1
    if rsi > 80 or rsi < 20:
        extreme_signals += 1
    if abs(price_change_pct) > 15:
        extreme_signals += 1
    if volume_ratio > 5:
        extreme_signals += 1

    if extreme_signals >= 3:
        return RiskLevel.EXTREME
    if extreme_signals >= 2:
        return RiskLevel.HIGH

    moderate_signals = 0
    if hype_score > 70:
        moderate_signals += 1
    if rsi > 70 or rsi < 30:
        moderate_signals += 1
    if abs(price_change_pct) > 8:
        moderate_signals += 1
    if volume_ratio > 3:
        moderate_signals += 1

    if moderate_signals >= 2:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


# -- Risk/Reward ratio --------------------------------------------------------

def calculate_risk_reward_ratio(
    current_price: Decimal,
    support: Decimal,
    resistance: Decimal,
) -> Optional[RiskRewardResult]:
    """Calculate risk/reward from support/resistance levels.

    Returns ``None`` if the risk amount is zero (meaningless ratio).
    """
    risk = current_price - support
    reward = resistance - current_price

    if risk <= 0:
        return None

    return RiskRewardResult(
        entry_price=current_price,
        stop_loss=support,
        take_profit=resistance,
        risk_amount=risk,
        reward_amount=reward,
        ratio=reward / risk,
    )


# -- Stop-loss / Take-profit -------------------------------------------------

def calculate_stop_take(
    entry_price: Decimal,
    stop_loss_pct: Decimal = Decimal("0.03"),
    take_profit_pct: Decimal = Decimal("0.05"),
) -> StopTakePair:
    """Derive stop-loss and take-profit prices from percentage offsets."""
    return StopTakePair(
        stop_loss=entry_price * (1 - stop_loss_pct),
        take_profit=entry_price * (1 + take_profit_pct),
    )


# -- Market-regime adjustment ------------------------------------------------

def adjust_for_market_regime(
    base_position_size: Decimal,
    regime: str,
    *,
    reduction_factor: Decimal = Decimal("0.5"),
) -> Decimal:
    """Halve position size in adverse market regimes.

    Args:
        base_position_size: Baseline allocation %.
        regime: One of ``"bull"``, ``"bear"``, ``"sideways"``, ``"crisis"``.
        reduction_factor: Multiplier applied in adverse regimes.
    """
    adverse = {"bear", "crisis"}
    if regime.lower() in adverse:
        return base_position_size * reduction_factor
    return base_position_size
