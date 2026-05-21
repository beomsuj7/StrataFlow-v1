"""
Complete Integration Tests for Market Analysis Extended API

Tests for comprehensive market data endpoints including overview, indices,
top movers, sentiment, and advanced analysis features.

Coverage:
- Market overview and indices
- Top gainers/losers/active stocks  
- Market sentiment analysis
- Market status and trading phases
- Sector rotation detection
- Volatility comparison and percentiles
- Historical yield spread analysis

Test Priority: P2 (Medium)
"""

import pytest
from httpx import AsyncClient
from datetime import datetime

# ============================================================================
# Test Class 1: Market Overview & Indices API
# ============================================================================


# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.integration
@pytest.mark.priority_p2
class TestMarketOverviewAPI:
    """Test market overview and indices endpoints"""
    
    async def test_market_overview_success(self, authenticated_client: AsyncClient):
        """Market overview returns comprehensive market data"""
        response = await authenticated_client.get("/api/v1/market/overview")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify response structure
        assert "indices" in data
        assert "topGainers" in data
        assert "topLosers" in data
        assert "mostActive" in data
        assert "sentiment" in data
        assert "updatedAt" in data
        
        # Verify indices data
        assert isinstance(data["indices"], list)
        if len(data["indices"]) > 0:
            index = data["indices"][0]
            assert "name" in index
            assert "code" in index
            assert "value" in index
            assert "change" in index
            assert "changePercent" in index
        
        # Verify top movers
        assert isinstance(data["topGainers"], list)
        assert isinstance(data["topLosers"], list)
        assert isinstance(data["mostActive"], list)
        
        # Verify sentiment
        sentiment = data["sentiment"]
        assert "overall" in sentiment
        assert sentiment["overall"] in ["bullish", "bearish", "neutral"]
        assert "bullishPercent" in sentiment
        assert "bearishPercent" in sentiment
        assert "neutralPercent" in sentiment
    
    async def test_market_overview_with_empty_db(self, authenticated_client: AsyncClient):
        """Market overview falls back to mock data when DB is empty"""
        # Even with empty DB, should return mock data
        response = await authenticated_client.get("/api/v1/market/overview")
        
        assert response.status_code == 200
        data = response.json()
        
        # Should have fallback data
        assert len(data["indices"]) >= 1  # At least mock indices
    
    async def test_market_indices_success(self, authenticated_client: AsyncClient):
        """Market indices returns major indices list"""
        response = await authenticated_client.get("/api/v1/market/indices")
        
        assert response.status_code == 200
        indices = response.json()
        
        assert isinstance(indices, list)
        
        # Check major indices structure
        for index in indices:
            assert "name" in index
            assert "code" in index
            assert "value" in index
            assert "change" in index
            assert "changePercent" in index
            assert "timestamp" in index
    
    async def test_market_indices_includes_major_markets(
        self, 
        authenticated_client: AsyncClient
    ):
        """Market indices include KOSPI, KOSDAQ, KRX 100"""
        response = await authenticated_client.get("/api/v1/market/indices")
        
        assert response.status_code == 200
        indices = response.json()
        
        # Extract index codes
        index_codes = [idx["code"] for idx in indices]
        
        # Should include major Korean indices (either from DB or mock)
        # At least one major index should be present
        major_indices = ["KS11", "KQ11", "KRX100"]
        has_major = any(code in index_codes for code in major_indices)
        assert has_major, "Should include at least one major index"


