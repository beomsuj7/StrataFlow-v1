"""
Integration Tests for Backend API
Tests all major API endpoints
"""
import pytest
import httpx
from typing import Dict, Any

# Base URL for API
BASE_URL = "http://localhost:28001/api/v1"



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.fixture
def client():
    """HTTP client fixture"""
    return httpx.Client(base_url=BASE_URL)


# =====================================
# Stock Endpoints Tests
# =====================================

def test_get_stocks_summary(client):
    """Test GET /stocks/summary"""
    response = client.get("/stocks/summary?symbols=005930&symbols=000660")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 2
    assert data[0]["symbol"] in ["005930", "000660"]


def test_get_stock_quote(client):
    """Test GET /stocks/{symbol}/quote"""
    response = client.get("/stocks/005930/quote")
    assert response.status_code == 200
    data = response.json()
    assert data["symbol"] == "005930"
    assert "price" in data
    assert "volume" in data


def test_get_stock_indicators(client):
    """Test GET /stocks/{symbol}/indicators"""
    response = client.get("/stocks/005930/indicators")
    assert response.status_code == 200
    data = response.json()
    assert data["symbol"] == "005930"
    assert "timestamp" in data


def test_search_stocks(client):
    """Test GET /stocks/search"""
    response = client.get("/stocks/search?query=005930")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


# =====================================
# Market Endpoints Tests
# =====================================

def test_get_market_overview(client):
    """Test GET /market/overview"""
    response = client.get("/market/overview")
    assert response.status_code == 200
    data = response.json()
    assert "indices" in data
    assert "topGainers" in data
    assert "topLosers" in data
    assert "sentiment" in data


def test_get_market_indices(client):
    """Test GET /market/indices"""
    response = client.get("/market/indices")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) > 0


def test_get_top_gainers(client):
    """Test GET /market/gainers"""
    response = client.get("/market/gainers?limit=5")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) <= 5


def test_get_top_losers(client):
    """Test GET /market/losers"""
    response = client.get("/market/losers?limit=5")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


def test_get_market_sentiment(client):
    """Test GET /market/sentiment"""
    response = client.get("/market/sentiment")
    assert response.status_code == 200
    data = response.json()
    assert "overall" in data
    assert data["overall"] in ["bullish", "bearish", "neutral"]


# =====================================
# Strategy Endpoints Tests
# =====================================

def test_create_strategy(client):
    """Test POST /strategies"""
    strategy_data = {
        "name": "Test Strategy",
        "type": "momentum",
        "description": "Test momentum strategy",
        "symbols": ["005930", "000660"],
        "parameters": {
            "rsi_threshold": 70
        },
        "riskLimits": {
            "maxPositionSize": 10000000,
            "stopLossPercent": 5.0
        }
    }
    response = client.post("/strategies", json=strategy_data)
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test Strategy"
    assert data["status"] == "testing"
    return data["id"]


def test_list_strategies(client):
    """Test GET /strategies"""
    response = client.get("/strategies")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)


def test_get_strategy(client):
    """Test GET /strategies/{strategy_id}"""
    # First create a strategy
    strategy_id = test_create_strategy(client)
    
    # Then retrieve it
    response = client.get(f"/strategies/{strategy_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == strategy_id


def test_update_strategy(client):
    """Test PUT /strategies/{strategy_id}"""
    # Create strategy
    strategy_id = test_create_strategy(client)
    
    # Update it
    update_data = {
        "name": "Updated Strategy",
        "type": "momentum",
        "symbols": ["005930"],
        "parameters": {},
        "riskLimits": {}
    }
    response = client.put(f"/strategies/{strategy_id}", json=update_data)
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated Strategy"


def test_strategy_lifecycle(client):
    """Test strategy start/pause/stop"""
    # Create strategy
    strategy_id = test_create_strategy(client)
    
    # Start strategy
    response = client.post(f"/strategies/{strategy_id}/start")
    assert response.status_code == 200
    assert response.json()["success"] is True
    
    # Pause strategy
    response = client.post(f"/strategies/{strategy_id}/pause")
    assert response.status_code == 200
    
    # Stop strategy
    response = client.post(f"/strategies/{strategy_id}/stop")
    assert response.status_code == 200


def test_get_strategy_performance(client):
    """Test GET /strategies/{strategy_id}/performance"""
    strategy_id = test_create_strategy(client)
    
    response = client.get(f"/strategies/{strategy_id}/performance")
    assert response.status_code == 200
    data = response.json()
    assert "strategyId" in data
    assert "totalTrades" in data
    assert "winRate" in data


# =====================================
# Health Check Tests
# =====================================

def test_health_check():
    """Test GET /health"""
    with httpx.Client(base_url="http://localhost:28001") as client:
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "services" in data


def test_root_endpoint():
    """Test GET /"""
    with httpx.Client(base_url="http://localhost:28001") as client:
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data


# =====================================
# Error Handling Tests
# =====================================

def test_invalid_symbol(client):
    """Test invalid stock symbol"""
    response = client.get("/stocks/12345/quote")  # Invalid symbol (5 digits)
    assert response.status_code == 400


def test_not_found_strategy(client):
    """Test non-existent strategy"""
    response = client.get("/strategies/nonexistent_id")
    assert response.status_code == 404


# =====================================
# Run Tests
# =====================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
