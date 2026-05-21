"""
Report Application Service

보고서 관련 비즈니스 워크플로우를 조율한다.
도메인 엔티티의 비즈니스 로직을 활용하여 데이터를 조합/변환한다.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Optional

from shared.core.exceptions import ValidationError
from shared.core.logger import get_logger

from app.domain.entities.report import (
    DateRange,
    FeeReportItem,
    PnLReportItem,
    compute_total_unrealized_pnl,
)
from app.domain.repositories.report_repository import IReportRepository

logger = get_logger(__name__)


class ReportService:
    """보고서 애플리케이션 서비스.

    Args:
        repository: IReportRepository 구현체 (DI로 주입).
    """

    def __init__(self, repository: IReportRepository) -> None:
        self._repo = repository

    # ------------------------------------------------------------------
    # P&L Report
    # ------------------------------------------------------------------

    async def get_pnl_report(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> list[PnLReportItem]:
        """일별 손익 보고서를 생성한다.

        마지막 날짜 항목에 미실현 손익이 합산된다.
        데이터가 없으면 오늘 날짜의 빈 항목을 반환한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 필터 (None이면 전체).
            start_date: 시작일 YYYY-MM-DD 문자열.
            end_date: 종료일 YYYY-MM-DD 문자열.

        Returns:
            날짜별 PnLReportItem 목록.

        Raises:
            ValidationError: 날짜 형식이 잘못된 경우.
        """
        date_range = DateRange.from_strings(start_date, end_date)

        if account_id is not None:
            _validate_account_id(account_id)

        # 1) 일별 실현 손익 조회
        items = await self._repo.get_daily_pnl(
            user_id,
            account_id=account_id,
            start_date=date_range.start,
            end_date=date_range.end,
        )

        # 2) 미실현 손익 계산 (열린 포지션)
        positions = await self._repo.get_open_positions(
            user_id, account_id=account_id,
        )
        total_unrealized = compute_total_unrealized_pnl(positions)

        # 3) 마지막 항목에 미실현 손익 부착
        if items and total_unrealized != Decimal("0"):
            last = items[-1]
            items = items[:-1] + [
                replace(last, unrealized_pnl=total_unrealized),
            ]

        # 4) 데이터 없으면 빈 항목 반환
        if not items:
            items = [
                PnLReportItem(trade_date=date.today()),
            ]

        return items

    # ------------------------------------------------------------------
    # Fee Report
    # ------------------------------------------------------------------

    async def get_fee_report(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> list[FeeReportItem]:
        """월별 수수료 보고서를 생성한다.

        데이터가 없으면 현재 월의 빈 항목을 반환한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 필터.
            start_date: 시작일 YYYY-MM-DD 문자열.
            end_date: 종료일 YYYY-MM-DD 문자열.

        Returns:
            월별 FeeReportItem 목록.

        Raises:
            ValidationError: 날짜 형식이 잘못된 경우.
        """
        date_range = DateRange.from_strings(start_date, end_date)

        if account_id is not None:
            _validate_account_id(account_id)

        items = await self._repo.get_monthly_fees(
            user_id,
            account_id=account_id,
            start_date=date_range.start,
            end_date=date_range.end,
        )

        if not items:
            current_month = date.today().strftime("%Y-%m")
            items = [FeeReportItem(month=current_month)]

        return items


# ============================================================================
# HELPERS
# ============================================================================


def _validate_account_id(account_id: int) -> None:
    """계좌 ID가 양의 정수인지 검증한다."""
    if account_id <= 0:
        raise ValidationError(f"잘못된 계좌 ID: {account_id}")


# ======================================================================
# KIS Broker-side Report Data
# ======================================================================

async def fetch_kis_period_profit(
    start_date: str = "",
    end_date: str = "",
) -> list[dict]:
    """Fetch KIS period profit/loss report (inquire_period_profit).

    Args:
        start_date / end_date: YYYYMMDD strings.
    """
    import asyncio
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await asyncio.to_thread(
            dsf.inquire_period_profit,
            stdt=start_date,
            eddt=end_date,
        )
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")
    except Exception as exc:
        logger.warning("KIS inquire_period_profit failed: %s", exc)
    return []


async def fetch_kis_balance_with_pnl() -> list[dict]:
    """Fetch KIS balance with realized P&L (inquire_balance_rlz_pl)."""
    import asyncio
    try:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await asyncio.to_thread(dsf.inquire_balance_rlz_pl)
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")
    except Exception as exc:
        logger.warning("KIS inquire_balance_rlz_pl failed: %s", exc)
    return []
