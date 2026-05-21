"""
Email Service & Client Unit Tests

EmailClient 및 EmailService의 발송 로직을 mock SMTP로 검증한다.
"""
from decimal import Decimal
from typing import List, Tuple
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from shared.clients.email.client import (
    EmailAttachment,
    EmailClient,
    EmailMessage,
)
from app.application.services.email_service import (
    EmailService,
    MonthlyReportData,
)


# ============================================================================
# EmailMessage dataclass tests
# ============================================================================


class TestEmailMessage:
    """EmailMessage의 기본 생성 및 기본값."""

    def test_minimal_creation(self) -> None:
        msg = EmailMessage(
            to=["user@example.com"],
            subject="Test",
            html_body="<p>Hello</p>",
        )
        assert msg.to == ["user@example.com"]
        assert msg.subject == "Test"
        assert msg.html_body == "<p>Hello</p>"
        assert msg.text_body is None
        assert msg.cc == []
        assert msg.bcc == []
        assert msg.attachments == []

    def test_full_creation(self) -> None:
        att = EmailAttachment(
            filename="report.pdf",
            content=b"%PDF-1.4 ...",
            mime_type="application/pdf",
        )
        msg = EmailMessage(
            to=["a@b.com"],
            subject="Report",
            html_body="<h1>Report</h1>",
            text_body="Report",
            cc=["cc@b.com"],
            bcc=["bcc@b.com"],
            attachments=[att],
        )
        assert len(msg.attachments) == 1
        assert msg.attachments[0].filename == "report.pdf"
        assert msg.cc == ["cc@b.com"]
        assert msg.bcc == ["bcc@b.com"]


# ============================================================================
# EmailClient -- MIME build tests (no network)
# ============================================================================


class TestEmailClientMimeBuild:
    """EmailClient._build_mime()의 MIME 구조 검증."""

    def setup_method(self) -> None:
        self.client = EmailClient(
            host="smtp.test.local",
            port=587,
            from_address="sender@test.com",
            from_name="TestBot",
        )

    def test_basic_mime_structure(self) -> None:
        msg = EmailMessage(
            to=["user@test.com"],
            subject="Hello",
            html_body="<p>World</p>",
        )
        mime = self.client._build_mime(msg)

        assert mime["From"] == "TestBot <sender@test.com>"
        assert mime["To"] == "user@test.com"
        assert mime["Subject"] == "Hello"
        assert mime.get_content_type() == "multipart/mixed"

    def test_cc_header_included(self) -> None:
        msg = EmailMessage(
            to=["a@b.com"],
            subject="CC test",
            html_body="<p>cc</p>",
            cc=["cc1@b.com", "cc2@b.com"],
        )
        mime = self.client._build_mime(msg)

        assert mime["Cc"] == "cc1@b.com, cc2@b.com"

    def test_attachment_included(self) -> None:
        att = EmailAttachment(
            filename="data.csv",
            content=b"a,b,c\n1,2,3",
            mime_type="text/csv",
        )
        msg = EmailMessage(
            to=["a@b.com"],
            subject="Attachment test",
            html_body="<p>See attached</p>",
            attachments=[att],
        )
        mime = self.client._build_mime(msg)

        payloads = mime.get_payload()
        # multipart/alternative + 1 attachment
        assert len(payloads) == 2
        attachment_part = payloads[1]
        assert attachment_part.get_filename() == "data.csv"

    def test_html_to_text_fallback(self) -> None:
        text = EmailClient._strip_html("<p>Hello <b>World</b></p><br>Line2")
        assert "Hello" in text
        assert "World" in text
        assert "<p>" not in text
        assert "<b>" not in text

    def test_html_entity_decoding(self) -> None:
        text = EmailClient._strip_html("A &amp; B &lt; C &gt; D &nbsp; E")
        assert "A & B < C > D" in text


# ============================================================================
# EmailClient -- send (mocked SMTP)
# ============================================================================


class TestEmailClientSend:
    """EmailClient.send()의 SMTP 호출 및 재시도 로직."""

    def setup_method(self) -> None:
        self.client = EmailClient(
            host="smtp.test.local",
            port=587,
            username="user",
            password="pass",
            max_retries=3,
        )

    @pytest.mark.asyncio
    async def test_send_success(self) -> None:
        msg = EmailMessage(
            to=["user@test.com"],
            subject="OK",
            html_body="<p>OK</p>",
        )
        with patch("shared.clients.email.client.aiosmtplib.send", new_callable=AsyncMock) as mock_send:
            result = await self.client.send(msg)

        assert result is True
        mock_send.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_send_smtp_failure_retries(self) -> None:
        import aiosmtplib

        msg = EmailMessage(
            to=["user@test.com"],
            subject="Fail",
            html_body="<p>Fail</p>",
        )
        with patch(
            "shared.clients.email.client.aiosmtplib.send",
            new_callable=AsyncMock,
            side_effect=aiosmtplib.SMTPException("Connection refused"),
        ) as mock_send:
            result = await self.client.send(msg)

        assert result is False
        assert mock_send.await_count == 3  # max_retries=3

    @pytest.mark.asyncio
    async def test_send_unexpected_error_no_retry(self) -> None:
        msg = EmailMessage(
            to=["user@test.com"],
            subject="Boom",
            html_body="<p>Boom</p>",
        )
        with patch(
            "shared.clients.email.client.aiosmtplib.send",
            new_callable=AsyncMock,
            side_effect=RuntimeError("Unexpected"),
        ) as mock_send:
            result = await self.client.send(msg)

        assert result is False
        assert mock_send.await_count == 1  # no retry on non-transient

    @pytest.mark.asyncio
    async def test_send_batch(self) -> None:
        msgs = [
            EmailMessage(to=[f"u{i}@test.com"], subject=f"S{i}", html_body=f"<p>{i}</p>")
            for i in range(3)
        ]
        with patch("shared.clients.email.client.aiosmtplib.send", new_callable=AsyncMock):
            results = await self.client.send_batch(msgs)

        assert len(results) == 3
        assert all(ok for _, ok in results)


