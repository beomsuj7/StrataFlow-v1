"""
Create Order Application Service

Orchestrates the full order-placement pipeline:
  1. Market hours check
  2. Circuit breaker gating
  3. Account lookup
  4. Price deviation check (LIMIT / STOP_LIMIT)
  5. Delegate to :class:`PlaceOrderUseCase`
  6. WebSocket broadcast (best-effort)

**Idempotency** remains at the router layer (HTTP header/409 are presentation
concerns).  The router wraps calls to this service with idempotency logic.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Awaitable, Callable, List, Optional, Tuple

from shared.core.exceptions import OrderValidationError
from shared.core.logger import get_logger

from app.domain.entities.order import Order
from app.domain.entities.trading_order import (
    CircuitBreakerCheck,
    OrderResponseData,
    build_order_response_data,
    check_price_deviation,
    find_open_circuit_breaker,
)

logger = get_logger(__name__)


# -- Type aliases for DI ----------------------------------------

# (is_allowed, phase_value: str, reason: str)
MarketHoursCheckFn = Callable[[], Tuple[bool, str, str]]

# (symbol) -> Optional[Decimal]  -- returns market price or None
FetchMarketPriceFn = Callable[[str], Awaitable[Optional[Decimal]]]

# Returns list of CircuitBreakerCheck VOs
CircuitBreakersFn = Callable[[], List[CircuitBreakerCheck]]

# account_repo duck type: get_by_id, list_by_user_id
# use_case duck type:     execute(**kwargs) -> Order

# broadcast_fn(order_data: dict) -> None  (best-effort)
BroadcastFn = Callable[[dict], Awaitable[None]]


class CreateOrderService:
    """Application-layer orchestrator for order placement.

    Each collaborator is injected as a callable / instance, making the service
    fully testable with fakes.
    """

    def __init__(
        self,
        *,
        market_hours_check_fn: MarketHoursCheckFn,
        circuit_breakers_fn: CircuitBreakersFn,
        account_repo,               # IAccountRepository (duck-typed)
        fetch_market_price_fn: FetchMarketPriceFn,
        place_order_use_case,        # PlaceOrderUseCase.execute(...)
        broadcast_fn: Optional[BroadcastFn] = None,
        order_repo=None,             # IOrderRepository (duck-typed) -- persists Order to DB
        outbox=None,                 # TransactionalOutbox -- writes outbox events
        session=None,                # AsyncSession -- shared session for transactional outbox
    ) -> None:
        self._market_hours = market_hours_check_fn
        self._circuit_breakers = circuit_breakers_fn
        self._account_repo = account_repo
        self._fetch_price = fetch_market_price_fn
        self._use_case = place_order_use_case
        self._broadcast = broadcast_fn
        self._order_repo = order_repo
        self._outbox = outbox
        self._session = session

    # -- Main entry point --------------------------------------

    async def execute(
        self,
        user_id: str,
        symbol: str,
        side: str,
        quantity: int,
        price: Optional[Decimal],
        order_type: str,
        strategy_id: Optional[str] = None,
        stop_loss: Optional[Decimal] = None,
        take_profit: Optional[Decimal] = None,
    ) -> OrderResponseData:
        """Run the full create-order pipeline.

        Raises:
            OrderValidationError - market closed, circuit breaker open,
                no account, price deviation
            (pass-through from PlaceOrderUseCase) - InsufficientFundsError,
                KISAPIError, etc.
        """
        # 1. Market hours
        is_allowed, phase, reason = self._market_hours()
        if not is_allowed:
            raise OrderValidationError(
                reason,
                context={"error_code": "MARKET_CLOSED", "market_phase": phase},
            )

        # 2. Circuit breakers
        checks = self._circuit_breakers()
        tripped = find_open_circuit_breaker(checks)
        if tripped:
            raise OrderValidationError(
                "외부 API 문제로 거래 서비스를 일시적으로 이용할 수 없습니다. "
                "잠시 후 다시 시도해 주세요.",
                context={
                    "error_code": "CIRCUIT_BREAKER_OPEN",
                    "service": tripped.service_name,
                    "state": tripped.state,
                    "failure_count": tripped.failure_count,
                },
            )

        # 3. Account lookup
        accounts = await self._account_repo.list_by_user_id(user_id)
        if not accounts:
            raise OrderValidationError(
                "활성 계좌가 없습니다. 먼저 계좌를 생성해 주세요.",
                context={"error_code": "NO_ACCOUNT"},
            )
        account = accounts[0]

        # 4. Price deviation (LIMIT / STOP_LIMIT only)
        if order_type in ("LIMIT", "STOP_LIMIT") and price is not None:
            await self._check_price(symbol, price, side)

        # 5. Execute use case (creates Order + calls broker)
        # Ensure side/order_type are proper enums (API layer may pass strings)
        from app.domain.entities.order import OrderSide, OrderType
        side_enum = OrderSide(side) if isinstance(side, str) else side
        order_type_enum = OrderType(order_type) if isinstance(order_type, str) else order_type

        order = await self._use_case.execute(
            account=account,
            symbol=symbol,
            side=side_enum,
            quantity=quantity,
            price=price,
            order_type=order_type_enum,
            strategy_id=strategy_id,
            stop_loss=stop_loss,
            take_profit=take_profit,
        )

        # 6. Persist order + outbox event in same transaction
        await self._persist_order_and_event(order)

        # 7. WebSocket broadcast (best-effort, fallback -- outbox dispatcher
        #    also publishes but this gives immediate push for the current request)
        await self._try_broadcast(order)

        logger.info(
            "Order created",
            order_id=str(order.id),
            symbol=symbol,
            side=side,
        )
        return build_order_response_data(order)

    # -- Private helpers ----------------------------------------

    async def _persist_order_and_event(self, order: Order) -> None:
        """Persist order to DB and record a Transactional Outbox event.

        Both writes use ``flush()`` only -- no commit inside repositories.
        The ``get_session()`` context manager commits both atomically on
        success, or rolls back both on any exception. This ensures the
        Transactional Outbox invariant: order + event always commit together.
        """
        # Record outbox event FIRST -- flush only, no commit.
        # The session context manager's commit makes order + event atomic.
        # If outbox fails, the exception propagates and both are rolled back.
        if self._outbox and self._session:
            from app.infrastructure.database.outbox import EventType

            await self._outbox.add_event(
                session=self._session,
                event_type=EventType.ORDER_PLACED,
                aggregate_id=str(order.id),
                aggregate_type="Order",
                payload={
                    "order_id": str(order.id),
                    "symbol": order.symbol,
                    "side": order.side.value if hasattr(order.side, "value") else str(order.side),
                    "quantity": order.quantity,
                    "price": float(order.price) if order.price else None,
                    "order_type": order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
                    "status": order.status.value if hasattr(order.status, "value") else str(order.status),
                    "account_id": str(order.account_id),
                },
                )

        # Persist order to DB (flush only -- session context manager commits both)
        if self._order_repo:
            try:
                await self._order_repo.create(order)
            except Exception as db_err:
                logger.error(
                    "Failed to persist order to DB",
                    order_id=str(order.id),
                    error=str(db_err),
                )
                raise

    async def _check_price(
        self,
        symbol: str,
        price: Decimal,
        side: str,
    ) -> None:
        """Fetch market price and validate deviation."""
        try:
            market_price = await self._fetch_price(symbol)
        except Exception as err:
            logger.warning(
                "Market price fetch failed, skipping deviation check",
                symbol=symbol,
                error=str(err),
            )
            return

        if market_price is None or market_price <= 0:
            logger.warning("Market price unavailable, skipping deviation check", symbol=symbol)
            return

        dev = check_price_deviation(price, market_price, side)
        if not dev.is_valid:
            raise OrderValidationError(
                dev.message,
                context={
                    "error_code": dev.error_code,
                    "requested_price": float(price),
                    "market_price": float(market_price),
                    "deviation_percent": dev.deviation_percent,
                    "max_deviation_percent": 10.0,
                },
            )

    async def _try_broadcast(self, order: Order) -> None:
        """Best-effort WebSocket broadcast -- never raises."""
        if not self._broadcast:
            return
        try:
            await self._broadcast({
                "id": str(order.id),
                "symbol": order.symbol,
                "side": order.side.value if hasattr(order.side, "value") else str(order.side),
                "order_type": order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
                "quantity": order.quantity,
                "filled_quantity": order.filled_quantity or 0,
                "price": float(order.price) if order.price else None,
                "status": order.status.value if hasattr(order.status, "value") else str(order.status),
            })
        except Exception as ws_err:
            logger.warning("WebSocket broadcast failed", error=str(ws_err))
