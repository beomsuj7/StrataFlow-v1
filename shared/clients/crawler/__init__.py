"""
Crawler API Client
==================

Client library for communicating with the crawler service API.

Per IMPORTANT_PROJECT_GOAL.md microservices architecture:
- Backend does NOT access crawler DB directly
- Communication happens via REST API
"""
from .client import (
    CrawlerAPIClient,
    NewsArticle,
    NewsListResponse,
    TrendingNewsResponse,
    get_crawler_client
)

__all__ = [
    "CrawlerAPIClient",
    "NewsArticle",
    "NewsListResponse",
    "TrendingNewsResponse",
    "get_crawler_client"
]
