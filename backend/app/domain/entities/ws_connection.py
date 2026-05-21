"""
WebSocket Connection Domain Entities

Frozen value objects and pure functions for WebSocket authentication,
message classification, and data transformation.
No I/O or framework imports -- fully unit-testable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence


# --- Constants ----------------------------------------------------

ANONYMOUS_USERNAME: str = "anonymous"
"""Default username when no valid token is provided."""

VALID_CLIENT_MESSAGE_TYPES: frozenset[str] = frozenset(
    {"ping", "subscribe", "unsubscribe", "broadcast"}
)
"""Message types recognised from the client side."""

WS_CLOSE_NORMAL: int = 1000
WS_CLOSE_POLICY_VIOLATION: int = 1008
"""Standard WebSocket close codes."""


# --- Value Objects ------------------------------------------------

@dataclass(frozen=True)
class TokenValidationResult:
    """Immutable outcome of a WebSocket JWT validation attempt."""
    username: Optional[str] = None
    is_valid: bool = False
    error_message: Optional[str] = None
    should_reject: bool = False


@dataclass(frozen=True)
class ClassifiedMessage:
    """Result of classifying a raw incoming WebSocket JSON payload."""
    msg_type: Optional[str] = None
    symbols: List[str] = field(default_factory=list)
    timestamp: Optional[str] = None
    is_known: bool = False
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PriceUpdatePayload:
    """Frontend-ready price update transformed from a Redis pub/sub message."""
    symbol: str = ""
    current_price: Decimal = Decimal("0")
    change_amount: Decimal = Decimal("0")
    change_percent: float = 0.0
    volume: int = 0
    timestamp: Optional[str] = None


@dataclass(frozen=True)
class ConnectionStatus:
    """Snapshot of WebSocket connection statistics."""
    total_connections: int = 0
    rooms: Dict[str, int] = field(default_factory=dict)
    active_subscriptions: int = 0


# --- Pure Functions -----------------------------------------------

def validate_token(
    token: Optional[str],
    *,
    allow_anonymous: bool = True,
    decode_fn: Any = None,
) -> TokenValidationResult:
    """Validate a JWT token for WebSocket connections.

    Parameters
    ----------
    token:
        Raw JWT string from the query parameter (may be *None*).
    allow_anonymous:
        When *True* a missing token is treated as anonymous access.
        When *False* a missing token triggers rejection.
    decode_fn:
        Callable ``(token: str, token_type: str) -> obj`` that returns an
        object with a ``.username`` attribute.  Raise any exception on
        failure.

    Returns
    -------
    TokenValidationResult
        Frozen VO carrying validation outcome.
    """
    # Case 1: no token
    if not token:
        if allow_anonymous:
            return TokenValidationResult(
                username=ANONYMOUS_USERNAME,
                is_valid=True,
            )
        return TokenValidationResult(
            error_message="Authentication required",
            should_reject=True,
        )

    # Case 2: token present -- try decoding
    if decode_fn is None:
        return TokenValidationResult(
            error_message="Token decoder not configured",
            should_reject=True,
        )

    try:
        token_data = decode_fn(token, "access")
        return TokenValidationResult(
            username=getattr(token_data, "username", ANONYMOUS_USERNAME),
            is_valid=True,
        )
    except Exception as exc:
        error_msg = str(exc).lower()
        if "expired" in error_msg:
            return TokenValidationResult(
                error_message="Token has expired",
                should_reject=True,
            )
        if "invalid" in error_msg or "could not validate" in error_msg:
            return TokenValidationResult(
                error_message="Invalid or malformed token",
                should_reject=True,
            )
        return TokenValidationResult(
            error_message="Authentication failed",
            should_reject=True,
        )


def classify_client_message(raw: Dict[str, Any]) -> ClassifiedMessage:
    """Parse and classify an incoming WebSocket JSON payload.

    Returns a *ClassifiedMessage* with ``is_known=True`` when the type
    is one of *VALID_CLIENT_MESSAGE_TYPES*.
    """
    msg_type = raw.get("type")
    return ClassifiedMessage(
        msg_type=msg_type,
        symbols=raw.get("symbols", []),
        timestamp=raw.get("timestamp"),
        is_known=msg_type in VALID_CLIENT_MESSAGE_TYPES,
        raw=raw,
    )


def transform_redis_market_data(message: Dict[str, Any]) -> PriceUpdatePayload:
    """Transform a Redis pub/sub market-data message into the frontend format."""
    return PriceUpdatePayload(
        symbol=message.get("symbol", ""),
        current_price=Decimal(str(message.get("price", 0))),
        change_amount=Decimal(str(message.get("change", 0))),
        change_percent=float(message.get("changePercent", 0)),
        volume=int(message.get("volume", 0)),
        timestamp=message.get("timestamp"),
    )


def build_price_update_envelope(payload: PriceUpdatePayload) -> Dict[str, Any]:
    """Wrap a *PriceUpdatePayload* into the JSON envelope the frontend expects.

    Converts Decimal money fields to float at the serialization boundary
    for JSON compatibility (WebSocket send_json uses standard json.dumps).
    """
    return {
        "type": "price_update",
        "symbol": payload.symbol,
        "data": {
            "current_price": float(payload.current_price),
            "change_amount": float(payload.change_amount),
            "change_percent": payload.change_percent,
            "volume": payload.volume,
        },
        "timestamp": payload.timestamp,
    }


def build_connection_status(
    total: int,
    room_counts: Dict[str, int],
    subscription_count: int,
) -> ConnectionStatus:
    """Create an immutable *ConnectionStatus* snapshot."""
    return ConnectionStatus(
        total_connections=total,
        rooms=dict(room_counts),
        active_subscriptions=subscription_count,
    )


def make_client_id(username: str, ws_id: int) -> str:
    """Deterministic client identifier from username and websocket object id."""
    return f"{username}_{ws_id}"


# --- Outbox Event -> WebSocket Room Routing ------------------------

# Maps outbox EventType.value -> (WebSocket room, message type for frontend)
_EVENT_ROOM_MAP: Dict[str, tuple[str, str]] = {
    "order.placed": ("orders", "order_created"),
    "order.filled": ("orders", "order_filled"),
    "order.cancelled": ("orders", "order_cancelled"),
    "position.opened": ("positions", "position_opened"),
    "position.closed": ("positions", "position_closed"),
    "alert.triggered": ("system_alerts", "alert_triggered"),
    "signal.generated": ("system_alerts", "signal_generated"),
    "trade.executed": ("orders", "trade_executed"),
    "balance.updated": ("positions", "balance_updated"),
}


@dataclass(frozen=True)
class OutboxEventEnvelope:
    """Envelope for broadcasting an outbox event over WebSocket."""
    room: str
    message: Dict[str, Any]


def route_outbox_event(
    event_type: str,
    payload: Dict[str, Any],
    event_id: str,
    created_at: Optional[str] = None,
) -> Optional[OutboxEventEnvelope]:
    """Route an outbox event to the correct WebSocket room.

    Parameters
    ----------
    event_type:
        Outbox event type string (e.g. ``"alert.triggered"``).
    payload:
        Deserialized event payload dict.
    event_id:
        Unique event identifier for traceability.
    created_at:
        ISO timestamp of event creation.

    Returns
    -------
    OutboxEventEnvelope | None
        Envelope with target room and formatted message, or *None* if the
        event type is not mapped to any WebSocket room.
    """
    mapping = _EVENT_ROOM_MAP.get(event_type)
    if mapping is None:
        return None

    room, ws_message_type = mapping
    message: Dict[str, Any] = {
        "type": ws_message_type,
        "event_id": event_id,
        "data": payload,
        "timestamp": created_at,
    }
    return OutboxEventEnvelope(room=room, message=message)
