"""
Tests for CorrelationRiskRule and VolatilityScalingRule (A6.5).
"""
from datetime import datetime, timezone
from decimal import Decimal

import numpy as np
import pytest

from shared.risk.rules import (
    CorrelationRiskRule,
    VolatilityScalingRule,
    RiskViolationType,
    RiskManager,
    DailyDrawdownRule,
    PositionConcentrationRule,
)
from shared.core.timezone import KST


def _portfolio(equity: float = 10_000_000, positions: dict | None = None):
    return {
        "equity": equity,
        "positions": positions or {},
        "timestamp": datetime.now(KST),
    }


# ---------------------------------------------------------------------------
# CorrelationRiskRule
# ---------------------------------------------------------------------------

class TestCorrelationRiskRule:

    def test_no_violation_when_positions_empty(self):
        rule = CorrelationRiskRule(max_correlation=0.85)
        v = rule.check(_portfolio(), "005930", 100, Decimal("70000"), "BUY")
        assert v is None

    def test_violation_on_high_correlation(self):
        rule = CorrelationRiskRule(max_correlation=0.80, min_observations=5)
        # Create two highly correlated series
        base = list(range(1, 21))
        shifted = [x + 0.1 for x in base]
        rule.set_price_history({"005930": base, "000660": shifted})
        portfolio = _portfolio(positions={"005930": {"market_value": 1_000_000}})

        v = rule.check(portfolio, "000660", 10, Decimal("150000"), "BUY")
        assert v is not None
        assert v.violation_type == RiskViolationType.CORRELATION_RISK
        assert v.current_value > 0.80

    def test_no_violation_on_low_correlation(self):
        rule = CorrelationRiskRule(max_correlation=0.85, min_observations=5)
        np.random.seed(42)
        a = np.random.randn(30).tolist()
        b = np.random.randn(30).tolist()
        rule.set_price_history({"005930": a, "000660": b})
        portfolio = _portfolio(positions={"005930": {"market_value": 1_000_000}})

        v = rule.check(portfolio, "000660", 10, Decimal("150000"), "BUY")
        assert v is None

    def test_skipped_for_sell(self):
        rule = CorrelationRiskRule()
        v = rule.check(_portfolio(), "005930", 100, Decimal("70000"), "SELL")
        assert v is None

    def test_skipped_when_insufficient_data(self):
        rule = CorrelationRiskRule(min_observations=50)
        rule.set_price_history({"005930": [1, 2, 3], "000660": [1, 2, 3]})
        portfolio = _portfolio(positions={"005930": {"market_value": 1_000_000}})
        v = rule.check(portfolio, "000660", 10, Decimal("150000"), "BUY")
        assert v is None


# ---------------------------------------------------------------------------
# VolatilityScalingRule
# ---------------------------------------------------------------------------

class TestVolatilityScalingRule:

    def test_no_violation_low_volatility(self):
        rule = VolatilityScalingRule(
            base_max_position_pct=20.0,
            vol_threshold=0.30,
            high_vol_scale=0.5,
        )
        rule.set_volatility({"005930": 0.15})  # Well below threshold
        portfolio = _portfolio(equity=10_000_000)

        # 10% position => well within 20% limit
        v = rule.check(portfolio, "005930", 100, Decimal("10000"), "BUY")
        assert v is None

    def test_violation_high_volatility_scaled_limit(self):
        rule = VolatilityScalingRule(
            base_max_position_pct=20.0,
            vol_threshold=0.30,
            high_vol_scale=0.5,
        )
        rule.set_volatility({"005930": 0.45})  # Above threshold
        portfolio = _portfolio(equity=10_000_000)

        # 15% position => > 10% (20% * 0.5 = 10% effective limit)
        v = rule.check(portfolio, "005930", 150, Decimal("10000"), "BUY")
        assert v is not None
        assert v.violation_type == RiskViolationType.VOLATILITY_THRESHOLD
        assert v.limit_value == 10.0  # 20 * 0.5

    def test_no_violation_when_vol_unknown(self):
        rule = VolatilityScalingRule()
        # No volatility data -- fail-open
        v = rule.check(_portfolio(), "005930", 999, Decimal("99999"), "BUY")
        assert v is None

    def test_skipped_for_sell(self):
        rule = VolatilityScalingRule()
        rule.set_volatility({"005930": 0.99})
        v = rule.check(_portfolio(), "005930", 100, Decimal("10000"), "SELL")
        assert v is None


# ---------------------------------------------------------------------------
# RiskManager integration
# ---------------------------------------------------------------------------

class TestRiskManagerIntegration:

    def test_multiple_rules_combined(self):
        mgr = RiskManager(strict_mode=True)
        mgr.add_rule(DailyDrawdownRule(max_daily_loss_pct=3.0))
        mgr.add_rule(PositionConcentrationRule(max_position_pct=20.0))
        mgr.add_rule(CorrelationRiskRule(max_correlation=0.85))
        mgr.add_rule(VolatilityScalingRule(base_max_position_pct=20.0))

        portfolio = _portfolio(equity=10_000_000)
        allowed, violations = mgr.can_open_position(
            portfolio, "005930", 10, Decimal("70000"), "BUY"
        )
        # No data injected -> should pass (fail-open for vol/corr)
        assert allowed is True
        assert len(violations) == 0
