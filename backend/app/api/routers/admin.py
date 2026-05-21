"""
Admin API Router

Administrative endpoints for system control and monitoring.
Thin controller -- all business logic delegated to AdminService.
"""

from typing import Any, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from app.api.dependencies import get_admin_service, get_db_session, get_redis_cache
from app.infrastructure.security import RequireAdmin

logger = get_logger(__name__)

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(RequireAdmin())],
)


# =====================================
# Pydantic Schemas (Presentation only)
# =====================================


class ManualReplayRequest(BaseModel):
    """Manual replay request for DLQ tasks."""

    task_ids: List[str] = Field(..., description="List of task IDs to replay")


class ManualReplayResponse(BaseModel):
    """Manual replay response."""

    success: bool = Field(..., description="Operation success status")
    replayed_count: int = Field(..., description="Number of tasks successfully replayed")
    total_requested: int = Field(..., description="Total number of tasks requested")
    message: str = Field(..., description="Operation result message")


class DLQTaskItem(BaseModel):
    """Single DLQ task item."""

    task_id: str = Field(..., description="Task unique identifier")
    task_type: str = Field(..., description="Task type (e.g. order_broadcast)")
    error_message: str = Field("", description="Error message")
    error_category: str = Field("unknown", description="Error category: transient/retriable/permanent/unknown")
    retry_count: int = Field(0, description="Number of retries attempted")
    max_retries: int = Field(3, description="Maximum retries allowed")
    created_at: str = Field("", description="Task creation timestamp")
    failed_at: str = Field("", description="Task failure timestamp")
    status: str = Field("pending", description="Task status: pending/abandoned")


class DLQStatsResponse(BaseModel):
    """DLQ statistics."""

    pending_count: int = Field(0, description="Pending tasks count")
    abandoned_count: int = Field(0, description="Abandoned tasks count")
    scheduled_count: int = Field(0, description="Scheduled retry count")
    total: int = Field(0, description="Total DLQ tasks")


class DLQTaskListResponse(BaseModel):
    """DLQ task list response."""

    pending: List[DLQTaskItem] = Field(default_factory=list, description="Pending tasks")
    abandoned: List[DLQTaskItem] = Field(default_factory=list, description="Abandoned tasks")
    stats: DLQStatsResponse = Field(default_factory=DLQStatsResponse, description="DLQ statistics")


class SystemInfo(BaseModel):
    """System information."""

    service: str = Field(..., description="Service name")
    service_name: str = Field("", description="Service name (frontend alias)")
    version: str = Field(..., description="Service version")
    environment: str = Field(..., description="Environment (dev/staging/production)")
    uptime_seconds: float = Field(..., description="Uptime in seconds")
    timestamp: str = Field(..., description="Current server time")
    start_time: str = Field("", description="Server start time (frontend alias)")


class DatabaseStats(BaseModel):
    """Database statistics."""

    status: str = Field("healthy", description="Database connection status")
    total_connections: int = Field(..., description="Total database connections")
    active_connections: int = Field(..., description="Active database connections")
    idle_connections: int = Field(..., description="Idle database connections")
    pool_size: int = Field(..., description="Connection pool size")
    pool_overflow: int = Field(..., description="Pool overflow count")


class CacheStats(BaseModel):
    """Cache statistics."""

    total_keys: int = Field(..., description="Total keys in cache")
    memory_used_mb: float = Field(..., description="Memory used in MB")
    hit_rate: float = Field(..., description="Cache hit rate percentage")
    connected: bool = Field(..., description="Redis connection status")


class RedisStats(BaseModel):
    """Redis stats for frontend compatibility."""

    status: str = Field(..., description="connected or disconnected")
    used_memory: float = Field(0, description="Memory used in MB")
    connected_clients: int = Field(0, description="Connected clients count")


