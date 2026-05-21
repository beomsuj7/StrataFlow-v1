"""
News API Router
===============

REST API endpoints for news data access.

Provides endpoints for:
- Latest news
- Trending news
- Symbol-specific news search
"""
import asyncio
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional, TypeVar

from fastapi import APIRouter, Query, HTTPException, Header, Request
from pydantic import BaseModel, ConfigDict, Field
from psycopg2.pool import ThreadedConnectionPool

from shared.core.logger import get_logger
from shared.core.config import settings
from shared.core.timezone import KST

logger = get_logger(__name__)

router = APIRouter(prefix="/api/news", tags=["news"])

# ---------------------------------------------------------------------------
# Connection pool (singleton) -- fixes per-request connection creation (#21)
# ---------------------------------------------------------------------------

_pool: Optional[ThreadedConnectionPool] = None


def _get_pool() -> ThreadedConnectionPool:
    """Lazily initialise and return the module-level connection pool."""
    global _pool
    if _pool is None:
        dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
        _pool = ThreadedConnectionPool(minconn=2, maxconn=10, dsn=dsn)
        logger.info("Initialised psycopg2 ThreadedConnectionPool (min=2, max=10)")
    return _pool


@contextmanager
def _get_db_cursor():
    """Get a cursor from the connection pool (returns conn when done)."""
    pool = _get_pool()
    conn = pool.getconn()
    cursor = conn.cursor()
    try:
        yield cursor
    finally:
        cursor.close()
        conn.rollback()  # Reset transaction state before returning to pool
        pool.putconn(conn)


T = TypeVar("T")


async def _run_db(fn: Callable[[], T]) -> T:
    """Run a blocking DB function in a thread -- prevents event-loop stall (#20)."""
    return await asyncio.to_thread(fn)


# ===========================
# Response Models
# ===========================

class NewsArticle(BaseModel):
    """News article response model"""
    id: Optional[int] = None
    title: str
    content: Optional[str] = None
    summary: Optional[str] = None
    url: Optional[str] = None
    source: str
    published_at: datetime
    symbols: List[str] = Field(default_factory=list)
    sentiment: Optional[str] = None
    sentiment_score: Optional[float] = None
    positive_prob: Optional[float] = None
    negative_prob: Optional[float] = None
    neutral_prob: Optional[float] = None
    
    model_config = ConfigDict(from_attributes=True)


class NewsListResponse(BaseModel):
    """Response model for news list endpoints"""
    articles: List[NewsArticle]
    total: int
    page: int
    page_size: int


class TrendingNewsResponse(BaseModel):
    """Response model for trending news"""
    articles: List[NewsArticle]
    trending_symbols: List[str]
    total: int


# ===========================
# Endpoints
# ===========================

