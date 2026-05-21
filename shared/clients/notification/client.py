"""
Async multi-channel notification client (Slack Webhook + Telegram Bot API).

Both channels use simple HTTP POST -- no external SDK required.
Channels are independently enabled/disabled: missing credentials -> channel skipped.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

import aiohttp
from shared.core.timezone import KST

logger = logging.getLogger(__name__)


class ChannelType(str, Enum):
    SLACK = "slack"
    TELEGRAM = "telegram"


@dataclass
class NotificationResult:
    """Result of sending to one or more channels."""
    channel: ChannelType
    success: bool
    status_code: Optional[int] = None
    error: Optional[str] = None
    sent_at: Optional[datetime] = None

    def __post_init__(self):
        if self.sent_at is None:
            self.sent_at = datetime.now(KST)


class NotificationClient:
    """
    Lightweight async notification dispatcher.

    Supports:
      - **Slack Incoming Webhook**: POST JSON ``{"text": message}``
      - **Telegram Bot API**: ``/bot{token}/sendMessage``

    Missing credentials simply disable that channel (no error).
    """

    TELEGRAM_API_BASE = "https://api.telegram.org"

    def __init__(
        self,
        *,
        slack_webhook_url: Optional[str] = None,
        telegram_bot_token: Optional[str] = None,
        telegram_chat_id: Optional[str] = None,
        timeout_seconds: int = 10,
        max_retries: int = 2,
    ):
        self.slack_webhook_url = slack_webhook_url or None
        self.telegram_bot_token = telegram_bot_token or None
        self.telegram_chat_id = telegram_chat_id or None
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._session: Optional[aiohttp.ClientSession] = None

    # -- Context manager -------------------------------------------------

    async def __aenter__(self) -> "NotificationClient":
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.timeout_seconds),
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._session:
            await self._session.close()
            self._session = None

    # -- Public API ------------------------------------------------------

    @property
    def enabled_channels(self) -> List[ChannelType]:
        """Return list of channels that have valid credentials."""
        channels: List[ChannelType] = []
        if self.slack_webhook_url:
            channels.append(ChannelType.SLACK)
        if self.telegram_bot_token and self.telegram_chat_id:
            channels.append(ChannelType.TELEGRAM)
        return channels

    async def send_slack(self, message: str) -> NotificationResult:
        """Send a message to Slack via Incoming Webhook."""
        if not self.slack_webhook_url:
            return NotificationResult(
                channel=ChannelType.SLACK,
                success=False,
                error="Slack webhook URL not configured",
            )

        payload = {"text": message}
        return await self._post(
            ChannelType.SLACK,
            self.slack_webhook_url,
            json_payload=payload,
        )

    async def send_telegram(
        self,
        message: str,
        parse_mode: str = "HTML",
    ) -> NotificationResult:
        """Send a message via Telegram Bot API."""
        if not self.telegram_bot_token or not self.telegram_chat_id:
            return NotificationResult(
                channel=ChannelType.TELEGRAM,
                success=False,
                error="Telegram bot token or chat ID not configured",
            )

        url = (
            f"{self.TELEGRAM_API_BASE}/bot{self.telegram_bot_token}/sendMessage"
        )
        payload = {
            "chat_id": self.telegram_chat_id,
            "text": message,
            "parse_mode": parse_mode,
        }
        return await self._post(
            ChannelType.TELEGRAM,
            url,
            json_payload=payload,
        )

    async def send_all(self, message: str) -> List[NotificationResult]:
        """Fan-out to ALL enabled channels concurrently."""
        tasks = []
        if ChannelType.SLACK in self.enabled_channels:
            tasks.append(self.send_slack(message))
        if ChannelType.TELEGRAM in self.enabled_channels:
            tasks.append(self.send_telegram(message))

        if not tasks:
            logger.warning("No notification channels enabled -- message discarded")
            return []

        return list(await asyncio.gather(*tasks, return_exceptions=False))

    # -- Internal --------------------------------------------------------

    async def _post(
        self,
        channel: ChannelType,
        url: str,
        json_payload: Dict[str, Any],
    ) -> NotificationResult:
        """POST with retry."""
        session = self._session or aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=self.timeout_seconds),
        )
        own_session = self._session is None

        last_error: Optional[str] = None
        last_status: Optional[int] = None

        try:
            for attempt in range(1, self.max_retries + 1):
                try:
                    async with session.post(url, json=json_payload) as resp:
                        last_status = resp.status
                        if 200 <= resp.status < 300:
                            logger.info(
                                "Notification sent to %s (status=%d)",
                                channel.value,
                                resp.status,
                            )
                            return NotificationResult(
                                channel=channel,
                                success=True,
                                status_code=resp.status,
                            )
                        body = await resp.text()
                        last_error = f"HTTP {resp.status}: {body[:200]}"
                        logger.warning(
                            "Notification to %s failed (attempt %d/%d): %s",
                            channel.value,
                            attempt,
                            self.max_retries,
                            last_error,
                        )
                except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                    last_error = f"{type(e).__name__}: {e}"
                    logger.warning(
                        "Notification to %s failed (attempt %d/%d): %s",
                        channel.value,
                        attempt,
                        self.max_retries,
                        last_error,
                    )

                if attempt < self.max_retries:
                    await asyncio.sleep(0.5 * attempt)

            return NotificationResult(
                channel=channel,
                success=False,
                status_code=last_status,
                error=last_error,
            )
        finally:
            if own_session:
                await session.close()
