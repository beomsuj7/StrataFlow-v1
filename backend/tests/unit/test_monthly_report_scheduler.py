"""
Monthly Report Scheduler Unit Tests

MonthlyReportScheduler의 코어 실행 로직을 mock 의존성으로 검증한다.
"""
from datetime import date
from decimal import Decimal
from typing import List, Optional, Tuple
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.domain.entities.report import FeeReportItem, PnLReportItem
from app.application.services.email_service import EmailService, MonthlyReportData
from app.application.services.monthly_report_scheduler import MonthlyReportScheduler


# ============================================================================
# In-Memory Mocks
# ============================================================================


class FakeUserRepo:
    """구독자 목록을 반환하는 가짜 리포지토리."""

    def __init__(self, subscribers: List[Tuple[int, str]]) -> None:
        self._subscribers = subscribers

    async def get_monthly_report_subscribers(self) -> List[Tuple[int, str]]:
        return list(self._subscribers)


class FakeReportService:
    """P&L/수수료 보고서를 반환하는 가짜 서비스."""

    def __init__(
        self,
        pnl_items: Optional[List[PnLReportItem]] = None,
        fee_items: Optional[List[FeeReportItem]] = None,
    ) -> None:
        self._pnl_items = pnl_items or []
        self._fee_items = fee_items or []

    async def get_pnl_report(
        self,
        user_id: int,
        *,
        account_id=None,
        start_date=None,
        end_date=None,
    ) -> List[PnLReportItem]:
        return list(self._pnl_items)

    async def get_fee_report(
        self,
        user_id: int,
        *,
        account_id=None,
        start_date=None,
        end_date=None,
    ) -> List[FeeReportItem]:
        return list(self._fee_items)


# ============================================================================
# Scheduler lifecycle tests
# ============================================================================


class TestMonthlyReportSchedulerLifecycle:
    """스케줄러 start/stop 생명주기."""

    @pytest.mark.asyncio
    async def test_start_sets_running_true(self) -> None:
        scheduler = MonthlyReportScheduler(
            email_service=MagicMock(),
            report_service=MagicMock(),
            user_repo=MagicMock(),
        )
        scheduler.start()
        assert scheduler._is_running is True
        scheduler.stop()

    @pytest.mark.asyncio
    async def test_stop_sets_running_false(self) -> None:
        scheduler = MonthlyReportScheduler(
            email_service=MagicMock(),
            report_service=MagicMock(),
            user_repo=MagicMock(),
        )
        scheduler.start()
        scheduler.stop()
        assert scheduler._is_running is False

    @pytest.mark.asyncio
    async def test_double_start_no_error(self) -> None:
        scheduler = MonthlyReportScheduler(
            email_service=MagicMock(),
            report_service=MagicMock(),
            user_repo=MagicMock(),
        )
        scheduler.start()
        scheduler.start()  # should not raise
        assert scheduler._is_running is True
        scheduler.stop()

    def test_stop_without_start_no_error(self) -> None:
        scheduler = MonthlyReportScheduler(
            email_service=MagicMock(),
            report_service=MagicMock(),
            user_repo=MagicMock(),
        )
        scheduler.stop()  # should not raise
        assert scheduler._is_running is False


# ============================================================================
# Scheduler execution tests
# ============================================================================


