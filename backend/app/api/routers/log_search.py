"""
Log Search API Router (Elasticsearch)
======================================

Queries application logs stored in Elasticsearch by Filebeat.
Indices: kis-logs-{service}-{date}

Endpoints:
    GET /api/v1/search/logs         -- Search logs with filters
    GET /api/v1/search/logs/stats   -- Log level distribution stats
    GET /api/v1/search/logs/errors  -- Recent error log summary
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.infrastructure.external.connections import ElasticsearchConnectionManager
from shared.core.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/search/logs", tags=["logs-search"])

_es_manager = ElasticsearchConnectionManager()
_LOG_INDEX_PATTERN = "kis-logs-*"


# =====================================
# Response Models
# =====================================


class LogEntry(BaseModel):
    """Single log entry."""
    timestamp: str = ""
    service: str = ""
    level: str = ""
    logger_name: Optional[str] = None
    message: str = ""
    trace_id: Optional[str] = None
    http_method: Optional[str] = None
    http_path: Optional[str] = None
    http_status: Optional[int] = None
    duration_ms: Optional[float] = None
    error_type: Optional[str] = None
    error_traceback: Optional[str] = None


class LogSearchResponse(BaseModel):
    """Log search response."""
    total: int = 0
    logs: List[LogEntry] = Field(default_factory=list)
    took_ms: int = 0


class LogLevelStats(BaseModel):
    """Log level distribution."""
    level: str
    count: int


class LogStatsResponse(BaseModel):
    """Log statistics response."""
    total_logs: int = 0
    levels: List[LogLevelStats] = Field(default_factory=list)
    services: List[Dict[str, Any]] = Field(default_factory=list)
    error_rate_percent: float = 0.0
    took_ms: int = 0


class ErrorSummaryItem(BaseModel):
    """Grouped error summary."""
    message: str
    count: int
    service: str = ""
    last_seen: str = ""


class ErrorSummaryResponse(BaseModel):
    """Recent error summary."""
    total_errors: int = 0
    errors: List[ErrorSummaryItem] = Field(default_factory=list)
    took_ms: int = 0


# =====================================
# Endpoints
# =====================================


@router.get(
    "",
    response_model=LogSearchResponse,
    summary="Search application logs",
    description="Full-text search over application logs (Filebeat → ES).",
)
async def search_logs(
    q: str = Query("", description="Search query (message field)"),
    service: Optional[str] = Query(None, description="Filter by service: backend, crawler, tradingbot, frontend"),
    level: Optional[str] = Query(None, description="Filter by level: ERROR, WARNING, INFO, DEBUG"),
    hours: int = Query(1, ge=1, le=168, description="Lookback period in hours"),
    size: int = Query(50, ge=1, le=500, description="Max results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    trace_id: Optional[str] = Query(None, description="Filter by trace/request ID"),
) -> LogSearchResponse:
    """Search application logs from ES."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return LogSearchResponse()

        must_clauses: List[Dict[str, Any]] = []
        filter_clauses: List[Dict[str, Any]] = [
            {"range": {"@timestamp": {"gte": f"now-{hours}h"}}},
        ]

        if q.strip():
            must_clauses.append({
                "multi_match": {
                    "query": q.strip(),
                    "fields": ["message^2", "error_type", "http_path"],
                    "type": "best_fields",
                }
            })

        if service:
            filter_clauses.append({"term": {"service": service.lower()}})
        if level:
            filter_clauses.append({"term": {"level": level.upper()}})
        if trace_id:
            filter_clauses.append({"term": {"trace_id": trace_id}})

        body: Dict[str, Any] = {
            "query": {
                "bool": {
                    "must": must_clauses if must_clauses else [{"match_all": {}}],
                    "filter": filter_clauses,
                }
            },
            "sort": [{"@timestamp": {"order": "desc"}}],
            "size": size,
            "from": offset,
        }

        if q.strip():
            body["highlight"] = {
                "fields": {"message": {"fragment_size": 300, "number_of_fragments": 1}},
            }

        response = await es_client.search(index=_LOG_INDEX_PATTERN, body=body, ignore_unavailable=True)
        hits = response.get("hits", {})
        total = hits.get("total", {}).get("value", 0)
        took_ms = response.get("took", 0)

        logs = []
        for hit in hits.get("hits", []):
            src = hit.get("_source", {})
            logs.append(LogEntry(
                timestamp=src.get("@timestamp", src.get("timestamp", "")),
                service=src.get("service", ""),
                level=src.get("level", src.get("log", {}).get("level", "INFO")).upper(),
                logger_name=src.get("logger") or src.get("logger_name"),
                message=src.get("message", ""),
                trace_id=src.get("trace_id"),
                http_method=src.get("http_method"),
                http_path=src.get("http_path"),
                http_status=src.get("http_status"),
                duration_ms=src.get("duration_ms"),
                error_type=src.get("error_type"),
                error_traceback=src.get("error_traceback") or src.get("traceback"),
            ))

        return LogSearchResponse(total=total, logs=logs, took_ms=took_ms)

    except Exception as exc:
        logger.error("Log search failed: %s", exc)
        return LogSearchResponse()


