"""
System API Router
Endpoints for system monitoring and health checks.
**Protected by JWT Authentication - READ scope required**

Refactored (Cycle 18): all business logic delegated to
``SystemMonitoringService`` and domain pure functions.
"""
import time
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, status, Query
from pydantic import BaseModel, Field

from shared.core.config import settings
from shared.core.logger import get_logger
from app.api.dependencies import (
    get_system_monitoring_service,
    get_health_check_service,
)
from shared.core.timezone import KST
from app.application.services.health_check import HealthCheckService
from app.application.services.system_monitoring_service import SystemMonitoringService
from app.infrastructure.security import RequireRead, RequireAdmin, get_current_user, User

logger = get_logger(__name__)

router = APIRouter(prefix="/system", tags=["System"])

_STARTUP_TIME = time.time()


# -- Health -------------------------------------------------------

@router.get(
    "/health/detailed",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Detailed health check",
    description="""
    Comprehensive system health monitoring with detailed metrics.
    
    **Checks:**
    - Database connection and latency
    - Redis cache status and latency
    - Elasticsearch cluster health (if available)
    - KIS API connectivity status
    - System resources (CPU, memory, disk)
    
    **Status Levels:**
    - `healthy`: All components operational
    - `degraded`: Some components have issues but system is functional
    - `unhealthy`: Critical components are down
    
    **Requires READ scope.**
    """,
    dependencies=[Depends(RequireRead())]
)
async def detailed_health_check(
    current_user: User = Depends(get_current_user),
    health_service: HealthCheckService = Depends(get_health_check_service),
):
    """Perform detailed health check on all system components."""
    logger.info("Detailed health check requested by user %s", current_user.username)

    result = await health_service.check_health()

    logger.info(
        "Health check completed: overall_status=%s, "
        "healthy_components=%s/%s",
        result.overall_status,
        result.healthy_components,
        result.total_components,
    )

    services: dict[str, str] = {
        "database": result.database.status,
        "redis": result.redis.status,
        "kis_api": result.kis_api.status,
    }
    if result.elasticsearch:
        services["elasticsearch"] = result.elasticsearch.status

    return {
        "status": result.overall_status,
        "timestamp": result.timestamp.isoformat() if hasattr(result.timestamp, "isoformat") else str(result.timestamp),
        "services": services,
        "kis_mode": settings.kis_mode,
    }


@router.get(
    "/health",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Simple health check",
    description="Simple health check endpoint (public, no authentication required)"
)
async def simple_health_check():
    """Simple liveness probe."""
    return {"status": "ok", "message": "서비스가 실행 중입니다", "kis_mode": settings.kis_mode}