@router.get("/latest", response_model=NewsListResponse)
async def get_latest_news(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    hours: int = Query(24, ge=1, le=168, description="Lookback hours")
) -> NewsListResponse:
    """
    Get latest news articles.
    
    Args:
        page: Page number (1-based)
        page_size: Number of articles per page (1-100)
        hours: Lookback hours (1-168, default 24)
        
    Returns:
        NewsListResponse with paginated articles
    """
    def _query() -> NewsListResponse:
        with _get_db_cursor() as cursor:
            offset = (page - 1) * page_size
            cutoff_time = datetime.now(KST) - timedelta(hours=hours)

            cursor.execute(
                "SELECT COUNT(*) FROM news_articles WHERE published_at >= %s",
                (cutoff_time,)
            )
            total = cursor.fetchone()[0]

            cursor.execute(
                """
                SELECT na.id, na.title, na.content, na.summary, na.url, na.source,
                       na.published_at, na.sentiment_score,
                       COALESCE(array_agg(ns.symbol) FILTER (WHERE ns.symbol IS NOT NULL), '{}'),
                       na.positive_prob, na.negative_prob, na.neutral_prob
                FROM news_articles na
                LEFT JOIN news_symbols ns ON ns.news_id = na.id
                WHERE na.published_at >= %s
                GROUP BY na.id
                ORDER BY na.published_at DESC
                LIMIT %s OFFSET %s
                """,
                (cutoff_time, page_size, offset)
            )

            articles = []
            for row in cursor.fetchall():
                score = row[7]
                pos_prob = float(row[9]) if row[9] is not None else None
                neg_prob = float(row[10]) if row[10] is not None else None
                neu_prob = float(row[11]) if row[11] is not None else None

                # Use individual probabilities for more nuanced sentiment
                if pos_prob is not None and neg_prob is not None:
                    if pos_prob > 0.3:
                        sentiment_label = "bullish"
                    elif neg_prob > 0.3:
                        sentiment_label = "bearish"
                    elif pos_prob > neg_prob and pos_prob > 0.1:
                        sentiment_label = "bullish"
                    elif neg_prob > pos_prob and neg_prob > 0.1:
                        sentiment_label = "bearish"
                    else:
                        sentiment_label = "neutral"
                elif score is not None:
                    if score > 0.55:
                        sentiment_label = "bullish"
                    elif score < 0.45:
                        sentiment_label = "bearish"
                    else:
                        sentiment_label = "neutral"
                else:
                    sentiment_label = None

                articles.append(NewsArticle(
                    id=row[0], title=row[1], content=row[2], summary=row[3],
                    url=row[4], source=row[5], published_at=row[6],
                    symbols=row[8] if row[8] else [],
                    sentiment=sentiment_label, sentiment_score=score,
                    positive_prob=pos_prob, negative_prob=neg_prob,
                    neutral_prob=neu_prob,
                ))

            logger.info(f"Retrieved {len(articles)} latest news articles (page {page})")
            return NewsListResponse(articles=articles, total=total, page=page, page_size=page_size)

    try:
        return await _run_db(_query)
    except Exception as e:
        logger.error(f"Error fetching latest news: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="뉴스 조회에 실패했습니다")


@router.get("/trending", response_model=TrendingNewsResponse)
async def get_trending_news(
    limit: int = Query(10, ge=1, le=50, description="Number of articles"),
    hours: int = Query(24, ge=1, le=168, description="Lookback hours")
) -> TrendingNewsResponse:
    """
    Get trending news articles based on mention frequency.
    """
    def _query() -> TrendingNewsResponse:
        with _get_db_cursor() as cursor:
            cutoff_time = datetime.now(KST) - timedelta(hours=hours)

            cursor.execute(
                """
                SELECT ns.symbol, COUNT(*) as mention_count
                FROM news_symbols ns
                JOIN news_articles na ON ns.news_id = na.id
                WHERE na.published_at >= %s
                GROUP BY ns.symbol
                ORDER BY mention_count DESC
                LIMIT 10
                """,
                (cutoff_time,)
            )
            trending_symbols = [row[0] for row in cursor.fetchall()]

            if trending_symbols:
                cursor.execute(
                    """
                    SELECT na.id, na.title, na.content, na.summary, na.url, na.source,
                           na.published_at, na.sentiment_score,
                           COALESCE(array_agg(ns2.symbol) FILTER (WHERE ns2.symbol IS NOT NULL), '{}')
                    FROM news_articles na
                    LEFT JOIN news_symbols ns2 ON ns2.news_id = na.id
                    WHERE na.published_at >= %s
                      AND na.id IN (
                          SELECT DISTINCT ns3.news_id FROM news_symbols ns3
                          WHERE ns3.symbol = ANY(%s)
                      )
                    GROUP BY na.id
                    ORDER BY na.published_at DESC
                    LIMIT %s
                    """,
                    (cutoff_time, trending_symbols, limit)
                )

                articles = []
                for row in cursor.fetchall():
                    articles.append(NewsArticle(
                        id=row[0], title=row[1], content=row[2], summary=row[3],
                        url=row[4], source=row[5], published_at=row[6],
                        symbols=row[8] if row[8] else [],
                        sentiment=None, sentiment_score=row[7]
                    ))
            else:
                articles = []

            logger.info(f"Retrieved {len(articles)} trending news articles")
            return TrendingNewsResponse(
                articles=articles, trending_symbols=trending_symbols, total=len(articles)
            )

    try:
        return await _run_db(_query)
    except Exception as e:
        logger.error(f"Error fetching trending news: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="인기 뉴스 조회에 실패했습니다")


@router.get("/search", response_model=NewsListResponse)
async def search_news(
    symbol: Optional[str] = Query(None, description="Filter by symbol"),
    keyword: Optional[str] = Query(None, description="Search in title/content"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    hours: int = Query(168, ge=1, le=720, description="Lookback hours (default 7 days)")
) -> NewsListResponse:
    """Search news articles by symbol or keyword."""
    def _query() -> NewsListResponse:
        with _get_db_cursor() as cursor:
            offset = (page - 1) * page_size
            cutoff_time = datetime.now(KST) - timedelta(hours=hours)

            where_clauses = ["na.published_at >= %s"]
            params: list = [cutoff_time]
            join_clause = ""

            if symbol:
                join_clause = "JOIN news_symbols ns ON ns.news_id = na.id"
                where_clauses.append("ns.symbol = %s")
                params.append(symbol)
            if keyword:
                where_clauses.append("(na.title ILIKE %s OR na.content ILIKE %s)")
                params.extend([f"%{keyword}%", f"%{keyword}%"])

            where_sql = " AND ".join(where_clauses)

            cursor.execute(
                f"SELECT COUNT(DISTINCT na.id) FROM news_articles na {join_clause} WHERE {where_sql}",
                params
            )
            total = cursor.fetchone()[0]

            cursor.execute(
                f"""
                SELECT DISTINCT na.id, na.title, na.content, na.summary, na.url, na.source,
                       na.published_at, na.sentiment_score
                FROM news_articles na
                {join_clause}
                WHERE {where_sql}
                ORDER BY na.published_at DESC
                LIMIT %s OFFSET %s
                """,
                params + [page_size, offset]
            )

            articles = []
            for row in cursor.fetchall():
                articles.append(NewsArticle(
                    id=row[0], title=row[1], content=row[2], summary=row[3],
                    url=row[4], source=row[5], published_at=row[6],
                    symbols=[symbol] if symbol else [],
                    sentiment=None, sentiment_score=row[7]
                ))

            logger.info(f"Search returned {len(articles)} articles (symbol={symbol}, keyword={keyword})")
            return NewsListResponse(articles=articles, total=total, page=page, page_size=page_size)

    try:
        return await _run_db(_query)
    except Exception as e:
        logger.error(f"Error searching news: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="뉴스 검색에 실패했습니다")


@router.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "crawler-api", "timestamp": datetime.now(KST)}


@router.get("/{news_id}", response_model=NewsArticle)
async def get_news_by_id(news_id: int) -> NewsArticle:
    """Get a specific news article by ID."""
    def _query() -> NewsArticle:
        with _get_db_cursor() as cursor:
            cursor.execute(
                """
                SELECT na.id, na.title, na.content, na.summary, na.url, na.source,
                       na.published_at, na.sentiment_score,
                       COALESCE(array_agg(ns.symbol) FILTER (WHERE ns.symbol IS NOT NULL), '{}')
                FROM news_articles na
                LEFT JOIN news_symbols ns ON ns.news_id = na.id
                WHERE na.id = %s
                GROUP BY na.id
                """,
                (news_id,)
            )
            row = cursor.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail=f"News article {news_id} not found")
            logger.info(f"Retrieved news article {news_id}")
            return NewsArticle(
                id=row[0], title=row[1], content=row[2], summary=row[3],
                url=row[4], source=row[5], published_at=row[6],
                symbols=row[8] if row[8] else [],
                sentiment=None, sentiment_score=row[7]
            )

    try:
        return await _run_db(_query)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching news article {news_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="뉴스 기사 조회에 실패했습니다")


@router.post("/trigger")
async def trigger_crawl(
    request: Request,
    source: Optional[str] = Query(None, description="Specific source to crawl"),
    force: bool = Query(False, description="Force crawl even if recently updated"),
    x_crawler_api_key: str = Header(..., alias="X-Crawler-API-Key", description="Admin API key for authentication"),
):
    """
    Manually trigger a news crawl operation.
    
    Args:
        source: Optional specific source to crawl (e.g., 'naver', 'daum')
        force: Force crawl even if recently updated
        api_key: Required API key for authentication
        
    Returns:
        Status message with crawl information
    """
    # Validate API key
    from shared.core.config import settings
    expected_key = getattr(settings, 'CRAWLER_API_KEY', None)
    if not expected_key or x_crawler_api_key != expected_key:
        raise HTTPException(status_code=403, detail="인증에 실패했습니다")

    try:
        from crawler.app.collectors.news_aggregator import NewsAggregator

        logger.info(f"Manual crawl triggered (source={source}, force={force})")

        # Actually run the news aggregation in the background
        async def _do_crawl():
            try:
                async with NewsAggregator() as aggregator:
                    stats = await aggregator.run_aggregation()
                    logger.info("Manual crawl completed", **stats)
            except Exception as e:
                logger.error(f"Manual crawl failed: {e}", exc_info=True)

        import asyncio
        asyncio.create_task(_do_crawl())

        return {
            "status": "success",
            "message": f"Crawl triggered for {source if source else 'all sources'}",
            "timestamp": datetime.now(KST).isoformat(),
            "force": force,
            "note": "Crawl running in background"
        }
        
    except ImportError:
        logger.warning("Crawler service not available for manual trigger")
        return {
            "status": "warning",
            "message": "Crawler service is not configured",
            "timestamp": datetime.now(KST).isoformat()
        }
    except Exception as e:
        logger.error(f"Error triggering crawl: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="크롤링 트리거에 실패했습니다")
