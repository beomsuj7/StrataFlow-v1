"""
Notification Configuration Mixin
=================================

Settings for multi-channel notification (Slack, Telegram).
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class NotificationConfigMixin(BaseSettings):
    """Notification channel settings -- mixed into the composed Settings class."""

    notification_enabled: bool = Field(
        default=False,
        description="Master switch for notification channels",
    )

    # Slack
    slack_webhook_url: Optional[str] = Field(
        default=None,
        description="Slack Incoming Webhook URL",
    )

    # Telegram
    telegram_bot_token: Optional[str] = Field(
        default=None,
        description="Telegram Bot API token (from @BotFather)",
    )
    telegram_chat_id: Optional[str] = Field(
        default=None,
        description="Telegram chat/group/channel ID to send messages to",
    )

    # Retry / timeout
    notification_timeout_seconds: int = Field(
        default=10, ge=1, le=60,
        description="HTTP timeout per notification request",
    )
    notification_max_retries: int = Field(
        default=2, ge=1, le=5,
        description="Maximum retry attempts per channel",
    )
