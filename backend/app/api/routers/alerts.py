"""
Alerts API Router (Anomaly Detection)
======================================

Retrieves ML anomaly detection results from Elasticsearch
and provides alert management endpoints.

Endpoints:
    GET /api/v1/alerts/anomalies       -- List recent anomalies
    GET /api/v1/alerts/anomalies/stats  -- Anomaly summary stats
    POST /api/v1/alerts/acknowledge     -- Acknowledge an alert
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.infrastructure.external.connections import ElasticsearchConnectionManager
from shared.core.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/alerts", tags=["alerts"])

_es_manager = ElasticsearchConnectionManager()


# =====================================
# Response Models
# =====================================


class AnomalyRecord(BaseModel):
    """Single anomaly record from ML job."""
    job_id: str
    timestamp: str
    anomaly_score: float = 0.0
    record_score: float = 0.0
    detector_index: int = 0
    function: Optional[str] = None
    function_description: Optional[str] = None
    field_name: Optional[str] = None
    partition_field_value: Optional[str] = None
    typical: Optional[List[float]] = None
    actual: Optional[List[float]] = None
    is_interim: bool = False


class AnomaliesResponse(BaseModel):
    """List of recent anomalies."""
    total: int = 0
    anomalies: List[AnomalyRecord] = Field(default_factory=list)
    took_ms: int = 0


class AnomalyStatsResponse(BaseModel):
    """Summary statistics for anomalies."""
    total_anomalies_24h: int = 0
    critical_count: int = 0  # score >= 75
    warning_count: int = 0   # score >= 50
    info_count: int = 0      # score >= 25
    top_services: List[Dict[str, Any]] = Field(default_factory=list)
    took_ms: int = 0


class AcknowledgeRequest(BaseModel):
    """Request to acknowledge an alert."""
    anomaly_id: str
    acknowledged_by: str = "system"
    notes: Optional[str] = None


class AcknowledgeResponse(BaseModel):
    """Acknowledgement result."""
    success: bool = False
    message: str = ""


# =====================================
# Endpoints
# =====================================


@router.get(
    "/anomalies",
    response_model=AnomaliesResponse,
    summary="List recent anomalies from ML jobs",
    description="""
    Queries Elasticsearch ML anomaly results index (.ml-anomalies-*).
    Returns anomalies sorted by score descending.
    """,
)
async def list_anomalies(
    hours: int = Query(24, ge=1, le=168, description="Lookback period in hours"),
    min_score: float = Query(25.0, ge=0, le=100, description="Minimum anomaly score"),
    job_id: Optional[str] = Query(None, description="Filter by specific ML job ID"),
    size: int = Query(50, ge=1, le=200, description="Max results"),
) -> AnomaliesResponse:
    """List recent ML anomaly records."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return AnomaliesResponse()

        filter_clauses: List[Dict[str, Any]] = [
            {"range": {"timestamp": {"gte": f"now-{hours}h"}}},
            {"range": {"record_score": {"gte": min_score}}},
            {"term": {"result_type": "record"}},
        ]
        if job_id:
            filter_clauses.append({"term": {"job_id": job_id}})

        body: Dict[str, Any] = {
            "query": {"bool": {"filter": filter_clauses}},
            "sort": [{"record_score": {"order": "desc"}}],
            "size": size,
        }

        response = await es_client.search(
            index=".ml-anomalies-*",
            body=body,
            ignore_unavailable=True,
        )
        hits = response.get("hits", {})
        total = hits.get("total", {}).get("value", 0)
        took_ms = response.get("took", 0)

        anomalies = []
        for hit in hits.get("hits", []):
            src = hit.get("_source", {})
            anomalies.append(AnomalyRecord(
                job_id=src.get("job_id", ""),
                timestamp=src.get("timestamp", ""),
                anomaly_score=src.get("anomaly_score", 0.0),
                record_score=src.get("record_score", 0.0),
                detector_index=src.get("detector_index", 0),
                function=src.get("function"),
                function_description=src.get("function_description"),
                field_name=src.get("field_name"),
                partition_field_value=src.get("partition_field_value"),
                typical=src.get("typical"),
                actual=src.get("actual"),
                is_interim=src.get("is_interim", False),
            ))

        return AnomaliesResponse(total=total, anomalies=anomalies, took_ms=took_ms)

    except Exception as exc:
        logger.error("Anomaly query failed: %s", exc)
        return AnomaliesResponse()


@router.get(
    "/anomalies/stats",
    response_model=AnomalyStatsResponse,
    summary="Get anomaly summary statistics",
    description="Aggregated anomaly counts by severity and service for dashboard widgets.",
)
async def anomaly_stats(
    hours: int = Query(24, ge=1, le=168, description="Lookback period"),
) -> AnomalyStatsResponse:
    """Get anomaly summary stats."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return AnomalyStatsResponse()

        body: Dict[str, Any] = {
            "size": 0,
            "query": {"bool": {"filter": [
                {"range": {"timestamp": {"gte": f"now-{hours}h"}}},
                {"term": {"result_type": "record"}},
                {"range": {"record_score": {"gte": 25}}},
            ]}},
            "aggs": {
                "severity": {
                    "range": {
                        "field": "record_score",
                        "ranges": [
                            {"key": "info", "from": 25, "to": 50},
                            {"key": "warning", "from": 50, "to": 75},
                            {"key": "critical", "from": 75},
                        ],
                    }
                },
                "top_services": {
                    "terms": {
                        "field": "partition_field_value",
                        "size": 10,
                    }
                },
            },
        }

        response = await es_client.search(
            index=".ml-anomalies-*",
            body=body,
            ignore_unavailable=True,
        )
        took_ms = response.get("took", 0)
        aggs = response.get("aggregations", {})

        # Parse severity counts
        severity_buckets = aggs.get("severity", {}).get("buckets", [])
        severity_map = {b["key"]: b.get("doc_count", 0) for b in severity_buckets}

        total = sum(severity_map.values())

        # Parse top services
        service_buckets = aggs.get("top_services", {}).get("buckets", [])
        top_services = [
            {"service": b["key"], "count": b["doc_count"]}
            for b in service_buckets
        ]

        return AnomalyStatsResponse(
            total_anomalies_24h=total,
            critical_count=severity_map.get("critical", 0),
            warning_count=severity_map.get("warning", 0),
            info_count=severity_map.get("info", 0),
            top_services=top_services,
            took_ms=took_ms,
        )

    except Exception as exc:
        logger.error("Anomaly stats query failed: %s", exc)
        return AnomalyStatsResponse()


@router.post(
    "/acknowledge",
    response_model=AcknowledgeResponse,
    summary="Acknowledge an anomaly alert",
)
async def acknowledge_alert(request: AcknowledgeRequest) -> AcknowledgeResponse:
    """Mark an anomaly as acknowledged (stored in a separate index)."""
    es_client = None
    try:
        es_client = await _es_manager.connect_async()
        if not es_client:
            return AcknowledgeResponse(success=False, message="ES unavailable")

        doc = {
            "anomaly_id": request.anomaly_id,
            "acknowledged_by": request.acknowledged_by,
            "acknowledged_at": datetime.now(timezone.utc).isoformat(),
            "notes": request.notes,
        }

        await es_client.index(
            index="alert_acknowledgements",
            body=doc,
        )

        return AcknowledgeResponse(success=True, message="Alert acknowledged")

    except Exception as exc:
        logger.error("Alert acknowledge failed: %s", exc)
        return AcknowledgeResponse(success=False, message=str(exc))
