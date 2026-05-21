"""
Unit Tests -- Domain Services
==============================
order_validator, position_calculator, risk_assessor
"""
from __future__ import annotations

import pytest
from decimal import Decimal

from app.domain.services.order_validator import (
    OrderCosts,
    RiskScore,
    assess_position_risk,
    calculate_order_costs,
    validate_minimum_order_value,
    validate_price_deviation,
    validate_quantity,
    validate_sufficient_funds,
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
    adjust_for_market_regime,
    assess_position_risk as ra_assess_position_risk,
    calculate_risk_reward_ratio,
    calculate_stop_take,
    check_position_size_limit,
)

pytestmark = pytest.mark.unit


# =============================================================================
# OrderValidator
# =============================================================================

class TestValidateSymbol:

    def test_valid_6_digit(self):
        assert validate_symbol("005930") == []

    def test_valid_another(self):
        assert validate_symbol("000660") == []

    def test_too_short(self):
        errors = validate_symbol("0059")
        assert len(errors) == 1

    def test_alpha_chars(self):
        errors = validate_symbol("ABCDEF")
        assert len(errors) == 1

    def test_empty_string(self):
        errors = validate_symbol("")
        assert len(errors) == 1

    def test_seven_digits(self):
        errors = validate_symbol("0059300")
        assert len(errors) == 1


class TestValidateQuantity:

    def test_positive_ok(self):
        assert validate_quantity(10) == []

    def test_zero_error(self):
        assert len(validate_quantity(0)) == 1

    def test_negative_error(self):
        assert len(validate_quantity(-5)) == 1


class TestValidateMinimumOrderValue:

    def test_above_minimum(self):
        assert validate_minimum_order_value(Decimal("100000")) == []

    def test_below_minimum(self):
        errors = validate_minimum_order_value(Decimal("5000"))
        assert len(errors) == 1

    def test_custom_minimum(self):
        errors = validate_minimum_order_value(
            Decimal("50000"), min_value=Decimal("100000")
        )
        assert len(errors) == 1

    def test_exactly_at_minimum(self):
        assert validate_minimum_order_value(Decimal("10000")) == []


class TestCalculateOrderCosts:

    def test_buy_no_tax(self):
        costs = calculate_order_costs(Decimal("50000"), 10, is_sell=False)
        assert isinstance(costs, OrderCosts)
        assert costs.tax == Decimal("0")
        assert costs.gross_value == Decimal("500000")
        assert costs.commission > 0

    def test_sell_has_tax(self):
        costs = calculate_order_costs(Decimal("50000"), 10, is_sell=True)
        assert costs.tax > 0

    def test_sell_total_less_than_gross(self):
        costs = calculate_order_costs(Decimal("50000"), 10, is_sell=True)
        assert costs.total_cost < costs.gross_value  # net after fees

    def test_buy_total_more_than_gross(self):
        costs = calculate_order_costs(Decimal("50000"), 10, is_sell=False)
        assert costs.total_cost > costs.gross_value  # gross + commission

    def test_precision_decimal(self):
        costs = calculate_order_costs(Decimal("52300"), 1, is_sell=False)
        # Commission is a Decimal, not rounded to int
        assert isinstance(costs.commission, Decimal)


class TestValidatePriceDeviation:

    def test_no_deviation(self):
        errors, warnings = validate_price_deviation(
            Decimal("50000"), Decimal("50000"), "BUY"
        )
        assert errors == []
        assert warnings == []

    def test_warning_above_10pct(self):
        # 15% above -> should produce a warning
        errors, warnings = validate_price_deviation(
            Decimal("57500"), Decimal("50000"), "BUY"
        )
        assert len(warnings) >= 1

    def test_large_deviation_above_30pct(self):
        errors, warnings = validate_price_deviation(
            Decimal("70000"), Decimal("50000"), "BUY"
        )
        assert len(warnings) >= 1

    def test_sell_below_market_warning(self):
        # Selling at 90% of market -> below 0.95 threshold
        errors, warnings = validate_price_deviation(
            Decimal("45000"), Decimal("50000"), "SELL"
        )
        assert any("below" in w.lower() for w in warnings)

    def test_zero_market_price_no_crash(self):
        errors, warnings = validate_price_deviation(
            Decimal("50000"), Decimal("0"), "BUY"
        )
        assert errors == []