# ============================================================================
# EmailService -- application layer
# ============================================================================


class TestEmailService:
    """EmailService 비즈니스 로직 검증."""

    def _make_service(self, *, enabled: bool = True) -> Tuple[EmailService, AsyncMock]:
        mock_client = AsyncMock(spec=EmailClient)
        mock_client.send = AsyncMock(return_value=True)
        svc = EmailService(email_client=mock_client, enabled=enabled)
        return svc, mock_client

    @pytest.mark.asyncio
    async def test_send_monthly_report_success(self) -> None:
        svc, mock_client = self._make_service(enabled=True)
        data = MonthlyReportData(
            month="2026-02",
            total_realized_pnl=Decimal("150000"),
            total_unrealized_pnl=Decimal("-30000"),
            total_fees=Decimal("5200"),
            trade_count=42,
            win_rate=Decimal("58.3"),
        )

        result = await svc.send_monthly_report(to="trader@example.com", report_data=data)

        assert result is True
        mock_client.send.assert_awaited_once()
        sent_msg: EmailMessage = mock_client.send.call_args[0][0]
        assert "2026-02" in sent_msg.subject
        assert "trader@example.com" in sent_msg.to
        assert "150,000" in sent_msg.html_body
        assert "58.3%" in sent_msg.html_body

    @pytest.mark.asyncio
    async def test_send_monthly_report_disabled(self) -> None:
        svc, mock_client = self._make_service(enabled=False)
        data = MonthlyReportData(month="2026-02")

        result = await svc.send_monthly_report(to="trader@example.com", report_data=data)

        assert result is False
        mock_client.send.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_send_generic_success(self) -> None:
        svc, mock_client = self._make_service(enabled=True)

        result = await svc.send_generic(
            to=["admin@example.com"],
            subject="Alert",
            html_body="<p>Alert!</p>",
        )

        assert result is True
        mock_client.send.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_send_generic_disabled(self) -> None:
        svc, mock_client = self._make_service(enabled=False)

        result = await svc.send_generic(
            to=["admin@example.com"],
            subject="Alert",
            html_body="<p>Alert!</p>",
        )

        assert result is False
        mock_client.send.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_monthly_report_failure_returns_false(self) -> None:
        svc, mock_client = self._make_service(enabled=True)
        mock_client.send = AsyncMock(return_value=False)
        data = MonthlyReportData(month="2026-03")

        result = await svc.send_monthly_report(to="user@example.com", report_data=data)

        assert result is False

    def test_monthly_report_html_contains_key_fields(self) -> None:
        """HTML 템플릿에 핵심 필드가 모두 포함되는지 확인."""
        data = MonthlyReportData(
            month="2026-01",
            total_realized_pnl=Decimal("-80000"),
            total_unrealized_pnl=Decimal("12000"),
            total_fees=Decimal("3100"),
            trade_count=15,
            win_rate=Decimal("40.0"),
        )
        html = EmailService._render_monthly_report_html(data)

        assert "2026-01" in html
        assert "-80,000" in html
        assert "12,000" in html
        assert "3,100" in html
        assert "15" in html
        assert "40.0%" in html
        # Negative P&L -> red color
        assert "#dc2626" in html

    def test_monthly_report_html_positive_pnl_color(self) -> None:
        data = MonthlyReportData(
            month="2026-04",
            total_realized_pnl=Decimal("500000"),
        )
        html = EmailService._render_monthly_report_html(data)
        assert "#16a34a" in html  # green for positive
        assert "+500,000" in html


# ============================================================================
# MonthlyReportData dataclass tests
# ============================================================================


class TestMonthlyReportData:
    """MonthlyReportData 기본값 및 생성 검증."""

    def test_defaults(self) -> None:
        data = MonthlyReportData(month="2026-05")
        assert data.total_realized_pnl == Decimal("0")
        assert data.total_unrealized_pnl == Decimal("0")
        assert data.total_fees == Decimal("0")
        assert data.trade_count == 0
        assert data.win_rate == Decimal("0")

    def test_custom_values(self) -> None:
        data = MonthlyReportData(
            month="2026-06",
            total_realized_pnl=Decimal("1000000"),
            trade_count=100,
            win_rate=Decimal("72.5"),
        )
        assert data.total_realized_pnl == Decimal("1000000")
        assert data.trade_count == 100
        assert data.win_rate == Decimal("72.5")
