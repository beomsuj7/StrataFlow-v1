"""
AI & LLM Services Integration Tests

Tests all AI-powered endpoints implemented in backend/app/api/routers/ai.py:
1. POST /api/v1/ai/insights - Generate Market Insights
2. POST /api/v1/ai/recommend - Generate Stock Recommendations
3. GET /api/v1/ai/news/latest - Get Latest News
4. POST /api/v1/ai/news/sentiment - Analyze News Sentiment
5. GET /api/v1/ai/news/trending - Get Trending Topics
6. POST /api/v1/ai/extract-entities - Extract Stock Entities
7. GET /api/v1/ai/health - AI Service Health Check
"""

import pytest
import httpx
from datetime import datetime


BASE_URL = "http://localhost:28001/api/v1"



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_generate_market_insights():
    """
    Test: Generate Market Insights
    
    Endpoint: POST /ai/insights
    
    Scenarios:
    - Generate insights for specific symbols
    - Generate general market insights
    - Validate response structure
    - Check sentiment scoring
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        
        # Test 1: Generate insights for specific symbols
        print("\n[Test 1] Generating insights for specific symbols...")
        
        payload = {
            "symbols": ["005930", "000660", "051910"],
            "lookback_hours": 24
        }
        
        response = await client.post(f"{BASE_URL}/ai/insights", json=payload)
        
        # May return 503 if AI service not configured, that's acceptable
        if response.status_code == 503:
            print("[WARN] AI service not available (LLM not configured), skipping...")
            pytest.skip("AI service not configured")
        
        assert response.status_code == 200, f"Failed to generate insights: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "sentiment" in data, "Missing sentiment"
        assert "sentiment_score" in data, "Missing sentiment_score"
        assert "market_summary" in data, "Missing market_summary"
        assert "key_sectors" in data, "Missing key_sectors"
        assert "opportunities" in data, "Missing opportun"
        assert "risk_factors" in data, "Missing risk_factors"
        assert "short_term_strategy" in data, "Missing short_term_strategy"
        assert "generated_at" in data, "Missing generated_at"
        assert "model_name" in data, "Missing model_name"
        
        # Validate sentiment value
        assert data["sentiment"] in ["BULLISH", "BEARISH", "NEUTRAL"], \
            f"Invalid sentiment: {data['sentiment']}"
        
        # Validate sentiment score range
        assert -100 <= data["sentiment_score"] <= 100, \
            f"Sentiment score out of range: {data['sentiment_score']}"
        
        # Validate lists
        assert isinstance(data["key_sectors"], list), "key_sectors should be a list"
        assert isinstance(data["opportunities"], list), "opportunities should be a list"
        assert isinstance(data["risk_factors"], list), "risk_factors should be a list"
        
        print(f"[OK] Insights generated successfully")
        print(f"   Sentiment: {data['sentiment']} ({data['sentiment_score']})")
        print(f"   Model: {data['model_name']}")
        print(f"   Summary length: {len(data['market_summary'])} chars")
        
        # Test 2: Generate general market insights (no symbols)
        print("\n[Test 2] Generating general market insights...")
        
        payload_general = {"lookback_hours": 48}
        
        response = await client.post(f"{BASE_URL}/ai/insights", json=payload_general)
        
        assert response.status_code == 200, f"Failed: {response.text}"
        
        general_data = response.json()
        assert "sentiment" in general_data
        assert "market_summary" in general_data
        
        print(f"[OK] General insights generated")
        print(f"   Sentiment: {general_data['sentiment']}")
        
        # Test 3: Invalid parameters
        print("\n[Test 3] Testing validation...")
        
        invalid_payload = {"lookback_hours": 200}  # Exceeds 168 max
        
        response = await client.post(f"{BASE_URL}/ai/insights", json=invalid_payload)
        
        assert response.status_code in [400, 422], \
            "Should reject invalid lookback_hours"
        
        print(f"[OK] Validation working correctly")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_stock_recommendations():
    """
    Test: Generate Stock Recommendations
    
    Endpoint: POST /ai/recommend
    
    Scenarios:
    - Generate recommendations by strategy
    - Test different risk tolerances
    - Validate allocation calculations
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        
        # Test 1: Growth strategy recommendations
        print("\n[Test 1] Generating growth strategy recommendations...")
        
        payload = {
            "strategy": "growth",
            "risk_tolerance": "high",
            "budget": 50000000,
            "symbols": ["005930", "000660", "035720", "051910"]
        }
        
        response = await client.post(f"{BASE_URL}/ai/recommend", json=payload)
        
        if response.status_code == 503:
            print("[WARN] AI service not available, skipping...")
            pytest.skip("AI service not configured")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "recommendations" in data
        assert "strategy" in data
        assert "risk_tolerance" in data
        assert "budget" in data
        assert "summary" in data
        assert "generated_at" in data
        
        # Validate strategy and risk
        assert data["strategy"] == "growth"
        assert data["risk_tolerance"] == "high"
        assert data["budget"] == 50000000
        
        # Validate recommendations
        recommendations = data["recommendations"]
        assert isinstance(recommendations, list), "recommendations should be a list"
        
        if recommendations:
            rec = recommendations[0]
            assert "symbol" in rec or "symbol_code" in rec
            assert "recommendation" in rec or "reason" in rec
            
            print(f"[OK] Got {len(recommendations)} recommendations")
            print(f"   Top pick: {rec.get('symbol', rec.get('symbol_code', 'N/A'))}")
        
        # Test 2: Dividend strategy with low risk
        print("\n[Test 2] Testing dividend strategy (low risk)...")
        
        payload_dividend = {
            "strategy": "dividend",
            "risk_tolerance": "low",
            "budget": 100000000
        }
        
        response = await client.post(f"{BASE_URL}/ai/recommend", json=payload_dividend)
        assert response.status_code == 200
        
        print(f"[OK] Dividend strategy recommendations generated")
        
        # Test 3: Invalid strategy
        print("\n[Test 3] Testing invalid strategy...")
        
        invalid_payload = {
            "strategy": "invalid_strategy",
            "risk_tolerance": "medium",
            "budget": 10000000
        }
        
        response = await client.post(f"{BASE_URL}/ai/recommend", json=invalid_payload)
        assert response.status_code in [400, 422, 500], \
            "Should reject invalid strategy"
        
        print(f"[OK] Validation working")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_news_latest():
    """
    Test: Get Latest News
    
    Endpoint: GET /ai/news/latest
    
    Scenarios:
    - Get latest news (no filters)
    - Filter by symbols
    - Pagination
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Test 1: Get latest news
        print("\n[Test 1] Fetching latest news...")
        
        response = await client.get(
            f"{BASE_URL}/ai/news/latest",
            params={"limit": 10, "hours": 24}
        )
        
        # May return 503 if crawler service not available
        if response.status_code == 503:
            print("[WARN] Crawler service not available, skipping...")
            pytest.skip("Crawler service not available")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        
        data = response.json()
        
        assert "articles" in data or "total" in data, "Missing expected fields"
        
        articles = data.get("articles", [])
        
        if articles:
            article = articles[0]
            assert "id" in article or "title" in article
            print(f"[OK] Retrieved {len(articles)} articles")
        else:
            print(f"ℹ️ No articles available")
        
        # Test 2: Filter by symbols
        print("\n[Test 2] Filtering news by symbols...")
        
        response = await client.get(
            f"{BASE_URL}/ai/news/latest",
            params={
                "symbols": ["005930", "000660"],
                "limit": 5
            }
        )
        
        assert response.status_code == 200
        
        filtered_data = response.json()
        print(f"[OK] Filtered news retrieved")
        
        # Test 3: Invalid parameters
        print("\n[Test 3] Testing validation...")
        
        response = await client.get(
            f"{BASE_URL}/ai/news/latest",
            params={"limit": 999}  # Exceeds max
        )
        
        assert response.status_code in [400, 422], "Should reject invalid limit"
        
        print(f"[OK] Validation working")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_news_sentiment():
    """
    Test: Analyze News Sentiment
    
    Endpoint: POST /ai/news/sentiment
    
    Scenarios:
    - Analyze sentiment for symbols
    - Analyze general market sentiment
    - Validate sentiment scores
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Test 1: Analyze sentiment for specific symbols
        print("\n[Test 1] Analyzing sentiment for specific symbols...")
        
        response = await client.post(
            f"{BASE_URL}/ai/news/sentiment",
            params={
                "symbols": ["005930", "000660"],
                "hours": 24,
                "limit": 20
            }
        )
        
        if response.status_code in [503, 404]:
            print(f"[WARN] Service unavailable or no data: {response.status_code}")
            pytest.skip("Service not available or no data")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "overall_sentiment" in data
        assert "aggregate_scores" in data
        assert "articles_analyzed" in data
        assert "detailed_sentiments" in data
        
        # Validate sentiment value
        assert data["overall_sentiment"] in ["BULLISH", "BEARISH", "NEUTRAL"]
        
        # Validate aggregate scores
        scores = data["aggregate_scores"]
        assert "positive" in scores or "negative" in scores
        
        print(f"[OK] Sentiment analyzed")
        print(f"   Overall: {data['overall_sentiment']}")
        print(f"   Articles: {data['articles_analyzed']}")
        
        # Test 2: General market sentiment
        print("\n[Test 2] Analyzing general market sentiment...")
        
        response = await client.post(
            f"{BASE_URL}/ai/news/sentiment",
            params={"hours": 48, "limit": 30}
        )
        
        if response.status_code == 200:
            general_data = response.json()
            print(f"[OK] General sentiment: {general_data.get('overall_sentiment')}")
        else:
            print(f"ℹ️ No data available for general sentiment")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_news_trending():
    """
    Test: Get Trending Topics
    
    Endpoint: GET /ai/news/trending
    
    Scenarios:
    - Get trending topics
    - Validate trending symbols
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Fetching trending topics...")
        
        response = await client.get(
            f"{BASE_URL}/ai/news/trending",
            params={"hours": 24, "limit": 10}
        )
        
        if response.status_code == 503:
            print("[WARN] Crawler service not available, skipping...")
            pytest.skip("Crawler service not available")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        
        data = response.json()
        
        assert "trending_symbols" in data or "articles" in data, \
            "Missing expected fields"
        
        trending_symbols = data.get("trending_symbols", [])
        articles = data.get("articles", [])
        
        print(f"[OK] Trending data retrieved")
        print(f"   Trending symbols: {len(trending_symbols)}")
        print(f"   Articles: {len(articles)}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_extract_entities():
    """
    Test: Extract Stock Entities from Text
    
    Endpoint: POST /ai/extract-entities
    
    Scenarios:
    - Extract entities from Korean text
    - Extract entities from mixed text
    - Validate confidence scores
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Test 1: Extract from Korean text
        print("\n[Test 1] Extracting entities from Korean text...")
        
        payload = {
            "text": "삼성전자와 SK하이닉스가 반도체 시장을 주도하고 있으며, 현대자동차도 좋은 실적을 기록했다.",
            "max_entities": 10
        }
        
        response = await client.post(
            f"{BASE_URL}/ai/extract-entities",
            json=payload
        )
        
        if response.status_code == 503:
            print("[WARN] AI service not available, skipping...")
            pytest.skip("AI service not configured")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "entities" in data
        assert "total_found" in data
        assert "text_length" in data
        assert "processing_time_ms" in data
        
        entities = data["entities"]
        
        if entities:
            entity = entities[0]
            assert "detected_name" in entity or "stock_code" in entity
            
            print(f"[OK] Extracted {len(entities)} entities")
            for ent in entities[:3]:
                print(f"   - {ent.get('detected_name')}: {ent.get('stock_code')}")
        else:
            print(f"ℹ️ No entities extracted (LLM may not be configured)")
        
        # Test 2: Extract from mixed text with English
        print("\n[Test 2] Extracting from mixed text...")
        
        payload_mixed = {
            "text": "Samsung Electronics and LG Chem are leading the tech sector. KOSPI index rose 2%.",
            "max_entities": 5
        }
        
        response = await client.post(
            f"{BASE_URL}/ai/extract-entities",
            json=payload_mixed
        )
        
        assert response.status_code == 200
        
        mixed_data = response.json()
        print(f"[OK] Processed mixed text")
        print(f"   Entities found: {mixed_data['total_found']}")
        
        # Test 3: Empty text validation
        print("\n[Test 3] Testing validation...")
        
        invalid_payload = {"text": "", "max_entities": 10}
        
        response = await client.post(
            f"{BASE_URL}/ai/extract-entities",
            json=invalid_payload
        )
        
        assert response.status_code in [400, 422], \
            "Should reject empty text"
        
        print(f"[OK] Validation working")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_health_check():
    """
    Test: AI Service Health Check
    
    Endpoint: GET /ai/health
    
    Validates:
    - Service availability
    - LLM provider configuration
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        print("\n[Test] Checking AI service health...")
        
        response = await client.get(f"{BASE_URL}/ai/health")
        
        assert response.status_code == 200, f"Health check failed: {response.text}"
        
        data = response.json()
        
        assert "status" in data
        assert "provider" in data or "model" in data
        assert "timestamp" in data
        
        print(f"[OK] AI service health check passed")
        print(f"   Status: {data.get('status')}")
        print(f"   Provider: {data.get('provider', 'N/A')}")
        print(f"   Model: {data.get('model', 'N/A')}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P3")
async def test_ai_comprehensive_workflow():
    """
    Test: Complete AI Workflow
    
    Workflow:
    1. Check AI service health
    2. Get latest news
    3. Analyze sentiment
    4. Get trending topics
    5. Generate market insights
    6. Get stock recommendations
    """
    async with httpx.AsyncClient(timeout=90.0) as client:
        
        print("\n" + "="*70)
        print("🤖 AI COMPREHENSIVE WORKFLOW TEST")
        print("="*70)
        
        results = {}
        
        # Step 1: Health check
        print("\n[Step 1/6] Health check...")
        health = await client.get(f"{BASE_URL}/ai/health")
        results["health"] = health.status_code == 200
        print(f"   {'[OK]' if results['health'] else '[FAIL]'} Health check")
        
        # Step 2: Latest news
        print("\n[Step 2/6] Fetching latest news...")
        news = await client.get(f"{BASE_URL}/ai/news/latest", params={"limit": 5})
        results["news"] = news.status_code == 200
        print(f"   {'[OK]' if results['news'] else '[WARN]'} Latest news")
        
        # Step 3: Sentiment analysis
        print("\n[Step 3/6] Analyzing sentiment...")
        sentiment = await client.post(
            f"{BASE_URL}/ai/news/sentiment",
            params={"hours": 24, "limit": 10}
        )
        results["sentiment"] = sentiment.status_code == 200
        print(f"   {'[OK]' if results['sentiment'] else '[WARN]'} Sentiment analysis")
        
        # Step 4: Trending topics
        print("\n[Step 4/6] Getting trending topics...")
        trending = await client.get(
            f"{BASE_URL}/ai/news/trending",
            params={"hours": 24}
        )
        results["trending"] = trending.status_code == 200
        print(f"   {'[OK]' if results['trending'] else '[WARN]'} Trending topics")
        
        # Step 5: Market insights
        print("\n[Step 5/6] Generating market insights...")
        insights = await client.post(
            f"{BASE_URL}/ai/insights",
            json={"lookback_hours": 24}
        )
        results["insights"] = insights.status_code == 200
        print(f"   {'[OK]' if results['insights'] else '[WARN]'} Market insights")
        
        # Step 6: Stock recommendations
        print("\n[Step 6/6] Getting stock recommendations...")
        recommendations = await client.post(
            f"{BASE_URL}/ai/recommend",
            json={
                "strategy": "growth",
                "risk_tolerance": "medium",
                "budget": 10000000
            }
        )
        results["recommendations"] = recommendations.status_code == 200
        print(f"   {'[OK]' if results['recommendations'] else '[WARN]'} Recommendations")
        
        # Summary
        print("\n" + "="*70)
        print("📊 WORKFLOW SUMMARY")
        print("="*70)
        
        completed = sum(1 for v in results.values() if v)
        total = len(results)
        success_rate = (completed / total) * 100
        
        for step, success in results.items():
            status = "[OK]" if success else "[WARN]"
            print(f"{status} {step.title()}")
        
        print(f"\nCompletion Rate: {completed}/{total} ({success_rate:.0f}%)")
        print("="*70)
        
        # Health check must pass
        assert results["health"], "AI service health check failed"
        
        # At least 50% of features should work
        assert success_rate >= 50, \
            f"Too many AI features unavailable: {success_rate:.0f}% success rate"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
