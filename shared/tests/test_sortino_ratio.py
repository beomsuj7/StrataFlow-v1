"""
Tests for Sortino Ratio calculation in PerformanceAnalyzer.

Verifies the corrected downside deviation formula:
  DD = sqrt(mean(min(r_i − target, 0)²))  over ALL data points

The old code returned 0.0 for all-positive strategies (P0 bug).
"""
import math
import statistics
import pytest
from decimal import Decimal

from shared.backtesting.performance import PerformanceAnalyzer


def _make_analyzer() -> PerformanceAnalyzer:
    """Create a bare PerformanceAnalyzer for unit testing _calculate_sortino_ratio."""
    return PerformanceAnalyzer(initial_capital=Decimal("10000000"))


class TestSortinoRatio:
    """Verify Sortino ratio calculation matches the standard formula."""

    def test_all_positive_returns_is_infinite(self):
        """All-positive daily returns -> no downside -> Sortino = inf."""
        pa = _make_analyzer()
        returns = [0.01, 0.005, 0.008, 0.003, 0.012, 0.002, 0.007]
        result = pa._calculate_sortino_ratio(returns)
        assert math.isinf(result) and result > 0, (
            f"All-positive returns should give inf Sortino, got {result}"
        )

    def test_all_positive_was_not_zero(self):
        """Regression: old code returned 0.0 for profitable strategies."""
        pa = _make_analyzer()
        returns = [0.01, 0.005, 0.003]
        result = pa._calculate_sortino_ratio(returns)
        assert result != 0.0, "All-positive returns must NOT yield 0.0 Sortino"

    def test_all_negative_returns_is_negative(self):
        """All-negative returns -> negative excess return / positive DD -> negative Sortino."""
        pa = _make_analyzer()
        returns = [-0.01, -0.005, -0.008, -0.003, -0.012]
        result = pa._calculate_sortino_ratio(returns)
        assert result < 0, f"All-negative returns should give negative Sortino, got {result}"

    def test_mixed_returns_is_positive_for_winning_strategy(self):
        """Strategy with positive mean return has positive Sortino."""
        pa = _make_analyzer()
        # 7 up days, 3 down days -- net positive
        returns = [0.02, 0.01, -0.005, 0.015, -0.003, 0.008, 0.012, -0.002, 0.006, 0.004]
        avg = statistics.mean(returns)
        assert avg > 0, "Sanity: test data must have positive mean"
        result = pa._calculate_sortino_ratio(returns)
        assert result > 0, f"Positive-mean strategy should have positive Sortino, got {result}"

    def test_single_return_gives_zero(self):
        """Less than 2 returns -> 0.0 (insufficient data)."""
        pa = _make_analyzer()
        assert pa._calculate_sortino_ratio([0.01]) == 0.0
        assert pa._calculate_sortino_ratio([]) == 0.0

    def test_formula_correctness_with_known_values(self):
        """Hand-computed Sortino for a simple case matches formula."""
        pa = _make_analyzer()
        # 4 days: +1%, -1%, +1%, -1%  -> mean = 0, target = 0
        returns = [0.01, -0.01, 0.01, -0.01]
        avg = statistics.mean(returns)  # = 0.0
        target = 0.0

        # Downside deviations: [0, -0.01, 0, -0.01]
        # Squared: [0, 0.0001, 0, 0.0001]
        # Mean squared: 0.00005
        # DD = sqrt(0.00005) ≈ 0.007071
        expected_dd = (0.00005) ** 0.5
        expected_sortino = (avg - target) / expected_dd * (252 ** 0.5)
        # avg = target = 0, so sortino = 0.0

        result = pa._calculate_sortino_ratio(returns)
        assert abs(result - expected_sortino) < 1e-6, (
            f"Expected sortino={expected_sortino:.6f}, got {result:.6f}"
        )

    def test_asymmetric_downside_is_larger_impact(self):
        """Strategy with one big loss and many small gains -> moderate Sortino."""
        pa = _make_analyzer()
        # 9 gains of 0.1% each, 1 loss of -5%
        returns = [0.001] * 9 + [-0.05]
        avg = statistics.mean(returns)
        result = pa._calculate_sortino_ratio(returns)
        # avg ~ (0.009 - 0.05) / 10 = -0.0041 -> negative mean -> negative Sortino
        assert result < 0, f"Fat-tail loss should yield negative Sortino, got {result}"

    def test_with_nonzero_risk_free_rate(self):
        """Sortino with risk_free_rate > 0 shifts the target."""
        pa = _make_analyzer()
        # All returns = 0.001 (0.1% daily), risk_free = 10% annual (≈ 0.04% daily)
        returns = [0.001] * 20
        rfr = 0.10  # 10% annual
        target = rfr / 252  # ~0.000397

        result = pa._calculate_sortino_ratio(returns, risk_free_rate=rfr)
        # All returns exceed target -> no downside -> inf
        assert math.isinf(result) and result > 0

    def test_returns_at_exactly_target_gives_zero(self):
        """If all returns = target exactly, DD = 0, excess = 0 -> Sortino = 0."""
        pa = _make_analyzer()
        target_daily = 0.05 / 252  # 5% annual
        returns = [target_daily] * 10
        result = pa._calculate_sortino_ratio(returns, risk_free_rate=0.05)
        assert result == 0.0, f"Zero excess return + zero DD -> 0.0, got {result}"

    def test_sortino_greater_than_sharpe_for_skewed_returns(self):
        """For positively skewed returns, Sortino > Sharpe."""
        pa = _make_analyzer()
        # Many small gains, one moderate loss
        returns = [0.005] * 15 + [-0.01] * 5
        sortino = pa._calculate_sortino_ratio(returns)
        sharpe = pa._calculate_sharpe_ratio(returns)
        assert sortino > sharpe, (
            f"Positively-skewed: Sortino ({sortino:.4f}) should exceed Sharpe ({sharpe:.4f})"
        )
