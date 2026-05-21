"""
Unit Tests for TradingService
=============================

Tests cache-first pattern, order execution (buy/sell/cancel),
validation methods, and edge cases.
"""
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from app.application.services.trading_service import TradingService
from shared.core.exceptions import InsufficientFundsError


# =============================================
# Helpers
# =============================================


class FakeCache:
    """In-memory cache replacement -- no Redis needed."""

    def __init__(self, initial: dict | None = None):
        self._store: dict = initial or {}

    async def get(self, key):
        return self._store.get(key)

    async def set(self, key, value, ttl=None):
        self._store[key] = value
        return True

    async def delete(self, key):
        return self._store.pop(key, None) is not None


def _svc(endpoints=None, cache=None) -> TradingService:
    """Create TradingService bypassing __init__'s get_cache_manager()."""
    svc = TradingService.__new__(TradingService)
    svc._client = AsyncMock()
    svc._endpoints = endpoints or AsyncMock()
    svc._cache = cache or FakeCache()
    svc._price_cache_ttl = 1
    svc._balance_cache_ttl = 5
    svc._order_cache_ttl = 2
    return svc


def _balance_response(available_cash="1000000", portfolio_value="5000000"):
    """Factory for a typical balance API response."""
    return {
        "output1": [
            {
                "pdno": "005930",
                "hldg_qty": "10",
                "pchs_avg_pric": "70000",
                "prpr": "72000",
            }
        ],
        "output2": [
            {"dnca_tot_amt": available_cash, "tot_evlu_amt": portfolio_value}
        ],
        "rt_cd": "0",
    }


def _order_result(order_number="0001234567"):
    """Factory for a typical order response."""
    return {
        "output": {"ODNO": order_number},
        "rt_cd": "0",
    }


# =============================================
# Test: get_balance -- Cache-First Pattern
# =============================================


class TestGetBalance:
    async def test_cache_hit_returns_cached(self):
        """When cache has data, returns cached value without calling endpoint."""
        cached = _balance_response("500000")
        cache = FakeCache({"balance:00000000-00": cached})
        endpoints = AsyncMock()
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.get_balance(use_cache=True)

        assert result == cached
        endpoints.get_balance.assert_not_called()

    async def test_cache_miss_fetches_api(self):
        """Cache miss -> calls endpoint, caches result."""
        api_response = _balance_response("800000")
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = api_response
        cache = FakeCache()
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.get_balance(use_cache=True)

        assert result == api_response
        endpoints.get_balance.assert_called_once()
        assert await cache.get("balance:00000000-00") == api_response

    async def test_skip_cache_when_disabled(self):
        """use_cache=False -> always calls API, never reads cache."""
        cached = _balance_response("old")
        cache = FakeCache({"balance:00000000-00": cached})
        endpoints = AsyncMock()
        fresh = _balance_response("new")
        endpoints.get_balance.return_value = fresh
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.get_balance(use_cache=False)

        assert result == fresh
        endpoints.get_balance.assert_called_once()

    async def test_error_response_not_cached(self):
        """API returns error dict -> result NOT cached."""
        error_resp = {"error": "rate_limit"}
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = error_resp
        cache = FakeCache()
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.get_balance(use_cache=True)

        assert result == error_resp
        assert await cache.get("balance:00000000-00") is None


# =============================================
# Test: get_current_price -- Cache-First Pattern
# =============================================


class TestGetCurrentPrice:
    async def test_cache_hit(self):
        endpoints = AsyncMock()
        price_data = {"stck_prpr": "72000"}
        cache = FakeCache({"price:005930": price_data})
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.get_current_price("005930")

        assert result == price_data
        endpoints.get_current_price.assert_not_called()

    async def test_cache_miss_fetches_and_caches(self):
        endpoints = AsyncMock()
        price_data = {"stck_prpr": "72000"}
        endpoints.get_current_price.return_value = price_data
        cache = FakeCache()
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.get_current_price("005930")

        assert result == price_data
        assert await cache.get("price:005930") == price_data


# =============================================
# Test: execute_buy_order
# =============================================


