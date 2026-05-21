"""
News Domain Entity
==================

Pure domain model for news articles in the trading platform.
No external dependencies - just business logic.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, List
from enum import Enum
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class NewsCategory(str, Enum):
    """News article category classification"""
    MARKET = "market"
    STOCK = "stock"
    ECONOMY = "economy"
    COMPANY = "company"
    EARNINGS = "earnings"
    REGULATORY = "regulatory"
    TECHNICAL = "technical"
    OTHER = "other"


class NewsSentiment(str, Enum):
    """Sentiment classification for news"""
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


@dataclass
class NewsArticle:
    """
    News Article Domain Entity
    
    Represents a financial news article with all relevant metadata.
    This is a pure domain object - no database, no external API concerns.
    """
    title: str
    content: str
    url: str
    source: str
    published_at: datetime
    category: NewsCategory = NewsCategory.OTHER
    sentiment: Optional[NewsSentiment] = None
    confidence: Optional[float] = None
    symbols: Optional[List[str]] = None  # Related stock symbols
    summary: Optional[str] = None
    author: Optional[str] = None
    
    def __post_init__(self):
        """Validate domain rules"""
        if not self.title:
            raise ValueError("News article must have a title")
        if not self.url:
            raise ValueError("News article must have a URL")
        if self.confidence is not None:
            if not 0.0 <= self.confidence <= 1.0:
                raise ValueError("Confidence must be between 0.0 and 1.0")
    
    def is_recent(self, hours: int = 24) -> bool:
        """Check if article is recent (within specified hours)"""
        from datetime import timedelta
        return _now_kst() - self.published_at < timedelta(hours=hours)
    
    @property
    def has_sentiment(self) -> bool:
        """Check if sentiment analysis has been performed"""
        return self.sentiment is not None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization"""
        return {
            "title": self.title,
            "content": self.content,
            "url": self.url,
            "source": self.source,
            "published_at": self.published_at.isoformat(),
            "category": self.category.value,
            "sentiment": self.sentiment.value if self.sentiment else None,
            "confidence": self.confidence,
            "symbols": self.symbols,
            "summary": self.summary,
            "author": self.author
        }


# NOTE: News collection is handled by the crawler service
# Backend receives news data via API or message queue
# See: IMPORTANT_PROJECT_GOAL.md - crawler/ is responsible for data collection
