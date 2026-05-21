"""
Email Application Service

이메일 발송 비즈니스 워크플로우를 조율한다.
``shared.clients.email.EmailClient``를 래핑하여 도메인-level 이메일 작업을 제공한다.

Usage::

    email_service = EmailService(settings)
    await email_service.send_monthly_report(
        to="trader@example.com",
        report_items=pnl_items,
        month="2026-02",
    )
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import List, Optional, TYPE_CHECKING

from shared.core.logger import get_logger

from shared.clients.email import EmailClient, EmailMessage

if TYPE_CHECKING:
    from shared.core.config import Settings

logger = get_logger(__name__)


@dataclass
class MonthlyReportData:
    """Minimal data structure for a monthly P&L email report.

    Attributes:
        month: Report month in ``YYYY-MM`` format.
        total_realized_pnl: Sum of realized P&L for the month.
        total_unrealized_pnl: Unrealized P&L at month-end.
        total_fees: Total commissions + taxes for the month.
        trade_count: Number of closed trades in the month.
        win_rate: Percentage of winning trades (0-100).
    """

    month: str
    total_realized_pnl: Decimal = Decimal("0")
    total_unrealized_pnl: Decimal = Decimal("0")
    total_fees: Decimal = Decimal("0")
    trade_count: int = 0
    win_rate: Decimal = Decimal("0")


class EmailService:
    """이메일 발송 애플리케이션 서비스.

    SMTP 클라이언트를 DI로 주입 받아
    도메인 이벤트(월간 보고서 등)에 대한 이메일을 구성.발송한다.

    Args:
        email_client: ``EmailClient`` 인스턴스 (DI 주입).
        enabled: 이메일 기능 활성화 여부 (``settings.email_enabled``).
    """

    def __init__(
        self,
        email_client: EmailClient,
        enabled: bool = False,
    ) -> None:
        self._client = email_client
        self._enabled = enabled

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def send_monthly_report(
        self,
        to: str,
        report_data: MonthlyReportData,
    ) -> bool:
        """월간 P&L 보고서 이메일을 발송한다.

        Args:
            to: 수신자 이메일 주소.
            report_data: 보고서 데이터.

        Returns:
            발송 성공 여부. 비활성 상태면 ``False``를 반환한다.
        """
        if not self._enabled:
            logger.info("Email sending is disabled -- skipping monthly report")
            return False

        html = self._render_monthly_report_html(report_data)
        message = EmailMessage(
            to=[to],
            subject=f"[KIS Trading] {report_data.month} 월간 투자 보고서",
            html_body=html,
        )

        success = await self._client.send(message)
        if success:
            logger.info(
                "Monthly report email sent",
                extra={"to": to, "month": report_data.month},
            )
        else:
            logger.error(
                "Failed to send monthly report email",
                extra={"to": to, "month": report_data.month},
            )
        return success

    async def send_generic(
        self,
        to: List[str],
        subject: str,
        html_body: str,
        text_body: Optional[str] = None,
    ) -> bool:
        """범용 이메일 발송.

        Args:
            to: 수신자 목록.
            subject: 제목.
            html_body: HTML 본문.
            text_body: 선택적 텍스트 본문.

        Returns:
            발송 성공 여부.
        """
        if not self._enabled:
            logger.info("Email sending is disabled -- skipping generic email")
            return False

        message = EmailMessage(
            to=to,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )
        return await self._client.send(message)

    # ------------------------------------------------------------------
    # Template rendering
    # ------------------------------------------------------------------

    @staticmethod
    def _render_monthly_report_html(data: MonthlyReportData) -> str:
        """월간 보고서 HTML 템플릿을 렌더링한다."""
        pnl_color = "#16a34a" if data.total_realized_pnl >= 0 else "#dc2626"
        pnl_sign = "+" if data.total_realized_pnl >= 0 else ""

        return f"""\
<!DOCTYPE html>
<html lang="ko">
<head><meta charset="UTF-8"></head>
<body style="font-family: 'Pretendard', -apple-system, sans-serif; background: #f8fafc; padding: 24px;">
  <div style="max-width: 600px; margin: 0 auto; background: #fff; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,.1); overflow: hidden;">
    <!-- Header -->
    <div style="background: linear-gradient(135deg, #1e293b 0%, #334155 100%); padding: 32px; color: #fff;">
      <h1 style="margin: 0; font-size: 20px;">📊 {data.month} 월간 투자 보고서</h1>
      <p style="margin: 8px 0 0; opacity: .8; font-size: 14px;">KIS Trading Platform</p>
    </div>

    <!-- Summary -->
    <div style="padding: 24px;">
      <table style="width: 100%; border-collapse: collapse;">
        <tr>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; color: #64748b;">실현 손익</td>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; text-align: right; font-weight: 700; color: {pnl_color};">
            {pnl_sign}{data.total_realized_pnl:,.0f} 원
          </td>
        </tr>
        <tr>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; color: #64748b;">미실현 손익</td>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; text-align: right;">
            {data.total_unrealized_pnl:,.0f} 원
          </td>
        </tr>
        <tr>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; color: #64748b;">총 수수료</td>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; text-align: right;">
            {data.total_fees:,.0f} 원
          </td>
        </tr>
        <tr>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; color: #64748b;">거래 횟수</td>
          <td style="padding: 12px 0; border-bottom: 1px solid #e2e8f0; text-align: right;">
            {data.trade_count} 건
          </td>
        </tr>
        <tr>
          <td style="padding: 12px 0; color: #64748b;">승률</td>
          <td style="padding: 12px 0; text-align: right; font-weight: 700;">
            {data.win_rate:.1f}%
          </td>
        </tr>
      </table>
    </div>

    <!-- Footer -->
    <div style="padding: 16px 24px; background: #f1f5f9; font-size: 12px; color: #94a3b8; text-align: center;">
      본 메일은 KIS Trading Platform에서 자동 발송되었습니다.<br>
      구독 해제는 플랫폼 설정에서 가능합니다.
    </div>
  </div>
</body>
</html>"""
