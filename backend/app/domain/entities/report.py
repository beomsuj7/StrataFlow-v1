"""
Report Domain Entities

P&L 보고서 및 수수료 보고서의 도메인 엔티티.
모든 금액은 Decimal로 처리한다 (float 금지).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from shared.core.exceptions import ValidationError


# ============================================================================
# CONSTANTS
# ============================================================================

KOSDAQ_TAX_RATE = Decimal("0.0023")
"""KOSDAQ 증권거래세 0.23% (보수적 기본값)."""


# ============================================================================
# VALUE OBJECTS
# ============================================================================


@dataclass(frozen=True)
class DateRange:
    """검증된 날짜 범위 Value Object.

    Args:
        start: 시작일 (inclusive, None이면 제한 없음).
        end: 종료일 (inclusive, None이면 제한 없음).
    """

    start: Optional[date] = None
    end: Optional[date] = None

    def __post_init__(self) -> None:
        if self.start is not None and self.end is not None:
            if self.start > self.end:
                raise ValidationError(
                    "시작일이 종료일보다 클 수 없습니다: "
                    f"{self.start.isoformat()} > {self.end.isoformat()}"
                )

    @classmethod
    def from_strings(
        cls,
        start_str: Optional[str] = None,
        end_str: Optional[str] = None,
    ) -> DateRange:
        """YYYY-MM-DD 문자열로부터 DateRange를 생성한다.

        Raises:
            ValidationError: 날짜 형식이 잘못된 경우.
        """
        start_date: Optional[date] = None
        end_date: Optional[date] = None

        if start_str is not None:
            try:
                start_date = datetime.strptime(start_str, "%Y-%m-%d").date()
            except ValueError:
                raise ValidationError(
                    f"잘못된 시작일 형식입니다. YYYY-MM-DD 형식이어야 합니다: {start_str}"
                )

        if end_str is not None:
            try:
                end_date = datetime.strptime(end_str, "%Y-%m-%d").date()
            except ValueError:
                raise ValidationError(
                    f"잘못된 종료일 형식입니다. YYYY-MM-DD 형식이어야 합니다: {end_str}"
                )

        return cls(start=start_date, end=end_date)


# ============================================================================
# DOMAIN ENTITIES
# ============================================================================


@dataclass(frozen=True)
class PnLReportItem:
    """일별 손익 보고서 항목.

    모든 금액은 :class:`Decimal` 타입을 사용한다.

    Attributes:
        trade_date: 거래일.
        realized_pnl: 실현 손익 (매도 - 매수 순 현금흐름).
        unrealized_pnl: 미실현 손익 (보유 포지션 평가).
        trade_count: 일일 체결 건수.
    """

    trade_date: date
    realized_pnl: Decimal = Decimal("0")
    unrealized_pnl: Decimal = Decimal("0")
    trade_count: int = 0

    @property
    def total_pnl(self) -> Decimal:
        """총 손익 = 실현 + 미실현."""
        return self.realized_pnl + self.unrealized_pnl


@dataclass(frozen=True)
class FeeReportItem:
    """월별 수수료 보고서 항목.

    Attributes:
        month: 월 문자열 (YYYY-MM).
        commission: 증권사 위탁 수수료 합계.
        sell_value: 매도 거래대금 합계 (세금 산출 기준).
    """

    month: str
    commission: Decimal = Decimal("0")
    sell_value: Decimal = Decimal("0")

    @property
    def tax(self) -> Decimal:
        """증권거래세 추정 (KOSDAQ 0.23% 기본 적용)."""
        return (self.sell_value * KOSDAQ_TAX_RATE).quantize(Decimal("0.01"))


# ============================================================================
# DOMAIN LOGIC -- UNREALIZED PNL CALCULATION
# ============================================================================


@dataclass(frozen=True)
class OpenPositionData:
    """열린 포지션 스냅샷 (미실현 손익 계산용).

    Attributes:
        current_price: 현재가.
        average_price: 평균 매수가.
        quantity: 보유 수량.
    """

    current_price: Decimal
    average_price: Decimal
    quantity: int

    @property
    def unrealized_pnl(self) -> Decimal:
        """해당 포지션의 미실현 손익."""
        return (self.current_price - self.average_price) * self.quantity


def compute_total_unrealized_pnl(positions: list[OpenPositionData]) -> Decimal:
    """여러 포지션의 미실현 손익 합계를 계산한다."""
    return sum(
        (p.unrealized_pnl for p in positions),
        Decimal("0"),
    )