class TestValidateSufficientFunds:

    def test_enough_funds(self):
        errors, warnings = validate_sufficient_funds(
            Decimal("1000000"), Decimal("500000")
        )
        assert errors == []

    def test_insufficient_funds(self):
        errors, warnings = validate_sufficient_funds(
            Decimal("100000"), Decimal("500000")
        )
        assert len(errors) == 1
        assert "Insufficient" in errors[0]

    def test_high_usage_warning(self):
        errors, warnings = validate_sufficient_funds(
            Decimal("100000"), Decimal("95000")
        )
        assert errors == []
        assert len(warnings) == 1  # >90% usage

    def test_exact_match_no_error(self):
        errors, warnings = validate_sufficient_funds(
            Decimal("100000"), Decimal("100000")
        )
        assert errors == []


class TestAssessPositionRisk:

    def test_high_risk(self):
        score, pct = assess_position_risk(Decimal("40000"), Decimal("100000"))
        assert score == RiskScore.HIGH

    def test_medium_risk(self):
        score, pct = assess_position_risk(Decimal("20000"), Decimal("100000"))
        assert score == RiskScore.MEDIUM

    def test_low_risk(self):
        score, pct = assess_position_risk(Decimal("5000"), Decimal("100000"))
        assert score == RiskScore.LOW

    def test_zero_portfolio(self):
        score, pct = assess_position_risk(Decimal("5000"), Decimal("0"))
        assert score == RiskScore.LOW
        assert pct == Decimal("0")


# =============================================================================
# PositionCalculator
# =============================================================================

class TestCalculateCostBasis:

    def test_basic(self):
        result = calculate_cost_basis(Decimal("50000"), 10)
        assert result == Decimal("500000")

    def test_negative_qty_uses_abs(self):
        result = calculate_cost_basis(Decimal("50000"), -10)
        assert result == Decimal("500000")


class TestCalculateCurrentValue:

    def test_basic(self):
        result = calculate_current_value(Decimal("55000"), 10)
        assert result == Decimal("550000")


class TestCalculateUnrealizedPnl:

    def test_long_profit(self):
        pnl = calculate_unrealized_pnl(Decimal("50000"), Decimal("55000"), 10, True)
        assert pnl == Decimal("50000")

    def test_long_loss(self):
        pnl = calculate_unrealized_pnl(Decimal("50000"), Decimal("45000"), 10, True)
        assert pnl == Decimal("-50000")

    def test_short_profit(self):
        pnl = calculate_unrealized_pnl(Decimal("50000"), Decimal("45000"), 10, False)
        assert pnl == Decimal("50000")

    def test_short_loss(self):
        pnl = calculate_unrealized_pnl(Decimal("50000"), Decimal("55000"), 10, False)
        assert pnl == Decimal("-50000")


class TestCalculateUnrealizedPnlPct:

    def test_long_10pct_gain(self):
        pct = calculate_unrealized_pnl_pct(Decimal("50000"), Decimal("55000"), True)
        assert pct == Decimal("10")

    def test_short_10pct_gain(self):
        pct = calculate_unrealized_pnl_pct(Decimal("50000"), Decimal("45000"), False)
        assert pct == Decimal("10")

    def test_zero_avg_price(self):
        pct = calculate_unrealized_pnl_pct(Decimal("0"), Decimal("55000"), True)
        assert pct == Decimal("0")


class TestCalculateRealizedPnl:

    def test_long_sell_profit(self):
        pnl = calculate_realized_pnl(Decimal("50000"), Decimal("55000"), 10, True)
        assert pnl == Decimal("50000")

    def test_long_sell_loss(self):
        pnl = calculate_realized_pnl(Decimal("50000"), Decimal("45000"), 10, True)
        assert pnl == Decimal("-50000")

    def test_short_cover_profit(self):
        pnl = calculate_realized_pnl(Decimal("50000"), Decimal("45000"), 10, False)
        assert pnl == Decimal("50000")