@router.get(
    "/stats",
    response_model=LogStatsResponse,
    summary="Get log level distribution",
    description="Aggregates log counts by level and service.",
)
async def log_stats(
    hours: int = Query(1, ge=1, le=168, description="Lookback hours"),
) -> LogStatsResponse:
    """Log level and service distribution stats."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return LogStatsResponse()

        body: Dict[str, Any] = {
            "size": 0,
            "query": {"bool": {"filter": [
                {"range": {"@timestamp": {"gte": f"now-{hours}h"}}},
            ]}},
            "aggs": {
                "by_level": {
                    "terms": {"field": "level", "size": 10},
                },
                "by_service": {
                    "terms": {"field": "service", "size": 20},
                },
            },
        }

        response = await es_client.search(index=_LOG_INDEX_PATTERN, body=body, ignore_unavailable=True)
        took_ms = response.get("took", 0)
        total = response.get("hits", {}).get("total", {}).get("value", 0)
        aggs = response.get("aggregations", {})

        levels = [
            LogLevelStats(level=b["key"].upper(), count=b["doc_count"])
            for b in aggs.get("by_level", {}).get("buckets", [])
        ]

        services = [
            {"service": b["key"], "count": b["doc_count"]}
            for b in aggs.get("by_service", {}).get("buckets", [])
        ]

        error_count = sum(l.count for l in levels if l.level in ("ERROR", "CRITICAL"))
        error_rate = (error_count / total * 100) if total > 0 else 0.0

        return LogStatsResponse(
            total_logs=total,
            levels=levels,
            services=services,
            error_rate_percent=round(error_rate, 2),
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Log stats query failed: %s", exc)
        return LogStatsResponse()


@router.get(
    "/errors",
    response_model=ErrorSummaryResponse,
    summary="Recent error summary",
    description="Groups recent errors by message for quick triage.",
)
async def error_summary(
    hours: int = Query(6, ge=1, le=48, description="Lookback hours"),
    size: int = Query(20, ge=1, le=100, description="Max error groups"),
) -> ErrorSummaryResponse:
    """Grouped error messages for triage."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return ErrorSummaryResponse()

        body: Dict[str, Any] = {
            "size": 0,
            "query": {"bool": {"filter": [
                {"range": {"@timestamp": {"gte": f"now-{hours}h"}}},
                {"terms": {"level": ["ERROR", "CRITICAL", "error", "critical"]}},
            ]}},
            "aggs": {
                "by_message": {
                    "terms": {
                        "field": "message.keyword",
                        "size": size,
                        "order": {"_count": "desc"},
                    },
                    "aggs": {
                        "last_seen": {"max": {"field": "@timestamp"}},
                        "service": {"terms": {"field": "service", "size": 1}},
                    },
                },
            },
        }

        response = await es_client.search(index=_LOG_INDEX_PATTERN, body=body, ignore_unavailable=True)
        took_ms = response.get("took", 0)
        total = response.get("hits", {}).get("total", {}).get("value", 0)
        buckets = response.get("aggregations", {}).get("by_message", {}).get("buckets", [])

        errors = []
        for b in buckets:
            service_buckets = b.get("service", {}).get("buckets", [])
            errors.append(ErrorSummaryItem(
                message=b["key"][:200],
                count=b["doc_count"],
                service=service_buckets[0]["key"] if service_buckets else "",
                last_seen=b.get("last_seen", {}).get("value_as_string", ""),
            ))

        return ErrorSummaryResponse(
            total_errors=total,
            errors=errors,
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Error summary query failed: %s", exc)
        return ErrorSummaryResponse()
