"""
News Search API Router (Elasticsearch NLP)
============================================

Provides full-text search over news articles indexed in Elasticsearch
with Nori Korean tokenizer support and sentiment filtering.

Endpoints:
    GET /api/v1/search/news -- Search news articles
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from shared.core.logger import get_logger
from app.infrastructure.external.connections import ElasticsearchConnectionManager

logger = get_logger(__name__)

# Singleton ES connection manager -- reused across all requests
_es_manager = ElasticsearchConnectionManager()

router = APIRouter(
    prefix="/search",
    tags=["Search"],
)


# =====================================
# Schemas
# =====================================


class NewsSearchResult(BaseModel):
    """Single news search result."""
    article_id: str = Field(..., description="Article unique ID")
    title: str = Field("", description="Article title")
    summary: Optional[str] = Field(None, description="Article summary")
    source: Optional[str] = Field(None, description="News source")
    url: Optional[str] = Field(None, description="Article URL")
    published_at: Optional[str] = Field(None, description="Publication date")
    symbols: List[str] = Field(default_factory=list, description="Related stock symbols")
    sentiment: Optional[str] = Field(None, description="Sentiment label (positive/negative/neutral)")
    sentiment_score: Optional[float] = Field(None, description="Sentiment confidence score")
    highlight: Dict[str, List[str]] = Field(default_factory=dict, description="Search highlight fragments")
    score: float = Field(0.0, description="Relevance score")


class NewsSearchResponse(BaseModel):
    """News search response."""
    total: int = Field(0, description="Total matching articles")
    results: List[NewsSearchResult] = Field(default_factory=list, description="Search results")
    query: str = Field("", description="Original query string")
    took_ms: int = Field(0, description="Search execution time in milliseconds")


# =====================================
# Endpoints
# =====================================


@router.get(
    "/news",
    response_model=NewsSearchResponse,
    summary="Search news articles with NLP (Nori)",
    description="""
    Full-text search over news articles using Elasticsearch with Korean NLP support.

    Features:
    - **Nori tokenizer** for Korean morphological analysis
    - **Synonym expansion** (삼성 -> 삼성전자, Samsung)
    - **Sentiment filtering** (positive / negative / neutral)
    - **Symbol filtering** (e.g., 005930 for Samsung Electronics)
    - **Highlighted** search result fragments
    
    Searches across title, content, and summary fields.
    """,
)
async def search_news(
    q: str = Query(..., description="Search query (Korean or English)", min_length=1, max_length=500),
    symbols: Optional[str] = Query(None, description="Comma-separated stock symbols (e.g., 005930,000660)"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment: positive, negative, neutral"),
    date_from: Optional[str] = Query(None, description="Start date (ISO format, e.g., 2026-03-01)"),
    date_to: Optional[str] = Query(None, description="End date (ISO format)"),
    source: Optional[str] = Query(None, description="Filter by news source (e.g., naver, dart)"),
    page: int = Query(1, ge=1, le=100, description="Page number"),
    size: int = Query(20, ge=1, le=100, description="Results per page"),
) -> NewsSearchResponse:
    """Search news articles in Elasticsearch."""
    es_client = None

    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            logger.warning("Elasticsearch not available")
            return NewsSearchResponse(query=q, total=0, results=[], took_ms=0)

        # Build ES query
        # Use Nori sub-fields if available, fallback to base fields
        search_fields = [
            "title^3",
            "title.nori^2.5",
            "title.nori_synonym^2",
            "summary^1.5",
            "summary.nori^1.2",
            "summary.nori_synonym",
            "content^1",
            "content.nori",
        ]

        must_clauses = [
            {
                "multi_match": {
                    "query": q,
                    "fields": search_fields,
                    "type": "best_fields",
                    "fuzziness": "AUTO",
                    "lenient": True,
                }
            }
        ]

        filter_clauses = []

        # Symbol filter
        if symbols:
            symbol_list = [s.strip() for s in symbols.split(",") if s.strip()]
            if symbol_list:
                filter_clauses.append({"terms": {"symbols": symbol_list}})

        # Sentiment filter (field is keyword type in Nori mapping)
        if sentiment and sentiment.lower() in ("positive", "negative", "neutral"):
            filter_clauses.append({"term": {"sentiment": sentiment.lower()}})

        # Source filter (field is keyword type in Nori mapping)
        if source:
            filter_clauses.append({"term": {"source": source}})

        # Date range filter
        date_range: Dict[str, Any] = {}
        if date_from:
            date_range["gte"] = date_from
        if date_to:
            date_range["lte"] = date_to
        if date_range:
            filter_clauses.append({"range": {"published_at": date_range}})

        body: Dict[str, Any] = {
            "query": {
                "bool": {
                    "must": must_clauses,
                    "filter": filter_clauses,
                }
            },
            "highlight": {
                "fields": {
                    "title": {"number_of_fragments": 1},
                    "content": {"number_of_fragments": 3, "fragment_size": 150},
                    "summary": {"number_of_fragments": 1},
                },
                "pre_tags": ["<em>"],
                "post_tags": ["</em>"],
            },
            "sort": [
                {"_score": "desc"},
                {"published_at": "desc"},
            ],
            "from": (page - 1) * size,
            "size": size,
        }

        response = await es_client.search(index="news_articles", body=body)

        hits = response.get("hits", {})
        total = hits.get("total", {}).get("value", 0)
        took_ms = response.get("took", 0)

        results = []
        for hit in hits.get("hits", []):
            src = hit.get("_source", {})
            results.append(
                NewsSearchResult(
                    article_id=src.get("article_id", hit.get("_id", "")),
                    title=src.get("title", ""),
                    summary=src.get("summary"),
                    source=src.get("source"),
                    url=src.get("url"),
                    published_at=src.get("published_at"),
                    symbols=src.get("symbols", []),
                    sentiment=src.get("sentiment"),
                    sentiment_score=src.get("sentiment_score"),
                    highlight=hit.get("highlight", {}),
                    score=hit.get("_score", 0.0),
                )
            )

        logger.info(
            "News search completed",
            query=q,
            total=total,
            returned=len(results),
            took_ms=took_ms,
        )

        return NewsSearchResponse(
            total=total,
            results=results,
            query=q,
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("News search failed: %s", exc)
        return NewsSearchResponse(query=q, total=0, results=[], took_ms=0)

    finally:
        # Singleton manager keeps connection alive -- no per-request close
        pass


# =====================================
# Sentiment Trend Aggregation
# =====================================


class SentimentBucket(BaseModel):
    """Single time bucket in sentiment trend."""
    date: str = Field(..., description="Bucket date (ISO)")
    avg_positive: float = Field(0.0, description="Average positive probability")
    avg_negative: float = Field(0.0, description="Average negative probability")
    avg_neutral: float = Field(0.0, description="Average neutral probability")
    article_count: int = Field(0, description="Number of articles in bucket")


class SentimentTrendResponse(BaseModel):
    """Sentiment trend aggregation response."""
    symbol: Optional[str] = Field(None, description="Filtered symbol (null = all)")
    interval: str = Field("day", description="Aggregation interval")
    buckets: List[SentimentBucket] = Field(default_factory=list)
    total_articles: int = Field(0, description="Total articles in range")
    took_ms: int = Field(0, description="ES query time in ms")


class SentimentSpikeItem(BaseModel):
    """Stock with unusual sentiment change."""
    symbol: str
    avg_positive: float
    avg_negative: float
    article_count: int
    sentiment_change: float = Field(0.0, description="Change vs previous period")


class SentimentSpikesResponse(BaseModel):
    """Stocks with unusual sentiment spikes."""
    period_hours: int = Field(24, description="Analysis period in hours")
    spikes: List[SentimentSpikeItem] = Field(default_factory=list)
    took_ms: int = Field(0)


@router.get(
    "/news/sentiment-trend",
    response_model=SentimentTrendResponse,
    summary="Get sentiment trend over time",
    description="""
    Aggregate news sentiment over time using Elasticsearch date_histogram.
    Returns average positive/negative/neutral probabilities per time bucket.
    Useful for detecting sentiment shifts for specific stocks.
    """,
)
async def get_sentiment_trend(
    symbol: Optional[str] = Query(None, description="Stock symbol (e.g., 005930). Omit for all."),
    days: int = Query(7, ge=1, le=90, description="Number of days to look back"),
    interval: str = Query("day", description="Aggregation interval: hour, day, week"),
) -> SentimentTrendResponse:
    """Aggregate sentiment trend from ES."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return SentimentTrendResponse(symbol=symbol, interval=interval)

        # Validate interval
        valid_intervals = {"hour": "1h", "day": "1d", "week": "1w"}
        es_interval = valid_intervals.get(interval, "1d")

        # Build query
        filter_clauses: List[Dict[str, Any]] = [
            {"range": {"published_at": {"gte": f"now-{days}d"}}}
        ]
        if symbol:
            filter_clauses.append({"terms": {"symbols": [symbol.strip()]}})

        # Determine histogram interval type
        calendar_intervals = {"1d", "1w"}
        interval_key = "calendar_interval" if es_interval in calendar_intervals else "fixed_interval"

        body = {
            "size": 0,
            "query": {"bool": {"filter": filter_clauses}},
            "aggs": {
                "sentiment_over_time": {
                    "date_histogram": {
                        "field": "published_at",
                        interval_key: es_interval,
                        "min_doc_count": 0,
                    },
                    "aggs": {
                        "avg_positive": {"avg": {"field": "positive_prob"}},
                        "avg_negative": {"avg": {"field": "negative_prob"}},
                        "avg_neutral": {"avg": {"field": "neutral_prob"}},
                    },
                }
            },
        }

        response = await es_client.search(index="news_articles", body=body)

        # Parse aggregation results
        agg = response.get("aggregations", {}).get("sentiment_over_time", {})
        buckets_raw = agg.get("buckets", [])
        total_hits = response.get("hits", {}).get("total", {}).get("value", 0)
        took_ms = response.get("took", 0)

        buckets = []
        for b in buckets_raw:
            buckets.append(SentimentBucket(
                date=b.get("key_as_string", ""),
                avg_positive=b.get("avg_positive", {}).get("value") or 0.0,
                avg_negative=b.get("avg_negative", {}).get("value") or 0.0,
                avg_neutral=b.get("avg_neutral", {}).get("value") or 0.0,
                article_count=b.get("doc_count", 0),
            ))

        return SentimentTrendResponse(
            symbol=symbol,
            interval=interval,
            buckets=buckets,
            total_articles=total_hits,
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Sentiment trend query failed: %s", exc)
        return SentimentTrendResponse(symbol=symbol, interval=interval)


@router.get(
    "/news/sentiment-spikes",
    response_model=SentimentSpikesResponse,
    summary="Detect stocks with unusual sentiment changes",
    description="""
    Identifies stocks whose news sentiment has significantly changed
    in the recent period compared to the prior period.
    Useful as a trading signal input.
    """,
)
async def get_sentiment_spikes(
    hours: int = Query(24, ge=1, le=168, description="Recent period in hours"),
    min_articles: int = Query(3, ge=1, le=50, description="Min articles to be considered"),
    threshold: float = Query(0.15, ge=0.01, le=1.0, description="Min sentiment change to report"),
) -> SentimentSpikesResponse:
    """Find stocks with abnormal sentiment shifts."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return SentimentSpikesResponse(period_hours=hours)

        # Query recent period: per-symbol sentiment average
        recent_body = {
            "size": 0,
            "query": {"bool": {"filter": [
                {"range": {"published_at": {"gte": f"now-{hours}h"}}},
                {"exists": {"field": "symbols"}},
            ]}},
            "aggs": {
                "by_symbol": {
                    "terms": {"field": "symbols", "size": 200, "min_doc_count": min_articles},
                    "aggs": {
                        "avg_positive": {"avg": {"field": "positive_prob"}},
                        "avg_negative": {"avg": {"field": "negative_prob"}},
                    },
                }
            },
        }

        # Query prior period (same length, right before recent)
        prior_body = {
            "size": 0,
            "query": {"bool": {"filter": [
                {"range": {"published_at": {"gte": f"now-{hours * 2}h", "lt": f"now-{hours}h"}}},
                {"exists": {"field": "symbols"}},
            ]}},
            "aggs": {
                "by_symbol": {
                    "terms": {"field": "symbols", "size": 200, "min_doc_count": 1},
                    "aggs": {
                        "avg_positive": {"avg": {"field": "positive_prob"}},
                    },
                }
            },
        }

        recent_resp = await es_client.search(index="news_articles", body=recent_body)
        prior_resp = await es_client.search(index="news_articles", body=prior_body)
        took_ms = recent_resp.get("took", 0) + prior_resp.get("took", 0)

        # Build prior baseline
        prior_map: Dict[str, float] = {}
        for b in prior_resp.get("aggregations", {}).get("by_symbol", {}).get("buckets", []):
            prior_map[b["key"]] = b.get("avg_positive", {}).get("value") or 0.5

        # Compare recent vs prior
        spikes = []
        for b in recent_resp.get("aggregations", {}).get("by_symbol", {}).get("buckets", []):
            sym = b["key"]
            recent_pos = b.get("avg_positive", {}).get("value") or 0.5
            recent_neg = b.get("avg_negative", {}).get("value") or 0.5
            prior_pos = prior_map.get(sym, 0.5)
            change = recent_pos - prior_pos

            if abs(change) >= threshold:
                spikes.append(SentimentSpikeItem(
                    symbol=sym,
                    avg_positive=round(recent_pos, 4),
                    avg_negative=round(recent_neg, 4),
                    article_count=b.get("doc_count", 0),
                    sentiment_change=round(change, 4),
                ))

        # Sort by absolute change descending
        spikes.sort(key=lambda x: abs(x.sentiment_change), reverse=True)

        return SentimentSpikesResponse(
            period_hours=hours,
            spikes=spikes[:30],
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Sentiment spikes query failed: %s", exc)
        return SentimentSpikesResponse(period_hours=hours)


# =====================================
# Trading Journal Search
# =====================================

_JOURNAL_INDEX = "trading_journal"


class JournalSearchResult(BaseModel):
    """Single journal search result."""
    entry_id: str
    timestamp: Optional[str] = None
    symbol: str
    side: str
    quantity: int = 0
    price: float = 0.0
    trigger_strategy_name: Optional[str] = None
    trigger_condition: Optional[str] = None
    status: Optional[str] = None
    realized_pnl: Optional[float] = None
    pnl_percentage: Optional[float] = None
    notes: Optional[str] = None
    highlight: Optional[Dict[str, List[str]]] = None


class JournalSearchResponse(BaseModel):
    """Journal search response."""
    query: str
    total: int = 0
    results: List[JournalSearchResult] = Field(default_factory=list)
    took_ms: int = 0


@router.get(
    "/journal",
    response_model=JournalSearchResponse,
    summary="Search trading journal entries",
    description="""
    Full-text search over trading journal entries (trigger_condition, notes).
    Also supports filtering by symbol, side, strategy, and date range.
    """,
)
async def search_journal(
    q: str = Query("", description="Search query (Korean/English). Searches trigger_condition, notes."),
    symbol: Optional[str] = Query(None, description="Filter by stock symbol"),
    side: Optional[str] = Query(None, description="Filter by side: BUY or SELL"),
    strategy: Optional[str] = Query(None, description="Filter by trigger_strategy_name"),
    days: int = Query(30, ge=1, le=365, description="Look back N days"),
    size: int = Query(20, ge=1, le=100, description="Results per page"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
) -> JournalSearchResponse:
    """Search journal via Elasticsearch."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return JournalSearchResponse(query=q)

        must_clauses: List[Dict[str, Any]] = []
        filter_clauses: List[Dict[str, Any]] = [
            {"range": {"timestamp": {"gte": f"now-{days}d"}}},
        ]

        if q.strip():
            must_clauses.append({
                "multi_match": {
                    "query": q.strip(),
                    "fields": ["trigger_condition^2", "notes", "trigger_strategy_name"],
                    "type": "best_fields",
                    "fuzziness": "AUTO",
                }
            })

        if symbol:
            filter_clauses.append({"term": {"symbol": symbol.strip()}})
        if side:
            filter_clauses.append({"term": {"side": side.strip().upper()}})
        if strategy:
            filter_clauses.append({"term": {"trigger_strategy_name": strategy.strip()}})

        body: Dict[str, Any] = {
            "query": {
                "bool": {
                    "must": must_clauses if must_clauses else [{"match_all": {}}],
                    "filter": filter_clauses,
                }
            },
            "sort": [{"timestamp": {"order": "desc"}}],
            "size": size,
            "from": offset,
        }

        if q.strip():
            body["highlight"] = {
                "fields": {
                    "trigger_condition": {"fragment_size": 200},
                    "notes": {"fragment_size": 200},
                }
            }

        response = await es_client.search(index=_JOURNAL_INDEX, body=body)
        hits = response.get("hits", {})
        total = hits.get("total", {}).get("value", 0)
        took_ms = response.get("took", 0)

        results = []
        for hit in hits.get("hits", []):
            src = hit.get("_source", {})
            results.append(JournalSearchResult(
                entry_id=src.get("entry_id", hit.get("_id", "")),
                timestamp=src.get("timestamp"),
                symbol=src.get("symbol", ""),
                side=src.get("side", ""),
                quantity=src.get("quantity", 0),
                price=src.get("price", 0.0),
                trigger_strategy_name=src.get("trigger_strategy_name"),
                trigger_condition=src.get("trigger_condition"),
                status=src.get("status"),
                realized_pnl=src.get("realized_pnl"),
                pnl_percentage=src.get("pnl_percentage"),
                notes=src.get("notes"),
                highlight=hit.get("highlight"),
            ))

        return JournalSearchResponse(
            query=q,
            total=total,
            results=results,
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Journal search failed: %s", exc)
        return JournalSearchResponse(query=q)


# =====================================
# Global Search (Cmd+K)
# =====================================

_GLOBAL_INDICES = ["news_articles", "trading_journal"]


class GlobalSearchHit(BaseModel):
    """Single hit from global search."""
    doc_type: str = Field(..., description="Source type: news, journal, backtest, etc.")
    id: str
    title: str = ""
    snippet: str = ""
    symbol: Optional[str] = None
    timestamp: Optional[str] = None
    score: float = 0.0
    url: Optional[str] = None


class GlobalSearchResponse(BaseModel):
    """Global search response combining multiple indices."""
    query: str
    total: int = 0
    results: List[GlobalSearchHit] = Field(default_factory=list)
    took_ms: int = 0


@router.get(
    "/global",
    response_model=GlobalSearchResponse,
    summary="Global search across all indices (Cmd+K)",
    description="""
    Searches across news, journal, backtest results, and market data indices.
    Returns unified results ranked by relevance. Designed for Cmd+K omni-search.
    """,
)
async def global_search(
    q: str = Query(..., min_length=1, max_length=200, description="Search query"),
    doc_types: Optional[str] = Query(None, description="Comma-separated doc types to filter: news,journal"),
    size: int = Query(10, ge=1, le=50, description="Number of results"),
) -> GlobalSearchResponse:
    """Multi-index global search."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return GlobalSearchResponse(query=q)

        # Determine which indices to search
        indices = list(_GLOBAL_INDICES)
        if doc_types:
            type_map = {"news": "news_articles", "journal": "trading_journal"}
            requested = [t.strip() for t in doc_types.split(",")]
            indices = [type_map[t] for t in requested if t in type_map]
            if not indices:
                indices = list(_GLOBAL_INDICES)

        # Multi-index search body
        body: Dict[str, Any] = {
            "query": {
                "multi_match": {
                    "query": q.strip(),
                    "fields": [
                        "title^3",
                        "summary^2",
                        "content",
                        "trigger_condition^2",
                        "notes",
                        "trigger_strategy_name",
                    ],
                    "type": "best_fields",
                    "fuzziness": "AUTO",
                }
            },
            "size": size,
            "highlight": {
                "fields": {
                    "title": {"fragment_size": 100, "number_of_fragments": 1},
                    "summary": {"fragment_size": 150, "number_of_fragments": 1},
                    "content": {"fragment_size": 150, "number_of_fragments": 1},
                    "trigger_condition": {"fragment_size": 150, "number_of_fragments": 1},
                    "notes": {"fragment_size": 150, "number_of_fragments": 1},
                },
            },
        }

        index_str = ",".join(indices)
        response = await es_client.search(index=index_str, body=body, ignore_unavailable=True)
        hits = response.get("hits", {})
        total = hits.get("total", {}).get("value", 0)
        took_ms = response.get("took", 0)

        results = []
        for hit in hits.get("hits", []):
            src = hit.get("_source", {})
            index_name = hit.get("_index", "")
            highlight = hit.get("highlight", {})

            # Determine doc_type from index
            if "news" in index_name:
                dtype = "news"
                title = src.get("title", "")
                snippet = (highlight.get("summary") or highlight.get("content") or [src.get("summary", "")])[0]
                symbol = (src.get("symbols") or [None])[0] if src.get("symbols") else None
                url = src.get("url")
            elif "journal" in index_name:
                dtype = "journal"
                title = f"{src.get('side', '')} {src.get('symbol', '')} - {src.get('trigger_strategy_name', '')}"
                snippet = (highlight.get("trigger_condition") or highlight.get("notes") or [src.get("trigger_condition", "")])[0]
                symbol = src.get("symbol")
                url = None
            else:
                dtype = "other"
                title = src.get("title", hit.get("_id", ""))
                snippet = ""
                symbol = src.get("symbol")
                url = None

            results.append(GlobalSearchHit(
                doc_type=dtype,
                id=hit.get("_id", ""),
                title=title,
                snippet=snippet,
                symbol=symbol,
                timestamp=src.get("published_at") or src.get("timestamp"),
                score=hit.get("_score", 0.0),
                url=url,
            ))

        return GlobalSearchResponse(
            query=q,
            total=total,
            results=results,
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Global search failed: %s", exc)
        return GlobalSearchResponse(query=q)


# =====================================
# Backtest Results Search
# =====================================

_BACKTEST_INDEX = "backtest_results"


class BacktestSearchResult(BaseModel):
    """Single backtest search result."""
    backtest_id: str
    strategy_id: Optional[str] = None
    strategy_name: Optional[str] = None
    strategy_type: Optional[str] = None
    symbols: List[str] = Field(default_factory=list)
    completed_at: Optional[str] = None
    total_return_pct: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    win_rate: float = 0.0
    total_trades: int = 0


class BacktestSearchResponse(BaseModel):
    """Backtest search response."""
    total: int = 0
    results: List[BacktestSearchResult] = Field(default_factory=list)
    took_ms: int = 0


@router.get(
    "/backtests",
    response_model=BacktestSearchResponse,
    summary="Search backtest results",
    description="Search and filter past backtest results stored in Elasticsearch.",
)
async def search_backtests(
    strategy_type: Optional[str] = Query(None, description="Filter by strategy type"),
    symbol: Optional[str] = Query(None, description="Filter by symbol"),
    min_return: Optional[float] = Query(None, description="Minimum return percentage"),
    min_sharpe: Optional[float] = Query(None, description="Minimum Sharpe ratio"),
    size: int = Query(20, ge=1, le=100),
    sort_by: str = Query("completed_at", description="Sort field: completed_at, total_return_pct, sharpe_ratio, win_rate"),
) -> BacktestSearchResponse:
    """Search backtest results via Elasticsearch."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return BacktestSearchResponse()

        filter_clauses: List[Dict[str, Any]] = []

        if strategy_type:
            filter_clauses.append({"term": {"strategy_type": strategy_type.upper()}})
        if symbol:
            filter_clauses.append({"terms": {"symbols": [symbol.strip()]}})
        if min_return is not None:
            filter_clauses.append({"range": {"total_return_pct": {"gte": min_return}}})
        if min_sharpe is not None:
            filter_clauses.append({"range": {"sharpe_ratio": {"gte": min_sharpe}}})

        body: Dict[str, Any] = {
            "query": {
                "bool": {"filter": filter_clauses} if filter_clauses else {"match_all": {}}
            },
            "sort": [{sort_by: {"order": "desc"}}],
            "size": size,
        }

        response = await es_client.search(index=_BACKTEST_INDEX, body=body, ignore_unavailable=True)
        hits = response.get("hits", {})
        total = hits.get("total", {}).get("value", 0)
        took_ms = response.get("took", 0)

        results = []
        for hit in hits.get("hits", []):
            src = hit.get("_source", {})
            results.append(BacktestSearchResult(
                backtest_id=src.get("backtest_id", hit.get("_id", "")),
                strategy_id=src.get("strategy_id"),
                strategy_name=src.get("strategy_name"),
                strategy_type=src.get("strategy_type"),
                symbols=src.get("symbols", []),
                completed_at=src.get("completed_at"),
                total_return_pct=src.get("total_return_pct", 0),
                sharpe_ratio=src.get("sharpe_ratio", 0),
                max_drawdown_pct=src.get("max_drawdown_pct", 0),
                win_rate=src.get("win_rate", 0),
                total_trades=src.get("total_trades", 0),
            ))

        return BacktestSearchResponse(total=total, results=results, took_ms=took_ms)

    except Exception as exc:
        logger.error("Backtest search failed: %s", exc)
        return BacktestSearchResponse()


# =====================================
# Market Data Statistics
# =====================================

_MARKET_INDEX = "market_data"


class MarketStatsBucket(BaseModel):
    """Aggregated market stats for a symbol."""
    symbol: str
    avg_close: float = 0.0
    max_high: float = 0.0
    min_low: float = 0.0
    total_volume: int = 0
    data_points: int = 0
    volatility: float = 0.0  # (max_high - min_low) / avg_close


class MarketStatsResponse(BaseModel):
    """Market data aggregation response."""
    symbols: List[str] = Field(default_factory=list)
    days: int = 30
    stats: List[MarketStatsBucket] = Field(default_factory=list)
    took_ms: int = 0


@router.get(
    "/market/stats",
    response_model=MarketStatsResponse,
    summary="Get aggregated market statistics from ES",
    description="""
    Retrieves aggregated OHLCV statistics per symbol from Elasticsearch.
    Useful for screener-like overviews and volatility analysis.
    """,
)
async def get_market_stats(
    symbols: str = Query(..., description="Comma-separated symbol list (e.g., 005930,000660)"),
    days: int = Query(30, ge=1, le=365, description="Lookback days"),
) -> MarketStatsResponse:
    """Aggregate market statistics from ES."""
    es_client = None
    symbol_list = [s.strip() for s in symbols.split(",") if s.strip()]
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return MarketStatsResponse(symbols=symbol_list, days=days)

        body: Dict[str, Any] = {
            "size": 0,
            "query": {"bool": {"filter": [
                {"terms": {"symbol": symbol_list}},
                {"range": {"timestamp": {"gte": f"now-{days}d"}}},
            ]}},
            "aggs": {
                "by_symbol": {
                    "terms": {"field": "symbol", "size": len(symbol_list) + 10},
                    "aggs": {
                        "avg_close": {"avg": {"field": "close_price"}},
                        "max_high": {"max": {"field": "high_price"}},
                        "min_low": {"min": {"field": "low_price"}},
                        "total_volume": {"sum": {"field": "volume"}},
                    },
                }
            },
        }

        response = await es_client.search(index=_MARKET_INDEX, body=body, ignore_unavailable=True)
        took_ms = response.get("took", 0)
        buckets = response.get("aggregations", {}).get("by_symbol", {}).get("buckets", [])

        stats = []
        for b in buckets:
            avg_close = b.get("avg_close", {}).get("value") or 0.0
            max_high = b.get("max_high", {}).get("value") or 0.0
            min_low = b.get("min_low", {}).get("value") or 0.0
            volatility = ((max_high - min_low) / avg_close) if avg_close > 0 else 0.0

            stats.append(MarketStatsBucket(
                symbol=b["key"],
                avg_close=round(avg_close, 2),
                max_high=round(max_high, 2),
                min_low=round(min_low, 2),
                total_volume=int(b.get("total_volume", {}).get("value") or 0),
                data_points=b.get("doc_count", 0),
                volatility=round(volatility, 4),
            ))

        return MarketStatsResponse(
            symbols=symbol_list,
            days=days,
            stats=stats,
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Market stats query failed: %s", exc)
        return MarketStatsResponse(symbols=symbol_list, days=days)
