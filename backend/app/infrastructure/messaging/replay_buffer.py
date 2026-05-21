"""
WebSocket Message Replay Buffer
=================================

Stores recent messages per room in a bounded ring buffer so that
reconnecting clients can catch up on missed events.

Usage::

    buffer = get_replay_buffer()
    buffer.push("market_data", {"type": "price_update", ...})
    missed = buffer.get_since(room="market_data", since_seq=42)
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)

_DEFAULT_MAX_SIZE = 200  # messages per room


@dataclass(frozen=True)
class ReplayEntry:
    """Single entry in the replay buffer."""
    seq: int            # monotonically increasing sequence number (per room)
    timestamp: float    # epoch seconds
    payload: Dict[str, Any]


class ReplayBuffer:
    """
    Bounded per-room message ring buffer.

    Thread-safety note: This is intended to be used within a single asyncio
    event loop, so no locking is required.  For multi-process deployments
    a Redis Streams-based implementation should replace this.
    """

    def __init__(self, max_size: int = _DEFAULT_MAX_SIZE) -> None:
        self._max_size = max_size
        # room -> deque[ReplayEntry]
        self._buffers: Dict[str, deque[ReplayEntry]] = {}
        # room -> latest sequence number
        self._sequences: Dict[str, int] = {}

    # ------------------------------------------------------------------
    # Write
    # ------------------------------------------------------------------

    def push(self, room: str, message: Dict[str, Any]) -> int:
        """
        Append *message* to the replay buffer for *room*.

        Returns the assigned sequence number.
        """
        if room not in self._buffers:
            self._buffers[room] = deque(maxlen=self._max_size)
            self._sequences[room] = 0

        seq = self._sequences[room] + 1
        self._sequences[room] = seq

        entry = ReplayEntry(seq=seq, timestamp=time.time(), payload=message)
        self._buffers[room].append(entry)
        return seq

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_since(
        self,
        room: str,
        since_seq: int = 0,
        limit: int | None = None,
    ) -> List[Dict[str, Any]]:
        """
        Return messages with *seq > since_seq*.

        Each returned dict includes ``_seq`` and ``_ts`` metadata keys so
        the client can track its own cursor.
        """
        buf = self._buffers.get(room)
        if not buf:
            return []

        result: List[Dict[str, Any]] = []
        for entry in buf:
            if entry.seq <= since_seq:
                continue
            enriched = {**entry.payload, "_seq": entry.seq, "_ts": entry.timestamp}
            result.append(enriched)
            if limit is not None and len(result) >= limit:
                break
        return result

    def get_latest(self, room: str, count: int = 50) -> List[Dict[str, Any]]:
        """Return the last *count* messages for *room*."""
        buf = self._buffers.get(room)
        if not buf:
            return []
        entries = list(buf)[-count:]
        return [{**e.payload, "_seq": e.seq, "_ts": e.timestamp} for e in entries]

    # ------------------------------------------------------------------
    # Info
    # ------------------------------------------------------------------

    def latest_seq(self, room: str) -> int:
        """Return the latest sequence number for *room* (0 if none)."""
        return self._sequences.get(room, 0)

    def size(self, room: str) -> int:
        """Return number of buffered messages for *room*."""
        buf = self._buffers.get(room)
        return len(buf) if buf else 0

    def clear(self, room: str | None = None) -> None:
        """Clear buffer for a specific room, or all rooms if None."""
        if room is not None:
            self._buffers.pop(room, None)
            self._sequences.pop(room, None)
        else:
            self._buffers.clear()
            self._sequences.clear()


# ============================================================================
# Singleton
# ============================================================================

_replay_buffer: Optional[ReplayBuffer] = None


def get_replay_buffer(max_size: int = _DEFAULT_MAX_SIZE) -> ReplayBuffer:
    """Get (or create) the singleton ReplayBuffer."""
    global _replay_buffer
    if _replay_buffer is None:
        _replay_buffer = ReplayBuffer(max_size=max_size)
    return _replay_buffer
