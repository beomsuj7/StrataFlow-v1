"""
Log Alert Monitor — Background task that periodically checks error rates from ES
and pushes alerts through the system_alerts WebSocket room when thresholds are exceeded.

Integrates with the existing WebSocket system_alerts infrastructure.
"""

import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional

from shared.core.logger import get_logger

logger = get_logger(__name__)

# Configuration
CHECK_INTERVAL_SECONDS = 60  # Check every minute
ERROR_RATE_THRESHOLD = 5.0  # Alert when error rate > 5%
ERROR_COUNT_THRESHOLD = 10  # Alert when > 10 errors in window
WINDOW_MINUTES = 5  # Look at last 5 minutes
COOLDOWN_SECONDS = 300  # Don't re-alert within 5 minutes

_last_alert_time: Optional[datetime] = None
_running = False
_task: Optional[asyncio.Task] = None


async def _check_error_rate():
    """Query ES for error rate in the last N minutes."""
    try:
        from app.infrastructure.external.connections import ElasticsearchConnectionManager
        es_mgr = ElasticsearchConnectionManager()
        es = await es_mgr.connect_async()
        if not es:
            return None

        now = datetime.now(timezone.utc)
        since = now - timedelta(minutes=WINDOW_MINUTES)

        # Query for total and error counts
        resp = await es.search(
            index="kis-logs-*",
            body={
                "size": 0,
                "query": {
                    "range": {
                        "@timestamp": {
                            "gte": since.isoformat(),
                            "lte": now.isoformat()
                        }
                    }
                },
                "aggs": {
                    "by_level": {
                        "terms": {"field": "level", "size": 10}
                    }
                }
            },
            ignore_unavailable=True,
        )

        total = resp.get("hits", {}).get("total", {}).get("value", 0)
        buckets = resp.get("aggregations", {}).get("by_level", {}).get("buckets", [])

        error_count = 0
        for b in buckets:
            if b["key"].upper() in ("ERROR", "CRITICAL"):
                error_count += b["doc_count"]

        error_rate = (error_count / total * 100) if total > 0 else 0.0

        return {
            "total": total,
            "error_count": error_count,
            "error_rate": error_rate,
            "window_minutes": WINDOW_MINUTES,
        }
    except Exception as e:
        logger.debug(f"Log alert check failed: {e}")
        return None


async def _broadcast_alert(stats: dict):
    """Send alert through WebSocket system_alerts room."""
    global _last_alert_time

    # Cooldown check
    now = datetime.now(timezone.utc)
    if _last_alert_time and (now - _last_alert_time).total_seconds() < COOLDOWN_SECONDS:
        return

    try:
        from app.infrastructure.messaging import get_websocket_manager
        ws_mgr = get_websocket_manager()

        severity = "CRITICAL" if stats["error_rate"] > 20 else "ERROR" if stats["error_rate"] > 10 else "WARNING"

        message = {
            "type": "alert",
            "severity": severity,
            "title": "에러율 급증 감지",
            "message": f"최근 {stats['window_minutes']}분간 에러율 {stats['error_rate']:.1f}% ({stats['error_count']}/{stats['total']}건)",
            "timestamp": now.isoformat(),
            "source": "elk-monitor",
            "context": {
                "error_count": stats["error_count"],
                "total_logs": stats["total"],
                "error_rate_percent": round(stats["error_rate"], 2),
                "window_minutes": stats["window_minutes"],
            }
        }

        await ws_mgr.broadcast_to_room("system_alerts", message)
        _last_alert_time = now
        logger.warning(
            "Log alert triggered",
            error_rate=stats["error_rate"],
            error_count=stats["error_count"],
        )
    except Exception as e:
        logger.error(f"Failed to broadcast log alert: {e}")


async def _monitor_loop():
    """Main monitoring loop."""
    global _running
    logger.info("Log alert monitor started", interval=CHECK_INTERVAL_SECONDS)

    while _running:
        try:
            stats = await _check_error_rate()
            if stats:
                if stats["error_rate"] > ERROR_RATE_THRESHOLD or stats["error_count"] > ERROR_COUNT_THRESHOLD:
                    await _broadcast_alert(stats)
        except Exception as e:
            logger.debug(f"Log alert monitor iteration error: {e}")

        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


def start_log_alert_monitor():
    """Start the background log alert monitor task."""
    global _running, _task
    if _running:
        return
    _running = True
    _task = asyncio.create_task(_monitor_loop())
    logger.info("Log alert monitor task created")


def stop_log_alert_monitor():
    """Stop the background log alert monitor task."""
    global _running, _task
    _running = False
    if _task and not _task.done():
        _task.cancel()
    _task = None
    logger.info("Log alert monitor stopped")
