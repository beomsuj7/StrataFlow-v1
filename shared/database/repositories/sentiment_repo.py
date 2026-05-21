"""
Sentiment Time-Series Repository

Repository for storing and querying sentiment analysis results
with TimescaleDB time-series optimizations.

Reads from **two** sources:
  1. ``news_sentiment``  ??LLM-sourced sentiment (written by AI endpoints)
  2. ``news_articles``   ??FinBert-sourced sentiment (written by crawler at collection time)

Write operations target ``news_sentiment`` only.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional, Dict, Any, Tuple
import uuid
from shared.core.logger import get_logger

from sqlalchemy import select, and_, func, text
from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models import NewsSentimentModel
from shared.database.models.news import NewsArticleModel
from shared.core.timezone import KST

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Helper: derive sentiment label from FinBert probabilities
# ---------------------------------------------------------------------------
def _finbert_label_and_confidence(
    positive_prob, negative_prob, neutral_prob
) -> tuple:
    """Return (label, confidence) from FinBert probability columns."""
    pp = float(positive_prob) if positive_prob else 0.0
    np_ = float(negative_prob) if negative_prob else 0.0
    ntp = float(neutral_prob) if neutral_prob else 0.0
    conf = max(pp, np_, ntp) or None
    if pp >= np_ and pp >= ntp:
        return "POSITIVE", conf
    if np_ >= pp and np_ >= ntp:
        return "NEGATIVE", conf
    return "NEUTRAL", conf


# ---------------------------------------------------------------------------
# Helper: UNION CTE combining both sentiment sources
# ---------------------------------------------------------------------------
_UNIFIED_SENTIMENT_CTE = """
unified_sentiment AS (
    SELECT symbol, sentiment_score, sentiment_label, published_at,
           article_title AS title, source, confidence, 'llm' AS origin
    FROM news_sentiment
    WHERE symbol = :symbol
    UNION ALL
    SELECT symbol,
           sentiment_score,
           CASE
               WHEN positive_prob > negative_prob AND positive_prob > neutral_prob THEN 'POSITIVE'
               WHEN negative_prob > positive_prob AND negative_prob > neutral_prob THEN 'NEGATIVE'
               ELSE 'NEUTRAL'
           END AS sentiment_label,
           published_at,
           title,
           source,
           GREATEST(COALESCE(positive_prob, 0), COALESCE(negative_prob, 0), COALESCE(neutral_prob, 0)) AS confidence,
           'finbert' AS origin
    FROM news_articles
    WHERE symbol = :symbol AND sentiment_score IS NOT NULL
)
"""


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class SentimentRepository:
    """Repository for news sentiment time-series operations"""
    
    def __init__(self, session: Session):
        """
        Initialize sentiment repository
        
        Args:
            session: SQLAlchemy session (sync or async)
        """
        self.session = session
    
    async def create_sentiment_record(
        self,
        symbol: str,
        sentiment_score: Decimal,
        sentiment_label: str,
        published_at: datetime,
        news_id: Optional[int] = None,
        confidence: Optional[Decimal] = None,
        impact_level: Optional[str] = None,
        market_impact_score: Optional[Decimal] = None,
        title: Optional[str] = None,
        summary: Optional[str] = None,
        source: Optional[str] = None,
        category: Optional[str] = None,
        model_used: str = "gpt-3.5-turbo",
        model_version: Optional[str] = None,
    ) -> NewsSentimentModel:
        """
        Create a new sentiment record
        
        Args:
            symbol: Stock symbol
            sentiment_score: Sentiment score (-1.0 to 1.0)
            sentiment_label: POSITIVE, NEGATIVE, NEUTRAL
            published_at: When the news was published
            news_id: Reference to news_articles table
            confidence: Model confidence (0.0 to 1.0)
            impact_level: LOW, MEDIUM, HIGH
            market_impact_score: Expected market impact
            title: News title
            summary: News summary
            source: News source
            category: News category
            model_used: Model name used for analysis
            model_version: Model version
            
        Returns:
            Created NewsSentimentModel
        """
        sentiment = NewsSentimentModel(
            article_id=str(uuid.uuid4()),
            symbol=symbol,
            article_title=title,
            article_url=None,
            sentiment_score=sentiment_score,
            sentiment_label=sentiment_label,
            confidence=confidence,
            source=source,
            published_at=published_at,
            model_version=model_version or model_used,
        )
        
        self.session.add(sentiment)
        
        if isinstance(self.session, AsyncSession):
            await self.session.commit()
            await self.session.refresh(sentiment)
        else:
            self.session.commit()
            self.session.refresh(sentiment)
        
        logger.info(
            f"Created sentiment record for {symbol}: "
            f"{sentiment_label} ({sentiment_score:.2f}) at {published_at}"
        )
        
        return sentiment
    
    async def get_sentiment_timeseries(
        self,
        symbol: str,
        start_date: datetime,
        end_date: Optional[datetime] = None,
        interval: str = "1 hour",
    ) -> List[Dict[str, Any]]:
        """
        Get aggregated sentiment time-series
        
        Args:
            symbol: Stock symbol
            start_date: Start of time range
            end_date: End of time range (defaults to now)
            interval: Time bucket interval ('1 hour', '1 day', etc.)
            
        Returns:
            List of time-bucketed sentiment averages
        """
        if end_date is None:
            end_date = _now_kst()
        
        # Validate and sanitize interval (prevent SQL injection)
        valid_intervals = {"1 hour", "1 day", "6 hours", "12 hours"}
        safe_interval = interval if interval in valid_intervals else "1 day"
        
        query = text(f"""
        WITH {_UNIFIED_SENTIMENT_CTE}
        SELECT 
            time_bucket('{safe_interval}'::interval, published_at) AS bucket,
            AVG(sentiment_score) AS avg_sentiment,
            STDDEV(sentiment_score) AS sentiment_volatility,
            COUNT(*) AS news_count,
            SUM(CASE WHEN sentiment_label = 'POSITIVE' THEN 1 ELSE 0 END) AS positive_count,
            SUM(CASE WHEN sentiment_label = 'NEGATIVE' THEN 1 ELSE 0 END) AS negative_count,
            SUM(CASE WHEN sentiment_label = 'NEUTRAL' THEN 1 ELSE 0 END) AS neutral_count
        FROM unified_sentiment
        WHERE published_at >= :start_date
        AND published_at <= :end_date
        GROUP BY bucket
        ORDER BY bucket ASC;
        """)
        
        # Strip timezone info for 'timestamp without time zone' columns
        naive_start = start_date.replace(tzinfo=None) if start_date.tzinfo else start_date
        naive_end = end_date.replace(tzinfo=None) if end_date.tzinfo else end_date
        
        params = {
            "symbol": symbol,
            "start_date": naive_start,
            "end_date": naive_end,
        }
        
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(query, params)
            rows = result.fetchall()
        else:
            result = self.session.execute(query, params)
            rows = result.fetchall()
        
        timeseries = [
            {
                "bucket": row.bucket,
                "avg_sentiment": float(row.avg_sentiment) if row.avg_sentiment else 0.0,
                "sentiment_volatility": float(row.sentiment_volatility) if row.sentiment_volatility else 0.0,
                "news_count": row.news_count,
                "positive_count": row.positive_count,
                "negative_count": row.negative_count,
                "neutral_count": row.neutral_count,
            }
            for row in rows
        ]
        
        logger.info(
            f"Fetched sentiment time-series for {symbol}: "
            f"{len(timeseries)} buckets from {start_date} to {end_date}"
        )
        
        return timeseries
    
    async def get_sentiment_correlation(
        self,
        symbol: str,
        start_date: datetime,
        end_date: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Calculate correlation between sentiment and price movement
        
        Args:
            symbol: Stock symbol
            start_date: Start date
            end_date: End date (defaults to now)
            
        Returns:
            Dict with correlation statistics
        """
        if end_date is None:
            end_date = _now_kst()
        
        # Query sentiment and price data
        query = text(f"""
        WITH {_UNIFIED_SENTIMENT_CTE},
        daily_sentiment AS (
            SELECT 
                DATE(published_at) AS date,
                AVG(sentiment_score) AS avg_sentiment
            FROM unified_sentiment
            WHERE published_at >= :start_date
            AND published_at <= :end_date
            GROUP BY DATE(published_at)
        ),
        daily_returns AS (
            SELECT 
                DATE(timestamp) AS date,
                (close - LAG(close) OVER (ORDER BY timestamp)) / LAG(close) OVER (ORDER BY timestamp) * 100 AS return_pct
            FROM market_data
            WHERE symbol = :symbol
            AND timestamp >= :start_date
            AND timestamp <= :end_date
        )
        SELECT 
            CORR(ds.avg_sentiment, dr.return_pct) AS correlation,
            COUNT(*) AS sample_size,
            AVG(ds.avg_sentiment) AS avg_sentiment,
            AVG(dr.return_pct) AS avg_return
        FROM daily_sentiment ds
        JOIN daily_returns dr ON ds.date = dr.date;
        """)
        
        # Strip timezone info for 'timestamp without time zone' columns
        naive_start = start_date.replace(tzinfo=None) if start_date.tzinfo else start_date
        naive_end = end_date.replace(tzinfo=None) if end_date.tzinfo else end_date
        
        params = {
            "symbol": symbol,
            "start_date": naive_start,
            "end_date": naive_end,
        }
        
        try:
            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(query, params)
                row = result.fetchone()
            else:
                result = self.session.execute(query, params)
                row = result.fetchone()
            
            if row and row.correlation is not None:
                correlation_data = {
                    "symbol": symbol,
                    "correlation": float(row.correlation),
                    "sample_size": row.sample_size,
                    "avg_sentiment": float(row.avg_sentiment) if row.avg_sentiment else 0.0,
                    "avg_return": float(row.avg_return) if row.avg_return else 0.0,
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                }
                
                logger.info(
                    f"Sentiment-price correlation for {symbol}: "
                    f"{correlation_data['correlation']:.3f} (n={correlation_data['sample_size']})"
                )
                
                return correlation_data
            
            else:
                logger.warning(f"Insufficient data for correlation calculation: {symbol}")
                return {
                    "symbol": symbol,
                    "correlation": None,
                    "error": "Insufficient data",
                }
        
        except Exception as e:
            logger.error(f"Failed to calculate sentiment correlation: {e}", exc_info=True)
            return {
                "symbol": symbol,
                "correlation": None,
                "error": str(e),
            }
    
    async def get_recent_sentiment(
        self,
        symbol: str,
        hours_back: int = 24,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Get recent sentiment records from both news_sentiment (LLM)
        and news_articles (FinBert) sources.
        
        Args:
            symbol: Stock symbol
            hours_back: Lookback window in hours
            limit: Maximum number of records
            
        Returns:
            List of sentiment records
        """
        cutoff_time = _now_kst() - timedelta(hours=hours_back)
        
        # Query from news_sentiment (LLM source)
        ns_filters = [
            NewsSentimentModel.symbol == symbol,
            NewsSentimentModel.published_at >= cutoff_time,
        ]
        
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                select(NewsSentimentModel)
                .where(and_(*ns_filters))
                .order_by(NewsSentimentModel.published_at.desc())
                .limit(limit)
            )
            ns_rows = result.scalars().all()
        else:
            ns_rows = (
                self.session.query(NewsSentimentModel)
                .filter(and_(*ns_filters))
                .order_by(NewsSentimentModel.published_at.desc())
                .limit(limit)
                .all()
            )
        
        sentiments = [
            {
                "id": row.id,
                "symbol": row.symbol,
                "sentiment_score": float(row.sentiment_score),
                "sentiment_label": row.sentiment_label,
                "confidence": float(row.confidence) if row.confidence else None,
                "impact_level": None,
                "title": row.article_title,
                "url": row.article_url,
                "published_at": row.published_at.isoformat(),
                "origin": "llm",
            }
            for row in ns_rows
        ]
        
        # Query from news_articles (FinBert source)
        na_filters = [
            NewsArticleModel.symbol == symbol,
            NewsArticleModel.published_at >= cutoff_time,
            NewsArticleModel.sentiment_score.isnot(None),
        ]
        
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                select(NewsArticleModel)
                .where(and_(*na_filters))
                .order_by(NewsArticleModel.published_at.desc())
                .limit(limit)
            )
            na_rows = result.scalars().all()
        else:
            na_rows = (
                self.session.query(NewsArticleModel)
                .filter(and_(*na_filters))
                .order_by(NewsArticleModel.published_at.desc())
                .limit(limit)
                .all()
            )
        
        for row in na_rows:
            label, conf = _finbert_label_and_confidence(
                row.positive_prob, row.negative_prob, row.neutral_prob,
            )
            sentiments.append({
                "id": row.id,
                "symbol": row.symbol,
                "sentiment_score": float(row.sentiment_score),
                "sentiment_label": label,
                "confidence": conf,
                "impact_level": None,
                "title": row.title,
                "url": row.url,
                "published_at": row.published_at.isoformat(),
                "origin": "finbert",
            })
        
        # Sort merged results by published_at desc and limit
        sentiments.sort(key=lambda x: x["published_at"], reverse=True)
        sentiments = sentiments[:limit]
        
        logger.info(f"Fetched {len(sentiments)} recent sentiment records for {symbol}")
        
        return sentiments
    
    async def get_sentiment_summary(
        self,
        symbol: str,
        days_back: int = 7,
    ) -> Dict[str, Any]:
        """
        Get sentiment summary statistics
        
        Args:
            symbol: Stock symbol
            days_back: Lookback period in days
            
        Returns:
            Dict with summary statistics
        """
        cutoff_date = _now_kst() - timedelta(days=days_back)
        
        query = text(f"""
        WITH {_UNIFIED_SENTIMENT_CTE}
        SELECT 
            COALESCE(COUNT(*), 0) AS total_news,
            COALESCE(AVG(sentiment_score), 0) AS avg_sentiment,
            COALESCE(STDDEV(sentiment_score), 0) AS sentiment_volatility,
            COALESCE(SUM(CASE WHEN sentiment_label = 'POSITIVE' THEN 1 ELSE 0 END), 0) AS positive_count,
            COALESCE(SUM(CASE WHEN sentiment_label = 'NEGATIVE' THEN 1 ELSE 0 END), 0) AS negative_count,
            COALESCE(SUM(CASE WHEN sentiment_label = 'NEUTRAL' THEN 1 ELSE 0 END), 0) AS neutral_count,
            0 AS high_impact_count
        FROM unified_sentiment
        WHERE published_at >= :cutoff_date;
        """)
        
        # Strip timezone info for 'timestamp without time zone' columns
        naive_cutoff = cutoff_date.replace(tzinfo=None) if cutoff_date.tzinfo else cutoff_date
        
        params = {
            "symbol": symbol,
            "cutoff_date": naive_cutoff,
        }
        
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(query, params)
            row = result.fetchone()
        else:
            result = self.session.execute(query, params)
            row = result.fetchone()
        
        if row:
            summary = {
                "symbol": symbol,
                "period_days": days_back,
                "total_news": row.total_news,
                "avg_sentiment": float(row.avg_sentiment) if row.avg_sentiment else 0.0,
                "sentiment_volatility": float(row.sentiment_volatility) if row.sentiment_volatility else 0.0,
                "positive_count": row.positive_count,
                "negative_count": row.negative_count,
                "neutral_count": row.neutral_count,
                "high_impact_count": row.high_impact_count,
                "sentiment_ratio": (row.positive_count - row.negative_count) / row.total_news if row.total_news > 0 else 0.0,
            }
            
            logger.info(f"Sentiment summary for {symbol}: avg={summary['avg_sentiment']:.2f}, n={summary['total_news']}")
            
            return summary
        
        return {
            "symbol": symbol,
            "error": "No data available",
        }

    async def get_by_symbol(
        self,
        symbol: str,
        limit: int = 20,
    ) -> List[NewsSentimentModel]:
        """종목별 감성 분석 결과를 ORM 모델 리스트로 반환한다.

        news_sentiment (LLM) 데이터를 우선 반환하되,
        부족하면 news_articles (FinBert) 데이터로 가상모델로 보충한다.
        """
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                select(NewsSentimentModel)
                .where(NewsSentimentModel.symbol == symbol)
                .order_by(NewsSentimentModel.published_at.desc())
                .limit(limit)
            )
            ns_rows = list(result.scalars().all())
        else:
            ns_rows = (
                self.session.query(NewsSentimentModel)
                .filter(NewsSentimentModel.symbol == symbol)
                .order_by(NewsSentimentModel.published_at.desc())
                .limit(limit)
                .all()
            )
        
        remaining = limit - len(ns_rows)
        if remaining <= 0:
            return ns_rows
        
        # Supplement with news_articles FinBert data
        na_filters = [
            NewsArticleModel.symbol == symbol,
            NewsArticleModel.sentiment_score.isnot(None),
        ]
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                select(NewsArticleModel)
                .where(and_(*na_filters))
                .order_by(NewsArticleModel.published_at.desc())
                .limit(remaining)
            )
            na_rows = result.scalars().all()
        else:
            na_rows = (
                self.session.query(NewsArticleModel)
                .filter(and_(*na_filters))
                .order_by(NewsArticleModel.published_at.desc())
                .limit(remaining)
                .all()
            )
        
        for row in na_rows:
            label, conf = _finbert_label_and_confidence(
                row.positive_prob, row.negative_prob, row.neutral_prob,
            )
            virtual = NewsSentimentModel(
                id=row.id,
                symbol=row.symbol,
                article_title=row.title,
                article_url=row.url,
                sentiment_score=row.sentiment_score,
                sentiment_label=label,
                confidence=conf,
                source=row.source,
                published_at=row.published_at,
                model_version="KR-FinBert-SC",
            )
            ns_rows.append(virtual)
        
        return ns_rows