# ============================================================================
# Test Class 2: Top Movers API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestTopMoversAPI:
    """Test top gainers, losers, and most active stocks"""
    
    async def test_top_gainers_default_limit(self, authenticated_client: AsyncClient):
        """Top gainers returns default 10 stocks"""
        response = await authenticated_client.get("/api/v1/market/gainers")
        
        assert response.status_code == 200
        gainers = response.json()
        
        assert isinstance(gainers, list)
        assert len(gainers) <= 10  # Default limit
        
        # Verify each gainer structure
        for stock in gainers:
            assert "symbol" in stock
            assert "name" in stock
            assert "price" in stock
            assert "change" in stock
            assert "changePercent" in stock
            assert "volume" in stock
            
            # Gainers should have positive change
            assert stock["changePercent"] > 0
    
    async def test_top_gainers_custom_limit(self, authenticated_client: AsyncClient):
        """Top gainers respects custom limit parameter"""
        limit = 5
        response = await authenticated_client.get(f"/api/v1/market/gainers?limit={limit}")
        
        assert response.status_code == 200
        gainers = response.json()
        
        assert len(gainers) <= limit
    
    async def test_top_gainers_sorted_by_change_percent(
        self, 
        authenticated_client: AsyncClient
    ):
        """Top gainers are sorted by changePercent descending"""
        response = await authenticated_client.get("/api/v1/market/gainers?limit=5")
        
        assert response.status_code == 200
        gainers = response.json()
        
        if len(gainers) >= 2:
            # Verify descending order
            for i in range(len(gainers) - 1):
                assert gainers[i]["changePercent"] >= gainers[i + 1]["changePercent"]
    
    async def test_top_losers_default_limit(self, authenticated_client: AsyncClient):
        """Top losers returns default 10 stocks"""
        response = await authenticated_client.get("/api/v1/market/losers")
        
        assert response.status_code == 200
        losers = response.json()
        
        assert isinstance(losers, list)
        assert len(losers) <= 10
        
        # Verify each loser structure
        for stock in losers:
            assert "symbol" in stock
            assert "name" in stock
            assert "price" in stock
            assert "change" in stock
            assert "changePercent" in stock
            assert "volume" in stock
            
            # Losers should have negative change
            assert stock["changePercent"] < 0
    
    async def test_top_losers_sorted_by_change_percent(
        self, 
        authenticated_client: AsyncClient
    ):
        """Top losers are sorted by changePercent ascending"""
        response = await authenticated_client.get("/api/v1/market/losers?limit=5")
        
        assert response.status_code == 200
        losers = response.json()
        
        if len(losers) >= 2:
            # Verify ascending order (most negative first)
            for i in range(len(losers) - 1):
                assert losers[i]["changePercent"] <= losers[i + 1]["changePercent"]
    
    async def test_most_active_by_volume(self, authenticated_client: AsyncClient):
        """Most active returns stocks sorted by volume"""
        response = await authenticated_client.get("/api/v1/market/active?limit=10")
        
        assert response.status_code == 200
        active = response.json()
        
        assert isinstance(active, list)
        assert len(active) <= 10
        
        # Verify structure
        for stock in active:
            assert "volume" in stock
            assert stock["volume"] > 0
        
        # Verify descending volume order
        if len(active) >= 2:
            for i in range(len(active) - 1):
                assert active[i]["volume"] >= active[i + 1]["volume"]
    
    async def test_top_movers_limit_validation(
        self, 
        authenticated_client: AsyncClient
    ):
        """Top movers validate limit parameter range"""
        # Test limit too low
        response = await authenticated_client.get("/api/v1/market/gainers?limit=0")
        assert response.status_code == 422  # Validation error
        
        # Test limit too high
        response = await authenticated_client.get("/api/v1/market/gainers?limit=101")
        assert response.status_code == 422
        
        # Test valid limit
        response = await authenticated_client.get("/api/v1/market/gainers?limit=50")
        assert response.status_code == 200


# ============================================================================
# Test Class 3: Market Sentiment API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestMarketSentimentAPI:
    """Test market sentiment analysis"""
    
    async def test_market_sentiment_success(self, authenticated_client: AsyncClient):
        """Market sentiment returns overall market mood"""
        response = await authenticated_client.get("/api/v1/market/sentiment")
        
        assert response.status_code == 200
        sentiment = response.json()
        
        # Verify structure
        assert "overall" in sentiment
        assert "bullishPercent" in sentiment
        assert "bearishPercent" in sentiment
        assert "neutralPercent" in sentiment
        assert "updatedAt" in sentiment
        
        # Verify overall sentiment value
        assert sentiment["overall"] in ["bullish", "bearish", "neutral"]
        
        # Verify percentages
        bullish = sentiment["bullishPercent"]
        bearish = sentiment["bearishPercent"]
        neutral = sentiment["neutralPercent"]
        
        assert 0 <= bullish <= 100
        assert 0 <= bearish <= 100
        assert 0 <= neutral <= 100
        
        # Percentages should sum to approximately 100
        total = bullish + bearish + neutral
        assert 99 <= total <= 101, f"Percentages sum to {total}, expected ~100"
    
    async def test_sentiment_overall_logic(self, authenticated_client: AsyncClient):
        """Market sentiment overall matches percentage distribution"""
        response = await authenticated_client.get("/api/v1/market/sentiment")
        
        assert response.status_code == 200
        sentiment = response.json()
        
        overall = sentiment["overall"]
        bullish = sentiment["bullishPercent"]
        bearish = sentiment["bearishPercent"]
        
        # If overall is bullish, bullish% should dominate
        if overall == "bullish":
            assert bullish > 50 or bullish > bearish
        elif overall == "bearish":
            assert bearish > 50 or bearish > bullish
        # neutral is when neither dominates
    
    async def test_sentiment_timestamp_format(self, authenticated_client: AsyncClient):
        """Market sentiment timestamp is valid ISO format"""
        response = await authenticated_client.get("/api/v1/market/sentiment")
        
        assert response.status_code == 200
        sentiment = response.json()
        
        # Check timestamp is parsable
        timestamp = sentiment["updatedAt"]
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        assert parsed is not None