@router.get(
    "/version",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get system version",
    description="Get application version information (public)"
)
async def get_version():
    """Get application version and build information."""
    from shared.core.config import settings
    return {
        "app_name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


# -- Metrics ------------------------------------------------------

@router.get(
    "/metrics/summary",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get system metrics summary",
    description="Get quick summary of key system metrics. **Requires READ scope.**",
    dependencies=[Depends(RequireRead())]
)
async def get_metrics_summary(
    current_user: User = Depends(get_current_user),
    svc: SystemMonitoringService = Depends(get_system_monitoring_service),
):
    """Get quick summary of system metrics."""
    metrics = svc.get_metrics()
    data = asdict(metrics)
    # Add frontend-compatible aliases
    data.setdefault("cpu_usage", data.get("cpu_percent", 0))
    data.setdefault("memory_usage", data.get("memory_percent", 0))
    data.setdefault("disk_usage", data.get("disk_percent", 0))
    data.setdefault("active_connections", data.get("total_connections", 0))
    data.setdefault("uptime_seconds", time.time() - _STARTUP_TIME)
    return data


# -- Logs ---------------------------------------------------------

@router.get(
    "/logs/recent",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get recent system logs",
    description="Retrieve recent system logs for quick diagnosis. **Admin Only.**",
    dependencies=[Depends(RequireAdmin())],
)
async def get_recent_logs(
    level: Optional[str] = Query(None, description="Filter by log level"),
    limit: int = Query(100, description="Number of recent log lines", le=1000),
    search: Optional[str] = Query(None, description="Search keyword"),
    current_user: User = Depends(get_current_user),
    svc: SystemMonitoringService = Depends(get_system_monitoring_service),
):
    """Get recent system logs (Admin only)."""
    logger.info("Admin %s requested recent logs", current_user.username)

    result = svc.get_recent_logs(level=level, limit=limit, search=search)

    if not result.log_file and result.total_lines == 0:
        return {
            "total_lines": 0,
            "filtered_lines": 0,
            "logs": [],
            "message": "\ub85c\uadf8 \ud30c\uc77c\uc744 \ucc3e\uc744 \uc218 \uc5c6\uc2b5\ub2c8\ub2e4. \ub85c\uae45\uc774 stdout\uc73c\ub85c\ub9cc \uc124\uc815\ub418\uc5b4 \uc788\uc744 \uc218 \uc788\uc2b5\ub2c8\ub2e4.",
            "filters": {"level": level, "limit": limit, "search": search},
        }

    return {
        "total_lines": result.total_lines,
        "filtered_lines": result.filtered_lines,
        "logs": [asdict(entry) for entry in result.logs],
        "log_file": result.log_file,
        "filters": {
            "level": result.level_filter,
            "limit": result.limit,
            "search": result.search_filter,
        },
    }


# -- Connections --------------------------------------------------

@router.get(
    "/connections",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get active service connections",
    description="Active connection information for all backend services. **Requires READ scope.**",
    dependencies=[Depends(RequireRead())],
)
async def get_connections(
    current_user: User = Depends(get_current_user),
    svc: SystemMonitoringService = Depends(get_system_monitoring_service),
):
    """Get active service connection counts and details."""
    snapshot = await svc.get_connections()
    return {
        "timestamp": datetime.now(KST).isoformat(),
        "connections": {
            "database": asdict(snapshot.database),
            "redis": asdict(snapshot.redis),
            "websocket": {"active": snapshot.websocket_active},
            "system": asdict(snapshot.tcp),
        },
    }


# -- Alerts -------------------------------------------------------

@router.get(
    "/alerts",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get system alerts",
    description="Retrieve recent system alerts and warnings. **Requires READ scope.**",
    dependencies=[Depends(RequireRead())],
)
async def get_system_alerts(
    level: Optional[str] = Query(None, description="Filter by level"),
    limit: int = Query(50, description="Max alerts to return", le=200),
    acknowledged: Optional[bool] = Query(None, description="Filter by acknowledged status"),
    current_user: User = Depends(get_current_user),
    svc: SystemMonitoringService = Depends(get_system_monitoring_service),
):
    """Get system alerts with optional filters."""
    alerts, total = svc.get_alerts(level=level, limit=limit, acknowledged=acknowledged)
    return {
        "count": len(alerts),
        "total": total,
        "alerts": [asdict(a) for a in alerts],
    }


# -- Backward-compatible add_system_alert -------------------------

def add_system_alert(
    level: str,
    message: str,
    source: str = "system",
    details: dict | None = None,
) -> None:
    """Add a system alert (used internally by other modules).

    Delegates to the global ``AlertStore`` singleton managed in
    ``dependencies.py``.
    """
    from app.api.dependencies import _get_alert_store
    store = _get_alert_store()
    store.add(level=level, message=message, source=source, details=details)


# -- Client Error Reporting ---------------------------------------

class ClientErrorReport(BaseModel):
    """Frontend error report payload."""
    message: str = Field(..., description="Error message")
    stack: Optional[str] = Field(None, description="Stack trace")
    component_name: Optional[str] = Field(None, description="React component/boundary name")
    url: Optional[str] = Field(None, description="Page URL where error occurred")
    user_agent: Optional[str] = Field(None, description="Browser user agent")
    timestamp: Optional[str] = Field(None, description="Client-side timestamp (ISO)")


@router.post(
    "/client-errors",
    status_code=status.HTTP_201_CREATED,
    summary="Report frontend client error",
    description="Receives error reports from the frontend ErrorBoundary and logs them as system alerts.",
)
async def report_client_error(payload: ClientErrorReport):
    """Accept a client-side error report and persist it as a system alert."""
    logger.warning(
        "Client error reported: %s (component=%s, url=%s)",
        payload.message,
        payload.component_name,
        payload.url,
    )
    add_system_alert(
        level="ERROR",
        message=f"[Frontend] {payload.message}",
        source=payload.component_name or "frontend",
        details={
            "stack": payload.stack,
            "url": payload.url,
            "user_agent": payload.user_agent,
            "client_timestamp": payload.timestamp,
        },
    )
    return {"success": True, "message": "Error report recorded"}


# -- Telegram Notification ----------------------------------------


class TelegramTestRequest(BaseModel):
    message: str = Field("🔔 KIS Trading Platform 텔레그램 알림 테스트입니다!", description="Test message")


@router.get(
    "/notification-settings",
    summary="Get notification settings",
    dependencies=[Depends(RequireAdmin())],
)
async def get_notification_settings():
    """Return current Telegram/notification configuration status."""
    from shared.core.config import settings

    return {
        "notification_enabled": getattr(settings, "notification_enabled", False),
        "telegram_configured": bool(
            getattr(settings, "telegram_bot_token", None)
            and getattr(settings, "telegram_chat_id", None)
        ),
        "telegram_chat_id": getattr(settings, "telegram_chat_id", None),
        "email_enabled": getattr(settings, "email_enabled", False),
    }


@router.post(
    "/telegram-test",
    summary="Send a test Telegram message",
    dependencies=[Depends(RequireAdmin())],
)
async def send_telegram_test(body: TelegramTestRequest):
    """Send a test message to the configured Telegram chat."""
    from shared.core.config import settings
    from shared.clients.notification import NotificationClient

    bot_token = getattr(settings, "telegram_bot_token", None)
    chat_id = getattr(settings, "telegram_chat_id", None)

    if not bot_token or not chat_id:
        return {
            "success": False,
            "error": "TELEGRAM_BOT_TOKEN 또는 TELEGRAM_CHAT_ID가 설정되지 않았습니다. .env 파일을 확인하세요.",
        }

    client = NotificationClient(
        telegram_bot_token=bot_token,
        telegram_chat_id=chat_id,
        timeout_seconds=getattr(settings, "notification_timeout_seconds", 10),
        max_retries=getattr(settings, "notification_max_retries", 2),
    )
    async with client:
        result = await client.send_telegram(body.message)

    return {
        "success": result.success,
        "status_code": result.status_code,
        "error": result.error,
    }


