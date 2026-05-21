"""
Bot Control Application Service

Orchestrates trading-mode management and bot-service proxy commands.
All infrastructure access (Redis, HTTP client) is injected via callables.
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict, Optional

from shared.core.logger import get_logger

from app.domain.entities.bot_control import (
    BotCommandResult,
    BotStatus,
    TradingMode,
    build_bot_status_from_health,
    build_default_bot_status,
    build_mode_label,
    determine_dry_run,
    normalise_cached_mode,
    validate_trading_mode,
)

logger = get_logger(__name__)


# --- Type aliases for DI callables ------------------------------
GetCacheFn = Callable[[str], Awaitable[Optional[str]]]
"""Read a string value from Redis by key."""

SetCacheFn = Callable[[str, str], Awaitable[None]]
"""Write a string value to Redis by key (no TTL)."""

HttpPostFn = Callable[[str, Optional[Dict[str, Any]]], Awaitable[Optional[Dict[str, Any]]]]
"""POST to *url* with optional JSON body.

Returns parsed JSON dict on success, ``None`` on any failure
(connection error, non-200, missing httpx, etc.).
"""

HttpGetFn = Callable[[str], Awaitable[Optional[Dict[str, Any]]]]
"""GET from *url*.

Returns parsed JSON dict on success, ``None`` on any failure.
"""


class BotControlService:
    """Application-layer orchestrator for bot control.

    All infrastructure access (Redis cache, HTTP proxy) is injected
    via callables so that the service can be tested in isolation.
    """

    def __init__(
        self,
        *,
        get_cache_fn: GetCacheFn,
        set_cache_fn: SetCacheFn,
        http_post_fn: HttpPostFn,
        http_get_fn: HttpGetFn,
        bot_service_url: str,
        mode_key: str,
    ):
        self._get_cache = get_cache_fn
        self._set_cache = set_cache_fn
        self._http_post = http_post_fn
        self._http_get = http_get_fn
        self._bot_url = bot_service_url
        self._mode_key = mode_key

    # -- Trading Mode ---------------------------------------------

    async def get_trading_mode(self) -> TradingMode:
        """Read trading mode from cache, default to paper.
        
        If ``KIS_MODE=local``, always return ``local`` regardless of cache.
        """
        from shared.core.config import settings
        if getattr(settings, 'kis_mode', '') == 'local':
            return TradingMode(mode='local')
        try:
            cached = await self._get_cache(self._mode_key)
            mode = normalise_cached_mode(cached)
        except Exception as exc:
            logger.warning(f"Failed to read trading mode from cache: {exc}")
            mode = "paper"
        return TradingMode(mode=mode)

    async def set_trading_mode(self, mode: str) -> TradingMode:
        """Validate and persist trading mode.

        Raises ``ValueError`` when *mode* is invalid or server is in local mode.
        """
        from shared.core.config import settings
        if getattr(settings, 'kis_mode', '') == 'local':
            raise ValueError("로컬 모드에서는 모드 전환이 불가합니다. 서버 환경변수(KIS_MODE)를 변경하세요.")

        if mode == 'local':
            raise ValueError("로컬 모드는 서버 환경변수(KIS_MODE=local)로만 설정 가능합니다.")

        if not validate_trading_mode(mode):
            raise ValueError(f"모드는 'paper' 또는 'live'여야 합니다 (got '{mode}')")

        await self._set_cache(self._mode_key, mode)
        label = build_mode_label(mode)
        return TradingMode(
            mode=mode,
            message=f"트레이딩 모드가 '{label}'(으)로 변경되었습니다.",
        )

    # -- Bot Commands ---------------------------------------------

    async def start_bot(self) -> BotCommandResult:
        """Determine dry-run from persisted mode, then proxy start command."""
        cached = await self._get_cache(self._mode_key)
        dry_run = determine_dry_run(normalise_cached_mode(cached))

        data = await self._http_post(
            f"{self._bot_url}/control/start",
            {"dry_run": dry_run},
        )
        if data is not None:
            return BotCommandResult(
                success=True,
                message="트레이딩 봇이 성공적으로 시작되었습니다",
                data=data,
            )
        return BotCommandResult(
            success=False,
            message="봇 서비스에 연결할 수 없습니다. TradingBot 컨테이너가 실행 중인지 확인해 주세요.",
        )

    async def stop_bot(self) -> BotCommandResult:
        """Proxy stop command to the bot service."""
        data = await self._http_post(f"{self._bot_url}/control/stop", None)
        if data is not None:
            return BotCommandResult(
                success=True,
                message="트레이딩 봇이 성공적으로 중지되었습니다",
                data=data,
            )
        return BotCommandResult(
            success=False,
            message="봇 서비스에 연결할 수 없습니다.",
        )

    # -- Status ---------------------------------------------------

    async def get_status(self) -> BotStatus:
        """Fetch bot health, or return default (stopped) status."""
        cached = await self._get_cache(self._mode_key)
        mode = normalise_cached_mode(cached)

        health = await self._http_get(f"{self._bot_url}/health")
        if health is not None:
            return build_bot_status_from_health(health, fallback_mode=mode)

        return build_default_bot_status(mode)

    # -- Proxy (pass-through to TradingBot) -----------------------

    async def proxy_get(self, path: str) -> Optional[Dict[str, Any]]:
        """GET proxy to the TradingBot service."""
        return await self._http_get(f"{self._bot_url}{path}")

    async def proxy_post(self, path: str, body: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """POST proxy to the TradingBot service."""
        return await self._http_post(f"{self._bot_url}{path}", body)
