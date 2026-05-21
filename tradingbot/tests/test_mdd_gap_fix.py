"""
Cycle 66 -- MDD all-time drawdown history preservation
       + GapDetector previous_close==0 ZeroDivisionError guard
"""

from datetime import datetime, timezone
from decimal import Decimal
import pytest

from tradingbot.app.services.mdd_protection import DrawdownTracker
from tradingbot.app.services.gap_correction import GapDetector, GapType
from shared.core.timezone import KST


# ------------------------------------------------------------
#  Defect #7: MDD history lost on new peak
# ------------------------------------------------------------


class TestMDDAllTimeHistory:
    """calculate_max_drawdown()가 신고점 갱신 후에도 역대 MDD 기억."""

    def _ts(self, minute: int = 0) -> datetime:
        return datetime(2026, 1, 1, 12, minute, tzinfo=KST)

    def test_mdd_survives_new_peak(self):
        """100->80 (20% MDD) -> 110 (new peak) -> max_drawdown still 20%."""
        tracker = DrawdownTracker(Decimal("100"))
        tracker.update_balance(Decimal("80"), self._ts(1))   # 20% DD
        tracker.update_balance(Decimal("110"), self._ts(2))  # new peak
        tracker.update_balance(Decimal("105"), self._ts(3))  # small DD

        mdd = tracker.calculate_max_drawdown()
        assert mdd >= 20.0, f"MDD should be >= 20%, got {mdd}"

    def test_mdd_updates_to_worse_drawdown(self):
        """100->90 (10%) -> 120 (new peak) -> 80 (33.3%) -> MDD=33.3%."""
        tracker = DrawdownTracker(Decimal("100"))
        tracker.update_balance(Decimal("90"), self._ts(1))   # 10% DD
        tracker.update_balance(Decimal("120"), self._ts(2))  # new peak
        tracker.update_balance(Decimal("80"), self._ts(3))   # 33.3% DD

        mdd = tracker.calculate_max_drawdown()
        assert mdd >= 33.0, f"MDD should be >= 33%, got {mdd}"

    def test_mdd_first_period_only(self):
        """단일 하락 기간만 -> MDD = current DD."""
        tracker = DrawdownTracker(Decimal("1000"))
        tracker.update_balance(Decimal("850"), self._ts(1))  # 15% DD
        assert abs(tracker.calculate_max_drawdown() - 15.0) < 0.1

    def test_mdd_no_drawdown(self):
        """계속 상승 -> MDD = 0."""
        tracker = DrawdownTracker(Decimal("100"))
        tracker.update_balance(Decimal("110"), self._ts(1))
        tracker.update_balance(Decimal("120"), self._ts(2))
        assert tracker.calculate_max_drawdown() == 0.0

    def test_current_drawdown_reflects_current_period(self):
        """calculate_current_drawdown은 현재 피크 기준."""
        tracker = DrawdownTracker(Decimal("100"))
        tracker.update_balance(Decimal("80"), self._ts(1))    # 20% DD
        tracker.update_balance(Decimal("110"), self._ts(2))   # new peak
        tracker.update_balance(Decimal("105"), self._ts(3))   # ~4.5% DD

        current = tracker.calculate_current_drawdown()
        assert current < 10.0  # current is small
        assert tracker.calculate_max_drawdown() >= 20.0  # all-time is big


# ------------------------------------------------------------
#  Defect #8: GapDetector ZeroDivisionError on previous_close==0
# ------------------------------------------------------------


class TestGapDetectorZeroClose:
    """previous_close=0일 때 ZeroDivisionError 방지."""

    def _ts(self) -> datetime:
        return datetime(2026, 1, 1, 9, 0, tzinfo=KST)

    def test_previous_close_zero_no_crash(self):
        """previous_close=0 -> NO_GAP, ZeroDivisionError 안남."""
        detector = GapDetector()
        result = detector.detect_gap("005930", 0.0, 50000.0, self._ts())
        assert result is not None
        assert result.gap_type == GapType.NO_GAP
        assert result.gap_percentage == 0.0

    def test_both_zero_no_crash(self):
        """둘 다 0 -> NO_GAP."""
        detector = GapDetector()
        result = detector.detect_gap("005930", 0.0, 0.0, self._ts())
        assert result is not None
        assert result.gap_type == GapType.NO_GAP

    def test_normal_gap_up_still_works(self):
        """일반 갭 상승 정상 작동."""
        detector = GapDetector(gap_threshold_percentage=0.5)
        result = detector.detect_gap("005930", 50000.0, 51000.0, self._ts())
        assert result is not None
        assert result.gap_type == GapType.GAP_UP
        assert abs(result.gap_percentage - 2.0) < 0.01

    def test_normal_gap_down_still_works(self):
        """일반 갭 하락 정상 작동."""
        detector = GapDetector(gap_threshold_percentage=0.5)
        result = detector.detect_gap("005930", 50000.0, 49000.0, self._ts())
        assert result is not None
        assert result.gap_type == GapType.GAP_DOWN
        assert abs(result.gap_percentage - 2.0) < 0.01
