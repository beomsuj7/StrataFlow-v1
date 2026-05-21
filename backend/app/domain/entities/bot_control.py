"""
Bot Control -- Domain Value Objects and Pure Functions

Extracts trading-mode validation, uptime computation, and status
derivation from the ``bot`` router into testable, infrastructure-free
units.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# --- Constants ---------------------------------------------------
VALID_TRADING_MODES = frozenset({"local", "paper", "live"})
DEFAULT_TRADING_MODE = "paper"
REDIS_MODE_KEY = "bot:trading_mode"


# --- Value Objects (frozen) --------------------------------------
@dataclass(frozen=True, slots=True)
class TradingMode:
    """Current trading mode value."""

    mode: str  # "local" | "paper" | "live"
    message: str = ""


@dataclass(frozen=True, slots=True)
class BotCommandResult:
    """Result of a bot start/stop command."""

    success: bool
    message: str
    data: Optional[Dict[str, Any]] = field(default_factory=lambda: None)


@dataclass(frozen=True, slots=True)
class BotStatus:
    """Bot status snapshot."""

    status: str  # "running" | "stopped" | "unknown"
    uptime: int  # seconds
    active_strategies: int
    mode: str  # "local" | "paper" | "live"


# --- Pure Functions ----------------------------------------------

def validate_trading_mode(mode: str) -> bool:
    """Return ``True`` if *mode* is a valid trading mode string."""
    return mode in VALID_TRADING_MODES


def normalise_cached_mode(cached: Optional[str]) -> str:
    """Normalise a Redis-cached mode to a valid value, defaulting to paper."""
    if cached in VALID_TRADING_MODES:
        return cached
    return DEFAULT_TRADING_MODE


def determine_dry_run(mode: str) -> bool:
    """Return ``True`` when *mode* is NOT ``\"live\"`` (safe default)."""
    return mode != "live"


def compute_uptime(start_time_iso: Optional[str], now: Optional[datetime] = None) -> int:
    """Compute seconds elapsed from an ISO-format start time.

    Returns ``0`` when the string is ``None``, empty, or unparseable.
    """
    if not start_time_iso:
        return 0
    try:
        start_dt = datetime.fromisoformat(start_time_iso)
        ref = now or _now_kst()
        return max(0, int((ref - start_dt).total_seconds()))
    except (ValueError, TypeError):
        return 0


def derive_active_strategies(health_data: Dict[str, Any]) -> int:
    """Derive active-strategy count from bot health payload."""
    return 1 if health_data.get("strategy") else 0


def build_mode_label(mode: str) -> str:
    """Return a user-friendly Korean label for the trading mode."""
    labels = {"local": "로컬 시뮬레이션", "paper": "KIS 모의투자", "live": "KIS 실전투자"}
    return labels.get(mode, "KIS 모의투자")


def build_bot_status_from_health(
    health_data: Dict[str, Any],
    fallback_mode: str,
    now: Optional[datetime] = None,
) -> BotStatus:
    """Build a ``BotStatus`` VO from a bot-service health response."""
    raw_mode = health_data.get("mode", "")
    mode = "live" if str(raw_mode).upper() == "LIVE" else "paper"
    return BotStatus(
        status=health_data.get("status", "unknown"),
        uptime=compute_uptime(health_data.get("start_time"), now),
        active_strategies=derive_active_strategies(health_data),
        mode=mode,
    )


def build_default_bot_status(mode: str = DEFAULT_TRADING_MODE) -> BotStatus:
    """Build the default (offline) bot status."""
    return BotStatus(
        status="stopped",
        uptime=0,
        active_strategies=0,
        mode=mode,
    )
