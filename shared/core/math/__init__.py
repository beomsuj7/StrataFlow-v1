"""
Mathematical Utilities for Quantitative Trading
================================================

Core mathematical functions for:
- Risk management (Kelly Criterion, Sharpe Ratio, etc.)
- Portfolio optimization
- Statistical analysis
- Performance metrics
"""

from .risk import (
    kelly_criterion,
    kelly_criterion_for_trading,
    optimal_f,
    position_size_by_kelly,
    sharpe_ratio,
    sortino_ratio,
    calmar_ratio,
    max_drawdown,
    value_at_risk,
    conditional_value_at_risk
)

__all__ = [
    "kelly_criterion",
    "kelly_criterion_for_trading",
    "optimal_f",
    "position_size_by_kelly",
    "sharpe_ratio",
    "sortino_ratio",
    "calmar_ratio",
    "max_drawdown",
    "value_at_risk",
    "conditional_value_at_risk"
]
