"""
Unit tests for ``backend.app.domain.entities.bot_control``

Tests constants, frozen VOs, and pure functions.
"""
from datetime import datetime, timezone, timedelta

import pytest

from app.domain.entities.bot_control import (
    VALID_TRADING_MODES,
    DEFAULT_TRADING_MODE,
    REDIS_MODE_KEY,
    TradingMode,
    BotCommandResult,
    BotStatus,
    validate_trading_mode,
    normalise_cached_mode,
    determine_dry_run,
    compute_uptime,
    derive_active_strategies,
    build_mode_label,
    build_bot_status_from_health,
    build_default_bot_status,
)
from shared.core.timezone import KST


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
class TestConstants:
    def test_valid_modes(self):
        assert VALID_TRADING_MODES == {"local", "paper", "live"}

    def test_valid_modes_is_frozenset(self):
        assert isinstance(VALID_TRADING_MODES, frozenset)

    def test_default_mode(self):
        assert DEFAULT_TRADING_MODE == "paper"

    def test_redis_mode_key(self):
        assert REDIS_MODE_KEY == "bot:trading_mode"


# ------------------------------------------------------------------
# VO immutability
# ------------------------------------------------------------------
class TestVOImmutability:
    def test_trading_mode_frozen(self):
        m = TradingMode(mode="paper")
        with pytest.raises(AttributeError):
            m.mode = "live"

    def test_bot_command_result_frozen(self):
        r = BotCommandResult(success=True, message="ok")
        with pytest.raises(AttributeError):
            r.success = False

    def test_bot_status_frozen(self):
        s = BotStatus(status="running", uptime=10, active_strategies=1, mode="live")
        with pytest.raises(AttributeError):
            s.status = "stopped"


# ------------------------------------------------------------------
# validate_trading_mode
# ------------------------------------------------------------------
class TestValidateTradingMode:
    def test_paper_valid(self):
        assert validate_trading_mode("paper") is True

    def test_live_valid(self):
        assert validate_trading_mode("live") is True

    def test_invalid_mode(self):
        assert validate_trading_mode("test") is False

    def test_empty_string(self):
        assert validate_trading_mode("") is False

    def test_uppercase_invalid(self):
        assert validate_trading_mode("PAPER") is False


# ------------------------------------------------------------------
# normalise_cached_mode
# ------------------------------------------------------------------
class TestNormaliseCachedMode:
    def test_paper(self):
        assert normalise_cached_mode("paper") == "paper"

    def test_live(self):
        assert normalise_cached_mode("live") == "live"

    def test_none_defaults_to_paper(self):
        assert normalise_cached_mode(None) == "paper"

    def test_garbage_defaults_to_paper(self):
        assert normalise_cached_mode("garbage") == "paper"

    def test_empty_defaults_to_paper(self):
        assert normalise_cached_mode("") == "paper"


# ------------------------------------------------------------------
# determine_dry_run
# ------------------------------------------------------------------
class TestDetermineDryRun:
    def test_paper_is_dry_run(self):
        assert determine_dry_run("paper") is True

    def test_live_is_not_dry_run(self):
        assert determine_dry_run("live") is False

    def test_unknown_is_dry_run(self):
        assert determine_dry_run("unknown") is True


# ------------------------------------------------------------------
# compute_uptime
# ------------------------------------------------------------------
class TestComputeUptime:
    def test_valid_iso_string(self):
        now = datetime(2026, 2, 22, 12, 0, 0, tzinfo=KST)
        start = (now - timedelta(seconds=600)).isoformat()
        assert compute_uptime(start, now) == 600

    def test_none_returns_zero(self):
        assert compute_uptime(None) == 0

    def test_empty_string_returns_zero(self):
        assert compute_uptime("") == 0

    def test_invalid_format_returns_zero(self):
        assert compute_uptime("not-a-date") == 0

    def test_future_start_returns_zero(self):
        now = datetime(2026, 1, 1, tzinfo=KST)
        future = (now + timedelta(hours=1)).isoformat()
        assert compute_uptime(future, now) == 0


# ------------------------------------------------------------------
# derive_active_strategies
# ------------------------------------------------------------------
class TestDeriveActiveStrategies:
    def test_with_strategy(self):
        assert derive_active_strategies({"strategy": "momentum"}) == 1

    def test_without_strategy(self):
        assert derive_active_strategies({}) == 0

    def test_strategy_is_none(self):
        assert derive_active_strategies({"strategy": None}) == 0

    def test_strategy_is_empty(self):
        assert derive_active_strategies({"strategy": ""}) == 0


# ------------------------------------------------------------------
# build_mode_label
# ------------------------------------------------------------------
class TestBuildModeLabel:
    def test_paper(self):
        assert build_mode_label("paper") == "KIS 모의투자"

    def test_live(self):
        assert build_mode_label("live") == "KIS 실전투자"


# ------------------------------------------------------------------
# build_bot_status_from_health
# ------------------------------------------------------------------
class TestBuildBotStatusFromHealth:
    def test_basic(self):
        now = datetime(2026, 2, 22, 12, 0, 0, tzinfo=KST)
        health = {
            "status": "running",
            "start_time": (now - timedelta(seconds=120)).isoformat(),
            "strategy": "momentum",
            "mode": "LIVE",
        }
        s = build_bot_status_from_health(health, fallback_mode="paper", now=now)
        assert s.status == "running"
        assert s.uptime == 120
        assert s.active_strategies == 1
        assert s.mode == "live"

    def test_paper_mode_default(self):
        health = {"status": "running"}
        s = build_bot_status_from_health(health, fallback_mode="paper")
        assert s.mode == "paper"

    def test_missing_status_defaults_to_unknown(self):
        health = {}
        s = build_bot_status_from_health(health, fallback_mode="paper")
        assert s.status == "unknown"

    def test_no_strategy_means_zero(self):
        health = {"status": "running"}
        s = build_bot_status_from_health(health, fallback_mode="paper")
        assert s.active_strategies == 0

    def test_no_start_time_zero_uptime(self):
        health = {"status": "running"}
        s = build_bot_status_from_health(health, fallback_mode="paper")
        assert s.uptime == 0


# ------------------------------------------------------------------
# build_default_bot_status
# ------------------------------------------------------------------
class TestBuildDefaultBotStatus:
    def test_default(self):
        s = build_default_bot_status()
        assert s.status == "stopped"
        assert s.uptime == 0
        assert s.active_strategies == 0
        assert s.mode == "paper"

    def test_with_mode(self):
        s = build_default_bot_status("live")
        assert s.mode == "live"

    def test_returns_bot_status_type(self):
        assert isinstance(build_default_bot_status(), BotStatus)
