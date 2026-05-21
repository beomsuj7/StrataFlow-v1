"""
News Domain Models

News articles and symbol relationships for financial news tracking.
Crawler service populates these tables; backend reads for analysis/briefings.
"""
from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    Text,
    NUMERIC,
    Index,
    func,
)
from shared.core.timezone import KST

from .base import Base


class NewsArticleModel(Base):
    """
    Financial news article.

    Populated by crawler service via news_aggregator/news_vectorizer.
    Consumed by backend (briefing.py, topics.py, ai_service.py).
    """
    __tablename__ = "news_articles"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # Content
    title = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    content = Column(Text, nullable=True)
    url = Column(String(2048), nullable=False, unique=True)

    # Metadata
    source = Column(String(100), nullable=True)           # e.g., 'Naver', 'Bloomberg'
    category = Column(String(50), nullable=True, index=True)
    author = Column(String(200), nullable=True)
    symbol = Column(String(20), nullable=True, index=True)   # Primary symbol (for simple queries)
    language = Column(String(5), default="ko")

    # Sentiment (pre-computed by KR-FinBert-SC at collection time)
    sentiment_score = Column(NUMERIC(5, 4), nullable=True)   # -1.0 to +1.0 mapped to 0~1
    positive_prob = Column(NUMERIC(6, 4), nullable=True)     # KR-FinBert-SC class 2 prob
    negative_prob = Column(NUMERIC(6, 4), nullable=True)     # KR-FinBert-SC class 0 prob
    neutral_prob = Column(NUMERIC(6, 4), nullable=True)      # KR-FinBert-SC class 1 prob

    # Timestamps
    published_at = Column(DateTime(timezone=True), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(KST), server_default=func.now(), nullable=False)

    # Sync tracking
    es_synced_at = Column(DateTime(timezone=True), nullable=True, index=True)
    sentiment_updated_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_news_category_time", "category", "published_at"),
    )


class NewsSymbolModel(Base):
    """
    Many-to-many relationship between news articles and stock symbols.

    Allows a single article to reference multiple symbols.
    """
    __tablename__ = "news_symbols"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    news_id = Column(
        Integer,
        ForeignKey("news_articles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    symbol = Column(String(20), nullable=False, index=True)

    __table_args__ = (
        Index("idx_news_symbols_symbol_time", "symbol", "news_id"),
    )
