"""
Sentiment Analysis API Router

뉴스 감성분석 데이터 조회 API.
SentimentRepository (shared/database/repositories/sentiment_repo.py)를 활용하여
종목별 감성 분석 요약, 최근 기록, 시계열을 제공한다.

Thin controller -- 비즈니스 로직은 SentimentRepository로 위임한다.
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from app.api.dependencies import get_db_session
from app.infrastructure.security import RequireRead, get_current_user, User
from shared.core.timezone import KST

logger = get_logger(__name__)

router = APIRouter(prefix="/sentiment", tags=["Sentiment Analysis"])


# ============================================================================
# SCHEMAS
# ============================================================================

class SentimentSummaryResponse(BaseModel):
    """종목별 감성 분석 요약."""

    symbol: str
    period_days: int
    total_news: int = 0
    avg_sentiment: float = 0.0
    sentiment_volatility: float = 0.0
    positive_count: int = 0
    negative_count: int = 0
    neutral_count: int = 0
    high_impact_count: int = 0
    sentiment_ratio: float = 0.0


class SentimentRecord(BaseModel):
    """개별 감성 분석 레코드."""

    id: int
    symbol: str
    sentiment_score: float
    sentiment_label: str
    confidence: Optional[float] = None
    title: Optional[str] = None
    url: Optional[str] = None
    published_at: str


class RecentSentimentResponse(BaseModel):
    """최근 감성 분석 레코드 목록."""

    symbol: str
    hours_back: int
    records: List[SentimentRecord] = Field(default_factory=list)
    count: int = 0


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.get(
    "/summary/{symbol}",
    response_model=SentimentSummaryResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get sentiment summary for a symbol",
    description="""
    Get aggregated sentiment statistics for a specific stock symbol.
    
    Returns positive/negative/neutral counts, average sentiment score,
    sentiment volatility, and sentiment ratio for the specified period.
    
    **Requires READ scope.**
    """,
)
async def get_sentiment_summary(
    symbol: str,
    days: int = Query(7, ge=1, le=90, description="Lookback period in days"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> SentimentSummaryResponse:
    """종목별 감성 분석 요약을 조회한다."""
    from shared.database.repositories.sentiment_repo import SentimentRepository

    repo = SentimentRepository(session)
    summary = await repo.get_sentiment_summary(symbol=symbol.upper(), days_back=days)

    if "error" in summary:
        logger.warning(f"No sentiment data for {symbol}: {summary.get('error')}")
        return SentimentSummaryResponse(symbol=symbol.upper(), period_days=days)

    logger.info(
        f"Sentiment summary for {symbol}: avg={summary.get('avg_sentiment', 0):.2f}, "
        f"n={summary.get('total_news', 0)}"
    )

    return SentimentSummaryResponse(
        symbol=summary.get("symbol", symbol.upper()),
        period_days=summary.get("period_days", days),
        total_news=summary.get("total_news", 0),
        avg_sentiment=summary.get("avg_sentiment", 0.0),
        sentiment_volatility=summary.get("sentiment_volatility", 0.0),
        positive_count=summary.get("positive_count", 0),
        negative_count=summary.get("negative_count", 0),
        neutral_count=summary.get("neutral_count", 0),
        high_impact_count=summary.get("high_impact_count", 0),
        sentiment_ratio=summary.get("sentiment_ratio", 0.0),
    )


@router.get(
    "/recent/{symbol}",
    response_model=RecentSentimentResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get recent sentiment records for a symbol",
    description="""
    Get recent individual sentiment analysis records for a specific stock symbol.
    
    Returns the most recent records within the specified lookback window.
    
    **Requires READ scope.**
    """,
)
async def get_recent_sentiment(
    symbol: str,
    hours: int = Query(24, ge=1, le=168, description="Lookback window in hours"),
    limit: int = Query(20, ge=1, le=100, description="Maximum records"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> RecentSentimentResponse:
    """종목별 최근 감성 분석 레코드를 조회한다."""
    from shared.database.repositories.sentiment_repo import SentimentRepository

    repo = SentimentRepository(session)
    records = await repo.get_recent_sentiment(
        symbol=symbol.upper(), hours_back=hours, limit=limit,
    )

    logger.info(f"Recent sentiment for {symbol}: {len(records)} records (last {hours}h)")

    return RecentSentimentResponse(
        symbol=symbol.upper(),
        hours_back=hours,
        records=[
            SentimentRecord(
                id=r.get("id", 0),
                symbol=r.get("symbol", symbol.upper()),
                sentiment_score=r.get("sentiment_score", 0.0),
                sentiment_label=r.get("sentiment_label", "NEUTRAL"),
                confidence=r.get("confidence"),
                title=r.get("title"),
                url=r.get("url"),
                published_at=r.get("published_at", ""),
            )
            for r in records
        ],
        count=len(records),
    )


# ============================================================================
# TIMESERIES ENDPOINT
# ============================================================================

class SentimentTimeseriesBucket(BaseModel):
    """시계열 감성 분석 버킷."""

    bucket: str
    avg_sentiment: float = 0.0
    sentiment_volatility: float = 0.0
    news_count: int = 0
    positive_count: int = 0
    negative_count: int = 0
    neutral_count: int = 0


class SentimentTimeseriesResponse(BaseModel):
    """감성 분석 시계열 응답."""

    symbol: str
    days: int
    interval: str
    buckets: List[SentimentTimeseriesBucket] = Field(default_factory=list)
    total_buckets: int = 0


@router.get(
    "/timeseries/{symbol}",
    response_model=SentimentTimeseriesResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get sentiment time-series for a symbol",
    description="""
    Get aggregated sentiment time-series data for charting.

    Returns time-bucketed sentiment averages using TimescaleDB `time_bucket`.
    Supports daily or hourly intervals for flexible chart rendering.

    **Requires READ scope.**
    """,
)
async def get_sentiment_timeseries(
    symbol: str,
    days: int = Query(30, ge=1, le=365, description="Lookback period in days"),
    interval: str = Query("1 day", description="Aggregation interval ('1 hour' or '1 day')"),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> SentimentTimeseriesResponse:
    """종목별 감성 분석 시계열 데이터를 조회한다."""
    from datetime import datetime, timedelta, timezone
    from shared.database.repositories.sentiment_repo import SentimentRepository

    # Validate interval
    valid_intervals = {"1 hour", "1 day", "6 hours", "12 hours"}
    if interval not in valid_intervals:
        interval = "1 day"

    repo = SentimentRepository(session)
    start_date = datetime.now(KST).replace(tzinfo=None) - timedelta(days=days)

    timeseries = await repo.get_sentiment_timeseries(
        symbol=symbol.upper(),
        start_date=start_date,
        interval=interval,
    )

    buckets = [
        SentimentTimeseriesBucket(
            bucket=b["bucket"].isoformat() if hasattr(b["bucket"], "isoformat") else str(b["bucket"]),
            avg_sentiment=b.get("avg_sentiment", 0.0),
            sentiment_volatility=b.get("sentiment_volatility", 0.0),
            news_count=b.get("news_count", 0),
            positive_count=b.get("positive_count", 0),
            negative_count=b.get("negative_count", 0),
            neutral_count=b.get("neutral_count", 0),
        )
        for b in timeseries
    ]

    logger.info(
        f"Sentiment timeseries for {symbol}: {len(buckets)} buckets "
        f"(interval={interval}, days={days})"
    )

    return SentimentTimeseriesResponse(
        symbol=symbol.upper(),
        days=days,
        interval=interval,
        buckets=buckets,
        total_buckets=len(buckets),
    )
