"""
Monthly Report Scheduler

매월 1일 09:00 KST에 구독 중인 사용자에게 월간 P&L 보고서 이메일을 발송한다.
APScheduler ``AsyncIOScheduler``를 사용하여 비동기 cron job으로 실행된다.

Lifecycle:
    - ``start()``: 스케줄러를 시작하고 cron job을 등록한다.
    - ``stop()``: 스케줄러를 정지한다.
    - ``run_once()``: 즉시 한 번 실행 (테스트/관리자 수동 실행용).
"""
from __future__ import annotations

import asyncio
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional, TYPE_CHECKING

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from shared.core.logger import get_logger
from shared.core.timezone import KST

if TYPE_CHECKING:
    from app.application.services.email_service import EmailService, MonthlyReportData
    from app.application.services.report_service import ReportService
    from app.domain.repositories.user_profile_repository import IUserProfileRepository

logger = get_logger(__name__)


class MonthlyReportScheduler:
    """월간 보고서 스케줄러.

    Args:
        email_service: 이메일 발송 서비스 (DI).
        report_service: P&L/수수료 보고서 서비스 (DI).
        user_repo: 사용자 프로필 리포지토리 (DI).
        cron_day: 실행 일 (기본: 1일).
        cron_hour: 실행 시 (기본: 9시 KST).
        cron_minute: 실행 분 (기본: 0분).
        timezone: 타임존 (기본: Asia/Seoul).
    """

    def __init__(
        self,
        email_service: "EmailService",
        report_service: "ReportService",
        user_repo: "IUserProfileRepository",
        *,
        cron_day: int = 1,
        cron_hour: int = 9,
        cron_minute: int = 0,
        timezone: str = "Asia/Seoul",
    ) -> None:
        self._email_service = email_service
        self._report_service = report_service
        self._user_repo = user_repo

        self._cron_day = cron_day
        self._cron_hour = cron_hour
        self._cron_minute = cron_minute
        self._timezone = timezone

        self._scheduler: Optional[AsyncIOScheduler] = None
        self._is_running = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """스케줄러를 시작하고 cron job을 등록한다."""
        if self._is_running:
            logger.warning("MonthlyReportScheduler is already running")
            return

        self._scheduler = AsyncIOScheduler(timezone=self._timezone)
        self._scheduler.add_job(
            self._execute,
            CronTrigger(
                day=self._cron_day,
                hour=self._cron_hour,
                minute=self._cron_minute,
                timezone=self._timezone,
            ),
            id="monthly_report_email",
            name="월간 보고서 이메일 발송",
            replace_existing=True,
        )
        self._scheduler.start()
        self._is_running = True

        logger.info(
            "MonthlyReportScheduler started -- "
            f"cron: day={self._cron_day} hour={self._cron_hour}:{self._cron_minute:02d} "
            f"tz={self._timezone}",
        )

    def stop(self) -> None:
        """스케줄러를 정지한다."""
        if self._scheduler and self._is_running:
            self._scheduler.shutdown(wait=False)
            self._is_running = False
            logger.info("MonthlyReportScheduler stopped")

    async def run_once(self) -> dict:
        """즉시 한 번 실행한다 (수동 트리거 / 테스트용).

        Returns:
            실행 결과 요약 딕셔너리.
        """
        return await self._execute()

    # ------------------------------------------------------------------
    # Core execution
    # ------------------------------------------------------------------

    async def _execute(self) -> dict:
        """구독 사용자에게 전월 P&L 보고서 이메일 발송.

        Returns:
            ``{"total": int, "sent": int, "failed": int}``
        """
        today = date.today()
        # 전월 기간 계산
        first_of_this_month = today.replace(day=1)
        last_of_prev_month = first_of_this_month - timedelta(days=1)
        first_of_prev_month = last_of_prev_month.replace(day=1)

        month_label = first_of_prev_month.strftime("%Y-%m")
        start_str = first_of_prev_month.isoformat()
        end_str = last_of_prev_month.isoformat()

        logger.info(f"Starting monthly report email job for {month_label}")

        # 1) 구독자 목록 조회
        try:
            subscribers = await self._user_repo.get_monthly_report_subscribers()
        except Exception:
            logger.exception("Failed to query monthly report subscribers")
            return {"total": 0, "sent": 0, "failed": 0}

        if not subscribers:
            logger.info("No monthly report subscribers -- skipping")
            return {"total": 0, "sent": 0, "failed": 0}

        sent = 0
        failed = 0

        for user_id, email in subscribers:
            try:
                report_data = await self._build_report_data(
                    user_id=user_id,
                    month_label=month_label,
                    start_date=start_str,
                    end_date=end_str,
                )
                ok = await self._email_service.send_monthly_report(
                    to=email,
                    report_data=report_data,
                )
                if ok:
                    sent += 1
                else:
                    failed += 1
            except Exception:
                logger.exception(
                    f"Failed to send monthly report to user_id={user_id}",
                )
                failed += 1

        summary = {"total": len(subscribers), "sent": sent, "failed": failed}
        logger.info(f"Monthly report job completed: {summary}")
        return summary

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    async def _build_report_data(
        self,
        user_id: int,
        month_label: str,
        start_date: str,
        end_date: str,
    ) -> "MonthlyReportData":
        """ReportService를 사용하여 사용자별 보고서 데이터를 생성한다."""
        from app.application.services.email_service import MonthlyReportData

        pnl_items = await self._report_service.get_pnl_report(
            user_id,
            start_date=start_date,
            end_date=end_date,
        )
        fee_items = await self._report_service.get_fee_report(
            user_id,
            start_date=start_date,
            end_date=end_date,
        )

        total_realized = sum(
            (item.realized_pnl or Decimal("0")) for item in pnl_items
        )
        total_unrealized = sum(
            (item.unrealized_pnl or Decimal("0")) for item in pnl_items
        )
        total_fees = sum(
            (item.commission + item.tax) for item in fee_items
        )
        trade_count = sum(
            (item.trade_count or 0) for item in pnl_items
        )

        # Win rate: trades with positive P&L / total trades
        winning = sum(
            1 for item in pnl_items
            if (item.realized_pnl or Decimal("0")) > 0
        )
        win_rate = (
            Decimal(str(round(winning / len(pnl_items) * 100, 1)))
            if pnl_items
            else Decimal("0")
        )

        return MonthlyReportData(
            month=month_label,
            total_realized_pnl=total_realized,
            total_unrealized_pnl=total_unrealized,
            total_fees=total_fees,
            trade_count=trade_count,
            win_rate=win_rate,
        )