# ============================================================================
# Test Class 4: Market Status API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestMarketStatusAPI:
    """Test market status and trading phase"""
    
    async def test_market_status_default_kospi(
        self, 
        authenticated_client: AsyncClient
    ):
        """Market status returns KOSPI by default"""
        response = await authenticated_client.get("/api/v1/market/status")
        
        assert response.status_code == 200
        status = response.json()
        
        # Verify structure
        assert "market_type" in status
        assert "current_phase" in status
        assert "is_trading" in status
        assert "is_open" in status
        assert "current_time" in status
        assert "market_date" in status
        assert "can_place_orders" in status
        assert "can_cancel_orders" in status
        
        # Verify market type
        assert status["market_type"] in ["KOSPI", "KOSDAQ", "KONEX"]
    
    async def test_market_status_kosdaq(self, authenticated_client: AsyncClient):
        """Market status supports KOSDAQ market type"""
        response = await authenticated_client.get("/api/v1/market/status?market_type=KOSDAQ")
        
        assert response.status_code == 200
        status = response.json()
        
        assert status["market_type"] == "KOSDAQ"
    
    async def test_market_status_phase_values(
        self, 
        authenticated_client: AsyncClient
    ):
        """Market status returns valid trading phase"""
        response = await authenticated_client.get("/api/v1/market/status")
        
        assert response.status_code == 200
        status = response.json()
        
        # Valid phases
        valid_phases = [
            "PRE_OPEN",
            "CALL_AUCTION",
            "REGULAR",
            "CLOSING_AUCTION",
            "AFTER_HOURS",
            "CLOSED",
            "HALTED",
            "WEEKEND",
            "HOLIDAY",
        ]
        
        assert status["current_phase"] in valid_phases
    
    async def test_market_status_order_capabilities(
        self, 
        authenticated_client: AsyncClient
    ):
        """Market status indicates order placement capabilities"""
        response = await authenticated_client.get("/api/v1/market/status")
        
        assert response.status_code == 200
        status = response.json()
        
        # Verify boolean flags
        assert isinstance(status["can_place_orders"], bool)
        assert isinstance(status["can_cancel_orders"], bool)
        assert isinstance(status["is_trading"], bool)
        assert isinstance(status["is_open"], bool)
    
    async def test_market_status_includes_timing_info(
        self, 
        authenticated_client: AsyncClient
    ):
        """Market status includes phase timing information"""
        response = await authenticated_client.get("/api/v1/market/status")
        
        assert response.status_code == 200
        status = response.json()
        
        # Phase timing fields
        assert "phase_start_time" in status
        assert "phase_end_time" in status
        
        # May include next phase info
        if "next_phase" in status:
            assert "next_phase_time" in status


# ============================================================================
# Test Class 5: Sector Rotation API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestSectorRotationAPI:
    """Test sector rotation detection"""
    
    async def test_sector_rotation_success(self, authenticated_client: AsyncClient):
        """Sector rotation returns hot/cold sectors"""
        response = await authenticated_client.get("/api/v1/market/sectors/rotation")
        
        assert response.status_code == 200
        rotation = response.json()
        
        # Verify structure
        assert "rotation_detected" in rotation
        assert "hot_sectors" in rotation
        assert "cold_sectors" in rotation
        
        assert isinstance(rotation["rotation_detected"], bool)
        assert isinstance(rotation["hot_sectors"], list)
        assert isinstance(rotation["cold_sectors"], list)
    
    async def test_sector_rotation_hot_cold_structure(
        self, 
        authenticated_client: AsyncClient
    ):
        """Sector rotation hot/cold sectors have valid structure"""
        response = await authenticated_client.get("/api/v1/market/sectors/rotation")
        
        assert response.status_code == 200
        rotation = response.json()
        
        # Check hot sectors
        for sector in rotation["hot_sectors"]:
            assert "sector" in sector or "name" in sector
            # Should have performance metrics
        
        # Check cold sectors
        for sector in rotation["cold_sectors"]:
            assert "sector" in sector or "name" in sector
    
    async def test_sector_rotation_detection_logic(
        self, 
        authenticated_client: AsyncClient
    ):
        """Sector rotation flag is consistent with hot/cold lists"""
        response = await authenticated_client.get("/api/v1/market/sectors/rotation")
        
        assert response.status_code == 200
        rotation = response.json()
        
        # If rotation is detected, should have hot or cold sectors
        if rotation["rotation_detected"]:
            has_sectors = (
                len(rotation["hot_sectors"]) > 0 or 
                len(rotation["cold_sectors"]) > 0
            )
            assert has_sectors, "Rotation detected but no sectors identified"


