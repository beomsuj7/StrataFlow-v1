"""
Sentiment Signal Provider
=========================

Queries Elasticsearch for news sentiment trends and generates
trading signal adjustments based on sentiment shifts.

Integration:
    Used by TradingEngine to adjust position sizing / entry confidence
    when news sentiment for a symbol shows significant positive or negative bias.

Data Source:
    Elasticsearch `news_articles` index (indexed by DataExporter).
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)


@dataclass(frozen=True)
class SentimentSignal:
    """Sentiment-based signal for a single symbol."""
    symbol: str
    score: float  # -1.0 (very negative) to +1.0 (very positive)
    confidence: float  # 0.0 to 1.0 (based on article count)
    article_count: int
    avg_positive_prob: float
    avg_negative_prob: float
    period_hours: int
    generated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class SentimentSignalConfig:
    """Configuration for sentiment signal generation."""
    # Lookback period
    recent_hours: int = 24
    # Minimum articles to generate signal
    min_articles: int = 3
    # Thresholds for signal generation
    bullish_threshold: float = 0.65  # avg positive_prob above this = bullish
    bearish_threshold: float = 0.55  # avg negative_prob above this = bearish
    # Signal weight in overall strategy
    max_weight: float = 0.3  # max contribution to position sizing
    # Cache duration (avoid hammering ES)
    cache_ttl_seconds: int = 300  # 5 minutes


class SentimentSignalProvider:
    """
    Provides sentiment-based trading signals by querying Elasticsearch.

    Usage:
        provider = SentimentSignalProvider()
        signals = await provider.get_signals(["005930", "000660"])
        for signal in signals:
            if signal.score > 0.3:
                # Increase position size confidence
                ...
    """

    def __init__(self, config: Optional[SentimentSignalConfig] = None):
        self.config = config or SentimentSignalConfig()
        self._cache: Dict[str, SentimentSignal] = {}
        self._cache_updated_at: Optional[datetime] = None
        self._es_available: Optional[bool] = None

    async def get_signals(self, symbols: List[str]) -> List[SentimentSignal]:
        """
        Get sentiment signals for given symbols.

        Returns cached results if within TTL, otherwise queries ES.
        """
        now = datetime.now(timezone.utc)

        # Check cache freshness
        if self._cache_updated_at:
            elapsed = (now - self._cache_updated_at).total_seconds()
            if elapsed < self.config.cache_ttl_seconds:
                return [self._cache[s] for s in symbols if s in self._cache]

        # Refresh from ES
        await self._refresh_signals(symbols)
        return [self._cache[s] for s in symbols if s in self._cache]

    async def get_signal(self, symbol: str) -> Optional[SentimentSignal]:
        """Get sentiment signal for a single symbol."""
        signals = await self.get_signals([symbol])
        return signals[0] if signals else None

    async def _refresh_signals(self, symbols: List[str]) -> None:
        """Query ES for fresh sentiment data."""
        try:
            from elasticsearch import AsyncElasticsearch

            es_url = getattr(settings, 'elasticsearch_url', 'http://localhost:9200')
            es_user = getattr(settings, 'elasticsearch_user', 'elastic')
            es_pass = getattr(settings, 'elasticsearch_password', '')

            es = AsyncElasticsearch(
                [es_url],
                basic_auth=(es_user, es_pass) if es_pass else None,
                verify_certs=False,
                request_timeout=10,
            )

            try:
                # Aggregate sentiment per symbol for recent period
                body = {
                    "size": 0,
                    "query": {"bool": {"filter": [
                        {"range": {"published_at": {"gte": f"now-{self.config.recent_hours}h"}}},
                        {"terms": {"symbols": symbols}},
                    ]}},
                    "aggs": {
                        "by_symbol": {
                            "terms": {"field": "symbols", "size": len(symbols) + 10},
                            "aggs": {
                                "avg_positive": {"avg": {"field": "positive_prob"}},
                                "avg_negative": {"avg": {"field": "negative_prob"}},
                                "avg_neutral": {"avg": {"field": "neutral_prob"}},
                            },
                        }
                    },
                }

                response = await es.search(index="news_articles", body=body)
                buckets = response.get("aggregations", {}).get("by_symbol", {}).get("buckets", [])

                now = datetime.now(timezone.utc)
                for bucket in buckets:
                    sym = bucket["key"]
                    count = bucket["doc_count"]
                    avg_pos = bucket.get("avg_positive", {}).get("value") or 0.5
                    avg_neg = bucket.get("avg_negative", {}).get("value") or 0.5

                    if count < self.config.min_articles:
                        continue

                    # Calculate signal score: positive bias = positive, negative bias = negative
                    score = self._calculate_score(avg_pos, avg_neg)
                    confidence = self._calculate_confidence(count)

                    self._cache[sym] = SentimentSignal(
                        symbol=sym,
                        score=score,
                        confidence=confidence,
                        article_count=count,
                        avg_positive_prob=round(avg_pos, 4),
                        avg_negative_prob=round(avg_neg, 4),
                        period_hours=self.config.recent_hours,
                        generated_at=now,
                    )

                self._cache_updated_at = now
                self._es_available = True
                logger.debug(
                    "Sentiment signals refreshed: %d symbols, %d signals generated",
                    len(symbols), len(buckets),
                )

            finally:
                await es.close()

        except ImportError:
            logger.warning("elasticsearch package not installed — sentiment signals disabled")
            self._es_available = False
        except Exception as exc:
            logger.warning("Sentiment signal refresh failed: %s", exc)
            self._es_available = False

    def _calculate_score(self, avg_positive: float, avg_negative: float) -> float:
        """
        Calculate sentiment score from -1.0 to +1.0.

        Logic:
        - If avg_positive > bullish_threshold: positive score
        - If avg_negative > bearish_threshold: negative score
        - Otherwise: neutral (near 0)
        """
        if avg_positive >= self.config.bullish_threshold:
            # Scale from threshold→1.0 to 0→1.0
            raw = (avg_positive - self.config.bullish_threshold) / (1.0 - self.config.bullish_threshold)
            return min(1.0, raw)
        elif avg_negative >= self.config.bearish_threshold:
            raw = (avg_negative - self.config.bearish_threshold) / (1.0 - self.config.bearish_threshold)
            return max(-1.0, -raw)
        else:
            # Neutral zone
            return (avg_positive - avg_negative) * 0.5

    def _calculate_confidence(self, article_count: int) -> float:
        """
        Calculate confidence based on article volume.

        More articles = higher confidence (capped at 1.0).
        """
        # Sigmoid-like scaling: 3 articles = 0.3, 10 = 0.7, 20+ = 0.95
        if article_count <= 0:
            return 0.0
        return min(1.0, 1.0 - (1.0 / (1.0 + article_count * 0.15)))

    def get_position_adjustment(self, signal: SentimentSignal) -> float:
        """
        Calculate position size adjustment factor based on sentiment signal.

        Returns:
            Multiplier adjustment: e.g., +0.2 means increase position by 20%,
            -0.15 means decrease by 15%.
        """
        return signal.score * signal.confidence * self.config.max_weight

    @property
    def is_available(self) -> bool:
        """Whether ES is reachable and signals can be generated."""
        return self._es_available is True
