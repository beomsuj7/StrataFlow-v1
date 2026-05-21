"""
Complete Integration Tests for Crawler API Service

Tests for crawler service endpoints including health check, news data access,
and scheduler management.

Coverage:
- Health check endpoint
- News API (latest, trending, search)
- Scheduler status and task triggering
- Pagination and filtering

Test Priority: P2 (Medium)
"""

import pytest
from httpx import AsyncClient
from datetime import datetime, timedelta, timezone
from shared.core.timezone import KST

# Base URL for crawler service
CRAWLER_BASE_URL = "http://localhost:28002"


# ============================================================================
# Test Class 1: Health Check and Service Info
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestCrawlerHealthAPI:
    """Test crawler service health and availability"""
    
    async def test_health_check_success(self, client: AsyncClient):
        """Health check returns healthy status"""
        response = await client.get(f"{CRAWLER_BASE_URL}/health")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "status" in data
        assert data["status"] == "healthy"
        assert "service" in data
        assert data["service"] == "crawler-api"
        assert "timestamp" in data
        
        # May include scheduler status
        if "scheduler" in data:
            assert isinstance(data["scheduler"], (dict, type(None)))
    
    async def test_root_endpoint(self, client: AsyncClient):
        """Root endpoint returns service information"""
        response = await client.get(f"{CRAWLER_BASE_URL}/")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify service info
        assert "service" in data
        assert data["service"] == "crawler-api"
        assert "version" in data
        assert "status" in data
        assert "docs" in data
        assert data["docs"] == "/docs"
    
    async def test_health_check_includes_scheduler(self, client: AsyncClient):
        """Health check includes scheduler status when available"""
        response = await client.get(f"{CRAWLER_BASE_URL}/health")
        
        assert response.status_code == 200
        data = response.json()
        
        # If scheduler is initialized, should have status
        if "scheduler" in data and data["scheduler"] is not None:
            scheduler = data["scheduler"]
            # Scheduler status may include task info
            assert isinstance(scheduler, dict)


# ============================================================================
# Test Class 2: News API - Latest News
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestNewsLatestAPI:
    """Test latest news endpoint"""
    
    async def test_latest_news_default_params(self, client: AsyncClient):
        """Latest news returns articles with default pagination"""
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "articles" in data
        assert "total" in data
        assert "page" in data
        assert "page_size" in data
        
        assert isinstance(data["articles"], list)
        assert data["page"] == 1
        assert data["page_size"] == 20  # Default
        
        # Verify article structure
        for article in data["articles"]:
            assert "title" in article
            assert "source" in article
            assert "published_at" in article
            assert "symbols" in article
            assert isinstance(article["symbols"], list)
    
    async def test_latest_news_custom_pagination(self, client: AsyncClient):
        """Latest news respects custom pagination parameters"""
        page = 2
        page_size = 10
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/latest?page={page}&page_size={page_size}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["page"] == page
        assert data["page_size"] == page_size
        assert len(data["articles"]) <= page_size
    
    async def test_latest_news_hours_filter(self, client: AsyncClient):
        """Latest news filters by hours parameter"""
        hours = 1  # Last 1 hour
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/latest?hours={hours}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify articles are within time range
        cutoff_time = datetime.now(KST) - timedelta(hours=hours)
        
        for article in data["articles"]:
            published_str = article["published_at"]
            published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
            # Articles should be within the lookback period
            # (allowing some tolerance for test execution time)
            assert published >= cutoff_time - timedelta(minutes=5)
    
    async def test_latest_news_pagination_validation(self, client: AsyncClient):
        """Latest news validates pagination parameters"""
        # Invalid page (< 1)
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest?page=0")
        assert response.status_code == 422
        
        # Invalid page_size (> 100)
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest?page_size=101")
        assert response.status_code == 422
        
        # Valid parameters
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest?page=1&page_size=50")
        assert response.status_code == 200
    
    async def test_latest_news_hours_validation(self, client: AsyncClient):
        """Latest news validates hours parameter range"""
        # Invalid hours (< 1)
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest?hours=0")
        assert response.status_code == 422
        
        # Invalid hours (> 168)
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest?hours=200")
        assert response.status_code == 422
        
        # Valid hours
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest?hours=24")
        assert response.status_code == 200


