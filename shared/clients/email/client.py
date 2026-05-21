"""
Async Email Client

Uses ``aiosmtplib`` for non-blocking SMTP delivery.
Supports HTML + plain-text multipart emails with optional attachments.

Usage::

    from shared.clients.email import EmailClient, EmailMessage

    client = EmailClient(
        host="smtp.gmail.com",
        port=587,
        username="user@gmail.com",
        password=os.environ["SMTP_PASSWORD"],
        use_tls=True,
    )
    msg = EmailMessage(
        to=["recipient@example.com"],
        subject="Monthly P&L Report",
        html_body="<h1>Report</h1><p>Details here…</p>",
    )
    await client.send(msg)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from typing import List, Optional, Tuple

import aiosmtplib

logger = logging.getLogger(__name__)


@dataclass
class EmailAttachment:
    """Binary attachment for an email message.

    Attributes:
        filename: Display name of the attached file.
        content: Raw bytes of the file.
        mime_type: MIME type string, e.g. ``"application/pdf"``.
    """

    filename: str
    content: bytes
    mime_type: str = "application/octet-stream"


@dataclass
class EmailMessage:
    """Structured email message.

    Attributes:
        to: List of recipient email addresses.
        subject: Email subject line.
        html_body: HTML-formatted body (required).
        text_body: Optional plain-text fallback. Auto-generated from html if omitted.
        cc: Optional CC recipients.
        bcc: Optional BCC recipients.
        attachments: Optional binary attachments.
    """

    to: List[str]
    subject: str
    html_body: str
    text_body: Optional[str] = None
    cc: List[str] = field(default_factory=list)
    bcc: List[str] = field(default_factory=list)
    attachments: List[EmailAttachment] = field(default_factory=list)


class EmailClient:
    """Async SMTP email client.

    Args:
        host: SMTP server hostname.
        port: SMTP server port (587 for STARTTLS, 465 for SSL).
        username: SMTP authentication username (optional).
        password: SMTP authentication password (optional).
        use_tls: Whether to use STARTTLS (default ``True``).
        from_address: Sender ``From`` address.
        from_name: Sender display name.
        timeout: Connection timeout in seconds.
        max_retries: Number of retry attempts on transient failure.
    """

    def __init__(
        self,
        host: str = "smtp.gmail.com",
        port: int = 587,
        username: Optional[str] = None,
        password: Optional[str] = None,
        use_tls: bool = True,
        from_address: str = "noreply@trading-platform.com",
        from_name: str = "KIS Trading Platform",
        timeout: int = 30,
        max_retries: int = 3,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._use_tls = use_tls
        self._from_address = from_address
        self._from_name = from_name
        self._timeout = timeout
        self._max_retries = max_retries

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def send(self, message: EmailMessage) -> bool:
        """Send an email message.

        Args:
            message: The ``EmailMessage`` to deliver.

        Returns:
            ``True`` if the email was sent successfully, ``False`` otherwise.

        Raises:
            No exceptions -- failures are caught, logged, and ``False`` is returned.
        """
        mime = self._build_mime(message)
        all_recipients = message.to + message.cc + message.bcc

        last_error: Optional[Exception] = None
        for attempt in range(1, self._max_retries + 1):
            try:
                await aiosmtplib.send(
                    mime,
                    hostname=self._host,
                    port=self._port,
                    username=self._username,
                    password=self._password,
                    start_tls=self._use_tls,
                    timeout=self._timeout,
                    recipients=all_recipients,
                )
                logger.info(
                    "Email sent successfully",
                    extra={
                        "subject": message.subject,
                        "to": message.to,
                        "attempt": attempt,
                    },
                )
                return True
            except aiosmtplib.SMTPException as exc:
                last_error = exc
                logger.warning(
                    "SMTP send failed (attempt %d/%d): %s",
                    attempt,
                    self._max_retries,
                    exc,
                )
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.error(
                    "Unexpected email error (attempt %d/%d): %s",
                    attempt,
                    self._max_retries,
                    exc,
                )
                break  # non-transient error -- stop retrying

        logger.error(
            "Email delivery failed after %d attempts: %s",
            self._max_retries,
            last_error,
            extra={"subject": message.subject, "to": message.to},
        )
        return False

    async def send_batch(
        self,
        messages: List[EmailMessage],
    ) -> List[Tuple[EmailMessage, bool]]:
        """Send multiple emails sequentially, returning per-message results.

        Args:
            messages: List of ``EmailMessage`` objects to send.

        Returns:
            List of ``(message, success)`` tuples.
        """
        results: List[Tuple[EmailMessage, bool]] = []
        for msg in messages:
            ok = await self.send(msg)
            results.append((msg, ok))
        return results

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _build_mime(self, message: EmailMessage) -> MIMEMultipart:
        """Construct a MIME multipart message from an ``EmailMessage``."""
        mime = MIMEMultipart("mixed")
        mime["From"] = f"{self._from_name} <{self._from_address}>"
        mime["To"] = ", ".join(message.to)
        mime["Subject"] = message.subject

        if message.cc:
            mime["Cc"] = ", ".join(message.cc)

        # Multipart/alternative for text + html
        alt = MIMEMultipart("alternative")
        text_body = message.text_body or self._strip_html(message.html_body)
        alt.attach(MIMEText(text_body, "plain", "utf-8"))
        alt.attach(MIMEText(message.html_body, "html", "utf-8"))
        mime.attach(alt)

        # Attachments
        for att in message.attachments:
            maintype, subtype = att.mime_type.split("/", 1) if "/" in att.mime_type else ("application", "octet-stream")
            part = MIMEBase(maintype, subtype)
            part.set_payload(att.content)
            encoders.encode_base64(part)
            part.add_header(
                "Content-Disposition",
                "attachment",
                filename=att.filename,
            )
            mime.attach(part)

        return mime

    @staticmethod
    def _strip_html(html: str) -> str:
        """Naive HTML-to-text conversion for plain-text fallback."""
        import re

        text = re.sub(r"<br\s*/?>", "\n", html)
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&amp;", "&", text)
        text = re.sub(r"&lt;", "<", text)
        text = re.sub(r"&gt;", ">", text)
        return text.strip()