class TestCalculateNewAveragePrice:

    def test_weighted_average(self):
        # Old: 10 @ 50000, New: 10 @ 60000 -> avg = 55000
        avg = calculate_new_average_price(
            Decimal("50000"), 10, Decimal("60000"), 10
        )
        assert avg == Decimal("55000")

    def test_zero_combined_raises(self):
        with pytest.raises(ValueError, match="zero"):
            calculate_new_average_price(Decimal("50000"), 0, Decimal("60000"), 0)


class TestSplitPosition:

    def test_partial_close_long(self):
        pnl, remaining = split_position(
            Decimal("50000"), Decimal("55000"), 10, 3, True
        )
        assert pnl == Decimal("15000")  # (55000-50000)*3
        assert remaining == 7

    def test_partial_close_short(self):
        pnl, remaining = split_position(
            Decimal("50000"), Decimal("45000"), 10, 3, False
        )
        assert pnl == Decimal("15000")  # (50000-45000)*3
        assert remaining == 13  # short: total + reduce

    def test_reduce_more_than_held_raises(self):
        with pytest.raises(ValueError, match="Cannot reduce"):
            split_position(Decimal("50000"), Decimal("55000"), 5, 10, True)


# =============================================================================
# RiskAssessor
# =============================================================================

class TestRaAssessPositionRisk:

    def test_high(self):
        assert ra_assess_position_risk(Decimal("40"), Decimal("100")) == RiskLevel.HIGH

    def test_moderate(self):
        assert ra_assess_position_risk(Decimal("20"), Decimal("100")) == RiskLevel.MODERATE

    def test_low(self):
        assert ra_assess_position_risk(Decimal("10"), Decimal("100")) == RiskLevel.LOW

    def test_zero_portfolio(self):
        assert ra_assess_position_risk(Decimal("10"), Decimal("0")) == RiskLevel.LOW


class TestCheckPositionSizeLimit:

    def test_within_limit(self):
        assert check_position_size_limit(Decimal("20"), Decimal("100")) is True

    def test_exceeds_limit(self):
        assert check_position_size_limit(Decimal("40"), Decimal("100")) is False

    def test_exactly_at_limit(self):
        assert check_position_size_limit(Decimal("30"), Decimal("100")) is True

    def test_zero_portfolio(self):
        assert check_position_size_limit(Decimal("10"), Decimal("0")) is True


class TestCalculateRiskRewardRatio:

    def test_basic(self):
        result = calculate_risk_reward_ratio(
            Decimal("50000"), Decimal("48000"), Decimal("54000")
        )
        assert result is not None
        assert result.risk_amount == Decimal("2000")
        assert result.reward_amount == Decimal("4000")
        assert result.ratio == Decimal("2")

    def test_no_risk_returns_none(self):
        # support >= current -> risk <= 0
        result = calculate_risk_reward_ratio(
            Decimal("50000"), Decimal("50000"), Decimal("55000")
        )
        assert result is None


class TestCalculateStopTake:

    def test_default_percentages(self):
        pair = calculate_stop_take(Decimal("100000"))
        assert pair.stop_loss == Decimal("97000")   # 100000 * 0.97
        assert pair.take_profit == Decimal("105000")  # 100000 * 1.05

    def test_custom_percentages(self):
        pair = calculate_stop_take(
            Decimal("100000"),
            stop_loss_pct=Decimal("0.05"),
            take_profit_pct=Decimal("0.10"),
        )
        assert pair.stop_loss == Decimal("95000")
        assert pair.take_profit == Decimal("110000")


class TestAdjustForMarketRegime:

    def test_bull_no_reduction(self):
        result = adjust_for_market_regime(Decimal("100"), "bull")
        assert result == Decimal("100")

    def test_sideways_no_reduction(self):
        result = adjust_for_market_regime(Decimal("100"), "sideways")
        assert result == Decimal("100")

    def test_bear_halved(self):
        result = adjust_for_market_regime(Decimal("100"), "bear")
        assert result == Decimal("50")

    def test_crisis_halved(self):
        result = adjust_for_market_regime(Decimal("100"), "crisis")
        assert result == Decimal("50")

    def test_custom_factor(self):
        result = adjust_for_market_regime(
            Decimal("100"), "bear", reduction_factor=Decimal("0.3")
        )
        assert result == Decimal("30.0")