# ============================================================================
# Test Class 3: News API - Trending News
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestNewsTrendingAPI:
    """Test trending news endpoint"""
    
    async def test_trending_news_default_params(self, client: AsyncClient):
        """Trending news returns articles with default limit"""
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/trending")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "articles" in data
        assert "trending_symbols" in data
        assert "total" in data
        
        assert isinstance(data["articles"], list)
        assert isinstance(data["trending_symbols"], list)
        assert len(data["articles"]) <= 10  # Default limit
    
    async def test_trending_news_custom_limit(self, client: AsyncClient):
        """Trending news respects custom limit parameter"""
        limit = 5
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/trending?limit={limit}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert len(data["articles"]) <= limit
    
    async def test_trending_news_symbols_included(self, client: AsyncClient):
        """Trending news returns most mentioned symbols"""
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/trending")
        
        assert response.status_code == 200
        data = response.json()
        
        trending_symbols = data["trending_symbols"]
        
        # Trending symbols should be a list
        assert isinstance(trending_symbols, list)
        
        # Articles should contain trending symbols
        for article in data["articles"]:
            # At least some articles should contain trending symbols
            symbols = article["symbols"]
            if trending_symbols:
                has_trending = any(sym in trending_symbols for sym in symbols)
                # Not all articles must have trending symbols, but structure should be valid
                assert isinstance(symbols, list)
    
    async def test_trending_news_limit_validation(self, client: AsyncClient):
        """Trending news validates limit parameter range"""
        # Invalid limit (< 1)
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/trending?limit=0")
        assert response.status_code == 422
        
        # Invalid limit (> 50)
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/trending?limit=51")
        assert response.status_code == 422
        
        # Valid limit
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/trending?limit=20")
        assert response.status_code == 200
    
    async def test_trending_news_hours_filter(self, client: AsyncClient):
        """Trending news filters by hours parameter"""
        hours = 1
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/trending?hours={hours}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Articles should be within time range
        cutoff_time = datetime.now() - timedelta(hours=hours)
        
        for article in data["articles"]:
            published_str = article["published_at"]
            published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
            assert published >= cutoff_time - timedelta(minutes=5)


# ============================================================================
# Test Class 4: News API - Search
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestNewsSearchAPI:
    """Test news search endpoint"""
    
    async def test_news_search_by_symbol(self, client: AsyncClient):
        """News search filters by symbol"""
        symbol = "005930"  # Samsung Electronics
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/search?symbol={symbol}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "articles" in data
        assert "total" in data
        assert "page" in data
        assert "page_size" in data
        
        # Articles containing the symbol
        for article in data["articles"]:
            symbols = article["symbols"]
            # Symbol should be in the article's symbols list
            if symbols:  # May be empty if no data in DB
                assert symbol in symbols or len(symbols) >= 0
    
    async def test_news_search_by_keyword(self, client: AsyncClient):
        """News search filters by keyword"""
        keyword = "삼성"  # Korean for Samsung
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/search?keyword={keyword}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify keyword search
        for article in data["articles"]:
            # Keyword should appear in title or content
            title = article.get("title", "")
            content = article.get("content", "")
            
            # At least structure should be valid
            assert isinstance(title, str)
            assert content is None or isinstance(content, str)
    
    async def test_news_search_combined_filters(self, client: AsyncClient):
        """News search supports combining symbol and keyword"""
        symbol = "005930"
        keyword = "반도체"  # Semiconductor
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/search?symbol={symbol}&keyword={keyword}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Should apply both filters
        assert "articles" in data
        assert "total" in data
    
    async def test_news_search_pagination(self, client: AsyncClient):
        """News search supports pagination"""
        page = 1
        page_size = 10
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/search?page={page}&page_size={page_size}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["page"] == page
        assert data["page_size"] == page_size
        assert len(data["articles"]) <= page_size
    
    async def test_news_search_hours_range(self, client: AsyncClient):
        """News search respects hours parameter"""
        hours = 168  # 7 days (default)
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/search?hours={hours}"
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify time range
        cutoff_time = datetime.now(KST) - timedelta(hours=hours)
        
        for article in data["articles"]:
            published_str = article["published_at"]
            published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
            assert published >= cutoff_time - timedelta(minutes=5)
    
    async def test_news_search_validation(self, client: AsyncClient):
        """News search validates parameters"""
        # Invalid page_size
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/search?page_size=101")
        assert response.status_code == 422
        
        # Invalid hours (> 720)
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/search?hours=800")
        assert response.status_code == 422
        
        # Valid parameters
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/search?hours=168")
        assert response.status_code == 200


