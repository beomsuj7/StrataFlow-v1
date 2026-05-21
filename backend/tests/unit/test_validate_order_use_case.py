"""
Tests for ValidateOrderUseCase -- application-layer order-validation orchestrator.

All tests use **real async callables** as stubs (no Mock/AsyncMock) per
DevelopingRule.md Constitution. The use case is tested in isolation from
HTTP and real broker connections.
"""
import pytest
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple
from zoneinfo import ZoneInfo

from app.application.services.validate_order_use_case import ValidateOrderUseCase
from shared.core.exceptions import BrokerUnavailableError
from app.application.services.order_validation import (
    OrderValidationRequest,
    OrderValidationResponse,
    OrderValidationService,
)
from shared.core.config import OrderSide, OrderType

# Regular trading hours: 2026-01-05 Mon 10:00 KST
_TRADING_TIME = datetime(2026, 1, 5, 10, 0, 0, tzinfo=ZoneInfo("Asia/Seoul"))


# -- Callable stubs (no Mock) ---------------------------------

def _make_connect_fn(*, should_fail: bool = False):
    """Return an async connect callable stub."""
    async def connect():
        if should_fail:
            raise ConnectionError("Broker connection refused")
    return connect


def _make_balance_fn(
    balance: Decimal = Decimal("10000000"),
    portfolio: Decimal = Decimal("10000000"),
):
    """Return an async balance callable stub."""
    async def fetch_balance() -> Tuple[Decimal, Decimal]:
        return balance, portfolio
    return fetch_balance


def _make_positions_fn(positions: Optional[Dict[str, Dict[str, Any]]] = None):
    """Return an async positions callable stub."""
    data = positions or {}
    async def fetch_positions() -> Dict[str, Dict[str, Any]]:
        return data
    return fetch_positions


def _make_price_fn(
    price: Optional[Decimal] = Decimal("70000"),
    *,
    should_fail: bool = False,
):
    """Return an async market-price callable stub."""
    async def fetch_market_price(symbol: str) -> Optional[Decimal]:
        if should_fail:
            raise RuntimeError("Price feed unavailable")
        return price
    return fetch_market_price


def _build_use_case(**overrides) -> ValidateOrderUseCase:
    """Build a ValidateOrderUseCase with sensible defaults and optional overrides."""
    defaults = dict(
        connect_broker_fn=_make_connect_fn(),
        fetch_balance_fn=_make_balance_fn(),
        fetch_positions_fn=_make_positions_fn(),
        fetch_market_price_fn=_make_price_fn(),
    )
    defaults.update(overrides)
    return ValidateOrderUseCase(**defaults)


def _buy_request(
    symbol: str = "005930",
    quantity: int = 10,
    price: Optional[Decimal] = Decimal("70000"),
    order_type: OrderType = OrderType.LIMIT,
) -> OrderValidationRequest:
    return OrderValidationRequest(
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=quantity,
        price=price,
        order_type=order_type,
    )


def _sell_request(
    symbol: str = "005930",
    quantity: int = 10,
    price: Optional[Decimal] = Decimal("70000"),
) -> OrderValidationRequest:
    return OrderValidationRequest(
        symbol=symbol,
        side=OrderSide.SELL,
        quantity=quantity,
        price=price,
        order_type=OrderType.LIMIT,
    )


# -- Tests -----------------------------------------------------


class TestValidateOrderUseCaseHappyPath:
    """Normal-flow validation delegation."""

    @pytest.mark.asyncio
    async def test_valid_buy_order_passes(self):
        """충분한 잔고로 매수 주문 시 검증 통과."""
        uc = _build_use_case(
            fetch_balance_fn=_make_balance_fn(
                balance=Decimal("10000000"),
                portfolio=Decimal("10000000"),
            ),
            fetch_market_price_fn=_make_price_fn(Decimal("70000")),
        )

        result = await uc.execute(_buy_request(quantity=10, price=Decimal("70000")), current_time=_TRADING_TIME)

        assert result.validation.valid is True
        assert len(result.validation.errors) == 0

    @pytest.mark.asyncio
    async def test_valid_sell_order_passes(self):
        """보유 포지션이 있는 종목 매도 검증 통과."""
        positions = {"005930": {"quantity": 100, "avg_price": 60000}}
        uc = _build_use_case(fetch_positions_fn=_make_positions_fn(positions))

        result = await uc.execute(_sell_request(quantity=10), current_time=_TRADING_TIME)

        assert result.validation.valid is True

    @pytest.mark.asyncio
    async def test_response_contains_financial_details(self):
        """응답에 예상 비용.수수료.세금 포함 확인."""
        uc = _build_use_case()
        result = await uc.execute(_buy_request(quantity=10, price=Decimal("70000")), current_time=_TRADING_TIME)

        assert result.estimated_cost > 0
        assert result.estimated_fee >= 0
        assert result.total_cost > 0


