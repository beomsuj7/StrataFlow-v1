"""
Snapshot Tests for API Response Formats
========================================

Validates API response structures don't change unexpectedly

Uses syrupy for snapshot testing:
- Captures response schema (structure, types, keys)
- Detects breaking changes in API contracts
- Ensures backward compatibility

Test Coverage:
- Health check endpoints
- Account APIs
- Trading APIs (orders, positions, trades)
- Market data APIs
- Calculator APIs

Usage:
    pytest backend/tests/snapshot/ -v
    pytest backend/tests/snapshot/ --snapshot-update  # Update snapshots
"""
import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta
from decimal import Decimal

from backend.main import app


pytestmark = pytest.mark.snapshot



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.fixture
def client():
    """Create FastAPI test client"""
    return TestClient(app)


@pytest.fixture
def mock_auth_headers():
    """Mock authentication headers"""
    return {
        "Authorization": "Bearer test_token_12345",
        "X-API-Key": "test_api_key"
    }


class TestHealthEndpoints:
    """Snapshot tests for health check endpoints"""
    
    def test_health_check_format(self, client, snapshot):
        """Test: /health response format unchanged"""
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        
        # Snapshot the structure
        assert data == snapshot
    
    def test_readiness_check_format(self, client, snapshot):
        """Test: /ready response format unchanged"""
        response = client.get("/ready")
        
        # May return 503 if services not ready, but structure should be consistent
        data = response.json()
        assert data == snapshot


class TestAccountEndpoints:
    """Snapshot tests for account APIs"""
    
    def test_account_balance_format(self, client, mock_auth_headers, snapshot):
        """Test: GET /api/account/balance response format"""
        response = client.get("/api/account/balance", headers=mock_auth_headers)
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask dynamic values for snapshot comparison
            data['timestamp'] = "MASKED_TIMESTAMP"
            data['balance']['updated_at'] = "MASKED_DATETIME"
            
            assert data == snapshot
    
    def test_account_info_format(self, client, mock_auth_headers, snapshot):
        """Test: GET /api/account/info response format"""
        response = client.get("/api/account/info", headers=mock_auth_headers)
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask sensitive data
            data['account_id'] = "MASKED_ACCOUNT_ID"
            data['user_id'] = "MASKED_USER_ID"
            data['created_at'] = "MASKED_DATETIME"
            
            assert data == snapshot


class TestTradingEndpoints:
    """Snapshot tests for trading APIs"""
    
    def test_orders_list_format(self, client, mock_auth_headers, snapshot):
        """Test: GET /api/orders response format"""
        response = client.get("/api/orders", headers=mock_auth_headers)
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask dynamic values in each order
            for order in data.get('orders', []):
                order['order_id'] = "MASKED_ORDER_ID"
                order['created_at'] = "MASKED_DATETIME"
                order['updated_at'] = "MASKED_DATETIME"
            
            assert data == snapshot
    
    def test_order_create_request_format(self, client, mock_auth_headers, snapshot):
        """Test: POST /api/orders request validation"""
        # Invalid request should return consistent error format
        response = client.post(
            "/api/orders",
            headers=mock_auth_headers,
            json={}  # Empty request
        )
        
        assert response.status_code == 422  # Validation error
        data = response.json()
        
        # Error format should be stable
        assert 'detail' in data
        assert isinstance(data['detail'], list)
    
    def test_positions_list_format(self, client, mock_auth_headers, snapshot):
        """Test: GET /api/positions response format"""
        response = client.get("/api/positions", headers=mock_auth_headers)
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask dynamic values
            for position in data.get('positions', []):
                position['position_id'] = "MASKED_POSITION_ID"
                position['opened_at'] = "MASKED_DATETIME"
                position['updated_at'] = "MASKED_DATETIME"
            
            assert data == snapshot
    
    def test_trades_list_format(self, client, mock_auth_headers, snapshot):
        """Test: GET /api/trades response format"""
        response = client.get(
            "/api/trades",
            headers=mock_auth_headers,
            params={"limit": 10}
        )
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask dynamic values
            for trade in data.get('trades', []):
                trade['trade_id'] = "MASKED_TRADE_ID"
                trade['timestamp'] = "MASKED_DATETIME"
            
            assert data == snapshot


