"""
Notification Client & Config Unit Tests

Tests:
- NotificationClient Slack / Telegram send
- send_all fan-out
- Retry on failure
- Missing credentials -> skip (no crash)
- NotificationConfigMixin field defaults
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from shared.clients.notification.client import (
    NotificationClient,
    NotificationResult,
    ChannelType,
)


# ===========================================================================
# ChannelType & NotificationResult
# ===========================================================================


class TestNotificationResult:
    def test_creation(self):
        result = NotificationResult(channel=ChannelType.SLACK, success=True, status_code=200)
        assert result.success is True
        assert result.channel == ChannelType.SLACK
        assert result.sent_at is not None

    def test_error_result(self):
        result = NotificationResult(
            channel=ChannelType.TELEGRAM,
            success=False,
            error="timeout",
        )
        assert result.success is False
        assert result.error == "timeout"


# ===========================================================================
# NotificationClient -- enabled_channels
# ===========================================================================


class TestEnabledChannels:
    def test_no_channels(self):
        client = NotificationClient()
        assert client.enabled_channels == []

    def test_slack_only(self):
        client = NotificationClient(slack_webhook_url="https://hooks.slack.com/test")
        assert client.enabled_channels == [ChannelType.SLACK]

    def test_telegram_only(self):
        client = NotificationClient(
            telegram_bot_token="123:ABC",
            telegram_chat_id="-100123",
        )
        assert client.enabled_channels == [ChannelType.TELEGRAM]

    def test_telegram_missing_chat_id(self):
        """Token alone is not enough -- chat_id required too."""
        client = NotificationClient(telegram_bot_token="123:ABC")
        assert ChannelType.TELEGRAM not in client.enabled_channels

    def test_all_channels(self):
        client = NotificationClient(
            slack_webhook_url="https://hooks.slack.com/test",
            telegram_bot_token="123:ABC",
            telegram_chat_id="-100123",
        )
        assert ChannelType.SLACK in client.enabled_channels
        assert ChannelType.TELEGRAM in client.enabled_channels

    def test_empty_string_treated_as_none(self):
        """Empty strings should be treated as unconfigured."""
        client = NotificationClient(
            slack_webhook_url="",
            telegram_bot_token="",
            telegram_chat_id="",
        )
        assert client.enabled_channels == []


# ===========================================================================
# NotificationClient -- Slack
# ===========================================================================


class TestSlackSend:
    @pytest.mark.asyncio
    async def test_send_slack_success(self):
        client = NotificationClient(slack_webhook_url="https://hooks.slack.com/test")

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_resp

        async with client:
            with patch.object(client._session, "post", return_value=mock_cm):
                result = await client.send_slack("Hello Slack!")

        assert result.success is True
        assert result.status_code == 200

    @pytest.mark.asyncio
    async def test_send_slack_no_webhook(self):
        client = NotificationClient()  # No webhook
        result = await client.send_slack("Hello")
        assert result.success is False
        assert "not configured" in result.error

    @pytest.mark.asyncio
    async def test_send_slack_http_error(self):
        client = NotificationClient(slack_webhook_url="https://hooks.slack.com/test")

        mock_resp = AsyncMock()
        mock_resp.status = 403
        mock_resp.text = AsyncMock(return_value="invalid_token")
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_resp

        async with client:
            with patch.object(client._session, "post", return_value=mock_cm):
                result = await client.send_slack("Hello")

        assert result.success is False
        assert result.status_code == 403


# ===========================================================================
# NotificationClient -- Telegram
# ===========================================================================


class TestTelegramSend:
    @pytest.mark.asyncio
    async def test_send_telegram_success(self):
        client = NotificationClient(
            telegram_bot_token="123:ABC",
            telegram_chat_id="-100123",
        )

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_resp

        async with client:
            with patch.object(client._session, "post", return_value=mock_cm):
                result = await client.send_telegram("Hello Telegram!")

        assert result.success is True

    @pytest.mark.asyncio
    async def test_send_telegram_no_credentials(self):
        client = NotificationClient()
        result = await client.send_telegram("Hello")
        assert result.success is False
        assert "not configured" in result.error

    @pytest.mark.asyncio
    async def test_send_telegram_missing_chat_id(self):
        client = NotificationClient(telegram_bot_token="123:ABC")
        result = await client.send_telegram("test")
        assert result.success is False


# ===========================================================================
# NotificationClient -- send_all
# ===========================================================================


class TestSendAll:
    @pytest.mark.asyncio
    async def test_send_all_both_channels(self):
        client = NotificationClient(
            slack_webhook_url="https://hooks.slack.com/test",
            telegram_bot_token="123:ABC",
            telegram_chat_id="-100123",
        )

        mock_resp = AsyncMock()
        mock_resp.status = 200
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_resp

        async with client:
            with patch.object(client._session, "post", return_value=mock_cm):
                results = await client.send_all("Broadcast message")

        assert len(results) == 2
        assert all(r.success for r in results)

    @pytest.mark.asyncio
    async def test_send_all_no_channels(self):
        client = NotificationClient()
        results = await client.send_all("Nobody will see this")
        assert len(results) == 0

    @pytest.mark.asyncio
    async def test_send_all_partial_failure(self):
        """One channel fails, the other succeeds."""
        client = NotificationClient(
            slack_webhook_url="https://hooks.slack.com/test",
            telegram_bot_token="123:ABC",
            telegram_chat_id="-100123",
        )

        def mock_post(url, **kwargs):
            mock_resp = AsyncMock()
            if "slack" in str(url):
                mock_resp.status = 500
                mock_resp.text = AsyncMock(return_value="server error")
            else:
                mock_resp.status = 200
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            return mock_cm

        async with client:
            with patch.object(client._session, "post", side_effect=mock_post):
                with patch("shared.clients.notification.client.asyncio.sleep", new=AsyncMock()):
                    results = await client.send_all("partial")

        slack_result = next(r for r in results if r.channel == ChannelType.SLACK)
        tg_result = next(r for r in results if r.channel == ChannelType.TELEGRAM)

        assert slack_result.success is False
        assert tg_result.success is True


# ===========================================================================
# NotificationClient -- retry behavior
# ===========================================================================


class TestRetry:
    @pytest.mark.asyncio
    async def test_retry_on_failure(self):
        """Should retry up to max_retries times."""
        client = NotificationClient(
            slack_webhook_url="https://hooks.slack.com/test",
            max_retries=3,
        )

        attempt_count = 0

        def mock_post(*args, **kwargs):
            nonlocal attempt_count
            attempt_count += 1
            mock_resp = AsyncMock()
            if attempt_count < 3:
                mock_resp.status = 500
                mock_resp.text = AsyncMock(return_value="error")
            else:
                mock_resp.status = 200
            mock_cm = AsyncMock()
            mock_cm.__aenter__.return_value = mock_resp
            return mock_cm

        async with client:
            with patch.object(client._session, "post", side_effect=mock_post):
                with patch("shared.clients.notification.client.asyncio.sleep", new=AsyncMock()):
                    result = await client.send_slack("retry test")

        assert result.success is True
        assert attempt_count == 3  # Failed 2 + success 1

    @pytest.mark.asyncio
    async def test_all_retries_exhausted(self):
        client = NotificationClient(
            slack_webhook_url="https://hooks.slack.com/test",
            max_retries=2,
        )

        mock_resp = AsyncMock()
        mock_resp.status = 503
        mock_resp.text = AsyncMock(return_value="unavailable")
        mock_cm = AsyncMock()
        mock_cm.__aenter__.return_value = mock_resp

        async with client:
            with patch.object(client._session, "post", return_value=mock_cm):
                with patch("shared.clients.notification.client.asyncio.sleep", new=AsyncMock()):
                    result = await client.send_slack("fail")

        assert result.success is False
        assert result.status_code == 503


# ===========================================================================
# NotificationConfigMixin
# ===========================================================================


class TestNotificationConfig:
    def test_notification_defaults_in_settings(self):
        """Settings singleton should have notification fields."""
        from shared.core.config import settings

        assert hasattr(settings, "notification_enabled")
        assert settings.notification_enabled is False

    def test_notification_timeout_default(self):
        from shared.core.config import settings

        assert settings.notification_timeout_seconds == 10
        assert settings.notification_max_retries == 2

    def test_notification_credentials_default_none(self):
        from shared.core.config import settings

        assert settings.slack_webhook_url is None
        assert settings.telegram_bot_token is None
        assert settings.telegram_chat_id is None
