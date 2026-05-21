"""
Unit tests for ``backend.app.application.services.bot_control_service``

Tests ``BotControlService`` with faked callables.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

import pytest

from app.application.services.bot_control_service import BotControlService
from app.domain.entities.bot_control import (
    BotCommandResult,
    BotStatus,
    REDIS_MODE_KEY,
    TradingMode,
)


# ------------------------------------------------------------------
# Fakes / Helpers
# ------------------------------------------------------------------
class FakeCache:
    """In-memory cache stub."""

    def __init__(self, data: Optional[Dict[str, str]] = None):
        self._data: Dict[str, str] = data or {}

    async def get(self, key: str) -> Optional[str]:
        return self._data.get(key)

    async def set(self, key: str, value: str) -> None:
        self._data[key] = value


class FakeHttpClient:
    """Configurable HTTP stub."""

    def __init__(
        self,
        post_response: Optional[Dict[str, Any]] = None,
        get_response: Optional[Dict[str, Any]] = None,
    ):
        self.post_response = post_response
        self.get_response = get_response
        self.last_post_url: Optional[str] = None
        self.last_post_body: Any = None
        self.last_get_url: Optional[str] = None

    async def post(self, url: str, body: Optional[Dict] = None):
        self.last_post_url = url
        self.last_post_body = body
        return self.post_response

    async def get(self, url: str):
        self.last_get_url = url
        return self.get_response


def _build_service(
    *,
    cache: Optional[FakeCache] = None,
    http: Optional[FakeHttpClient] = None,
    bot_url: str = "http://bot:8001",
) -> tuple[BotControlService, FakeCache, FakeHttpClient]:
    c = cache or FakeCache()
    h = http or FakeHttpClient()
    svc = BotControlService(
        get_cache_fn=c.get,
        set_cache_fn=c.set,
        http_post_fn=h.post,
        http_get_fn=h.get,
        bot_service_url=bot_url,
        mode_key=REDIS_MODE_KEY,
    )
    return svc, c, h


# ------------------------------------------------------------------
# get_trading_mode
# ------------------------------------------------------------------
class TestGetTradingMode:
    async def test_returns_paper_when_no_cache(self):
        svc, _, _ = _build_service()
        result = await svc.get_trading_mode()
        assert isinstance(result, TradingMode)
        assert result.mode == "paper"

    async def test_returns_cached_mode(self):
        svc, _, _ = _build_service(cache=FakeCache({REDIS_MODE_KEY: "live"}))
        result = await svc.get_trading_mode()
        assert result.mode == "live"

    async def test_invalid_cache_falls_back_to_paper(self):
        svc, _, _ = _build_service(cache=FakeCache({REDIS_MODE_KEY: "garbage"}))
        result = await svc.get_trading_mode()
        assert result.mode == "paper"


# ------------------------------------------------------------------
# set_trading_mode
# ------------------------------------------------------------------
class TestSetTradingMode:
    async def test_set_paper(self):
        svc, cache, _ = _build_service()
        result = await svc.set_trading_mode("paper")
        assert result.mode == "paper"
        assert cache._data[REDIS_MODE_KEY] == "paper"
        assert "모의투자" in result.message

    async def test_set_live(self):
        svc, cache, _ = _build_service()
        result = await svc.set_trading_mode("live")
        assert result.mode == "live"
        assert cache._data[REDIS_MODE_KEY] == "live"
        assert "실전투자" in result.message

    async def test_invalid_mode_raises_value_error(self):
        svc, _, _ = _build_service()
        with pytest.raises(ValueError, match="paper.*live"):
            await svc.set_trading_mode("invalid")


# ------------------------------------------------------------------
# start_bot
# ------------------------------------------------------------------
class TestStartBot:
    async def test_success(self):
        http = FakeHttpClient(post_response={"status": "started"})
        svc, _, _ = _build_service(http=http)
        result = await svc.start_bot()
        assert isinstance(result, BotCommandResult)
        assert result.success is True
        assert result.data == {"status": "started"}
        assert "control/start" in http.last_post_url

    async def test_dry_run_true_when_paper(self):
        http = FakeHttpClient(post_response={"status": "started"})
        svc, _, _ = _build_service(
            cache=FakeCache({REDIS_MODE_KEY: "paper"}),
            http=http,
        )
        await svc.start_bot()
        assert http.last_post_body == {"dry_run": True}

    async def test_dry_run_false_when_live(self):
        http = FakeHttpClient(post_response={"status": "started"})
        svc, _, _ = _build_service(
            cache=FakeCache({REDIS_MODE_KEY: "live"}),
            http=http,
        )
        await svc.start_bot()
        assert http.last_post_body == {"dry_run": False}

    async def test_failure_when_http_returns_none(self):
        http = FakeHttpClient(post_response=None)
        svc, _, _ = _build_service(http=http)
        result = await svc.start_bot()
        assert result.success is False
        assert "연결" in result.message


# ------------------------------------------------------------------
# stop_bot
# ------------------------------------------------------------------
class TestStopBot:
    async def test_success(self):
        http = FakeHttpClient(post_response={"status": "stopped"})
        svc, _, _ = _build_service(http=http)
        result = await svc.stop_bot()
        assert result.success is True
        assert "control/stop" in http.last_post_url

    async def test_failure(self):
        http = FakeHttpClient(post_response=None)
        svc, _, _ = _build_service(http=http)
        result = await svc.stop_bot()
        assert result.success is False


# ------------------------------------------------------------------
# get_status
# ------------------------------------------------------------------
class TestGetStatus:
    async def test_returns_bot_status_from_health(self):
        http = FakeHttpClient(get_response={
            "status": "running",
            "strategy": "momentum",
            "mode": "LIVE",
        })
        svc, _, _ = _build_service(http=http)
        result = await svc.get_status()
        assert isinstance(result, BotStatus)
        assert result.status == "running"
        assert result.mode == "live"

    async def test_returns_default_when_unreachable(self):
        http = FakeHttpClient(get_response=None)
        svc, _, _ = _build_service(http=http)
        result = await svc.get_status()
        assert result.status == "stopped"
        assert result.mode == "paper"

    async def test_respects_cached_mode_for_default(self):
        http = FakeHttpClient(get_response=None)
        svc, _, _ = _build_service(
            cache=FakeCache({REDIS_MODE_KEY: "live"}),
            http=http,
        )
        result = await svc.get_status()
        assert result.mode == "live"
        assert result.status == "stopped"

    async def test_health_url_correct(self):
        http = FakeHttpClient(get_response=None)
        svc, _, _ = _build_service(bot_url="http://mybot:9000", http=http)
        await svc.get_status()
        assert http.last_get_url == "http://mybot:9000/health"