class TestExecuteBuyOrder:
    async def test_market_order_success(self):
        """Market order (order_type='01', no price) succeeds and invalidates cache."""
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = _balance_response("10000000")
        endpoints.place_order.return_value = _order_result()
        cache = FakeCache({"balance:00000000-00": _balance_response()})
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.execute_buy_order("005930", quantity=10)

        assert result["rt_cd"] == "0"
        endpoints.place_order.assert_called_once()
        # Balance cache should be invalidated
        assert await cache.get("balance:00000000-00") is None

    async def test_limit_order_with_sufficient_funds(self):
        """Limit order with price, balance check passes."""
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = _balance_response("10000000")
        endpoints.place_order.return_value = _order_result()
        svc = _svc(endpoints=endpoints)

        result = await svc.execute_buy_order(
            "005930", quantity=10, price=70000, order_type="00"
        )

        assert result["rt_cd"] == "0"
        call_args = endpoints.place_order.call_args
        assert call_args.kwargs["order_side"] == "BUY"
        assert call_args.kwargs["price"] == Decimal("70000")

    async def test_zero_quantity_raises_value_error(self):
        svc = _svc()
        with pytest.raises(ValueError, match="positive"):
            await svc.execute_buy_order("005930", quantity=0)

    async def test_negative_price_raises_value_error(self):
        svc = _svc()
        with pytest.raises(ValueError, match="positive"):
            await svc.execute_buy_order("005930", quantity=10, price=-100)

    async def test_limit_order_no_price_raises_value_error(self):
        svc = _svc()
        with pytest.raises(ValueError, match="Limit orders require"):
            await svc.execute_buy_order("005930", quantity=10, order_type="00")

    async def test_insufficient_funds_raises(self):
        """Available cash < total cost -> InsufficientFundsError."""
        endpoints = AsyncMock()
        # Available: 500,000 but trying to buy 10 × 70,000 = 700,000
        endpoints.get_balance.return_value = _balance_response("500000")
        svc = _svc(endpoints=endpoints)

        with pytest.raises(InsufficientFundsError):
            await svc.execute_buy_order("005930", quantity=10, price=70000, order_type="00")

        # Order should NOT have been placed
        endpoints.place_order.assert_not_called()

    async def test_balance_check_failure_continues_order(self):
        """If balance check raises non-InsufficientFundsError, order proceeds."""
        endpoints = AsyncMock()
        endpoints.get_balance.side_effect = RuntimeError("network error")
        endpoints.place_order.return_value = _order_result()
        svc = _svc(endpoints=endpoints)

        result = await svc.execute_buy_order("005930", quantity=10, price=70000, order_type="00")

        assert result["rt_cd"] == "0"
        endpoints.place_order.assert_called_once()

    async def test_invalidates_balance_cache_after_order(self):
        """After successful buy, balance cache key is deleted."""
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = _balance_response("10000000")
        endpoints.place_order.return_value = _order_result()
        cache = FakeCache({"balance:00000000-00": {"cached": True}})
        svc = _svc(endpoints=endpoints, cache=cache)

        await svc.execute_buy_order("005930", quantity=1)

        assert await cache.get("balance:00000000-00") is None


# =============================================
# Test: execute_sell_order
# =============================================


class TestExecuteSellOrder:
    async def test_sell_order_success(self):
        endpoints = AsyncMock()
        endpoints.place_order.return_value = _order_result()
        cache = FakeCache({"balance:00000000-00": {"cached": True}})
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.execute_sell_order("005930", quantity=5)

        assert result["rt_cd"] == "0"
        call_args = endpoints.place_order.call_args
        assert call_args.kwargs["order_side"] == "SELL"
        # Balance cache invalidated
        assert await cache.get("balance:00000000-00") is None

    async def test_sell_zero_quantity_raises(self):
        svc = _svc()
        with pytest.raises(ValueError, match="positive"):
            await svc.execute_sell_order("005930", quantity=0)

    async def test_sell_limit_no_price_raises(self):
        svc = _svc()
        with pytest.raises(ValueError, match="Limit orders require"):
            await svc.execute_sell_order("005930", quantity=5, order_type="00")


# =============================================
# Test: cancel_order
# =============================================


class TestCancelOrder:
    async def test_cancel_delegates_and_invalidates_cache(self):
        endpoints = AsyncMock()
        endpoints.cancel_order.return_value = {"rt_cd": "0"}
        cache = FakeCache({"balance:00000000-00": {"cached": True}})
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.cancel_order(
            stock_code="005930",
            order_number="0001234",
            order_branch="06010",
            quantity=10,
        )

        assert result["rt_cd"] == "0"
        endpoints.cancel_order.assert_called_once()
        assert await cache.get("balance:00000000-00") is None


# =============================================
# Test: get_order_list -- Cache-First
# =============================================


class TestGetOrderList:
    async def test_order_list_cached(self):
        """Returns cached order list when available."""
        endpoints = AsyncMock()
        # Pre-populate cache with today's key pattern
        from datetime import datetime
        from zoneinfo import ZoneInfo

        today = datetime.now(ZoneInfo("Asia/Seoul")).strftime("%Y%m%d")
        cache_key = f"orders:00000000-00:{today}"
        cached_orders = {"output": [{"ODNO": "001"}]}
        cache = FakeCache({cache_key: cached_orders})
        svc = _svc(endpoints=endpoints, cache=cache)

        result = await svc.get_order_list(use_cache=True)

        assert result == cached_orders
        endpoints.get_order_list.assert_not_called()


