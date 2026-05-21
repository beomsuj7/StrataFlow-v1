"""
AI Analysis Application Service

Orchestrates sentiment history management and stock analysis
operations using domain pure functions.
All infrastructure (EntityExtractor, AIService, Crawler) stays injected.
"""
from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence

from shared.core.logger import get_logger

from app.domain.entities.ai_analysis import (
    MAX_SENTIMENT_HISTORY,
    SentimentSnapshot,
    filter_sentiment_history,
)
from shared.core.timezone import KST

logger = get_logger(__name__)


# --- Type aliases for DI callables ------------------------------
ExtractEntitiesFn = Callable[[str, int], Awaitable[List[Any]]]
"""Extract entities from text. Returns list of entity objects with ``to_dict()``."""


# --- Sentiment History Store -------------------------------------

class SentimentHistoryStore:
    """In-memory store for sentiment snapshots.

    Extracted from the router module to decouple mutable state from
    the presentation layer.
    """

    def __init__(self, max_size: int = MAX_SENTIMENT_HISTORY):
        self._snapshots: deque[SentimentSnapshot] = deque(maxlen=max_size)

    def record(
        self,
        sentiment: str,
        score: int,
        source: str = "ai_insights",
        details: Optional[Dict[str, Any]] = None,
    ) -> SentimentSnapshot:
        snapshot = SentimentSnapshot(
            timestamp=datetime.now(KST).isoformat(),
            sentiment=sentiment,
            score=score,
            source=source,
            details=details or {},
        )
        self._snapshots.append(snapshot)
        return snapshot

    def list_all(self) -> List[SentimentSnapshot]:
        return list(self._snapshots)

    def query(self, *, cutoff_iso: str, limit: int = 100) -> List[SentimentSnapshot]:
        return filter_sentiment_history(
            list(self._snapshots), cutoff_iso=cutoff_iso, limit=limit,
        )

    @property
    def total(self) -> int:
        return len(self._snapshots)
