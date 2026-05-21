"""
Report Application Service Tests

ReportService의 비즈니스 워크플로우를 In-Memory 목 리포지토리로 검증한다.
"""
from datetime import date
from decimal import Decimal
from typing import Dict, List, Optional

import pytest

from app.domain.entities.report import (
    FeeReportItem,
    OpenPositionData,
    PnLReportItem,
)
from app.domain.repositories.report_repository import IReportRepository
from app.application.services.report_service import ReportService
from shared.core.exceptions import ValidationError


# ============================================================================
# IN-MEMORY MOCK REPOSITORY
# ============================================================================


class InMemoryReportRepository:
    """테스트용 In-Memory 리포지토리."""

    def __init__(self) -> None:
        self.daily_pnl: List[PnLReportItem] = []
        self.open_positions: List[OpenPositionData] = []
        self.monthly_fees: List[FeeReportItem] = []

    async def get_daily_pnl(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> List[PnLReportItem]:
        return list(self.daily_pnl)

    async def get_open_positions(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
    ) -> List[OpenPositionData]:
        return list(self.open_positions)

    async def get_monthly_fees(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> List[FeeReportItem]:
        return list(self.monthly_fees)


# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def repo() -> InMemoryReportRepository:
    return InMemoryReportRepository()


@pytest.fixture
def service(repo: InMemoryReportRepository) -> ReportService:
    return ReportService(repo)


# ============================================================================
# get_pnl_report
# ============================================================================


class TestGetPnlReport:
    """get_pnl_report 테스트."""

    @pytest.mark.asyncio
    async def test_empty_returns_today(self, service: ReportService):
        """데이터가 없으면 오늘 날짜의 빈 항목을 반환."""
        result = await service.get_pnl_report(user_id=1)
        assert len(result) == 1
        assert result[0].trade_date == date.today()
        assert result[0].realized_pnl == Decimal("0")
        assert result[0].unrealized_pnl == Decimal("0")

    @pytest.mark.asyncio
    async def test_returns_daily_items(
        self, repo: InMemoryReportRepository, service: ReportService,
    ):
        repo.daily_pnl = [
            PnLReportItem(
                trade_date=date(2025, 6, 1),
                realized_pnl=Decimal("10000"),
                trade_count=5,
            ),
            PnLReportItem(
                trade_date=date(2025, 6, 2),
                realized_pnl=Decimal("-5000"),
                trade_count=3,
            ),
        ]
        result = await service.get_pnl_report(user_id=1)
        assert len(result) == 2
        assert result[0].realized_pnl == Decimal("10000")
        assert result[1].realized_pnl == Decimal("-5000")

    @pytest.mark.asyncio
    async def test_unrealized_pnl_on_last_item(
        self, repo: InMemoryReportRepository, service: ReportService,
    ):
        """미실현 손익이 마지막 항목에만 부착된다."""
        repo.daily_pnl = [
            PnLReportItem(
                trade_date=date(2025, 6, 1),
                realized_pnl=Decimal("1000"),
                trade_count=1,
            ),
            PnLReportItem(
                trade_date=date(2025, 6, 2),
                realized_pnl=Decimal("2000"),
                trade_count=2,
            ),
        ]
        repo.open_positions = [
            OpenPositionData(
                current_price=Decimal("55000"),
                average_price=Decimal("50000"),
                quantity=10,
            ),
        ]
        result = await service.get_pnl_report(user_id=1)
        assert result[0].unrealized_pnl == Decimal("0")
        assert result[1].unrealized_pnl == Decimal("50000")
        assert result[1].total_pnl == Decimal("52000")

    @pytest.mark.asyncio
    async def test_no_unrealized_when_no_positions(
        self, repo: InMemoryReportRepository, service: ReportService,
    ):
        repo.daily_pnl = [
            PnLReportItem(
                trade_date=date(2025, 6, 1),
                realized_pnl=Decimal("3000"),
                trade_count=4,
            ),
        ]
        result = await service.get_pnl_report(user_id=1)
        assert result[0].unrealized_pnl == Decimal("0")
        assert result[0].total_pnl == Decimal("3000")

    @pytest.mark.asyncio
    async def test_invalid_start_date_raises(self, service: ReportService):
        with pytest.raises(ValidationError, match="시작일"):
            await service.get_pnl_report(user_id=1, start_date="bad-date")

    @pytest.mark.asyncio
    async def test_invalid_end_date_raises(self, service: ReportService):
        with pytest.raises(ValidationError, match="종료일"):
            await service.get_pnl_report(user_id=1, end_date="2025/06/01")

    @pytest.mark.asyncio
    async def test_start_after_end_raises(self, service: ReportService):
        with pytest.raises(ValidationError, match="시작일"):
            await service.get_pnl_report(
                user_id=1, start_date="2025-12-31", end_date="2025-01-01",
            )

    @pytest.mark.asyncio
    async def test_invalid_account_id_raises(self, service: ReportService):
        with pytest.raises(ValidationError, match="계좌 ID"):
            await service.get_pnl_report(user_id=1, account_id=0)

    @pytest.mark.asyncio
    async def test_valid_account_id(
        self, repo: InMemoryReportRepository, service: ReportService,
    ):
        """양의 정수 account_id는 정상 통과."""
        repo.daily_pnl = [
            PnLReportItem(trade_date=date(2025, 6, 1), trade_count=0),
        ]
        result = await service.get_pnl_report(user_id=1, account_id=42)
        assert len(result) == 1


# ============================================================================
# get_fee_report
# ============================================================================


class TestGetFeeReport:
    """get_fee_report 테스트."""

    @pytest.mark.asyncio
    async def test_empty_returns_current_month(self, service: ReportService):
        result = await service.get_fee_report(user_id=1)
        assert len(result) == 1
        assert result[0].month == date.today().strftime("%Y-%m")
        assert result[0].commission == Decimal("0")

    @pytest.mark.asyncio
    async def test_returns_monthly_items(
        self, repo: InMemoryReportRepository, service: ReportService,
    ):
        repo.monthly_fees = [
            FeeReportItem(
                month="2025-05",
                commission=Decimal("15000"),
                sell_value=Decimal("5000000"),
            ),
            FeeReportItem(
                month="2025-06",
                commission=Decimal("8000"),
                sell_value=Decimal("3000000"),
            ),
        ]
        result = await service.get_fee_report(user_id=1)
        assert len(result) == 2
        assert result[0].commission == Decimal("15000")
        assert result[1].tax == Decimal("6900.00")  # 3000000 * 0.0023

    @pytest.mark.asyncio
    async def test_invalid_start_date_raises(self, service: ReportService):
        with pytest.raises(ValidationError, match="시작일"):
            await service.get_fee_report(user_id=1, start_date="nope")

    @pytest.mark.asyncio
    async def test_invalid_account_id_raises(self, service: ReportService):
        with pytest.raises(ValidationError, match="계좌 ID"):
            await service.get_fee_report(user_id=1, account_id=-1)

    @pytest.mark.asyncio
    async def test_valid_date_range(
        self, repo: InMemoryReportRepository, service: ReportService,
    ):
        repo.monthly_fees = [
            FeeReportItem(month="2025-06", commission=Decimal("1000")),
        ]
        result = await service.get_fee_report(
            user_id=1, start_date="2025-01-01", end_date="2025-12-31",
        )
        assert len(result) == 1