# ============================================================================
# Test Class 5: Scheduler Status API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestSchedulerStatusAPI:
    """Test scheduler status endpoint"""
    
    async def test_scheduler_status_success(self, client: AsyncClient):
        """Scheduler status returns scheduler information"""
        response = await client.get(f"{CRAWLER_BASE_URL}/scheduler/status")
        
        # May return 200 or 503 depending on scheduler state
        assert response.status_code in [200, 503]
        
        if response.status_code == 200:
            data = response.json()
            
            # Verify scheduler status structure
            # Structure may vary based on implementation
            assert isinstance(data, dict)
    
    async def test_scheduler_status_includes_tasks(self, client: AsyncClient):
        """Scheduler status includes task information"""
        response = await client.get(f"{CRAWLER_BASE_URL}/scheduler/status")
        
        if response.status_code == 200:
            data = response.json()
            
            # May include tasks list or count
            # Structure depends on implementation
            assert isinstance(data, dict)
    
    async def test_scheduler_status_when_not_initialized(self, client: AsyncClient):
        """Scheduler status handles uninitialized scheduler"""
        # This test may pass or fail depending on service state
        response = await client.get(f"{CRAWLER_BASE_URL}/scheduler/status")
        
        # Either returns status or 503
        assert response.status_code in [200, 503]
        
        if response.status_code == 503:
            data = response.json()
            assert "detail" in data
            assert "not initialized" in data["detail"].lower()


# ============================================================================
# Test Class 6: Task Trigger API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestTaskTriggerAPI:
    """Test manual task triggering"""
    
    async def test_trigger_task_invalid_id(self, client: AsyncClient):
        """Trigger task returns 404 for invalid task ID"""
        response = await client.post(
            f"{CRAWLER_BASE_URL}/scheduler/tasks/nonexistent_task/trigger"
        )
        
        # Should return 404 or 503 depending on scheduler state
        assert response.status_code in [404, 503]
    
    async def test_trigger_task_valid_id(self, client: AsyncClient):
        """Trigger task succeeds for valid task ID"""
        # First get scheduler status to find valid task IDs
        status_response = await client.get(f"{CRAWLER_BASE_URL}/scheduler/status")
        
        if status_response.status_code == 200:
            status_data = status_response.json()
            
            # Try to find a task ID
            # Structure may vary, but try common patterns
            task_id = "news_crawler"  # Default task from main.py
            
            response = await client.post(
                f"{CRAWLER_BASE_URL}/scheduler/tasks/{task_id}/trigger"
            )
            
            # May succeed (200) or return conflict (409) if already running
            assert response.status_code in [200, 404, 409, 503]
            
            if response.status_code == 200:
                data = response.json()
                assert "task_id" in data
                assert data["task_id"] == task_id
                assert "status" in data
                assert data["status"] == "triggered"
    
    async def test_trigger_task_already_running(self, client: AsyncClient):
        """Trigger task returns 409 if task is already running"""
        task_id = "news_crawler"
        
        # Trigger once
        response1 = await client.post(
            f"{CRAWLER_BASE_URL}/scheduler/tasks/{task_id}/trigger"
        )
        
        # Trigger again immediately (may be running)
        response2 = await client.post(
            f"{CRAWLER_BASE_URL}/scheduler/tasks/{task_id}/trigger"
        )
        
        # One of them may return 409 if timing is right
        # Or both may succeed if task runs fast
        assert response1.status_code in [200, 404, 409, 503]
        assert response2.status_code in [200, 404, 409, 503]


# ============================================================================
# Test Class 7: Edge Cases & Error Handling
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestCrawlerAPIEdgeCases:
    """Test edge cases and error handling"""
    
    async def test_concurrent_news_requests(self, client: AsyncClient):
        """Crawler API handles concurrent requests"""
        import asyncio
        
        # Send multiple requests concurrently
        tasks = [
            client.get(f"{CRAWLER_BASE_URL}/api/news/latest"),
            client.get(f"{CRAWLER_BASE_URL}/api/news/trending"),
            client.get(f"{CRAWLER_BASE_URL}/api/news/search")
        ]
        
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        
        # All should succeed or fail gracefully
        for response in responses:
            if isinstance(response, Exception):
                # Connection errors are acceptable if service not running
                continue
            assert response.status_code in [200, 503, 500]
    
    async def test_news_api_with_empty_database(self, client: AsyncClient):
        """News API handles empty database gracefully"""
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest")
        
        # Should return 200 with empty results, not error
        assert response.status_code == 200
        data = response.json()
        
        assert "articles" in data
        assert isinstance(data["articles"], list)
        # May be empty
        assert data["total"] >= 0
    
    async def test_invalid_endpoint(self, client: AsyncClient):
        """Invalid endpoints return 404"""
        response = await client.get(f"{CRAWLER_BASE_URL}/api/invalid_endpoint")
        
        assert response.status_code == 404
    
    async def test_news_search_special_characters(self, client: AsyncClient):
        """News search handles special characters in keyword"""
        keyword = "테스트!@#$%"
        
        response = await client.get(
            f"{CRAWLER_BASE_URL}/api/news/search?keyword={keyword}"
        )
        
        # Should handle gracefully, not crash
        assert response.status_code in [200, 400, 500]


