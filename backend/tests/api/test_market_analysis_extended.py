"""
Complete Integration Tests for Market Analysis Extended API
Tests newly implemented endpoints: heatmap, institutional-flow, scanner, calendar
"""
import pytest
from httpx import AsyncClient
from datetime import datetime, timedelta



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

class TestMarketHeatmap:
    """Test /api/market/heatmap endpoint"""
    
    @pytest.mark.asyncio
    async def test_get_market_heatmap_success(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test successful heatmap retrieval"""
        response = await async_client.get(
            "/api/v1/market/heatmap",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify heatmap structure
        assert "sectors" in data
        assert "timestamp" in data
        assert "market_status" in data
        
        # Verify at least one sector exists
        assert len(data["sectors"]) > 0
        
        # Verify sector data structure
        for sector_name, sector_data in data["sectors"].items():
            assert "stocks" in sector_data
            assert "avg_change" in sector_data
            assert "count" in sector_data
            assert len(sector_data["stocks"]) > 0
            
            # Verify stock data structure
            for stock in sector_data["stocks"]:
                assert "symbol" in stock
                assert "change_pct" in stock
                assert "volume" in stock
    
    @pytest.mark.asyncio
    async def test_heatmap_unauthorized(self, async_client: AsyncClient):
        """Test heatmap access without authentication"""
        response = await async_client.get("/api/v1/market/heatmap")
        assert response.status_code == 401


class TestInstitutionalFlow:
    """Test /api/market/institutional-flow endpoint"""
    
    @pytest.mark.asyncio
    async def test_get_institutional_flow_default(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test institutional flow with default parameters"""
        response = await async_client.get(
            "/api/v1/market/institutional-flow",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify flow structure
        assert "flows" in data
        assert "net_flow" in data
        assert "period_days" in data
        assert "timestamp" in data
        
        # Verify flow data
        assert len(data["flows"]) > 0
        assert data["period_days"] == 30  # Default
        
        # Verify each flow entry
        for flow in data["flows"]:
            assert "date" in flow
            assert "foreigners" in flow
            assert "institutions" in flow
            assert "individuals" in flow
            assert "net_buy" in flow
    
    @pytest.mark.asyncio
    async def test_institutional_flow_with_symbol(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test institutional flow for specific stock"""
        response = await async_client.get(
            "/api/v1/market/institutional-flow?symbol=005930&days=15",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["symbol"] == "005930"
        assert data["period_days"] == 15
        assert len(data["flows"]) > 0
    
    @pytest.mark.asyncio
    async def test_institutional_flow_validation(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test institutional flow parameter validation"""
        # Days too large
        response = await async_client.get(
            "/api/v1/market/institutional-flow?days=500",
            headers=auth_headers
        )
        assert response.status_code == 422
        
        # Days too small
        response = await async_client.get(
            "/api/v1/market/institutional-flow?days=0",
            headers=auth_headers
        )
        assert response.status_code == 422
    
    @pytest.mark.asyncio
    async def test_institutional_flow_net_calculation(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test net flow calculation"""
        response = await async_client.get(
            "/api/v1/market/institutional-flow?days=10",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify net flow is sum of net_buy
        calculated_net = sum(flow["net_buy"] for flow in data["flows"])
        assert data["net_flow"] == calculated_net


class TestStockScanner:
    """Test /api/market/scanner endpoint"""
    
    @pytest.mark.asyncio
    async def test_scan_stocks_no_filters(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test stock scanner without filters"""
        response = await async_client.post(
            "/api/v1/market/scanner?limit=10",
            json={"filters": {}},
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify scanner result structure
        assert "matches" in data
        assert "total" in data
        assert "filters_applied" in data
        assert "timestamp" in data
        
        # Verify matches
        assert len(data["matches"]) <= 10
        assert data["total"] >= len(data["matches"])
        
        # Verify stock data structure
        for stock in data["matches"]:
            assert "symbol" in stock
            assert "name" in stock
            assert "price" in stock
            assert "change_pct" in stock
            assert "volume" in stock
            assert "rsi" in stock
            assert "sector" in stock
            assert "match_score" in stock
    
    @pytest.mark.asyncio
    async def test_scan_stocks_with_filters(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test stock scanner with multiple filters"""
        filters = {
            "price_min": 10000,
            "price_max": 150000,
            "volume_min": 1000000,
            "rsi_min": 30,
            "rsi_max": 70,
            "sector": "Technology"
        }
        
        response = await async_client.post(
            "/api/v1/market/scanner?limit=20",
            json={"filters": filters},
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify filters were applied
        assert data["filters_applied"] == filters
        
        # Verify results match filters (for placeholder data)
        for stock in data["matches"]:
            if "sector" in filters:
                assert stock["sector"] == filters["sector"]
    
    @pytest.mark.asyncio
    async def test_scan_stocks_limit_control(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test scanner result limit control"""
        response = await async_client.post(
            "/api/v1/market/scanner?limit=1",
            json={"filters": {}},
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert len(data["matches"]) <= 1
    
    @pytest.mark.asyncio
    async def test_scan_stocks_price_range_filter(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test scanner with price range filter"""
        filters = {
            "price_min": 50000,
            "price_max": 100000
        }
        
        response = await async_client.post(
            "/api/v1/market/scanner",
            json={"filters": filters},
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify filters are recorded
        assert "price_min" in data["filters_applied"]
        assert "price_max" in data["filters_applied"]
    
    @pytest.mark.asyncio
    async def test_scan_stocks_unauthorized(self, async_client: AsyncClient):
        """Test scanner without authentication"""
        response = await async_client.post(
            "/api/v1/market/scanner",
            json={"filters": {}}
        )
        assert response.status_code == 401


class TestEconomicCalendar:
    """Test /api/market/calendar endpoint"""
    
    @pytest.mark.asyncio
    async def test_get_calendar_default_period(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test economic calendar with default period"""
        response = await async_client.get(
            "/api/v1/market/calendar",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify calendar structure
        assert "events" in data
        assert "period" in data
        assert "count" in data
        assert "timestamp" in data
        
        # Verify events exist
        assert len(data["events"]) > 0
        assert data["count"] == len(data["events"])
        
        # Verify event data structure
        for event in data["events"]:
            assert "date" in event
            assert "event" in event
            assert "category" in event
            assert "impact" in event
    
    @pytest.mark.asyncio
    async def test_get_calendar_custom_period(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test economic calendar with custom date range"""
        start_date = "2026-02-01"
        end_date = "2026-02-28"
        
        response = await async_client.get(
            f"/api/v1/market/calendar?start_date={start_date}&end_date={end_date}",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify period is correct
        assert start_date in data["period"]
        assert end_date in data["period"]
    
    @pytest.mark.asyncio
    async def test_calendar_category_filter(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test economic calendar with category filter"""
        category = "monetary_policy"
        
        response = await async_client.get(
            f"/api/v1/market/calendar?category={category}",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify all events match category
        for event in data["events"]:
            assert event["category"] == category
    
    @pytest.mark.asyncio
    async def test_calendar_event_details(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test economic calendar event details"""
        response = await async_client.get(
            "/api/v1/market/calendar",
            headers=auth_headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Find high impact event and verify details
        high_impact_events = [
            e for e in data["events"] 
            if e["impact"] == "high"
        ]
        
        assert len(high_impact_events) > 0
        
        # Verify detailed event has previous/forecast data
        event = high_impact_events[0]
        if "monetary_policy" in event["category"] or "economic_indicator" in event["category"]:
            assert "previous" in event or "forecast" in event
    
    @pytest.mark.asyncio
    async def test_calendar_unauthorized(self, async_client: AsyncClient):
        """Test calendar access without authentication"""
        response = await async_client.get("/api/v1/market/calendar")
        assert response.status_code == 401


class TestMarketAnalysisIntegration:
    """Integration tests for all market analysis extended endpoints"""
    
    @pytest.mark.asyncio
    async def test_market_analysis_workflow(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test complete market analysis workflow"""
        
        # Step 1: Get market heatmap overview
        heatmap_response = await async_client.get(
            "/api/v1/market/heatmap",
            headers=auth_headers
        )
        assert heatmap_response.status_code == 200
        heatmap = heatmap_response.json()
        
        # Step 2: Check institutional flow
        flow_response = await async_client.get(
            "/api/v1/market/institutional-flow?days=15",
            headers=auth_headers
        )
        assert flow_response.status_code == 200
        flow = flow_response.json()
        
        # Step 3: Scan for stocks matching criteria
        scanner_response = await async_client.post(
            "/api/v1/market/scanner",
            json={
                "filters": {
                    "rsi_min": 30,
                    "rsi_max": 70,
                    "volume_min": 1000000
                }
            },
            headers=auth_headers
        )
        assert scanner_response.status_code == 200
        scanner = scanner_response.json()
        
        # Step 4: Check economic calendar for upcoming events
        calendar_response = await async_client.get(
            "/api/v1/market/calendar",
            headers=auth_headers
        )
        assert calendar_response.status_code == 200
        calendar = calendar_response.json()
        
        # Verify all data retrieved successfully
        assert len(heatmap["sectors"]) > 0
        assert len(flow["flows"]) > 0
        assert len(scanner["matches"]) > 0
        assert len(calendar["events"]) > 0
        
        # Verify workflow coherence
        assert heatmap["market_status"] in ["open", "closed"]
        assert flow["period_days"] == 15
        assert scanner["total"] >= len(scanner["matches"])
        assert calendar["count"] == len(calendar["events"])
    
    @pytest.mark.asyncio
    async def test_sector_based_analysis(
        self, 
        async_client: AsyncClient, 
        auth_headers: dict
    ):
        """Test sector-focused market analysis"""
        
        # Get heatmap to identify top sector
        heatmap_response = await async_client.get(
            "/api/v1/market/heatmap",
            headers=auth_headers
        )
        assert heatmap_response.status_code == 200
        heatmap = heatmap_response.json()
        
        # Pick first sector
        sector_name = list(heatmap["sectors"].keys())[0]
        
        # Scan for stocks in that sector
        scanner_response = await async_client.post(
            "/api/v1/market/scanner",
            json={"filters": {"sector": sector_name}},
            headers=auth_headers
        )
        assert scanner_response.status_code == 200
        scanner = scanner_response.json()
        
        # Verify sector filter was applied
        for stock in scanner["matches"]:
            assert stock["sector"] == sector_name
    
    @pytest.mark.asyncio
    async def test_all_endpoints_require_auth(self, async_client: AsyncClient):
        """Test that all market analysis extended endpoints require authentication"""
        
        endpoints = [
            ("/api/v1/market/heatmap", "get"),
            ("/api/v1/market/institutional-flow", "get"),
            ("/api/v1/market/scanner", "post"),
            ("/api/v1/market/calendar", "get")
        ]
        
        for endpoint, method in endpoints:
            if method == "get":
                response = await async_client.get(endpoint)
            else:
                response = await async_client.post(endpoint, json={})
            
            assert response.status_code == 401, f"{endpoint} should require auth"