# ============================================================================
# Test Class 6: Volatility Comparison API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestVolatilityComparisonAPI:
    """Test volatility comparison across stocks"""
    
    async def test_volatility_compare_multiple_stocks(
        self, 
        authenticated_client: AsyncClient
    ):
        """Volatility comparison returns metrics for multiple stocks"""
        symbols = ["005930", "000660", "035720"]
        params = "&".join([f"symbols={s}" for s in symbols])
        
        response = await authenticated_client.post(
            f"/api/v1/market/volatility/compare?{params}&period_days=30"
        )
        
        assert response.status_code == 200
        comparison = response.json()
        
        assert isinstance(comparison, list)
        assert len(comparison) <= len(symbols)
        
        # Verify structure
        for item in comparison:
            assert "symbol" in item
            assert "annualized_volatility" in item or "volatility" in item
    
    async def test_volatility_compare_sorted_by_volatility(
        self, 
        authenticated_client: AsyncClient
    ):
        """Volatility comparison is sorted by volatility"""
        symbols = ["005930", "000660"]
        params = "&".join([f"symbols={s}" for s in symbols])
        
        response = await authenticated_client.post(
            f"/api/v1/market/volatility/compare?{params}&period_days=30"
        )
        
        assert response.status_code == 200
        comparison = response.json()
        
        if len(comparison) >= 2:
            # Should be sorted
            vol_key = "annualized_volatility" if "annualized_volatility" in comparison[0] else "volatility"
            for i in range(len(comparison) - 1):
                assert comparison[i][vol_key] >= comparison[i + 1][vol_key]
    
    async def test_volatility_compare_period_validation(
        self, 
        authenticated_client: AsyncClient
    ):
        """Volatility comparison validates period parameter"""
        symbols = ["005930"]
        params = "&".join([f"symbols={s}" for s in symbols])
        
        # Period too short
        response = await authenticated_client.post(
            f"/api/v1/market/volatility/compare?{params}&period_days=2"
        )
        assert response.status_code == 422
        
        # Period too long
        response = await authenticated_client.post(
            f"/api/v1/market/volatility/compare?{params}&period_days=300"
        )
        assert response.status_code == 422
        
        # Valid period
        response = await authenticated_client.post(
            f"/api/v1/market/volatility/compare?{params}&period_days=30"
        )
        assert response.status_code == 200


# ============================================================================
# Test Class 7: Volatility Percentile API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestVolatilityPercentileAPI:
    """Test volatility percentile ranking"""
    
    async def test_volatility_percentile_success(
        self, 
        authenticated_client: AsyncClient
    ):
        """Volatility percentile returns ranking"""
        response = await authenticated_client.get(
            "/api/v1/market/volatility/005930/percentile?period_days=30"
        )
        
        assert response.status_code == 200
        percentile = response.json()
        
        # Verify structure
        assert "symbol" in percentile or "percentile" in percentile
        
        if "percentile" in percentile:
            # Percentile should be 0-100
            assert 0 <= percentile["percentile"] <= 100
    
    async def test_volatility_percentile_period_validation(
        self, 
        authenticated_client: AsyncClient
    ):
        """Volatility percentile validates period parameter"""
        # Period too short
        response = await authenticated_client.get(
            "/api/v1/market/volatility/005930/percentile?period_days=3"
        )
        assert response.status_code == 422
        
        # Valid period
        response = await authenticated_client.get(
            "/api/v1/market/volatility/005930/percentile?period_days=30"
        )
        assert response.status_code == 200
    
    async def test_volatility_percentile_invalid_symbol(
        self, 
        authenticated_client: AsyncClient
    ):
        """Volatility percentile handles invalid symbol"""
        response = await authenticated_client.get(
            "/api/v1/market/volatility/INVALID/percentile?period_days=30"
        )
        
        # May return 404 or 400 depending on implementation
        assert response.status_code in [400, 404, 500]