class AdminHealthResponse(BaseModel):
    """Admin health check response."""

    status: str = Field(..., description="Overall system status")
    timestamp: str = Field(..., description="Health check timestamp")
    database: DatabaseStats
    cache: CacheStats
    redis: RedisStats = Field(default_factory=lambda: RedisStats(status="disconnected"))
    system: SystemInfo
    uptime_seconds: float = Field(0, description="Uptime in seconds (top-level alias)")


class FlushCacheResponse(BaseModel):
    """Flush cache response."""

    success: bool = Field(..., description="Operation success status")
    keys_deleted: int = Field(..., description="Number of keys deleted")
    message: str = Field(..., description="Operation result message")


class ConfigUpdateRequest(BaseModel):
    """Configuration update request."""

    _ALLOWED_KEYS = frozenset({"log_level", "rate_limit_enabled", "maintenance_mode"})

    key: str = Field(..., description="Configuration key")
    value: Any = Field(..., description="Configuration value")

    @field_validator("key")
    @classmethod
    def validate_key(cls, v: str) -> str:
        if v not in cls._ALLOWED_KEYS:
            raise ValueError(f"Configuration key '{v}' is not updatable. Allowed: {sorted(cls._ALLOWED_KEYS)}")
        return v


class ConfigUpdateResponse(BaseModel):
    """Configuration update response."""

    success: bool = Field(..., description="Update success status")
    key: str = Field(..., description="Updated configuration key")
    old_value: Any = Field(..., description="Previous value")
    new_value: Any = Field(..., description="New value")
    message: str = Field(..., description="Update message")


class AdminUserResponse(BaseModel):
    """User info for admin listing."""

    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    is_active: bool
    is_verified: bool
    is_superuser: bool
    scopes: str = "[]"
    last_login_at: Optional[str] = None
    created_at: str


class AdminUserListResponse(BaseModel):
    """Paginated user list."""

    users: List[AdminUserResponse]
    total: int
    page: int
    page_size: int


class UpdateUserRoleRequest(BaseModel):
    """Update user role/status."""

    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None
    scopes: Optional[str] = None


# =====================================
# System Monitoring Endpoints
# =====================================


@router.get("/health", response_model=AdminHealthResponse, summary="Detailed admin health check")
async def admin_health_check(
    service=Depends(get_admin_service),
    session: AsyncSession = Depends(get_db_session),
):
    """Get detailed system health information."""
    cache = get_redis_cache()
    health = await service.get_system_health(db_session=session, cache=cache)

    _connected = health.cache.connected
    _uptime = health.system.uptime_seconds

    # Compute start_time from uptime
    from datetime import datetime, timezone, timedelta
    _now = datetime.now(timezone(timedelta(hours=9)))
    _start = _now - timedelta(seconds=_uptime)

    return AdminHealthResponse(
        status=health.status,
        timestamp=health.timestamp,
        uptime_seconds=_uptime,
        database=DatabaseStats(
            status="healthy" if health.database.active_connections >= 0 else "unhealthy",
            total_connections=health.database.total_connections,
            active_connections=health.database.active_connections,
            idle_connections=health.database.idle_connections,
            pool_size=health.database.pool_size,
            pool_overflow=health.database.pool_overflow,
        ),
        cache=CacheStats(
            total_keys=health.cache.total_keys,
            memory_used_mb=health.cache.memory_used_mb,
            hit_rate=health.cache.hit_rate,
            connected=_connected,
        ),
        redis=RedisStats(
            status="connected" if _connected else "disconnected",
            used_memory=health.cache.memory_used_mb,
            connected_clients=health.cache.total_keys,
        ),
        system=SystemInfo(
            service=health.system.service,
            service_name=health.system.service,
            version=health.system.version,
            environment=health.system.environment,
            uptime_seconds=_uptime,
            timestamp=health.system.timestamp,
            start_time=_start.isoformat(),
        ),
    )


