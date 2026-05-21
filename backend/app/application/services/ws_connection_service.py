"""
WebSocket Connection Application Service

Manages client subscription state and provides DI type aliases
for WebSocket infrastructure callables.
"""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Dict, Optional, Set

from shared.core.logger import get_logger

logger = get_logger(__name__)


# --- DI callable type aliases ------------------------------------

DecodeTokenFn = Callable[[str, str], Any]
"""``(token, token_type) -> token_data`` -- raises on failure."""

ConnectWsFn = Callable[..., Awaitable[None]]
"""``(websocket, client_id, room) -> None``"""

DisconnectWsFn = Callable[..., Awaitable[None]]
"""``(websocket) -> None``"""

SendMessageFn = Callable[..., Awaitable[None]]
"""``(message, websocket) -> None``"""

SubscribeChannelFn = Callable[..., Awaitable[None]]
"""``(channel, callback) -> None``"""

UnsubscribeChannelFn = Callable[[str], Awaitable[None]]
"""``(channel) -> None``"""

GetTotalConnectionsFn = Callable[[], int]
"""``() -> int`` -- total WebSocket connections count."""

GetRoomConnectionsFn = Callable[[str], int]
"""``(room) -> int`` -- connections count for a specific room."""

GetActiveRoomsFn = Callable[[], Dict[str, Any]]
"""``() -> dict`` -- active rooms mapping."""


# --- Subscription Registry ---------------------------------------

class SubscriptionRegistry:
    """Thread-safe registry of per-client symbol subscriptions.

    Extracted from the router module to encapsulate the mutable
    ``client_subscriptions`` dict and its asyncio lock.

    Each *client_key* maps to ``{"symbols": set(), "task": asyncio.Task | None}``.
    """

    def __init__(self) -> None:
        self._store: Dict[Any, Dict] = {}
        self._lock = asyncio.Lock()

    # -- read-only ----------------------------------------------

    @property
    def count(self) -> int:
        """Approximate number of registered clients (no lock)."""
        return len(self._store)

    def get_symbols(self, client_key: Any) -> Set[str]:
        """Return a *copy* of the client's subscribed symbols."""
        entry = self._store.get(client_key)
        if entry is None:
            return set()
        return set(entry["symbols"])

    def has_client(self, client_key: Any) -> bool:
        return client_key in self._store

    def is_subscribed(self, client_key: Any, symbol: str) -> bool:
        entry = self._store.get(client_key)
        if entry is None:
            return False
        return symbol in entry["symbols"]

    # -- mutations (lock-guarded) ------------------------------

    async def add_symbols(
        self,
        client_key: Any,
        symbols: list[str],
    ) -> None:
        """Register *symbols* for the client, creating the entry if needed."""
        async with self._lock:
            if client_key not in self._store:
                self._store[client_key] = {"symbols": set(), "task": None}
            for sym in symbols:
                self._store[client_key]["symbols"].add(sym)

    async def remove_symbols(
        self,
        client_key: Any,
        symbols: list[str],
    ) -> None:
        async with self._lock:
            entry = self._store.get(client_key)
            if entry is not None:
                for sym in symbols:
                    entry["symbols"].discard(sym)

    async def set_task(self, client_key: Any, task: asyncio.Task) -> None:
        async with self._lock:
            if client_key not in self._store:
                self._store[client_key] = {"symbols": set(), "task": None}
            self._store[client_key]["task"] = task

    async def get_task(self, client_key: Any) -> Optional[asyncio.Task]:
        async with self._lock:
            entry = self._store.get(client_key)
            if entry is None:
                return None
            return entry.get("task")

    async def remove_client(self, client_key: Any) -> Optional[asyncio.Task]:
        """Remove the client entry and return its task (if any) for cancellation."""
        async with self._lock:
            entry = self._store.pop(client_key, None)
            if entry is None:
                return None
            return entry.get("task")
