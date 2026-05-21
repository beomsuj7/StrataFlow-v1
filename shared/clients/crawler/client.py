"""
Crawler API Client
==================

HTTP client for accessing crawler service endpoints.

Provides:
- Typed API client with Pydantic models
- Automatic retry with exponential backoff
- Connection pooling
- Error handling

Example:
    >>> client = CrawlerAPIClient("http://crawler:8002")
    >>> news = await client.get_latest_news(hours=24, page_size=50)
    >>> for article in news.articles:
    ...     print(article.title)
"""
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
import httpx

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)


# ===========================
# Response Models
# ===========================

class NewsArticle(BaseModel):
    """News article model"""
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
# API Client
# ===========================

class CrawlerAPIClient:
    """
    HTTP client for crawler service API.
    
    Features:
    - Connection pooling (reuses TCP connections)
    - Automatic retry with exponential backoff
    - Timeout configuration
    - Error handling and logging
    
    Args:
        base_url: Crawler service URL (e.g., "http://crawler:8002")
        timeout: Request timeout in seconds (default: 60, accounts for collection cycles)
        max_retries: Maximum retry attempts (default: 3)
    """
    
    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: float = 60.0,
        max_retries: int = 3
    ):
        """Initialize crawler API client"""
        self.base_url = base_url or getattr(settings, 'crawler_api_url', 'http://localhost:8002')
        self.timeout = timeout
        self.max_retries = max_retries
        
        # HTTP client with connection pooling
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(timeout),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=5),
            transport=httpx.AsyncHTTPTransport(retries=max_retries)
        )
        
        logger.info(f"CrawlerAPIClient initialized: {self.base_url}")
    
    async def __aenter__(self):
        """Async context manager entry"""
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
    
    async def close(self):
        """Close HTTP client"""
        await self.client.aclose()
        logger.debug("CrawlerAPIClient closed")
    
    async def health_check(self) -> dict:
        """
        Check crawler service health.
        
        Returns:
            Health status dictionary
            
        Raises:
            httpx.HTTPError: If request fails
        """
        try:
            response = await self.client.get("/api/news/health")
            response.raise_for_status()
            return response.json()
        except httpx.HTTPError as e:
            logger.error(f"Crawler health check failed: {e}")
            raise
    
    async def get_latest_news(
        self,
        page: int = 1,
        page_size: int = 20,
        hours: int = 24
    ) -> NewsListResponse:
        """
        Get latest news articles.
        
        Args:
            page: Page number (1-based)
            page_size: Articles per page (1-100)
            hours: Lookback hours (1-168)
            
        Returns:
            NewsListResponse with articles
            
        Raises:
            httpx.HTTPError: If request fails
        """
        try:
            response = await self.client.get(
                "/api/news/latest",
                params={"page": page, "page_size": page_size, "hours": hours}
            )
            response.raise_for_status()
            data = response.json()
            
            logger.debug(f"Fetched {len(data['articles'])} latest news articles")
            return NewsListResponse(**data)
            
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch latest news: {e}")
            raise
    
    async def get_trending_news(
        self,
        limit: int = 10,
        hours: int = 24
    ) -> TrendingNewsResponse:
        """
        Get trending news articles.
        
        Args:
            limit: Number of articles (1-50)
            hours: Lookback hours (1-168)
            
        Returns:
            TrendingNewsResponse with trending articles
            
        Raises:
            httpx.HTTPError: If request fails
        """
        try:
            response = await self.client.get(
                "/api/news/trending",
                params={"limit": limit, "hours": hours}
            )
            response.raise_for_status()
            data = response.json()
            
            logger.debug(f"Fetched {len(data['articles'])} trending news articles")
            return TrendingNewsResponse(**data)
            
        except httpx.HTTPError as e:
            logger.error(f"Failed to fetch trending news: {e}")
            raise
    
    async def search_news(
        self,
        symbol: Optional[str] = None,
        keyword: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
        hours: int = 168
    ) -> NewsListResponse:
        """
        Search news articles by symbol or keyword.
        
        Args:
            symbol: Filter by stock symbol
            keyword: Search keyword in title/content
            page: Page number (1-based)
            page_size: Articles per page (1-100)
            hours: Lookback hours (1-720, default 168 = 7 days)
            
        Returns:
            NewsListResponse with filtered articles
            
        Raises:
            httpx.HTTPError: If request fails
        """
        try:
            params = {
                "page": page,
                "page_size": page_size,
                "hours": hours
            }
            
            if symbol:
                params["symbol"] = symbol
            if keyword:
                params["keyword"] = keyword
            
            response = await self.client.get("/api/news/search", params=params)
            response.raise_for_status()
            data = response.json()
            
            logger.debug(f"Search returned {len(data['articles'])} articles")
            return NewsListResponse(**data)
            
        except httpx.HTTPError as e:
            logger.error(f"Failed to search news: {e}")
            raise
    
    async def get_news_for_symbols(
        self,
        symbols: List[str],
        hours: int = 24
    ) -> List[NewsArticle]:
        """
        Get news for multiple symbols (convenience method).
        
        Args:
            symbols: List of stock symbols
            hours: Lookback hours
            
        Returns:
            List of NewsArticle for all symbols
        """
        all_articles = []
        
        for symbol in symbols:
            try:
                response = await self.search_news(symbol=symbol, hours=hours, page_size=100)
                all_articles.extend(response.articles)
            except httpx.HTTPError as e:
                logger.warning(f"Failed to fetch news for {symbol}: {e}")
                continue
        
        # Remove duplicates by ID
        seen_ids = set()
        unique_articles = []
        for article in all_articles:
            if article.id and article.id not in seen_ids:
                seen_ids.add(article.id)
                unique_articles.append(article)
        
        logger.info(f"Fetched {len(unique_articles)} unique articles for {len(symbols)} symbols")
        return unique_articles


# ===========================
# Factory Function
# ===========================

def get_crawler_client(base_url: Optional[str] = None) -> CrawlerAPIClient:
    """
    Factory function to create crawler API client.
    
    Args:
        base_url: Optional custom base URL
        
    Returns:
        Configured CrawlerAPIClient instance
    """
    return CrawlerAPIClient(base_url=base_url)
