"""
Cycle 64 -- Sortino RMS downside deviation
       + Kelly position sizing for all-winner strategies
"""

import math
from decimal import Decimal
import pytest

from shared.core.math.risk import sortino_ratio
from tradingbot.app.services.position_sizing import (
    TradingStatistics,
    KellyCriterionCalculator,
    KellyConfig,
    KellyMode,
)


# ------------------------------------------------------------
#  Defect #3: Sortino ratio RMS downside deviation
# ------------------------------------------------------------


class TestSortinoRMS:
    """Sortino denominator should be sqrt(mean(min(r-target,0)^2)) over ALL returns."""

    def test_all_positive_returns_infinite(self):
        """모든 수익률 양수 -> 하방 편차 0 -> Sortino = inf."""
        returns = [0.01, 0.02, 0.015, 0.008, 0.012]
        result = sortino_ratio(returns)
        assert result == float("inf")

    def test_mixed_returns_finite(self):
        """음양 혼합 -> 유한한 Sortino."""
        returns = [0.01, -0.005, 0.02, -0.01, 0.015]
        result = sortino_ratio(returns)
        assert math.isfinite(result)
        assert result > 0  # positive mean -> positive Sortino

    def test_rms_larger_than_stdev_of_negatives(self):
        """
        정확한 RMS 하방 편차 > stdev(negatives only)이 되어야 함.
        OLD CODE: stdev of [-0.01, -0.02] = 0.00707...
        NEW CODE: sqrt(mean([0, 0.0001, 0, 0.0004, 0])) = sqrt(0.0001) = 0.01
        RMS includes zeros from positive returns -> denominator is different.
        """
        returns = [0.01, -0.01, 0.02, -0.02, 0.015]
        # Manual: squared = [0, 0.0001, 0, 0.0004, 0] = sum 0.0005
        # mean = 0.0001, sqrt = 0.01
        # Old stdev of [-0.01, -0.02] = 0.00707 (smaller -> overstated Sortino)
        result = sortino_ratio(returns, risk_free_rate=0.0, periods_per_year=1)
        expected_mean = sum(returns) / len(returns)  # 0.005
        expected_dd = 0.01
        expected = expected_mean / expected_dd
        assert abs(result - expected) < 0.001

    def test_with_risk_free_rate(self):
        """target = rfr/periods -> 양수 수익률도 target 미만이면 downside."""
        # rfr = 5.04 annually, periods = 252 -> per-period target = 0.02
        # returns all at 0.01 -> below target -> all are downside
        returns = [0.01, 0.01, 0.01, 0.01]
        result = sortino_ratio(returns, risk_free_rate=5.04, periods_per_year=252)
        assert math.isfinite(result)
        assert result < 0  # mean 0.01 < per-period target 0.02 -> negative excess

    def test_empty_returns(self):
        assert sortino_ratio([]) == 0.0

    def test_single_negative_return(self):
        result = sortino_ratio([-0.05])
        assert math.isfinite(result)


# ------------------------------------------------------------
#  Defect #4: Kelly position sizing for all-winner strategies
# ------------------------------------------------------------


class TestKellyAllWinners:
    """100% 승률 전략에 대해 Kelly가 0이 아닌 적절한 값을 반환해야 함."""

    def test_profit_factor_inf_all_winners(self):
        stats = TradingStatistics(
            total_trades=50,
            winning_trades=50,
            losing_trades=0,
            total_profit=Decimal("1000000"),
            total_loss=Decimal("0"),
        )
        assert stats.profit_factor == float("inf")

    def test_risk_reward_ratio_inf_all_winners(self):
        stats = TradingStatistics(
            total_trades=50,
            winning_trades=50,
            losing_trades=0,
            total_profit=Decimal("1000000"),
            total_loss=Decimal("0"),
        )
        assert stats.risk_reward_ratio == float("inf")

    def test_profit_factor_zero_no_trades(self):
        """수익.손실 모두 0이면 0.0."""
        stats = TradingStatistics(
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            total_profit=Decimal("0"),
            total_loss=Decimal("0"),
        )
        assert stats.profit_factor == 0.0

    def test_risk_reward_ratio_zero_no_trades(self):
        stats = TradingStatistics(
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            total_profit=Decimal("0"),
            total_loss=Decimal("0"),
        )
        assert stats.risk_reward_ratio == 0.0

    def test_kelly_fraction_inf_rr(self):
        """risk_reward_ratio=inf -> kelly_fraction = p (승률)."""
        calc = KellyCriterionCalculator()
        # 80% win rate, inf RR -> kelly = 0.8
        fraction = calc.calculate_kelly_fraction(80.0, float("inf"))
        assert abs(fraction - 0.8) < 0.001

    def test_kelly_fraction_100pct_win_inf_rr(self):
        """100% win, inf RR -> kelly = 1.0."""
        calc = KellyCriterionCalculator()
        fraction = calc.calculate_kelly_fraction(100.0, float("inf"))
        assert abs(fraction - 1.0) < 0.001

    def test_kelly_position_size_all_winners(self):
        """all-winner -> max_position_size 할당 (min이 아님)."""
        config = KellyConfig(
            mode=KellyMode.HALF,
            min_position_size=0.01,
            max_position_size=0.25,
            min_trades_required=10,
        )
        calc = KellyCriterionCalculator(config=config)
        stats = TradingStatistics(
            total_trades=50,
            winning_trades=50,
            losing_trades=0,
            total_profit=Decimal("1000000"),
            total_loss=Decimal("0"),
        )
        result = calc.calculate_position_size(stats, Decimal("10000000"))
        # kelly_fraction should be 1.0 (100% win, inf RR)
        # Half-Kelly -> 0.5 -> clamped to max 0.25
        assert result.kelly_fraction == 1.0
        assert result.actual_size == config.max_position_size

    def test_normal_stats_unchanged(self):
        """일반 통계는 기존과 동일하게 작동."""
        stats = TradingStatistics(
            total_trades=100,
            winning_trades=60,
            losing_trades=40,
            total_profit=Decimal("600000"),
            total_loss=Decimal("-400000"),
        )
        assert abs(stats.profit_factor - 1.5) < 0.01
        # average_win = 600000/60 = 10000, average_loss = 400000/40 = 10000
        assert abs(stats.risk_reward_ratio - 1.0) < 0.01