class TestMonthlyReportSchedulerExecution:
    """_execute() 코어 로직 검증."""

    @pytest.mark.asyncio
    async def test_no_subscribers_returns_zero(self) -> None:
        email_svc = AsyncMock(spec=EmailService)
        scheduler = MonthlyReportScheduler(
            email_service=email_svc,
            report_service=FakeReportService(),
            user_repo=FakeUserRepo(subscribers=[]),
        )

        result = await scheduler.run_once()

        assert result == {"total": 0, "sent": 0, "failed": 0}
        email_svc.send_monthly_report.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_one_subscriber_sends_email(self) -> None:
        email_svc = AsyncMock(spec=EmailService)
        email_svc.send_monthly_report = AsyncMock(return_value=True)

        pnl = [
            PnLReportItem(
                trade_date=date(2026, 1, 15),
                realized_pnl=Decimal("50000"),
                trade_count=5,
            ),
        ]
        fee = [FeeReportItem(month="2026-01", commission=Decimal("3000"))]

        scheduler = MonthlyReportScheduler(
            email_service=email_svc,
            report_service=FakeReportService(pnl_items=pnl, fee_items=fee),
            user_repo=FakeUserRepo(subscribers=[(1, "test@example.com")]),
        )

        result = await scheduler.run_once()

        assert result["total"] == 1
        assert result["sent"] == 1
        assert result["failed"] == 0
        email_svc.send_monthly_report.assert_awaited_once()

        call_args = email_svc.send_monthly_report.call_args
        assert call_args.kwargs["to"] == "test@example.com"
        report_data: MonthlyReportData = call_args.kwargs["report_data"]
        assert report_data.total_realized_pnl == Decimal("50000")
        assert report_data.trade_count == 5

    @pytest.mark.asyncio
    async def test_multiple_subscribers(self) -> None:
        email_svc = AsyncMock(spec=EmailService)
        email_svc.send_monthly_report = AsyncMock(return_value=True)

        scheduler = MonthlyReportScheduler(
            email_service=email_svc,
            report_service=FakeReportService(
                pnl_items=[PnLReportItem(trade_date=date(2026, 2, 10))],
            ),
            user_repo=FakeUserRepo(
                subscribers=[
                    (1, "a@test.com"),
                    (2, "b@test.com"),
                    (3, "c@test.com"),
                ]
            ),
        )

        result = await scheduler.run_once()

        assert result["total"] == 3
        assert result["sent"] == 3
        assert email_svc.send_monthly_report.await_count == 3

    @pytest.mark.asyncio
    async def test_email_failure_counted(self) -> None:
        email_svc = AsyncMock(spec=EmailService)
        email_svc.send_monthly_report = AsyncMock(return_value=False)

        scheduler = MonthlyReportScheduler(
            email_service=email_svc,
            report_service=FakeReportService(
                pnl_items=[PnLReportItem(trade_date=date(2026, 3, 1))],
            ),
            user_repo=FakeUserRepo(subscribers=[(1, "fail@test.com")]),
        )

        result = await scheduler.run_once()

        assert result["total"] == 1
        assert result["sent"] == 0
        assert result["failed"] == 1

    @pytest.mark.asyncio
    async def test_exception_in_report_service_counted_as_failure(self) -> None:
        email_svc = AsyncMock(spec=EmailService)

        class BrokenReportService:
            async def get_pnl_report(self, *args, **kwargs):
                raise RuntimeError("DB down")

            async def get_fee_report(self, *args, **kwargs):
                return []

        scheduler = MonthlyReportScheduler(
            email_service=email_svc,
            report_service=BrokenReportService(),
            user_repo=FakeUserRepo(subscribers=[(1, "u@test.com")]),
        )

        result = await scheduler.run_once()

        assert result["total"] == 1
        assert result["failed"] == 1

    @pytest.mark.asyncio
    async def test_subscriber_query_failure_returns_empty(self) -> None:
        class FailingRepo:
            async def get_monthly_report_subscribers(self):
                raise RuntimeError("Connection lost")

        email_svc = AsyncMock(spec=EmailService)
        scheduler = MonthlyReportScheduler(
            email_service=email_svc,
            report_service=FakeReportService(),
            user_repo=FailingRepo(),
        )

        result = await scheduler.run_once()

        assert result == {"total": 0, "sent": 0, "failed": 0}


# ============================================================================
# _build_report_data tests
# ============================================================================


class TestBuildReportData:
    """보고서 데이터 생성 로직 검증."""

    @pytest.mark.asyncio
    async def test_pnl_aggregation(self) -> None:
        pnl = [
            PnLReportItem(trade_date=date(2026, 1, 10), realized_pnl=Decimal("10000"), trade_count=2),
            PnLReportItem(trade_date=date(2026, 1, 20), realized_pnl=Decimal("-5000"), trade_count=3),
        ]
        fee = [
            FeeReportItem(month="2026-01", commission=Decimal("1000"), sell_value=Decimal("500000")),
        ]

        scheduler = MonthlyReportScheduler(
            email_service=MagicMock(),
            report_service=FakeReportService(pnl_items=pnl, fee_items=fee),
            user_repo=MagicMock(),
        )

        data = await scheduler._build_report_data(
            user_id=1,
            month_label="2026-01",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )

        assert data.month == "2026-01"
        assert data.total_realized_pnl == Decimal("5000")  # 10000 + (-5000)
        assert data.trade_count == 5  # 2 + 3
        assert data.total_fees > Decimal("0")  # commission + tax

    @pytest.mark.asyncio
    async def test_win_rate_calculation(self) -> None:
        pnl = [
            PnLReportItem(trade_date=date(2026, 1, 1), realized_pnl=Decimal("100")),
            PnLReportItem(trade_date=date(2026, 1, 2), realized_pnl=Decimal("-50")),
            PnLReportItem(trade_date=date(2026, 1, 3), realized_pnl=Decimal("200")),
            PnLReportItem(trade_date=date(2026, 1, 4), realized_pnl=Decimal("0")),
        ]

        scheduler = MonthlyReportScheduler(
            email_service=MagicMock(),
            report_service=FakeReportService(pnl_items=pnl),
            user_repo=MagicMock(),
        )

        data = await scheduler._build_report_data(
            user_id=1,
            month_label="2026-01",
            start_date="2026-01-01",
            end_date="2026-01-31",
        )

        # 2 out of 4 items have positive P&L -> 50%
        assert data.win_rate == Decimal("50.0")

    @pytest.mark.asyncio
    async def test_empty_reports_zero_values(self) -> None:
        scheduler = MonthlyReportScheduler(
            email_service=MagicMock(),
            report_service=FakeReportService(),
            user_repo=MagicMock(),
        )

        data = await scheduler._build_report_data(
            user_id=42,
            month_label="2026-05",
            start_date="2026-05-01",
            end_date="2026-05-31",
        )

        assert data.total_realized_pnl == Decimal("0")
        assert data.total_unrealized_pnl == Decimal("0")
        assert data.total_fees == Decimal("0")
        assert data.trade_count == 0
        assert data.win_rate == Decimal("0")