@router.get("/system/info", response_model=SystemInfo, summary="Get system information")
async def get_system_info(service=Depends(get_admin_service)):
    """Get system information."""
    info = service.get_system_info()

    from datetime import datetime, timezone, timedelta
    _now = datetime.now(timezone(timedelta(hours=9)))
    _start = _now - timedelta(seconds=info.uptime_seconds)

    return SystemInfo(
        service=info.service,
        service_name=info.service,
        version=info.version,
        environment=info.environment,
        uptime_seconds=info.uptime_seconds,
        timestamp=info.timestamp,
        start_time=_start.isoformat(),
    )


# =====================================
# System Operations Endpoints
# =====================================


@router.post("/cache/flush", response_model=FlushCacheResponse, summary="Flush Redis cache")
async def flush_cache(service=Depends(get_admin_service)):
    """Flush all Redis cache data."""
    cache = get_redis_cache()
    keys_deleted = await service.flush_cache(cache)

    return FlushCacheResponse(
        success=True,
        keys_deleted=keys_deleted,
        message="캐시가 초기화되었습니다.",
    )


@router.post("/config/update", response_model=ConfigUpdateResponse, summary="Update runtime configuration")
async def update_config(
    request: ConfigUpdateRequest,
    service=Depends(get_admin_service),
):
    """Update runtime configuration."""
    result = await service.update_config(request.key, request.value)

    return ConfigUpdateResponse(
        success=True,
        key=result.key,
        old_value=result.old_value,
        new_value=result.new_value,
        message=f"설정 '{result.key}'이(가) 성공적으로 업데이트되었습니다",
    )


@router.get("/dlq/tasks", response_model=DLQTaskListResponse, summary="List DLQ tasks")
async def list_dlq_tasks(
    limit: int = Query(100, ge=1, le=500, description="Max tasks per category"),
    service=Depends(get_admin_service),
    redis_cache=Depends(get_redis_cache),
):
    """List all DLQ tasks (pending + abandoned) with statistics."""
    result = await service.get_dlq_tasks(
        redis_client=redis_cache.client,
        limit=limit,
    )

    def _to_item(raw: dict, status: str) -> DLQTaskItem:
        return DLQTaskItem(
            task_id=raw.get("task_id", ""),
            task_type=raw.get("task_type", ""),
            error_message=raw.get("error_message", ""),
            error_category=raw.get("error_category", "unknown"),
            retry_count=raw.get("retry_count", 0),
            max_retries=raw.get("max_retries", 3),
            created_at=raw.get("created_at", ""),
            failed_at=raw.get("failed_at", ""),
            status=status,
        )

    return DLQTaskListResponse(
        pending=[_to_item(t, "pending") for t in result["pending"]],
        abandoned=[_to_item(t, "abandoned") for t in result["abandoned"]],
        stats=DLQStatsResponse(**result["stats"]),
    )


@router.post("/dlq/replay", response_model=ManualReplayResponse, summary="Manual replay DLQ tasks")
async def manual_replay_dlq_tasks(
    request: ManualReplayRequest,
    service=Depends(get_admin_service),
    redis_cache=Depends(get_redis_cache),
):
    """Manually replay DLQ tasks."""
    result = await service.replay_dlq_tasks(
        request.task_ids, redis_client=redis_cache.client,
    )

    return ManualReplayResponse(
        success=True,
        replayed_count=result.replayed_count,
        total_requested=result.total_requested,
        message=f"{result.replayed_count}/{result.total_requested}개 작업이 성공적으로 재실행되었습니다",
    )


# =====================================
# User Management Endpoints
# =====================================