class TestValidateOrderUseCaseRejections:
    """Use-case correctly propagates domain-level rejections."""

    @pytest.mark.asyncio
    async def test_insufficient_funds_rejected(self):
        """잔고 부족 시 검증 실패."""
        uc = _build_use_case(
            fetch_balance_fn=_make_balance_fn(
                balance=Decimal("100000"),   # 100K
                portfolio=Decimal("100000"),
            ),
        )
        # 10 shares * 70,000 = 700,000 > 100,000
        result = await uc.execute(_buy_request(quantity=10, price=Decimal("70000")), current_time=_TRADING_TIME)

        assert result.validation.valid is False
        assert any("insufficient" in e.lower() for e in result.validation.errors)

    @pytest.mark.asyncio
    async def test_sell_without_position_rejected(self):
        """미보유 종목 매도 시 검증 실패."""
        uc = _build_use_case(fetch_positions_fn=_make_positions_fn({}))

        result = await uc.execute(_sell_request(quantity=10), current_time=_TRADING_TIME)

        assert result.validation.valid is False
        assert any(
            "shares" in e.lower() or "position" in e.lower()
            for e in result.validation.errors
        )

    @pytest.mark.asyncio
    async def test_oversell_rejected(self):
        """보유 수량 초과 매도 시 검증 실패."""
        positions = {"005930": {"quantity": 5, "avg_price": 60000}}
        uc = _build_use_case(fetch_positions_fn=_make_positions_fn(positions))

        result = await uc.execute(_sell_request(quantity=10), current_time=_TRADING_TIME)

        assert result.validation.valid is False


class TestValidateOrderUseCaseMarketPrice:
    """Market price fetching with graceful degradation."""

    @pytest.mark.asyncio
    async def test_fallback_to_request_price_on_feed_failure(self):
        """시세 조회 실패 시 요청 가격으로 대체."""
        uc = _build_use_case(
            fetch_market_price_fn=_make_price_fn(should_fail=True),
        )

        result = await uc.execute(
            _buy_request(price=Decimal("70000")),
            current_time=_TRADING_TIME,
        )

        # Should still succeed (uses request.price as fallback)
        assert result.validation.valid is True
        assert result.estimated_cost > 0

    @pytest.mark.asyncio
    async def test_fallback_to_zero_when_no_price(self):
        """시세 조회 실패 + 요청 가격 없음 -> 0원 대체."""
        uc = _build_use_case(
            fetch_market_price_fn=_make_price_fn(price=None),
        )

        request = OrderValidationRequest(
            symbol="005930",
            side=OrderSide.BUY,
            quantity=10,
            price=None,
            order_type=OrderType.MARKET,
        )
        result = await uc.execute(request, current_time=_TRADING_TIME)

        # Domain validation should reject (no price, no market price -> can't validate)
        assert result.validation.valid is False

    @pytest.mark.asyncio
    async def test_uses_broker_price_when_available(self):
        """브로커 시세 정상 조회 시 해당 가격 사용."""
        uc = _build_use_case(
            fetch_market_price_fn=_make_price_fn(Decimal("75000")),
        )

        result = await uc.execute(_buy_request(price=Decimal("70000")), current_time=_TRADING_TIME)

        # current_market_price should be from broker, not request
        assert result.current_market_price == Decimal("75000")


class TestValidateOrderUseCaseBrokerConnectivity:
    """Broker connection failure handling."""

    @pytest.mark.asyncio
    async def test_broker_connect_failure_raises(self):
        """브로커 연결 실패 시 예외 전파."""
        uc = _build_use_case(
            connect_broker_fn=_make_connect_fn(should_fail=True),
        )

        with pytest.raises(ConnectionError):
            await uc.execute(_buy_request(), current_time=_TRADING_TIME)


class TestValidateOrderUseCaseCustomValidationService:
    """Injection of custom OrderValidationService configuration."""

    @pytest.mark.asyncio
    async def test_custom_fee_rates(self):
        """커스텀 수수료율 주입 시 올바르게 적용."""
        custom_svc = OrderValidationService(
            trading_fee_rate=Decimal("0.001"),  # 0.1%
            tax_rate=Decimal("0.005"),           # 0.5%
        )
        uc = _build_use_case(validation_service=custom_svc)

        result = await uc.execute(_buy_request(quantity=10, price=Decimal("70000")), current_time=_TRADING_TIME)

        # 10 * 70000 * 0.001 = 700
        assert result.estimated_fee == Decimal("700.000")

    @pytest.mark.asyncio
    async def test_high_risk_position_warning(self):
        """포트폴리오 대비 높은 비중 주문 시 경고."""
        uc = _build_use_case(
            fetch_balance_fn=_make_balance_fn(
                balance=Decimal("10000000"),
                portfolio=Decimal("2000000"),  # small portfolio
            ),
        )
        # 10 * 70000 = 700000, which is 35% of 2M -> HIGH risk
        result = await uc.execute(_buy_request(quantity=10, price=Decimal("70000")), current_time=_TRADING_TIME)

        assert result.risk_score == "HIGH"
        assert any("risk" in w.lower() for w in result.validation.warnings)
