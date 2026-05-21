"""
Unit Tests -- Create Order Service

Tests: market hours gate, circuit breaker gate, account lookup,
       price deviation, use case delegation, broadcast, error paths
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import List, Optional
from uuid import uuid4

import pytest

from app.domain.entities.account import Account
from app.domain.entities.order import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from app.domain.entities.trading_order import (
    CircuitBreakerCheck,
    OrderResponseData,
)
from app.application.services.create_order_service import (
    CreateOrderService,
)
from shared.core.exceptions import OrderValidationError


# -- Fakes & Helpers --------------------------------------------

_ACCOUNT_ID = uuid4()
_USER_ID = "42"


def _account(**overrides) -> Account:
    defaults = dict(id=_ACCOUNT_ID, account_number="1234-56", user_id=int(_USER_ID))
    defaults.update(overrides)
    return Account(**defaults)


def _order(**overrides) -> Order:
    defaults = dict(
        id=uuid4(),
        account_id=str(_ACCOUNT_ID),
        symbol="005930",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=10,
        price=Decimal("70000"),
        filled_quantity=0,
        status=OrderStatus.PENDING,
    )
    defaults.update(overrides)
    return Order(**defaults)


class FakeAccountRepo:
    def __init__(self, accounts: List[Account] | None = None):
        self._accounts = accounts or []

    async def list_by_user_id(self, user_id: str) -> List[Account]:
        return [a for a in self._accounts if str(a.user_id) == str(user_id)]


class FakeOrderRepo:
    """Captures ``create`` calls.  Returns the same order."""

    def __init__(self, *, raise_on_create: Exception | None = None):
        self.created: list[Order] = []
        self._raise = raise_on_create

    async def create(self, order: Order) -> Order:
        if self._raise:
            raise self._raise
        self.created.append(order)
        return order


class FakeOutbox:
    """Captures ``add_event`` calls."""

    def __init__(self, *, raise_on_add: Exception | None = None):
        self.events: list[dict] = []
        self._raise = raise_on_add

    async def add_event(self, session, event_type, aggregate_id, aggregate_type, payload, **kw):
        if self._raise:
            raise self._raise
        self.events.append({
            "session": session,
            "event_type": event_type,
            "aggregate_id": aggregate_id,
            "aggregate_type": aggregate_type,
            "payload": payload,
        })


class FakeSession:
    """Minimal stub so the service can pass it to the outbox."""
    pass


class FakeUseCase:
    """Captures calls and returns a fixed Order."""

    def __init__(self, order: Order | None = None):
        self._order = order or _order()
        self.calls: list = []

    async def execute(self, **kwargs) -> Order:
        self.calls.append(kwargs)
        return self._order


def _market_hours_ok():
    return True, "REGULAR", ""


def _market_hours_closed():
    return False, "WEEKEND", "Market is closed on weekends"


def _no_breakers():
    return [
        CircuitBreakerCheck("kis_api", False, 0, "CLOSED"),
        CircuitBreakerCheck("trading_service", False, 0, "CLOSED"),
    ]


def _kis_open():
    return [
        CircuitBreakerCheck("kis_api", True, 5, "OPEN"),
        CircuitBreakerCheck("trading_service", False, 0, "CLOSED"),
    ]


async def _price_70000(symbol: str) -> Optional[Decimal]:
    return Decimal("70000")


async def _price_none(symbol: str) -> Optional[Decimal]:
    return None


async def _price_raises(symbol: str):
    raise RuntimeError("price fetch failed")


def _svc(
    *,
    market_hours_fn=None,
    circuit_breakers_fn=None,
    accounts=None,
    fetch_price_fn=None,
    use_case=None,
    broadcast_fn=None,
    order_repo=None,
    outbox=None,
    session=None,
) -> CreateOrderService:
    return CreateOrderService(
        market_hours_check_fn=market_hours_fn or _market_hours_ok,
        circuit_breakers_fn=circuit_breakers_fn or _no_breakers,
        account_repo=FakeAccountRepo(accounts if accounts is not None else [_account()]),
        fetch_market_price_fn=fetch_price_fn or _price_70000,
        place_order_use_case=use_case or FakeUseCase(),
        broadcast_fn=broadcast_fn,
        order_repo=order_repo,
        outbox=outbox,
        session=session,
    )


_BASE_ARGS = dict(
    user_id=_USER_ID,
    symbol="005930",
    side="BUY",
    quantity=10,
    price=Decimal("70000"),
    order_type="LIMIT",
)


# ===============================================================
# Market Hours Gate
# ===============================================================

class TestMarketHoursGate:
    async def test_market_open_passes(self):
        svc = _svc()
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)

    async def test_market_closed_raises(self):
        svc = _svc(market_hours_fn=_market_hours_closed)
        with pytest.raises(OrderValidationError, match="weekend"):
            await svc.execute(**_BASE_ARGS)

    async def test_market_closed_context(self):
        svc = _svc(market_hours_fn=_market_hours_closed)
        with pytest.raises(OrderValidationError) as exc_info:
            await svc.execute(**_BASE_ARGS)
        assert exc_info.value.context["error_code"] == "MARKET_CLOSED"
        assert exc_info.value.context["market_phase"] == "WEEKEND"


# ===============================================================
# Circuit Breaker Gate
# ===============================================================

class TestCircuitBreakerGate:
    async def test_all_closed_passes(self):
        svc = _svc()
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)

    async def test_kis_open_raises(self):
        svc = _svc(circuit_breakers_fn=_kis_open)
        with pytest.raises(OrderValidationError) as exc_info:
            await svc.execute(**_BASE_ARGS)
        assert exc_info.value.context["error_code"] == "CIRCUIT_BREAKER_OPEN"
        assert exc_info.value.context["service"] == "kis_api"

    async def test_trading_service_open_raises(self):
        def trading_open():
            return [
                CircuitBreakerCheck("kis_api", False, 0, "CLOSED"),
                CircuitBreakerCheck("trading_service", True, 3, "OPEN"),
            ]

        svc = _svc(circuit_breakers_fn=trading_open)
        with pytest.raises(OrderValidationError) as exc_info:
            await svc.execute(**_BASE_ARGS)
        assert exc_info.value.context["service"] == "trading_service"


# ===============================================================
# Account Lookup
# ===============================================================

class TestAccountLookup:
    async def test_no_account_raises(self):
        svc = _svc(accounts=[])
        with pytest.raises(OrderValidationError, match="계좌"):
            await svc.execute(**_BASE_ARGS)

    async def test_uses_first_account(self):
        uc = FakeUseCase()
        svc = _svc(use_case=uc)
        await svc.execute(**_BASE_ARGS)
        assert uc.calls[0]["account"].id == _ACCOUNT_ID


# ===============================================================
# Price Deviation
# ===============================================================

class TestPriceDeviation:
    async def test_within_limit_passes(self):
        """Price at market -> 0% deviation -> passes."""
        svc = _svc(fetch_price_fn=_price_70000)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)

    async def test_exceeds_limit_raises(self):
        """Price 20% above market -> raises."""
        async def price_58000(symbol):
            return Decimal("58000")

        svc = _svc(fetch_price_fn=price_58000)
        args = {**_BASE_ARGS, "price": Decimal("70000")}
        with pytest.raises(OrderValidationError) as exc_info:
            await svc.execute(**args)
        assert exc_info.value.context["error_code"] == "PRICE_TOO_HIGH"

    async def test_market_price_none_skips_check(self):
        """If market price unavailable, skip deviation check."""
        svc = _svc(fetch_price_fn=_price_none)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)

    async def test_price_fetch_error_skips_check(self):
        """If price fetch raises, skip check and proceed."""
        svc = _svc(fetch_price_fn=_price_raises)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)

    async def test_market_order_skips_check(self):
        """MARKET orders have no price check."""
        uc = FakeUseCase()
        svc = _svc(use_case=uc, fetch_price_fn=_price_raises)
        args = {**_BASE_ARGS, "order_type": "MARKET", "price": None}
        await svc.execute(**args)
        assert len(uc.calls) == 1


# ===============================================================
# Use Case Delegation
# ===============================================================

class TestUseCaseDelegation:
    async def test_forwards_all_params(self):
        uc = FakeUseCase()
        svc = _svc(use_case=uc)
        await svc.execute(**_BASE_ARGS, strategy_id="strat-1")
        call = uc.calls[0]
        assert call["symbol"] == "005930"
        assert call["side"] == "BUY"
        assert call["quantity"] == 10
        assert call["price"] == Decimal("70000")
        assert call["order_type"] == "LIMIT"
        assert call["strategy_id"] == "strat-1"

    async def test_returns_order_response_data(self):
        svc = _svc()
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)
        assert result.symbol == "005930"


# ===============================================================
# WebSocket Broadcast
# ===============================================================

class TestBroadcast:
    async def test_broadcast_called(self):
        calls = []

        async def fake_broadcast(data):
            calls.append(data)

        svc = _svc(broadcast_fn=fake_broadcast)
        await svc.execute(**_BASE_ARGS)
        assert len(calls) == 1
        assert calls[0]["symbol"] == "005930"

    async def test_broadcast_failure_does_not_raise(self):
        async def failing_broadcast(data):
            raise RuntimeError("ws down")

        svc = _svc(broadcast_fn=failing_broadcast)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)

    async def test_no_broadcast_fn_ok(self):
        svc = _svc(broadcast_fn=None)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)


# ===============================================================
# HTTP-level: Market Hours & Circuit Breaker via Dependency Overrides
# ===============================================================

class TestCreateOrderHTTP:
    """Verify the full HTTP path (router -> service -> error handler) without
    infrastructure by overriding FastAPI dependencies."""

    @pytest.fixture(autouse=True)
    def _setup_client(self, monkeypatch):
        import sys

        # Middleware needs admin API keys even for non-admin paths (init-time check)
        monkeypatch.setenv("ADMIN_API_KEYS", "test-key-for-unit-tests")

        # Windows cp949 chokes on Unicode chars in structlog output (e.g. µs).
        # Reconfigure stdout to UTF-8 so middleware logging doesn't explode.
        _orig_stdout = sys.stdout
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")

        from app.main import app
        from fastapi.testclient import TestClient

        self.app = app
        self.client = TestClient(app, raise_server_exceptions=False)
        yield
        # clean up all overrides after each test
        self.app.dependency_overrides.clear()
        if hasattr(_orig_stdout, "reconfigure"):
            try:
                sys.stdout.reconfigure(encoding=_orig_stdout.encoding)
            except Exception:
                pass

    def _override_auth(self):
        """Override auth to return a fake user with TRADE scope.
        
        The user id MUST match ``_USER_ID`` so the fake account-repo
        lookup succeeds.
        """
        from app.infrastructure.security.auth_dependencies import get_current_user
        from app.infrastructure.security.jwt_auth import User

        fake_user = User(
            id=int(_USER_ID), username="trader", email="t@t.com",
            full_name="Trader", is_active=True, scopes=["read", "trade"],
        )
        self.app.dependency_overrides[get_current_user] = lambda: fake_user

    def _override_order_service(self, svc_instance):
        """Override CreateOrderService DI to inject a controlled fake."""
        from app.api.dependencies import get_create_order_service

        async def _factory():
            yield svc_instance

        self.app.dependency_overrides[get_create_order_service] = _factory

    def _override_idempotency(self):
        """Override IdempotencyManager so Redis is never touched."""
        from app.api.dependencies import get_idempotency_manager

        self.app.dependency_overrides[get_idempotency_manager] = lambda: None

    # -- Tests -------------------------------------------------

    def test_market_closed_returns_400(self):
        """POST /trading/orders while market closed -> 400 + MARKET_CLOSED details."""
        self._override_auth()
        self._override_idempotency()
        self._override_order_service(_svc(market_hours_fn=_market_hours_closed))

        resp = self.client.post(
            "/api/v1/trading/orders",
            json={"symbol": "005930", "side": "BUY", "order_type": "MARKET", "quantity": 10},
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["error_code"] == "ORDER_VALIDATION_ERROR"
        assert body["details"]["error_code"] == "MARKET_CLOSED"
        assert body["details"]["market_phase"] == "WEEKEND"

    def test_circuit_breaker_open_returns_400(self):
        """POST /trading/orders with KIS circuit breaker open -> 400 + CIRCUIT_BREAKER_OPEN."""
        self._override_auth()
        self._override_idempotency()
        self._override_order_service(_svc(circuit_breakers_fn=_kis_open))

        resp = self.client.post(
            "/api/v1/trading/orders",
            json={"symbol": "005930", "side": "BUY", "order_type": "MARKET", "quantity": 10},
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["error_code"] == "ORDER_VALIDATION_ERROR"
        assert body["details"]["error_code"] == "CIRCUIT_BREAKER_OPEN"
        assert body["details"]["service"] == "kis_api"

    def test_market_open_order_succeeds(self):
        """POST /trading/orders with market open + valid account -> 201."""
        self._override_auth()
        self._override_idempotency()
        self._override_order_service(_svc())

        resp = self.client.post(
            "/api/v1/trading/orders",
            json={
                "symbol": "005930", "side": "BUY",
                "order_type": "LIMIT", "quantity": 10, "price": 70000,
            },
        )
        # The service returns OrderResponseData which the router maps to 201
        assert resp.status_code in (200, 201)


# ===============================================================
# Order DB Persistence
# ===============================================================

class TestOrderPersistence:
    """Verify that orders are persisted to DB after use case execution."""

    async def test_order_persisted_when_repo_injected(self):
        repo = FakeOrderRepo()
        svc = _svc(order_repo=repo)
        await svc.execute(**_BASE_ARGS)
        assert len(repo.created) == 1
        assert repo.created[0].symbol == "005930"

    async def test_order_not_persisted_when_repo_none(self):
        """Backward compat -- no repo injected -> no DB write, no error."""
        svc = _svc(order_repo=None)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)

    async def test_order_repo_failure_propagates(self):
        """DB failure must propagate (caller can retry)."""
        repo = FakeOrderRepo(raise_on_create=RuntimeError("DB down"))
        svc = _svc(order_repo=repo)
        with pytest.raises(RuntimeError, match="DB down"):
            await svc.execute(**_BASE_ARGS)

    async def test_persisted_order_has_correct_side(self):
        repo = FakeOrderRepo()
        svc = _svc(order_repo=repo)
        await svc.execute(**_BASE_ARGS)
        order = repo.created[0]
        assert order.side == OrderSide.BUY or str(order.side) == "BUY"

    async def test_persisted_order_has_correct_quantity(self):
        repo = FakeOrderRepo()
        svc = _svc(order_repo=repo)
        await svc.execute(**_BASE_ARGS)
        assert repo.created[0].quantity == 10


# ===============================================================
# Transactional Outbox Event
# ===============================================================

class TestOutboxEvent:
    """Verify that an outbox event is recorded alongside the order."""

    async def test_outbox_event_recorded(self):
        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS)
        assert len(outbox.events) == 1

    async def test_outbox_event_type_is_order_placed(self):
        from app.infrastructure.database.outbox import EventType

        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS)
        assert outbox.events[0]["event_type"] == EventType.ORDER_PLACED

    async def test_outbox_event_aggregate_type(self):
        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS)
        assert outbox.events[0]["aggregate_type"] == "Order"

    async def test_outbox_event_payload_contains_symbol(self):
        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS)
        assert outbox.events[0]["payload"]["symbol"] == "005930"

    async def test_outbox_event_payload_contains_quantity(self):
        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS)
        assert outbox.events[0]["payload"]["quantity"] == 10

    async def test_outbox_event_payload_contains_price(self):
        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS)
        assert outbox.events[0]["payload"]["price"] == 70000.0

    async def test_outbox_event_uses_injected_session(self):
        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS)
        assert outbox.events[0]["session"] is session

    async def test_outbox_failure_rolls_back_order(self):
        """Outbox failure propagates -- order + event are atomic (both roll back)."""
        outbox = FakeOutbox(raise_on_add=RuntimeError("Redis down"))
        repo = FakeOrderRepo()
        session = FakeSession()
        svc = _svc(outbox=outbox, session=session, order_repo=repo)
        with pytest.raises(RuntimeError, match="Redis down"):
            await svc.execute(**_BASE_ARGS)
        assert len(repo.created) == 0  # order rolled back with outbox

    async def test_outbox_skipped_when_no_session(self):
        """No session injected -> outbox step silently skipped."""
        outbox = FakeOutbox()
        svc = _svc(outbox=outbox, session=None)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)
        assert len(outbox.events) == 0

    async def test_outbox_skipped_when_no_outbox(self):
        """No outbox injected -> outbox step silently skipped."""
        session = FakeSession()
        svc = _svc(outbox=None, session=session)
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)


# ===============================================================
# Combined Persist + Outbox + Broadcast
# ===============================================================

class TestFullPipeline:
    """End-to-end: order is persisted, outbox event recorded, broadcast fires."""

    async def test_all_three_fire(self):
        repo = FakeOrderRepo()
        outbox = FakeOutbox()
        session = FakeSession()
        broadcasts = []

        async def fake_broadcast(data):
            broadcasts.append(data)

        svc = _svc(
            order_repo=repo, outbox=outbox, session=session,
            broadcast_fn=fake_broadcast,
        )
        result = await svc.execute(**_BASE_ARGS)

        assert isinstance(result, OrderResponseData)
        assert len(repo.created) == 1
        assert len(outbox.events) == 1
        assert len(broadcasts) == 1

    async def test_broadcast_after_persist(self):
        """Even if broadcast fails, the order is already persisted."""
        repo = FakeOrderRepo()
        outbox = FakeOutbox()
        session = FakeSession()

        async def failing_broadcast(data):
            raise RuntimeError("ws down")

        svc = _svc(
            order_repo=repo, outbox=outbox, session=session,
            broadcast_fn=failing_broadcast,
        )
        result = await svc.execute(**_BASE_ARGS)
        assert isinstance(result, OrderResponseData)
        assert len(repo.created) == 1
        assert len(outbox.events) == 1


# ===============================================================
# Stop-Loss / Take-Profit Propagation
# ===============================================================

class TestStopLossTakeProfit:
    """Verify SL/TP are threaded through the entire pipeline."""

    async def test_stop_loss_forwarded_to_use_case(self):
        uc = FakeUseCase()
        svc = _svc(use_case=uc)
        await svc.execute(**_BASE_ARGS, stop_loss=Decimal("68000"))
        assert uc.calls[0]["stop_loss"] == Decimal("68000")

    async def test_take_profit_forwarded_to_use_case(self):
        uc = FakeUseCase()
        svc = _svc(use_case=uc)
        await svc.execute(**_BASE_ARGS, take_profit=Decimal("72000"))
        assert uc.calls[0]["take_profit"] == Decimal("72000")

    async def test_both_in_response_data(self):
        order = _order(stop_loss=Decimal("68000"), take_profit=Decimal("72000"))
        uc = FakeUseCase(order=order)
        svc = _svc(use_case=uc)
        result = await svc.execute(**_BASE_ARGS, stop_loss=Decimal("68000"), take_profit=Decimal("72000"))
        assert result.stop_loss == Decimal("68000")
        assert result.take_profit == Decimal("72000")

    async def test_none_by_default(self):
        svc = _svc()
        result = await svc.execute(**_BASE_ARGS)
        assert result.stop_loss is None
        assert result.take_profit is None

    async def test_persisted_order_has_sl_tp(self):
        order = _order(stop_loss=Decimal("68000"), take_profit=Decimal("72000"))
        uc = FakeUseCase(order=order)
        repo = FakeOrderRepo()
        svc = _svc(use_case=uc, order_repo=repo)
        await svc.execute(**_BASE_ARGS, stop_loss=Decimal("68000"), take_profit=Decimal("72000"))
        assert repo.created[0].stop_loss == Decimal("68000")
        assert repo.created[0].take_profit == Decimal("72000")

    async def test_outbox_event_payload_has_symbol(self):
        order = _order(stop_loss=Decimal("68000"), take_profit=Decimal("72000"))
        uc = FakeUseCase(order=order)
        outbox = FakeOutbox()
        session = FakeSession()
        svc = _svc(use_case=uc, outbox=outbox, session=session)
        await svc.execute(**_BASE_ARGS, stop_loss=Decimal("68000"), take_profit=Decimal("72000"))
        payload = outbox.events[0]["payload"]
        assert payload["symbol"] == "005930"
