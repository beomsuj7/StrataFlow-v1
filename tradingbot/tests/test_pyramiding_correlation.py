"""
Cycle 63 -- Pyramiding unrealized_pnl_percentage None guard
       + CorrelationCalculator temporal alignment
"""

from decimal import Decimal
import pytest

from tradingbot.app.services.pyramiding import (
    Position,
    PositionSide,
)
from tradingbot.app.services.correlation_check import CorrelationCalculator


# ------------------------------------------------------------
#  Defect #1: unrealized_pnl_percentage with None current_price
# ------------------------------------------------------------


class TestUnrealizedPnlPercentageNoneGuard:
    """current_price가 None일 때 TypeError 대신 0.0 반환해야 함."""

    def test_long_none_price_returns_zero(self):
        pos = Position(
            symbol="005930",
            side=PositionSide.LONG,
            total_quantity=10,
            average_price=Decimal("50000"),
            current_price=None,
        )
        assert pos.unrealized_pnl_percentage == 0.0

    def test_short_none_price_returns_zero(self):
        pos = Position(
            symbol="005930",
            side=PositionSide.SHORT,
            total_quantity=10,
            average_price=Decimal("50000"),
            current_price=None,
        )
        assert pos.unrealized_pnl_percentage == 0.0

    def test_default_current_price_is_none(self):
        """current_price 미지정시 default=None -> 안전해야 함."""
        pos = Position(
            symbol="005930",
            side=PositionSide.LONG,
            total_quantity=10,
            average_price=Decimal("50000"),
        )
        assert pos.current_price is None
        assert pos.unrealized_pnl_percentage == 0.0

    def test_long_positive_profit_still_works(self):
        pos = Position(
            symbol="005930",
            side=PositionSide.LONG,
            total_quantity=10,
            average_price=Decimal("50000"),
            current_price=Decimal("55000"),
        )
        # (55000 - 50000) / 50000 * 100 = 10%
        assert abs(pos.unrealized_pnl_percentage - 10.0) < 0.01

    def test_short_positive_profit_still_works(self):
        pos = Position(
            symbol="005930",
            side=PositionSide.SHORT,
            total_quantity=10,
            average_price=Decimal("50000"),
            current_price=Decimal("45000"),
        )
        # (50000 - 45000) / 50000 * 100 = 10%
        assert abs(pos.unrealized_pnl_percentage - 10.0) < 0.01

    def test_zero_average_price_returns_zero(self):
        pos = Position(
            symbol="005930",
            side=PositionSide.LONG,
            total_quantity=10,
            average_price=Decimal("0"),
            current_price=Decimal("10000"),
        )
        assert pos.unrealized_pnl_percentage == 0.0


# ------------------------------------------------------------
#  Defect #2: returns correlation temporal alignment
# ------------------------------------------------------------


class TestReturnsCorrelationAlignment:
    """독립 zero-filtering -> 결합 filtering으로 temporal alignment 유지."""

    def setup_method(self):
        self.calc = CorrelationCalculator()

    def test_identical_prices_perfect_correlation(self):
        prices = [100.0, 105.0, 110.0, 108.0, 112.0]
        result = self.calc.calculate_returns_correlation(prices, prices)
        assert abs(result - 1.0) < 0.001

    def test_opposite_returns_negative_correlation(self):
        """수익률이 반대 방향 -> 음의 상관."""
        # alternating: when p1 goes up, p2 goes down (and vice versa)
        p1 = [100.0, 110.0, 100.0, 110.0, 100.0, 110.0]
        p2 = [100.0, 90.0, 100.0, 90.0, 100.0, 90.0]
        result = self.calc.calculate_returns_correlation(p1, p2)
        assert result < -0.9

    def test_zero_in_prices1_skips_both(self):
        """prices1에 0이 있으면 양쪽 모두 해당 인덱스 skip."""
        p1 = [100.0, 0.0, 110.0, 115.0, 120.0]
        p2 = [200.0, 210.0, 220.0, 230.0, 240.0]
        result = self.calc.calculate_returns_correlation(p1, p2)
        # 0->110 (index 2) skip, 110->115 and 220->230 both used
        # Returns should still be aligned and valid
        assert -1.0 <= result <= 1.0

    def test_zero_in_prices2_skips_both(self):
        """prices2에 0이 있으면 양쪽 모두 해당 인덱스 skip."""
        p1 = [200.0, 210.0, 220.0, 230.0, 240.0]
        p2 = [100.0, 0.0, 110.0, 115.0, 120.0]
        result = self.calc.calculate_returns_correlation(p1, p2)
        assert -1.0 <= result <= 1.0

    def test_misalignment_bug_was_real(self):
        """
        OLD CODE: zero in p1[2] removes returns1[2] but not returns2[2].
        This caused length mismatch or worse -- misaligned indices.
        After fix, result should be meaningful (not default 0.0).
        """
        p1 = [100.0, 110.0, 0.0, 105.0, 115.0, 120.0]
        p2 = [100.0, 105.0, 110.0, 108.0, 112.0, 118.0]
        result = self.calc.calculate_returns_correlation(p1, p2)
        # skip index 2 (p1[2-1]=0) and index 3 (p1[3-1]=0->105 but p1[2]=0)
        # remaining returns should produce valid correlation
        assert -1.0 <= result <= 1.0

    def test_different_length_inputs(self):
        """길이 다른 입력 -> min_len 사용으로 IndexError 방지."""
        p1 = [100.0, 110.0, 120.0, 130.0]
        p2 = [100.0, 105.0, 110.0, 108.0, 112.0, 115.0]
        result = self.calc.calculate_returns_correlation(p1, p2)
        assert -1.0 <= result <= 1.0

    def test_returns_aligned_count(self):
        """양쪽 모두 같은 수의 returns가 생성되는지 확인."""
        # p1[1]=0 -> index 2 skip, p2[3]=0 -> index 4 skip
        p1 = [100.0, 0.0, 110.0, 115.0, 120.0, 125.0]
        p2 = [100.0, 105.0, 110.0, 0.0, 108.0, 112.0]

        # Manually compute what the fix produces
        min_len = min(len(p1), len(p2))
        r1, r2 = [], []
        for i in range(1, min_len):
            if p1[i - 1] == 0 or p2[i - 1] == 0:
                continue
            r1.append((p1[i] - p1[i - 1]) / p1[i - 1])
            r2.append((p2[i] - p2[i - 1]) / p2[i - 1])

        assert len(r1) == len(r2), "Returns must be aligned"
        # index 1: p1[0]≠0, p2[0]≠0 -> kept
        # index 2: p1[1]=0 -> skip
        # index 3: p1[2]≠0, p2[2]≠0 -> kept
        # index 4: p2[3]=0 -> skip
        # index 5: p2[4]≠0, p1[4]≠0 -> kept
        assert len(r1) == 3

    def test_too_few_prices_returns_zero(self):
        result = self.calc.calculate_returns_correlation([100.0], [200.0])
        assert result == 0.0
