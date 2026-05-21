"""
Report Domain Entity Tests

DateRange, PnLReportItem, FeeReportItem, OpenPositionData 및
compute_total_unrealized_pnl 의 비즈니스 규칙을 검증한다.
"""
from datetime import date
from decimal import Decimal

import pytest

from app.domain.entities.report import (
    KOSDAQ_TAX_RATE,
    DateRange,
    FeeReportItem,
    OpenPositionData,
    PnLReportItem,
    compute_total_unrealized_pnl,
)
from shared.core.exceptions import ValidationError


# ============================================================================
# DateRange
# ============================================================================


class TestDateRange:
    """DateRange Value Object 테스트."""

    def test_create_no_bounds(self):
        dr = DateRange()
        assert dr.start is None
        assert dr.end is None

    def test_create_with_start_only(self):
        d = date(2025, 1, 1)
        dr = DateRange(start=d)
        assert dr.start == d
        assert dr.end is None

    def test_create_with_both(self):
        dr = DateRange(start=date(2025, 1, 1), end=date(2025, 12, 31))
        assert dr.start == date(2025, 1, 1)
        assert dr.end == date(2025, 12, 31)

    def test_start_after_end_raises(self):
        with pytest.raises(ValidationError, match="시작일"):
            DateRange(start=date(2025, 12, 31), end=date(2025, 1, 1))

    def test_same_day_ok(self):
        dr = DateRange(start=date(2025, 6, 15), end=date(2025, 6, 15))
        assert dr.start == dr.end


class TestDateRangeFromStrings:
    """DateRange.from_strings() 팩토리 테스트."""

    def test_both_none(self):
        dr = DateRange.from_strings()
        assert dr.start is None and dr.end is None

    def test_valid_strings(self):
        dr = DateRange.from_strings("2025-01-01", "2025-06-30")
        assert dr.start == date(2025, 1, 1)
        assert dr.end == date(2025, 6, 30)

    def test_invalid_start_format(self):
        with pytest.raises(ValidationError, match="시작일"):
            DateRange.from_strings("01-01-2025")

    def test_invalid_end_format(self):
        with pytest.raises(ValidationError, match="종료일"):
            DateRange.from_strings(None, "not-a-date")

    def test_start_after_end_raises(self):
        with pytest.raises(ValidationError, match="시작일"):
            DateRange.from_strings("2025-12-31", "2025-01-01")


# ============================================================================
# PnLReportItem
# ============================================================================


class TestPnLReportItem:
    """PnLReportItem 도메인 엔티티 테스트."""

    def test_default_values(self):
        item = PnLReportItem(trade_date=date(2025, 6, 1))
        assert item.realized_pnl == Decimal("0")
        assert item.unrealized_pnl == Decimal("0")
        assert item.trade_count == 0

    def test_total_pnl(self):
        item = PnLReportItem(
            trade_date=date(2025, 6, 1),
            realized_pnl=Decimal("1000"),
            unrealized_pnl=Decimal("-200"),
        )
        assert item.total_pnl == Decimal("800")

    def test_total_pnl_negative(self):
        item = PnLReportItem(
            trade_date=date(2025, 6, 1),
            realized_pnl=Decimal("-500"),
            unrealized_pnl=Decimal("-300"),
        )
        assert item.total_pnl == Decimal("-800")

    def test_frozen(self):
        item = PnLReportItem(trade_date=date(2025, 6, 1))
        with pytest.raises(AttributeError):
            item.realized_pnl = Decimal("100")  # type: ignore[misc]


# ============================================================================
# FeeReportItem
# ============================================================================


class TestFeeReportItem:
    """FeeReportItem 도메인 엔티티 테스트."""

    def test_default_values(self):
        item = FeeReportItem(month="2025-06")
        assert item.commission == Decimal("0")
        assert item.sell_value == Decimal("0")
        assert item.tax == Decimal("0.00")

    def test_tax_calculation(self):
        item = FeeReportItem(
            month="2025-06",
            commission=Decimal("10000"),
            sell_value=Decimal("1000000"),
        )
        expected_tax = (Decimal("1000000") * KOSDAQ_TAX_RATE).quantize(
            Decimal("0.01")
        )
        assert item.tax == expected_tax
        assert item.tax == Decimal("2300.00")

    def test_tax_zero_sell(self):
        item = FeeReportItem(
            month="2025-06",
            commission=Decimal("500"),
            sell_value=Decimal("0"),
        )
        assert item.tax == Decimal("0.00")

    def test_tax_precision(self):
        """매도금액이 소수점을 만들 때도 2자리로 정확히 내림."""
        item = FeeReportItem(
            month="2025-06",
            sell_value=Decimal("123456"),  # 123456 * 0.0023 = 283.9488
        )
        assert item.tax == Decimal("283.95")

    def test_frozen(self):
        item = FeeReportItem(month="2025-06")
        with pytest.raises(AttributeError):
            item.commission = Decimal("100")  # type: ignore[misc]


# ============================================================================
# OpenPositionData
# ============================================================================


class TestOpenPositionData:
    """OpenPositionData Value Object 테스트."""

    def test_unrealized_pnl_profit(self):
        pos = OpenPositionData(
            current_price=Decimal("55000"),
            average_price=Decimal("50000"),
            quantity=10,
        )
        assert pos.unrealized_pnl == Decimal("50000")

    def test_unrealized_pnl_loss(self):
        pos = OpenPositionData(
            current_price=Decimal("48000"),
            average_price=Decimal("50000"),
            quantity=10,
        )
        assert pos.unrealized_pnl == Decimal("-20000")

    def test_unrealized_pnl_zero(self):
        pos = OpenPositionData(
            current_price=Decimal("50000"),
            average_price=Decimal("50000"),
            quantity=5,
        )
        assert pos.unrealized_pnl == Decimal("0")

    def test_frozen(self):
        pos = OpenPositionData(
            current_price=Decimal("100"),
            average_price=Decimal("100"),
            quantity=1,
        )
        with pytest.raises(AttributeError):
            pos.quantity = 10  # type: ignore[misc]


# ============================================================================
# compute_total_unrealized_pnl
# ============================================================================


class TestComputeTotalUnrealizedPnl:
    """compute_total_unrealized_pnl() 헬퍼 함수 테스트."""

    def test_empty(self):
        assert compute_total_unrealized_pnl([]) == Decimal("0")

    def test_single(self):
        pos = OpenPositionData(
            current_price=Decimal("55000"),
            average_price=Decimal("50000"),
            quantity=10,
        )
        assert compute_total_unrealized_pnl([pos]) == Decimal("50000")

    def test_multiple(self):
        p1 = OpenPositionData(
            current_price=Decimal("55000"),
            average_price=Decimal("50000"),
            quantity=10,
        )  # +50000
        p2 = OpenPositionData(
            current_price=Decimal("9000"),
            average_price=Decimal("10000"),
            quantity=20,
        )  # -20000
        assert compute_total_unrealized_pnl([p1, p2]) == Decimal("30000")

    def test_all_break_even(self):
        positions = [
            OpenPositionData(
                current_price=Decimal("100"),
                average_price=Decimal("100"),
                quantity=i + 1,
            )
            for i in range(5)
        ]
        assert compute_total_unrealized_pnl(positions) == Decimal("0")