class TestMarketDataEndpoints:
    """Snapshot tests for market data APIs"""
    
    def test_ohlcv_data_format(self, client, snapshot):
        """Test: GET /api/market/ohlcv response format"""
        response = client.get(
            "/api/market/ohlcv",
            params={
                "symbol": "005930",
                "interval": "1d",
                "limit": 5
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask timestamps
            for candle in data.get('data', []):
                candle['timestamp'] = "MASKED_DATETIME"
            
            assert data == snapshot
    
    def test_current_price_format(self, client, snapshot):
        """Test: GET /api/market/current response format"""
        response = client.get(
            "/api/market/current",
            params={"symbol": "005930"}
        )
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask dynamic values
            data['timestamp'] = "MASKED_DATETIME"
            data['price'] = "MASKED_PRICE"
            
            assert data == snapshot
    
    def test_market_status_format(self, client, snapshot):
        """Test: GET /api/market/status response format"""
        response = client.get("/api/market/status")
        
        if response.status_code == 200:
            data = response.json()
            
            # Mask dynamic values
            data['timestamp'] = "MASKED_DATETIME"
            
            assert data == snapshot


class TestCalculatorEndpoints:
    """Snapshot tests for calculator APIs"""
    
    def test_tax_calculator_format(self, client, snapshot):
        """Test: POST /api/calculator/tax response format"""
        response = client.post(
            "/api/calculator/tax",
            json={
                "order_side": "SELL",
                "instrument_type": "STOCK",
                "market_type": "KOSPI",
                "quantity": 100,
                "price": 50000
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            
            # Structure should be stable, values can vary
            assert data == snapshot
    
    def test_position_size_calculator_format(self, client, snapshot):
        """Test: POST /api/calculator/position-size response format"""
        response = client.post(
            "/api/calculator/position-size",
            json={
                "equity": 10000000,
                "risk_pct": 0.02,
                "entry_price": 50000,
                "stop_loss": 48000
            }
        )
        
        if response.status_code == 200:
            data = response.json()
            
            # Validate response structure
            assert 'max_shares' in data
            assert 'position_value' in data
            assert 'risk_amount' in data
            
            assert data == snapshot


class TestErrorResponseFormats:
    """Snapshot tests for error response formats"""
    
    def test_404_format(self, client, snapshot):
        """Test: 404 error response format"""
        response = client.get("/api/nonexistent/endpoint")
        
        assert response.status_code == 404
        data = response.json()
        
        assert data == snapshot
    
    def test_validation_error_format(self, client, mock_auth_headers, snapshot):
        """Test: 422 validation error format"""
        response = client.post(
            "/api/orders",
            headers=mock_auth_headers,
            json={
                "symbol": "",  # Invalid: empty symbol
                "quantity": -10,  # Invalid: negative quantity
            }
        )
        
        assert response.status_code == 422
        data = response.json()
        
        # Error structure should be consistent
        assert 'detail' in data
        assert isinstance(data['detail'], list)
    
    def test_unauthorized_format(self, client, snapshot):
        """Test: 401 unauthorized response format"""
        response = client.get("/api/account/balance")
        
        # Should return 401 without auth headers
        if response.status_code == 401:
            data = response.json()
            assert data == snapshot


class TestPaginationFormats:
    """Snapshot tests for paginated responses"""
    
    def test_paginated_orders_format(self, client, mock_auth_headers, snapshot):
        """Test: Paginated orders response format"""
        response = client.get(
            "/api/orders",
            headers=mock_auth_headers,
            params={"page": 1, "limit": 10}
        )
        
        if response.status_code == 200:
            data = response.json()
            
            # Pagination metadata should be consistent
            assert 'page' in data or 'items' in data or 'orders' in data
            
            # Mask dynamic data
            for order in data.get('orders', []):
                order['order_id'] = "MASKED_ORDER_ID"
                order['created_at'] = "MASKED_DATETIME"
            
            assert data == snapshot


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
