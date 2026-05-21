"""
API Router Integration Tests

httpx AsyncClient-based integration tests for key routers:
- Trading (order validation, order CRUD, rebalancing)
- Market Data (quote, historical)
- AI (insights, health, news)

Tests verify: route existence, auth middleware, request validation,
response format, and error handling -- WITHOUT external infrastructure.
Service dependencies are overridden with AsyncMock.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone
from httpx import AsyncClient, ASGITransport
from shared.core.timezone import KST


# -- Fixtures --------------------------------------------------------

@pytest.fixture
def _mock_user():
    """Authenticated test user with all scopes."""
    from app.infrastructure.security.jwt_auth import User
    return User(
        id=1,
        username="testuser",
        email="test@example.com",
        full_name="Test User",
        is_active=True,
        scopes=["read", "trade", "admin"],
    )


@pytest.fixture
def _override_app(_mock_user):
    """
    Return the FastAPI app with auth and heavy service deps overridden.
    Cleans up overrides after each test.
    """
    from app.api.main import app
    from app.infrastructure.security.auth_dependencies import get_current_user

    # Auth override -- all endpoints get this user
    app.dependency_overrides[get_current_user] = lambda: _mock_user

    yield app

    app.dependency_overrides.clear()


@pytest.fixture
async def api(_override_app):
    """AsyncClient wired to the overridden FastAPI app."""
    transport = ASGITransport(app=_override_app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# -- Helpers ---------------------------------------------------------

API = "/api/v1"


# ====================================================================
# Trading Router Tests
# ====================================================================

class TestTradingAuth:
    """Auth / scope enforcement on protected trading endpoints."""

    async def test_orders_no_auth_returns_401(self):
        """Request without JWT token returns 401."""
        from app.api.main import app

        # Clear any overrides so auth actually fires
        app.dependency_overrides.clear()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get(f"{API}/trading/orders")
        assert r.status_code in (401, 403)
        app.dependency_overrides.clear()

    async def test_rebalance_no_auth_returns_401(self):
        from app.api.main import app

        app.dependency_overrides.clear()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.post(f"{API}/trading/rebalance", json={})
        assert r.status_code in (401, 403, 422)
        app.dependency_overrides.clear()


class TestTradingOrders:
    """Trading order endpoints -- request validation and response format."""

    async def test_list_orders_success(self, api, _override_app):
        """GET /trading/orders returns 200 with mocked service."""
        from app.api.dependencies import get_order_management_service

        mock_svc = AsyncMock()
        mock_svc.list_orders.return_value = []
        _override_app.dependency_overrides[get_order_management_service] = lambda: mock_svc

        r = await api.get(f"{API}/trading/orders")
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    async def test_get_order_not_found(self, api, _override_app):
        """GET /trading/orders/{id} with unknown ID returns 404."""
        from app.api.dependencies import get_order_management_service
        from fastapi import HTTPException

        mock_svc = AsyncMock()
        mock_svc.get_order.side_effect = HTTPException(status_code=404, detail="Not found")
        _override_app.dependency_overrides[get_order_management_service] = lambda: mock_svc

        r = await api.get(f"{API}/trading/orders/99999")
        assert r.status_code == 404

    async def test_create_order_invalid_body_returns_422(self, api, _override_app):
        """POST /trading/orders with empty body returns 422."""
        from app.api.dependencies import get_create_order_service, get_idempotency_manager

        mock_svc = AsyncMock()
        mock_idem = MagicMock()
        _override_app.dependency_overrides[get_create_order_service] = lambda: mock_svc
        _override_app.dependency_overrides[get_idempotency_manager] = lambda: mock_idem

        r = await api.post(
            f"{API}/trading/orders",
            json={},
            headers={"Idempotency-Key": "test-key-1"},
        )
        assert r.status_code == 422

    async def test_cancel_order_success(self, api, _override_app):
        """DELETE /trading/orders/{id} returns 200 on successful cancel."""
        from app.api.dependencies import get_order_management_service

        mock_svc = AsyncMock()
        mock_svc.cancel_order.return_value = "Order cancelled successfully"
        _override_app.dependency_overrides[get_order_management_service] = lambda: mock_svc

        r = await api.delete(f"{API}/trading/orders/123")
        assert r.status_code == 200
        assert r.json()["success"] is True


class TestTradingRebalance:
    """POST /trading/rebalance -- request validation and response."""

    async def test_rebalance_invalid_body_422(self, api, _override_app):
        """Missing required fields -> 422."""
        from app.api.dependencies import get_rebalancing_service

        mock_svc = AsyncMock()
        _override_app.dependency_overrides[get_rebalancing_service] = lambda: mock_svc

        r = await api.post(f"{API}/trading/rebalance", json={})
        assert r.status_code == 422

    async def test_rebalance_success(self, api, _override_app):
        """Valid payload -> 200 with response fields."""
        from decimal import Decimal
        from app.api.dependencies import get_rebalancing_service
        from app.application.services.rebalancing import RebalancingResponse, RebalancingSummary

        mock_svc = AsyncMock()
        mock_svc.calculate_rebalancing.return_value = RebalancingResponse(
            success=True,
            account_number="12345678-01",
            trades=[],
            summary=RebalancingSummary(
                total_portfolio_value=Decimal("10000000"),
                cash_balance=Decimal("3000000"),
                target_cash_reserve=Decimal("500000"),
                investable_amount=Decimal("9500000"),
                net_cash_impact=Decimal("0"),
            ),
            warnings=[],
            timestamp=datetime.now(KST).isoformat(),
        )

        # get_rebalancing_service yields a factory: build(user_id) -> service
        def mock_factory(user_id):
            return mock_svc

        _override_app.dependency_overrides[get_rebalancing_service] = lambda: mock_factory

        r = await api.post(
            f"{API}/trading/rebalance",
            json={
                "target_allocations": [
                    {"symbol": "005930", "target_percent": 60.0},
                    {"symbol": "000660", "target_percent": 40.0},
                ],
                "account_number": "12345678-01",
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        assert "trades" in body
        assert "summary" in body


class TestTradingValidateOrder:
    """POST /trading/orders/validate -- order pre-validation."""

    async def test_validate_order_invalid_body_422(self, api, _override_app):
        """Empty body -> 422."""
        from app.api.dependencies import get_validate_order_use_case

        mock_uc = AsyncMock()
        _override_app.dependency_overrides[get_validate_order_use_case] = lambda: mock_uc

        r = await api.post(f"{API}/trading/orders/validate", json={})
        assert r.status_code == 422


# ====================================================================
# Market Data Router Tests
# ====================================================================

class TestMarketDataQuote:
    """GET /market-data/quote/{symbol}."""

    async def test_quote_invalid_symbol_400(self, api, _override_app):
        """Non-6-digit symbol -> 400."""
        from app.api.dependencies import get_fetch_market_data_use_case

        mock_uc = AsyncMock()
        _override_app.dependency_overrides[get_fetch_market_data_use_case] = lambda: mock_uc

        r = await api.get(f"{API}/market-data/quote/INVALID")
        assert r.status_code == 400
        body = r.json()
        assert "종목" in body.get("message", "")

    async def test_quote_success(self, api, _override_app):
        """Valid 6-digit symbol -> 200 with quote data."""
        from app.api.dependencies import get_fetch_market_data_use_case

        mock_uc = AsyncMock()
        mock_uc.get_current_quote.return_value = MagicMock(
            symbol="005930",
            timestamp=datetime.now(KST),
            bid_price=69900,
            bid_size=1000,
            ask_price=70000,
            ask_size=500,
            last_price=69950,
            last_size=100,
        )
        _override_app.dependency_overrides[get_fetch_market_data_use_case] = lambda: mock_uc

        r = await api.get(f"{API}/market-data/quote/005930")
        assert r.status_code == 200
        body = r.json()
        assert body["symbol"] == "005930"

    async def test_quote_no_auth_401(self):
        """No token -> 401 (RequireRead scope)."""
        from app.api.main import app

        app.dependency_overrides.clear()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get(f"{API}/market-data/quote/005930")
        assert r.status_code in (401, 403)
        app.dependency_overrides.clear()


class TestMarketDataHistorical:
    """POST /market-data/historical."""

    async def test_historical_invalid_body_422(self, api, _override_app):
        """Empty body -> 422."""
        from app.api.dependencies import get_fetch_market_data_use_case

        mock_uc = AsyncMock()
        _override_app.dependency_overrides[get_fetch_market_data_use_case] = lambda: mock_uc

        r = await api.post(f"{API}/market-data/historical", json={})
        assert r.status_code == 422


# ====================================================================
# AI Router Tests
# ====================================================================

class TestAIHealth:
    """GET /ai/health -- health check endpoint."""

    async def test_ai_health_success(self, api, _override_app):
        """AI health returns 200."""
        from app.api.dependencies import get_ai_service

        mock_svc = MagicMock()
        mock_svc.health_check.return_value = {
            "status": "healthy",
            "llm_available": False,
            "vectorizer_loaded": False,
        }
        _override_app.dependency_overrides[get_ai_service] = lambda: mock_svc

        r = await api.get(f"{API}/ai/health")
        assert r.status_code == 200
        assert r.json()["status"] == "healthy"


class TestAIInsights:
    """POST /ai/insights -- market insights generation."""

    async def test_insights_invalid_body_422(self, api, _override_app):
        """lookback_hours > 168 -> 422."""
        from app.api.dependencies import get_ai_service

        mock_svc = AsyncMock()
        _override_app.dependency_overrides[get_ai_service] = lambda: mock_svc

        r = await api.post(f"{API}/ai/insights", json={"lookback_hours": 999})
        assert r.status_code == 422

    async def test_ai_no_auth_401(self):
        """AI endpoint without auth -> 401."""
        from app.api.main import app

        app.dependency_overrides.clear()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            r = await c.get(f"{API}/ai/health")
        assert r.status_code in (401, 403)
        app.dependency_overrides.clear()


class TestAINews:
    """GET /ai/news/latest -- latest news retrieval."""

    async def test_news_latest_success(self, api, _override_app):
        """Returns 200 with news list."""
        from app.api.dependencies import get_ai_service

        mock_crawler = AsyncMock()
        mock_crawler.get_latest_news.return_value = MagicMock(
            articles=[], total=0, page=1, page_size=20
        )
        mock_svc = AsyncMock()
        mock_svc.crawler = mock_crawler
        _override_app.dependency_overrides[get_ai_service] = lambda: mock_svc

        r = await api.get(f"{API}/ai/news/latest")
        assert r.status_code == 200


class TestAIAnalyze:
    """GET /ai/analyze/{symbol} -- stock analysis."""

    async def test_analyze_success(self, api, _override_app):
        """Returns 200 with analysis data."""
        from app.api.dependencies import get_ai_service, get_db_session

        mock_insight = MagicMock(
            market_summary="Test analysis",
            sentiment="neutral",
            sentiment_score=50,
            opportunities=[],
            risk_factors=[],
            short_term_strategy="Hold",
            model_name="test-model",
        )
        mock_svc = AsyncMock()
        mock_svc.generate_market_insight.return_value = mock_insight
        _override_app.dependency_overrides[get_ai_service] = lambda: mock_svc

        mock_session = AsyncMock()
        _override_app.dependency_overrides[get_db_session] = lambda: mock_session

        r = await api.get(f"{API}/ai/analyze/005930")
        assert r.status_code == 200


# ====================================================================
# System Router Tests (no auth required for some)
# ====================================================================

class TestSystemEndpoints:
    """System health / ping / version endpoints."""

    async def test_health(self, api):
        """GET /system/health is public and returns 200."""
        r = await api.get(f"{API}/system/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

    async def test_version(self, api):
        """GET /system/version returns 200 with version info."""
        r = await api.get(f"{API}/system/version")
        assert r.status_code == 200
        body = r.json()
        assert "version" in body


# ====================================================================
# Calculator Router Tests
# ====================================================================

class TestCalculatorEndpoints:
    """Trading calculator endpoints."""

    async def test_fee_schedule(self, api):
        """GET /trading/calculator/fee-schedule returns 200."""
        r = await api.get(f"{API}/trading/calculator/fee-schedule")
        assert r.status_code == 200

    async def test_calculate_fees_invalid_422(self, api):
        """POST /trading/calculator/fees with empty body -> 422."""
        r = await api.post(f"{API}/trading/calculator/fees", json={})
        assert r.status_code == 422

    async def test_calculate_profit_loss_invalid_422(self, api):
        """POST /trading/calculator/profit-loss with empty body -> 422."""
        r = await api.post(f"{API}/trading/calculator/profit-loss", json={})
        assert r.status_code == 422


# ====================================================================
# Error Format Tests
# ====================================================================

class TestErrorFormat:
    """API error responses follow consistent format."""

    async def test_404_returns_json(self, api):
        """Non-existent path returns JSON error."""
        r = await api.get(f"{API}/nonexistent-path")
        assert r.status_code in (404, 405)

    async def test_422_has_error_code(self, api, _override_app):
        """Validation error uses custom error format with error_code."""
        from app.api.dependencies import get_order_management_service

        mock_svc = AsyncMock()
        _override_app.dependency_overrides[get_order_management_service] = lambda: mock_svc

        r = await api.post(f"{API}/trading/orders", json={}, headers={"Idempotency-Key": "k"})
        assert r.status_code == 422
        body = r.json()
        assert body["error_code"] == "VALIDATION_ERROR"
        assert "details" in body
