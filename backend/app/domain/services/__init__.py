"""
Domain Services
===============

Stateless domain logic extracted from application services and entities.
"""
from app.domain.services.order_validator import (
    OrderCosts,
    RiskScore,
    ValidationResult,
    assess_position_risk,
    calculate_margin_available,
    calculate_order_costs,
    validate_minimum_order_value,
    validate_price_deviation,
    validate_quantity,
    validate_sufficient_funds,
    validate_sufficient_shares,
    validate_symbol,
)
from app.domain.services.position_calculator import (
    calculate_cost_basis,
    calculate_current_value,
    calculate_new_average_price,
    calculate_realized_pnl,
    calculate_unrealized_pnl,
    calculate_unrealized_pnl_pct,
    split_position,
)
from app.domain.services.risk_assessor import (
    RiskLevel,
    RiskRewardResult,
    StopTakePair,
    adjust_for_market_regime,
    assess_opportunity_risk,
    calculate_risk_reward_ratio,
    calculate_stop_take,
    check_position_size_limit,
)

__all__ = [
    # OrderValidator
    "OrderCosts",
    "RiskScore",
    "ValidationResult",
    "assess_position_risk",
    "calculate_margin_available",
    "calculate_order_costs",
    "validate_minimum_order_value",
    "validate_price_deviation",
    "validate_quantity",
    "validate_sufficient_funds",
    "validate_sufficient_shares",
    "validate_symbol",
    # PositionCalculator
    "calculate_cost_basis",
    "calculate_current_value",
    "calculate_new_average_price",
    "calculate_realized_pnl",
    "calculate_unrealized_pnl",
    "calculate_unrealized_pnl_pct",
    "split_position",
    # RiskAssessor
    "RiskLevel",
    "RiskRewardResult",
    "StopTakePair",
    "adjust_for_market_regime",
    "assess_opportunity_risk",
    "calculate_risk_reward_ratio",
    "calculate_stop_take",
    "check_position_size_limit",
]