# =============================================
# Test: get_daily_price_history
# =============================================


class TestGetDailyPriceHistory:
    async def test_passes_args_to_endpoint(self):
        """Delegates directly to endpoint with correct parameters."""
        endpoints = AsyncMock()
        history = {"output1": []}
        endpoints.get_daily_price.return_value = history
        svc = _svc(endpoints=endpoints)

        result = await svc.get_daily_price_history(
            "005930", start_date="20260101", end_date="20260301", period="D"
        )

        assert result == history
        endpoints.get_daily_price.assert_called_once_with(
            stock_code="005930",
            period_div_code="D",
            start_date="20260101",
            end_date="20260301",
        )


# =============================================
# Test: _extract_available_cash
# =============================================


class TestExtractAvailableCash:
    def test_normal_extraction(self):
        svc = _svc()
        balance = _balance_response("1500000")
        result = svc._extract_available_cash(balance)
        assert result == Decimal("1500000")

    def test_empty_output2_returns_none(self):
        svc = _svc()
        result = svc._extract_available_cash({"output2": []})
        assert result is None

    def test_missing_output2_returns_none(self):
        svc = _svc()
        result = svc._extract_available_cash({})
        assert result is None

    def test_malformed_data_returns_none(self):
        svc = _svc()
        result = svc._extract_available_cash({"output2": "not_a_list"})
        assert result is None


# =============================================
# Test: Convenience / Validation Methods
# =============================================


class TestValidationMethods:
    async def test_get_account_balance_for_validation(self):
        """Returns (account_balance, portfolio_value) tuple."""
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = _balance_response("2000000", "8000000")
        svc = _svc(endpoints=endpoints)

        acct, portfolio = await svc.get_account_balance_for_validation()

        assert acct == Decimal("2000000")
        assert portfolio == Decimal("8000000")

    async def test_get_account_balance_empty_output2(self):
        """Empty output2 -> (0, 0)."""
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = {"output1": [], "output2": []}
        svc = _svc(endpoints=endpoints)

        acct, portfolio = await svc.get_account_balance_for_validation()

        assert acct == Decimal("0")
        assert portfolio == Decimal("0")

    async def test_get_positions_for_validation(self):
        """Builds positions dict from output1 holdings."""
        endpoints = AsyncMock()
        endpoints.get_balance.return_value = {
            "output1": [
                {"pdno": "005930", "hldg_qty": "10", "pchs_avg_pric": "70000", "prpr": "72000"},
                {"pdno": "035720", "hldg_qty": "0", "pchs_avg_pric": "50000", "prpr": "48000"},
            ],
            "output2": [{"dnca_tot_amt": "1000000", "tot_evlu_amt": "5000000"}],
        }
        svc = _svc(endpoints=endpoints)

        positions = await svc.get_positions_for_validation()

        # Only symbol with qty > 0
        assert "005930" in positions
        assert positions["005930"]["quantity"] == 10
        assert positions["005930"]["avg_price"] == Decimal("70000")
        assert "035720" not in positions

    async def test_get_market_price_decimal_happy(self):
        """Returns Decimal price when API returns valid data."""
        endpoints = AsyncMock()
        endpoints.get_current_price.return_value = {"stck_prpr": "72500"}
        svc = _svc(endpoints=endpoints)

        result = await svc.get_market_price_decimal("005930")

        assert result == Decimal("72500")

    async def test_get_market_price_decimal_zero_returns_none(self):
        """Price = '0' -> returns None."""
        endpoints = AsyncMock()
        endpoints.get_current_price.return_value = {"stck_prpr": "0"}
        svc = _svc(endpoints=endpoints)

        result = await svc.get_market_price_decimal("005930")

        assert result is None

    async def test_get_market_price_decimal_api_error_returns_none(self):
        """Endpoint raises -> returns None gracefully."""
        endpoints = AsyncMock()
        endpoints.get_current_price.side_effect = RuntimeError("API down")
        svc = _svc(endpoints=endpoints)

        result = await svc.get_market_price_decimal("005930")

        assert result is None


# =============================================
# Test: connect / close lifecycle
# =============================================


class TestLifecycle:
    async def test_close_sets_none(self):
        """After close, _client and _endpoints are None."""
        svc = _svc()
        assert svc._client is not None

        await svc.close()

        assert svc._client is None
        assert svc._endpoints is None
