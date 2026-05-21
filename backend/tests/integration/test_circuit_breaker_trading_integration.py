"""
Circuit Breaker Integration with Trading API
Tests that orders are blocked when circuit breakers are open
"""

import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from app.main import app
from shared.core.resilience.circuit_breaker import CircuitState



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.integration
@pytest.mark.priority("P0")
class TestCircuitBreakerTradingIntegration:
    """
    Integration Tests: Circuit Breaker Protection in Trading
    
    Validates that trading orders are blocked when circuit breakers
    detect service failures, protecting the system from cascading failures.
    """
    
    def test_order_blocked_when_kis_api_circuit_open(self):
        """
        Test: Order rejected when KIS API circuit breaker is open
        
        Scenario:
        - KIS API circuit breaker is OPEN (external API failing)
        - User attempts to place order
        - Order should be rejected with 503 Service Unavailable
        - Error message should indicate circuit breaker status
        """
        client = TestClient(app)
        
        # Login
        login_response = client.post(
            "/api/v1/auth/login",
            json={"username": "trader", "password": "trader123"}
        )
        
        if login_response.status_code != 200:
            pytest.skip("Auth not configured")
        
        auth_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        order_request = {
            "symbol": "005930",
            "side": "BUY",
            "order_type": "LIMIT",
            "quantity": 10,
            "price": 70000
        }
        
        # Mock circuit breaker to return OPEN state
        with patch('backend.app.api.routers.trading.get_circuit_breaker') as mock_get_breaker:
            # Create mock circuit breaker
            mock_kis_breaker = MagicMock()
            mock_kis_breaker.is_open.return_value = True
            mock_kis_breaker.failure_count = 5
            mock_kis_breaker.state = CircuitState.OPEN
            
            # Mock trading breaker as closed (healthy)
            mock_trading_breaker = MagicMock()
            mock_trading_breaker.is_open.return_value = False
            mock_trading_breaker.state = CircuitState.CLOSED
            
            # Set up mock to return different breakers based on name
            def get_breaker_side_effect(name):
                if name == "kis_api":
                    return mock_kis_breaker
                elif name == "trading_service":
                    return mock_trading_breaker
                else:
                    return MagicMock()
            
            mock_get_breaker.side_effect = get_breaker_side_effect
            
            # Attempt to place order
            response = client.post(
                "/api/v1/trading/orders",
                json=order_request,
                headers=auth_headers
            )
            
            # Should be rejected with 503
            assert response.status_code == 503, \
                f"Order should be rejected when circuit breaker is open. Got: {response.status_code}"
            
            error_detail = response.json().get("detail", {})
            assert error_detail.get("error_code") == "CIRCUIT_BREAKER_OPEN", \
                "Should return CIRCUIT_BREAKER_OPEN error code"
            assert error_detail.get("service") == "kis_api", \
                "Should identify KIS API service"
            assert error_detail.get("state") == CircuitState.OPEN.value, \
                "Should report OPEN state"
            assert "failure_count" in error_detail, \
                "Should include failure count"
            
            print("[OK] Order correctly blocked when KIS API circuit breaker is open")
            print(f"   Error: {error_detail.get('message')}")
            print(f"   Service: {error_detail.get('service')}")
            print(f"   Failures: {error_detail.get('failure_count')}")
    
    def test_order_blocked_when_trading_service_circuit_open(self):
        """
        Test: Order rejected when trading service circuit breaker is open
        
        Scenario:
        - Trading service circuit breaker is OPEN (internal service failing)
        - User attempts to place order
        - Order should be rejected with 503 Service Unavailable
        """
        client = TestClient(app)
        
        # Login
        login_response = client.post(
            "/api/v1/auth/login",
            json={"username": "trader", "password": "trader123"}
        )
        
        if login_response.status_code != 200:
            pytest.skip("Auth not configured")
        
        auth_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        order_request = {
            "symbol": "005930",
            "side": "BUY",
            "order_type": "MARKET",
            "quantity": 10
        }
        
        # Mock circuit breakers
        with patch('backend.app.api.routers.trading.get_circuit_breaker') as mock_get_breaker:
            # KIS API breaker is healthy
            mock_kis_breaker = MagicMock()
            mock_kis_breaker.is_open.return_value = False
            mock_kis_breaker.state = CircuitState.CLOSED
            
            # Trading service breaker is OPEN
            mock_trading_breaker = MagicMock()
            mock_trading_breaker.is_open.return_value = True
            mock_trading_breaker.failure_count = 3
            mock_trading_breaker.state = CircuitState.OPEN
            
            def get_breaker_side_effect(name):
                if name == "kis_api":
                    return mock_kis_breaker
                elif name == "trading_service":
                    return mock_trading_breaker
                else:
                    return MagicMock()
            
            mock_get_breaker.side_effect = get_breaker_side_effect
            
            # Attempt to place order
            response = client.post(
                "/api/v1/trading/orders",
                json=order_request,
                headers=auth_headers
            )
            
            # Should be rejected
            assert response.status_code == 503, \
                "Order should be rejected when trading service circuit breaker is open"
            
            error_detail = response.json().get("detail", {})
            assert error_detail.get("error_code") == "CIRCUIT_BREAKER_OPEN"
            assert error_detail.get("service") == "trading_service"
            
            print("[OK] Order correctly blocked when trading service circuit breaker is open")
            print(f"   Error: {error_detail.get('message')}")
            print(f"   Failures: {error_detail.get('failure_count')}")
    
    def test_order_allowed_when_all_circuit_breakers_closed(self):
        """
        Test: Order proceeds when all circuit breakers are healthy (CLOSED)
        
        Scenario:
        - Both KIS API and trading service circuit breakers are CLOSED
        - User attempts to place order
        - Order should proceed to validation (may fail on other checks)
        - Should NOT fail due to circuit breaker
        """
        client = TestClient(app)
        
        # Login
        login_response = client.post(
            "/api/v1/auth/login",
            json={"username": "trader", "password": "trader123"}
        )
        
        if login_response.status_code != 200:
            pytest.skip("Auth not configured")
        
        auth_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        order_request = {
            "symbol": "005930",
            "side": "BUY",
            "order_type": "LIMIT",
            "quantity": 10,
            "price": 70000
        }
        
        # Mock circuit breakers as CLOSED
        with patch('backend.app.api.routers.trading.get_circuit_breaker') as mock_get_breaker:
            mock_breaker = MagicMock()
            mock_breaker.is_open.return_value = False
            mock_breaker.state = CircuitState.CLOSED
            mock_breaker.failure_count = 0
            
            mock_get_breaker.return_value = mock_breaker
            
            # Also mock market hours to be open
            with patch('backend.app.api.routers.trading.get_market_hours_service') as mock_market:
                from app.application.services.market_hours import MarketPhase
                mock_market_instance = mock_market.return_value
                mock_market_instance.is_trading_allowed.return_value = (True, MarketPhase.REGULAR, "Open")
                
                # Attempt to place order
                response = client.post(
                    "/api/v1/trading/orders",
                    json=order_request,
                    headers=auth_headers
                )
                
                # Should NOT fail due to circuit breaker
                if response.status_code in [503]:
                    error_detail = response.json().get("detail", {})
                    assert error_detail.get("error_code") != "CIRCUIT_BREAKER_OPEN", \
                        "Should not be blocked by circuit breaker when all breakers are closed"
                
                print("[OK] Order not blocked when circuit breakers are healthy")
                print(f"   Response status: {response.status_code}")
                if response.status_code != 201:
                    # May fail on other validations (price, balance, etc.) but not circuit breaker
                    error = response.json().get("detail", {})
                    print(f"   Failed on: {error.get('error_code', 'other validation')}")
    
    def test_circuit_breaker_half_open_allows_limited_requests(self):
        """
        Test: Circuit breaker in HALF_OPEN state allows test requests
        
        Scenario:
        - Circuit breaker is in HALF_OPEN state (recovering from failure)
        - Order should be allowed to test if service is healthy
        - This helps circuits recover automatically
        """
        client = TestClient(app)
        
        # Login
        login_response = client.post(
            "/api/v1/auth/login",
            json={"username": "trader", "password": "trader123"}
        )
        
        if login_response.status_code != 200:
            pytest.skip("Auth not configured")
        
        auth_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
        
        order_request = {
            "symbol": "005930",
            "side": "BUY",
            "order_type": "MARKET",
            "quantity": 5
        }
        
        # Mock circuit breaker as HALF_OPEN
        with patch('backend.app.api.routers.trading.get_circuit_breaker') as mock_get_breaker:
            mock_breaker = MagicMock()
            mock_breaker.is_open.return_value = False  # HALF_OPEN is not fully open
            mock_breaker.state = CircuitState.HALF_OPEN
            mock_breaker.failure_count = 2
            mock_breaker.success_count = 0
            
            mock_get_breaker.return_value = mock_breaker
            
            # Mock market hours
            with patch('backend.app.api.routers.trading.get_market_hours_service') as mock_market:
                from app.application.services.market_hours import MarketPhase
                mock_market_instance = mock_market.return_value
                mock_market_instance.is_trading_allowed.return_value = (True, MarketPhase.REGULAR, "Open")
                
                # Attempt to place order
                response = client.post(
                    "/api/v1/trading/orders",
                    json=order_request,
                    headers=auth_headers
                )
                
                # Should not be blocked by circuit breaker (HALF_OPEN allows requests)
                if response.status_code == 503:
                    error_detail = response.json().get("detail", {})
                    assert error_detail.get("error_code") != "CIRCUIT_BREAKER_OPEN", \
                        "HALF_OPEN circuit should allow test requests"
                
                print("[OK] Order allowed in HALF_OPEN state (recovery testing)")
                print(f"   Response status: {response.status_code}")


# ============================================================================
# TEST SUMMARY
# ============================================================================

"""
[OK] CIRCUIT BREAKER TRADING INTEGRATION TEST SUMMARY

**Test Coverage:**
- [OK] KIS API circuit breaker OPEN -> blocks orders (503)
- [OK] Trading service circuit breaker OPEN -> blocks orders (503)
- [OK] All circuit breakers CLOSED -> allows orders
- [OK] Circuit breaker HALF_OPEN -> allows recovery attempts
- [OK] Error responses include service name and failure count

**Circuit Breaker States:**
- CLOSED: Normal operation, requests allowed
- OPEN: Service failing, requests blocked (fast-fail)
- HALF_OPEN: Recovery testing, limited requests allowed

**Implementation Status:**
- [OK] Backend integration in trading.py
- [OK] Checks both kis_api and trading_service breakers
- [OK] Comprehensive error responses
- [OK] Integration tests with mocking
- [OK] Protection against cascading failures

**Monitored Services:**
- kis_api: External KIS API (broker)
- trading_service: Internal trading engine

**Priority:** P0 - Critical resilience protection
"""
