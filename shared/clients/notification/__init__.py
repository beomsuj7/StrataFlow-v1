"""
Multi-channel Notification Client -- Slack / Telegram

Usage:
    from shared.clients.notification import NotificationClient

    client = NotificationClient(
        slack_webhook_url=os.environ.get("SLACK_WEBHOOK_URL"),
        telegram_bot_token=os.environ.get("TELEGRAM_BOT_TOKEN"),
        telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID"),
    )

    async with client:
        await client.send_all("Price alert triggered: AAPL > $200")
"""

from shared.clients.notification.client import (
    NotificationClient,
    NotificationResult,
    ChannelType,
)

__all__ = ["NotificationClient", "NotificationResult", "ChannelType"]