@router.get("/users", response_model=AdminUserListResponse, summary="List all users (admin)")
async def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None, description="Search username or email"),
    is_active: Optional[bool] = Query(None),
    service=Depends(get_admin_service),
):
    """List all users with pagination and optional filters."""
    result = await service.list_users(
        page=page, page_size=page_size, search=search, is_active=is_active,
    )

    return AdminUserListResponse(
        users=[
            AdminUserResponse(
                id=u.id,
                username=u.username,
                email=u.email,
                full_name=u.full_name,
                is_active=u.is_active,
                is_verified=u.is_verified,
                is_superuser=u.is_superuser,
                scopes=u.scopes,
                last_login_at=u.last_login_at,
                created_at=u.created_at,
            )
            for u in result.users
        ],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.get("/users/{user_id}", response_model=AdminUserResponse, summary="Get user details (admin)")
async def get_user(user_id: int, service=Depends(get_admin_service)):
    """Get a user by ID."""
    user = await service.get_user(user_id)

    return AdminUserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_superuser=user.is_superuser,
        scopes=user.scopes,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.put("/users/{user_id}/role", response_model=AdminUserResponse, summary="Update user role/status (admin)")
async def update_user_role(
    user_id: int,
    request: UpdateUserRoleRequest,
    service=Depends(get_admin_service),
):
    """Update a user's active status, superuser flag, or scopes."""
    user = await service.update_user_role(
        user_id,
        is_active=request.is_active,
        is_superuser=request.is_superuser,
        scopes=request.scopes,
    )

    return AdminUserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_superuser=user.is_superuser,
        scopes=user.scopes,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.post("/users/{user_id}/deactivate", response_model=AdminUserResponse, summary="Deactivate a user (admin)")
async def deactivate_user(
    user_id: int,
    service=Depends(get_admin_service),
):
    """Deactivate a user account."""
    user = await service.deactivate_user(user_id)

    return AdminUserResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_verified=user.is_verified,
        is_superuser=user.is_superuser,
        scopes=user.scopes,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


# =====================================
# Elasticsearch Sync Endpoint
# =====================================

class ESSyncResponse(BaseModel):
    """ES sync trigger response."""

    success: bool = Field(..., description="Whether the sync completed without fatal errors")
    news: dict = Field(default_factory=dict, description="News export results")
    sentiment: dict = Field(default_factory=dict, description="Sentiment export results")
    message: str = Field("", description="Human-readable summary")


@router.post("/es-sync", response_model=ESSyncResponse, summary="Trigger Elasticsearch sync")
async def trigger_es_sync():
    """
    Trigger incremental sync of news articles and sentiment data to Elasticsearch.
    Called by the crawler scheduler every 5 minutes, or manually by admins.
    """
    from app.application.services.data_exporter import DataExporter

    exporter = DataExporter()
    try:
        await exporter.connect_elasticsearch()
        news_result = await exporter.export_news_to_es()
        sentiment_result = await exporter.export_sentiment_to_es()
        return ESSyncResponse(
            success=True,
            news=news_result,
            sentiment=sentiment_result,
            message=(
                f"News: {news_result.get('exported', 0)} indexed, "
                f"Sentiment: {sentiment_result.get('updated', 0)} updated"
            ),
        )
    except Exception as exc:
        logger.warning("ES sync failed: %s", exc, exc_info=True)
        return ESSyncResponse(
            success=False,
            news={},
            sentiment={},
            message=f"ES sync error: {exc}",
        )
    finally:
        await exporter.close_async()


# =====================================
# Pipeline Run Logs
# =====================================


class PipelineRunLogResponse(BaseModel):
    """Pipeline run log item."""
    id: int
    run_date: str
    started_at: str
    finished_at: Optional[str] = None
    status: str
    total_news_collected: int = 0
    total_dart_collected: int = 0
    passed_sentiment_filter: int = 0
    passed_risk_filter: int = 0
    final_recommendations: int = 0
    llm_calls: int = 0
    llm_tokens_used: int = 0
    error_message: Optional[str] = None


class PipelineRunLogListResponse(BaseModel):
    """Pipeline run log list."""
    runs: List[PipelineRunLogResponse]
    total: int


@router.get("/pipeline-runs", response_model=PipelineRunLogListResponse, summary="List pipeline run logs")
async def list_pipeline_runs(
    status: Optional[str] = Query(None, description="Filter by status (running/completed/failed)"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """파이프라인 실행 로그를 조회한다."""
    from shared.database.repositories.pipeline_run_log_repo import PipelineRunLogRepository

    repo = PipelineRunLogRepository(session)
    runs = await repo.list_runs(status=status, limit=limit, offset=offset)
    total = await repo.count(status=status)

    return PipelineRunLogListResponse(
        runs=[
            PipelineRunLogResponse(
                id=r.id,
                run_date=str(r.run_date),
                started_at=r.started_at.isoformat() if r.started_at else "",
                finished_at=r.finished_at.isoformat() if r.finished_at else None,
                status=r.status or "unknown",
                total_news_collected=r.total_news_collected or 0,
                total_dart_collected=r.total_dart_collected or 0,
                passed_sentiment_filter=r.passed_sentiment_filter or 0,
                passed_risk_filter=r.passed_risk_filter or 0,
                final_recommendations=r.final_recommendations or 0,
                llm_calls=r.llm_calls or 0,
                llm_tokens_used=r.llm_tokens_used or 0,
                error_message=r.error_message,
            )
            for r in runs
        ],
        total=total,
    )


# =====================================
# Stock Recommendations History
# =====================================


class RecommendationResponse(BaseModel):
    """Stock recommendation item."""
    id: int
    run_date: str
    rank: int
    symbol: str
    name: str
    total_score: float
    dart_score: float = 0
    llm_strength: float = 0
    volume_ratio: float = 0
    summary: Optional[str] = None
    keywords: Optional[list] = None
    positive_prob: Optional[float] = None
    passed_risk_filter: bool = True


class RecommendationHistoryResponse(BaseModel):
    """Recommendation history list."""
    recommendations: List[RecommendationResponse]
    total: int
    available_dates: List[str] = []


@router.get("/recommendations/history", response_model=RecommendationHistoryResponse, summary="Recommendation history")
async def recommendation_history(
    from_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    symbol: Optional[str] = Query(None, description="Filter by symbol"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """추천 종목 이력을 조회한다."""
    from datetime import date as date_type
    from shared.database.repositories.recommendation_repo import StockRecommendationRepository

    repo = StockRecommendationRepository(session)

    fd = date_type.fromisoformat(from_date) if from_date else None
    td = date_type.fromisoformat(to_date) if to_date else None

    recs = await repo.get_history(from_date=fd, to_date=td, symbol=symbol, limit=limit, offset=offset)
    total = await repo.count(from_date=fd, to_date=td)
    dates = await repo.get_available_dates(limit=30)

    return RecommendationHistoryResponse(
        recommendations=[
            RecommendationResponse(
                id=r.id,
                run_date=str(r.run_date),
                rank=r.rank,
                symbol=r.symbol,
                name=r.name,
                total_score=float(r.total_score or 0),
                dart_score=float(r.dart_score or 0),
                llm_strength=float(r.llm_strength or 0),
                volume_ratio=float(r.volume_ratio or 0),
                summary=r.summary,
                keywords=r.keywords,
                positive_prob=float(r.positive_prob) if r.positive_prob else None,
                passed_risk_filter=r.passed_risk_filter if r.passed_risk_filter is not None else True,
            )
            for r in recs
        ],
        total=total,
        available_dates=[str(d) for d in dates],
    )


# =====================================
# Trade Explanations
# =====================================


class TradeExplanationResponse(BaseModel):
    """Trade explanation item."""
    id: int
    order_id: Optional[str] = None
    summary: Optional[str] = None
    llm_model: Optional[str] = None
    tokens_used: Optional[int] = None
    confidence_score: Optional[float] = None
    created_at: str


class TradeExplanationListResponse(BaseModel):
    """Trade explanation list."""
    explanations: List[TradeExplanationResponse]
    total: int


@router.get("/trade-explanations", response_model=TradeExplanationListResponse, summary="List trade explanations")
async def list_trade_explanations(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """AI가 생성한 매매 설명 목록을 조회한다."""
    from shared.database.repositories.trade_explanation_repo import TradeExplanationRepository

    repo = TradeExplanationRepository(session)
    items = await repo.list_recent(limit=limit, offset=offset)
    total = await repo.count()

    return TradeExplanationListResponse(
        explanations=[
            TradeExplanationResponse(
                id=e.id,
                order_id=str(e.order_id) if e.order_id else None,
                summary=e.summary,
                llm_model=e.llm_model,
                tokens_used=e.tokens_used,
                confidence_score=float(e.confidence_score) if e.confidence_score else None,
                created_at=e.created_at.isoformat() if e.created_at else "",
            )
            for e in items
        ],
        total=total,
    )


# =====================================
# Earnings Summaries
# =====================================


class EarningsSummaryResponse(BaseModel):
    """Earnings summary item."""
    id: int
    symbol: str
    company: Optional[str] = None
    fiscal_year: int
    fiscal_quarter: int
    summary_text: Optional[str] = None
    source: Optional[str] = None
    llm_model: Optional[str] = None
    created_at: str


class EarningsSummaryListResponse(BaseModel):
    """Earnings summary list."""
    summaries: List[EarningsSummaryResponse]
    total: int


@router.get("/earnings-summaries", response_model=EarningsSummaryListResponse, summary="List earnings summaries")
async def list_earnings_summaries(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """AI가 생성한 실적 요약 목록을 조회한다."""
    from shared.database.repositories.earnings_summary_repo import EarningsSummaryRepository

    repo = EarningsSummaryRepository(session)
    items = await repo.list_recent(limit=limit, offset=offset)
    total = await repo.count()

    return EarningsSummaryListResponse(
        summaries=[
            EarningsSummaryResponse(
                id=s.id,
                symbol=s.symbol,
                company=s.company,
                fiscal_year=s.fiscal_year,
                fiscal_quarter=s.fiscal_quarter,
                summary_text=s.summary_text,
                source=s.source,
                llm_model=s.llm_model,
                created_at=s.created_at.isoformat() if s.created_at else "",
            )
            for s in items
        ],
        total=total,
    )


# =====================================
# Yield Curves (금리 커브)
# =====================================


class YieldCurveResponse(BaseModel):
    id: int
    date: str
    tenor_1m: Optional[float] = None
    tenor_3m: Optional[float] = None
    tenor_6m: Optional[float] = None
    tenor_1y: Optional[float] = None
    tenor_2y: Optional[float] = None
    tenor_3y: Optional[float] = None
    tenor_5y: Optional[float] = None
    tenor_10y: Optional[float] = None
    tenor_20y: Optional[float] = None
    tenor_30y: Optional[float] = None
    source: Optional[str] = None


class YieldCurveListResponse(BaseModel):
    curves: List[YieldCurveResponse]
    total: int


@router.get("/yield-curves", response_model=YieldCurveListResponse, summary="List yield curves")
async def list_yield_curves(
    limit: int = Query(30, ge=1, le=365),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """금리 커브 이력을 조회한다."""
    from shared.database.repositories.yield_curve_repo import YieldCurveRepository

    repo = YieldCurveRepository(session)
    items = await repo.list_recent(limit=limit, offset=offset)
    total = await repo.count()

    return YieldCurveListResponse(
        curves=[
            YieldCurveResponse(
                id=c.id,
                date=c.date.isoformat() if c.date else "",
                tenor_1m=float(c.tenor_1m) if c.tenor_1m else None,
                tenor_3m=float(c.tenor_3m) if c.tenor_3m else None,
                tenor_6m=float(c.tenor_6m) if c.tenor_6m else None,
                tenor_1y=float(c.tenor_1y) if c.tenor_1y else None,
                tenor_2y=float(c.tenor_2y) if c.tenor_2y else None,
                tenor_3y=float(c.tenor_3y) if c.tenor_3y else None,
                tenor_5y=float(c.tenor_5y) if c.tenor_5y else None,
                tenor_10y=float(c.tenor_10y) if c.tenor_10y else None,
                tenor_20y=float(c.tenor_20y) if c.tenor_20y else None,
                tenor_30y=float(c.tenor_30y) if c.tenor_30y else None,
                source=c.source,
            )
            for c in items
        ],
        total=total,
    )


@router.get("/yield-curves/latest", summary="Get latest yield curve")
async def get_latest_yield_curve(
    session: AsyncSession = Depends(get_db_session),
):
    """가장 최근 금리 커브를 조회한다."""
    from shared.database.repositories.yield_curve_repo import YieldCurveRepository

    repo = YieldCurveRepository(session)
    latest = await repo.get_latest()
    if not latest:
        return {"data": None}

    return {
        "data": YieldCurveResponse(
            id=latest.id,
            date=latest.date.isoformat() if latest.date else "",
            tenor_1m=float(latest.tenor_1m) if latest.tenor_1m else None,
            tenor_3m=float(latest.tenor_3m) if latest.tenor_3m else None,
            tenor_6m=float(latest.tenor_6m) if latest.tenor_6m else None,
            tenor_1y=float(latest.tenor_1y) if latest.tenor_1y else None,
            tenor_2y=float(latest.tenor_2y) if latest.tenor_2y else None,
            tenor_3y=float(latest.tenor_3y) if latest.tenor_3y else None,
            tenor_5y=float(latest.tenor_5y) if latest.tenor_5y else None,
            tenor_10y=float(latest.tenor_10y) if latest.tenor_10y else None,
            tenor_20y=float(latest.tenor_20y) if latest.tenor_20y else None,
            tenor_30y=float(latest.tenor_30y) if latest.tenor_30y else None,
            source=latest.source,
        )
    }


# =====================================
# News Sentiment (뉴스 감성 분석)
# =====================================


class NewsSentimentResponse(BaseModel):
    id: int
    symbol: str
    article_title: Optional[str] = None
    article_url: Optional[str] = None
    source: Optional[str] = None
    sentiment_score: Optional[float] = None
    sentiment_label: Optional[str] = None
    confidence: Optional[float] = None
    published_at: Optional[str] = None
    created_at: str


class NewsSentimentListResponse(BaseModel):
    sentiments: List[NewsSentimentResponse]
    total: int


@router.get("/news-sentiment", response_model=NewsSentimentListResponse, summary="List news sentiment")
async def list_news_sentiment(
    symbol: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """뉴스 감성 분석 결과를 조회한다."""
    from sqlalchemy import select, func, desc
    from shared.database.models.analytics import NewsSentimentModel

    stmt = select(NewsSentimentModel)
    count_stmt = select(func.count()).select_from(NewsSentimentModel)
    if symbol:
        stmt = stmt.where(NewsSentimentModel.symbol == symbol)
        count_stmt = count_stmt.where(NewsSentimentModel.symbol == symbol)

    stmt = stmt.order_by(desc(NewsSentimentModel.published_at)).limit(limit).offset(offset)
    result = await session.execute(stmt)
    items = result.scalars().all()
    total = (await session.execute(count_stmt)).scalar_one()

    return NewsSentimentListResponse(
        sentiments=[
            NewsSentimentResponse(
                id=s.id,
                symbol=s.symbol,
                article_title=s.article_title,
                article_url=s.article_url,
                source=s.source,
                sentiment_score=float(s.sentiment_score) if s.sentiment_score else None,
                sentiment_label=s.sentiment_label,
                confidence=float(s.confidence) if s.confidence else None,
                published_at=s.published_at.isoformat() if s.published_at else None,
                created_at=s.created_at.isoformat() if s.created_at else "",
            )
            for s in items
        ],
        total=total,
    )


# =====================================
# Corporate Actions (기업 이벤트)
# =====================================


class CorporateActionResponse(BaseModel):
    id: int
    symbol: str
    action_type: str
    ex_date: Optional[str] = None
    split_ratio: Optional[float] = None
    dividend_amount: Optional[float] = None
    is_processed: bool = False
    source: Optional[str] = None
    created_at: str


class CorporateActionListResponse(BaseModel):
    actions: List[CorporateActionResponse]
    total: int


@router.get("/corporate-actions", response_model=CorporateActionListResponse, summary="List corporate actions")
async def list_corporate_actions(
    symbol: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """기업 이벤트(배당, 분할 등) 목록을 조회한다."""
    from shared.database.repositories.corporate_actions_repo import CorporateActionsRepository

    repo = CorporateActionsRepository(session)
    if symbol:
        items = await repo.get_by_symbol(symbol)
        items = items[offset:offset + limit]
        total = len(items)
    else:
        items = await repo.get_recent(limit=limit, offset=offset)
        total = await repo.count()

    return CorporateActionListResponse(
        actions=[
            CorporateActionResponse(
                id=a.id,
                symbol=a.symbol,
                action_type=a.action_type,
                ex_date=a.ex_date.isoformat() if a.ex_date else None,
                split_ratio=float(a.split_ratio) if a.split_ratio else None,
                dividend_amount=float(a.dividend_amount) if a.dividend_amount else None,
                is_processed=a.is_processed or False,
                source=a.source,
                created_at=a.created_at.isoformat() if a.created_at else "",
            )
            for a in items
        ],
        total=total,
    )


# =====================================
# Order Fills (주문 체결 내역)
# =====================================


class OrderFillResponse(BaseModel):
    id: int
    order_id: int
    fill_quantity: int
    fill_price: float
    commission: Optional[float] = None
    external_fill_id: Optional[str] = None
    filled_at: str


class OrderFillListResponse(BaseModel):
    fills: List[OrderFillResponse]
    total: int


@router.get("/order-fills", response_model=OrderFillListResponse, summary="List order fills")
async def list_order_fills(
    order_id: Optional[int] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """주문 체결 내역을 조회한다."""
    from shared.database.repositories.order_fill_repo import OrderFillRepository

    repo = OrderFillRepository(session)

    if order_id is not None:
        items = await repo.get_by_order_id(order_id)
        items = items[offset:offset + limit]
        total = await repo.count(order_id=order_id)
    else:
        items = await repo.list_recent(limit=limit, offset=offset)
        total = await repo.count()

    return OrderFillListResponse(
        fills=[
            OrderFillResponse(
                id=f.id,
                order_id=f.order_id,
                fill_quantity=f.fill_quantity,
                fill_price=float(f.fill_price),
                commission=float(f.commission) if f.commission else None,
                external_fill_id=f.external_fill_id,
                filled_at=f.filled_at.isoformat() if f.filled_at else "",
            )
            for f in items
        ],
        total=total,
    )


# =====================================
# News Articles (뉴스 기사)
# =====================================


class NewsArticleAdminResponse(BaseModel):
    id: int
    title: str
    url: Optional[str] = None
    source: Optional[str] = None
    category: Optional[str] = None
    symbol: Optional[str] = None
    sentiment_score: Optional[float] = None
    published_at: Optional[str] = None
    created_at: str


class NewsArticleListResponse(BaseModel):
    articles: List[NewsArticleAdminResponse]
    total: int


@router.get("/news-articles", response_model=NewsArticleListResponse, summary="List news articles")
async def list_news_articles(
    symbol: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_db_session),
):
    """뉴스 기사 목록을 조회한다."""
    from shared.database.repositories.news_article_repo import NewsArticleRepository

    repo = NewsArticleRepository(session)

    if symbol:
        items = await repo.get_by_symbol(symbol, category=category, limit=limit, offset=offset)
    else:
        items = await repo.list_recent(category=category, limit=limit, offset=offset)
    total = await repo.count(symbol=symbol)

    return NewsArticleListResponse(
        articles=[
            NewsArticleAdminResponse(
                id=a.id,
                title=a.title,
                url=a.url,
                source=a.source,
                category=a.category,
                symbol=a.symbol,
                sentiment_score=float(a.sentiment_score) if a.sentiment_score else None,
                published_at=a.published_at.isoformat() if a.published_at else None,
                created_at=a.created_at.isoformat() if a.created_at else "",
            )
            for a in items
        ],
        total=total,
    )