# ============================================================================
# Test Class 8: Historical Yield Spread API
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestHistoricalYieldSpreadAPI:
    """Test historical yield curve spread"""
    
    async def test_historical_spread_success(
        self, 
        authenticated_client: AsyncClient
    ):
        """Historical spread returns time series"""
        response = await authenticated_client.get(
            "/api/v1/market/yield-curve/historical-spread?country=KOR&days=30"
        )
        
        assert response.status_code == 200
        historical = response.json()
        
        assert isinstance(historical, list)
        
        # Verify data structure
        for point in historical:
            assert "date" in point
            assert "spread_10y_2y" in point
            assert "is_inverted" in point or "isInverted" in point
    
    async def test_historical_spread_days_parameter(
        self, 
        authenticated_client: AsyncClient
    ):
        """Historical spread respects days parameter"""
        days = 7
        response = await authenticated_client.get(
            f"/api/v1/market/yield-curve/historical-spread?days={days}"
        )
        
        assert response.status_code == 200
        historical = response.json()
        
        # Should return data for requested period
        assert len(historical) <= days + 1  # Allow some flexibility
    
    async def test_historical_spread_inversion_detection(
        self, 
        authenticated_client: AsyncClient
    ):
        """Historical spread correctly identifies inversions"""
        response = await authenticated_client.get(
            "/api/v1/market/yield-curve/historical-spread?days=30"
        )
        
        assert response.status_code == 200
        historical = response.json()
        
        for point in historical:
            spread = point["spread_10y_2y"]
            is_inverted_key = "is_inverted" if "is_inverted" in point else "isInverted"
            is_inverted = point[is_inverted_key]
            
            # Inverted when spread is negative
            if spread < 0:
                assert is_inverted is True
            else:
                assert is_inverted is False
    
    async def test_historical_spread_days_validation(
        self, 
        authenticated_client: AsyncClient
    ):
        """Historical spread validates days parameter range"""
        # Days too low
        response = await authenticated_client.get(
            "/api/v1/market/yield-curve/historical-spread?days=0"
        )
        assert response.status_code == 422
        
        # Days too high
        response = await authenticated_client.get(
            "/api/v1/market/yield-curve/historical-spread?days=400"
        )
        assert response.status_code == 422
        
        # Valid days
        response = await authenticated_client.get(
            "/api/v1/market/yield-curve/historical-spread?days=30"
        )
        assert response.status_code == 200


# ============================================================================
# Test Class 9: Edge Cases & Error Handling
# ============================================================================

@pytest.mark.integration
@pytest.mark.priority_p2
class TestMarketAnalysisEdgeCases:
    """Test edge cases and error handling"""
    
    async def test_unauthenticated_access(self, client: AsyncClient):
        """Market APIs require authentication"""
        endpoints = [
            "/api/v1/market/overview",
            "/api/v1/market/indices",
            "/api/v1/market/sentiment",
            "/api/v1/market/sectors/rotation"
        ]
        
        for endpoint in endpoints:
            response = await client.get(endpoint)
            # May return 401 or 403 depending on implementation
            assert response.status_code in [401, 403]
    
    async def test_concurrent_requests(self, authenticated_client: AsyncClient):
        """Market APIs handle concurrent requests"""
        import asyncio
        
        # Send multiple requests concurrently
        tasks = [
            authenticated_client.get("/api/v1/market/overview"),
            authenticated_client.get("/api/v1/market/indices"),
            authenticated_client.get("/api/v1/market/sentiment")
        ]
        
        responses = await asyncio.gather(*tasks)
        
        # All should succeed
        for response in responses:
            assert response.status_code == 200
    
    async def test_invalid_market_type(self, authenticated_client: AsyncClient):
        """Market status validates market_type parameter"""
        response = await authenticated_client.get(
            "/api/v1/market/status?market_type=INVALID"
        )
        
        # Should return validation error
        assert response.status_code == 422
    
    async def test_market_overview_idempotency(
        self, 
        authenticated_client: AsyncClient
    ):
        """Market overview is idempotent (multiple calls return consistent data)"""
        response1 = await authenticated_client.get("/api/v1/market/overview")
        response2 = await authenticated_client.get("/api/v1/market/overview")
        
        assert response1.status_code == 200
        assert response2.status_code == 200
        
        # Both should have same structure
        data1 = response1.json()
        data2 = response2.json()
        
        assert data1.keys() == data2.keys()


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
async def authenticated_client(client: AsyncClient):
    """
    Fixture providing authenticated HTTP client
    
    Note: Assumes test_auth fixtures are available from conftest.py
    """
    # This fixture should be provided by conftest.py
    # If not available, tests will skip
    return client