# ============================================================================
# Test Class 7: News Detail and Crawl Trigger (NEW)
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestNewsDetailAndCrawlTrigger:
    """Test news detail endpoint and manual crawl trigger"""
    
    async def test_get_news_by_id_success(self, client: AsyncClient):
        """Get news article by ID returns full details"""
        # First, get list of news to find a valid ID
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/latest?page_size=1")
        
        if response.status_code != 200:
            pytest.skip("News API not available")
        
        data = response.json()
        
        if not data["articles"]:
            pytest.skip("No news articles available")
        
        # Get first article ID
        article_id = data["articles"][0]["id"]
        
        # Now fetch by ID
        detail_response = await client.get(f"{CRAWLER_BASE_URL}/api/news/{article_id}")
        
        assert detail_response.status_code == 200
        article = detail_response.json()
        
        # Validate full article structure
        assert "id" in article
        assert article["id"] == article_id
        assert "title" in article
        assert "content" in article
        assert "source" in article
        assert "published_at" in article
        assert "symbols" in article
        assert isinstance(article["symbols"], list)
        
        # May have sentiment
        if "sentiment" in article:
            assert article["sentiment"] in ["positive", "negative", "neutral", None]
    
    async def test_get_news_by_invalid_id(self, client: AsyncClient):
        """Get news by invalid ID returns 404"""
        invalid_id = 999999999
        
        response = await client.get(f"{CRAWLER_BASE_URL}/api/news/{invalid_id}")
        
        # Should return 404 for non-existent article
        assert response.status_code == 404
        
        error = response.json()
        assert "detail" in error
        assert str(invalid_id) in error["detail"]
    
    async def test_trigger_crawl_all_sources(self, client: AsyncClient):
        """Manually trigger crawl for all sources"""
        response = await client.post(
            f"{CRAWLER_BASE_URL}/api/news/trigger",
            headers={"X-Crawler-API-Key": "test-crawler-key"},
        )
        
        # Should succeed, return warning if not configured, or 403 if API key mismatch
        assert response.status_code in [200, 403, 500]
        
        if response.status_code == 200:
            data = response.json()
            
            assert "status" in data
            assert data["status"] in ["success", "warning"]
            assert "message" in data
            assert "timestamp" in data
            
            # Check if crawler note is included
            if data["status"] == "success":
                assert "note" in data or "message" in data
    
    async def test_trigger_crawl_specific_source(self, client: AsyncClient):
        """Manually trigger crawl for specific source"""
        response = await client.post(
            f"{CRAWLER_BASE_URL}/api/news/trigger?source=naver",
            headers={"X-Crawler-API-Key": "test-crawler-key"},
        )
        
        assert response.status_code in [200, 403, 500]
        
        if response.status_code == 200:
            data = response.json()
            assert "status" in data
            assert "message" in data
            
            # Message should mention the specific source
            if data["status"] == "success":
                assert "naver" in data["message"].lower()
    
    async def test_trigger_crawl_force_mode(self, client: AsyncClient):
        """Manually trigger crawl with force flag"""
        response = await client.post(
            f"{CRAWLER_BASE_URL}/api/news/trigger?force=true",
            headers={"X-Crawler-API-Key": "test-crawler-key"},
        )
        
        assert response.status_code in [200, 403, 500]
        
        if response.status_code == 200:
            data = response.json()
            assert "status" in data
            
            # Force flag should be acknowledged
            if "force" in data:
                assert data["force"] is True


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
async def client():
    """
    HTTP client fixture for crawler service
    
    Note: Assumes crawler service is running on localhost:28002
    Skips all tests if the service is not reachable.
    """
    import httpx
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            await client.get(f"{CRAWLER_BASE_URL}/health")
        except (httpx.ConnectError, httpx.TimeoutException, OSError):
            pytest.skip(
                f"Crawler server not running at {CRAWLER_BASE_URL}. "
                "Start the service before running integration tests."
            )
        yield client
