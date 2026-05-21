"""
Trading Order Domain -- Constants, VOs, and Pure Functions

Extracted from ``backend/app/api/routers/trading.py`` to eliminate duplication
and move business rules out of the router layer.

Constants:
  - MODIFIABLE_STATUSES / CANCELLABLE_STATUSES
  - MAX_PRICE_DEVIATION_PERCENT

Value Objects:
  - PriceDeviationCheck
  - OrderResponseData
  - CircuitBreakerCheck

Pure Functions:
  - is_order_modifiable / is_order_cancellable
  - check_price_deviation
  - build_order_response_data
  - find_open_circuit_breaker
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from app.domain.entities.order import Order, OrderSide, OrderStatus


# -- Constants --------------------------------------------------

MODIFIABLE_STATUSES: frozenset[OrderStatus] = frozenset({
    OrderStatus.PENDING,
    OrderStatus.SUBMITTED,
})

CANCELLABLE_STATUSES: frozenset[OrderStatus] = frozenset({
    OrderStatus.PENDING,
    OrderStatus.SUBMITTED,
    OrderStatus.ACCEPTED,
    OrderStatus.PARTIALLY_FILLED,  # Traders must be able to cancel unfilled remainder
})

MAX_PRICE_DEVIATION_PERCENT: Decimal = Decimal("10.0")

CANCEL_BROKER_ORDER_TYPE: str = "00"


# -- Value Objects ----------------------------------------------

@dataclass(frozen=True)
class PriceDeviationCheck:
    """Result of a price deviation validation."""
    is_valid: bool
    deviation_percent: float
    error_code: str          # "", "PRICE_TOO_HIGH", "PRICE_TOO_LOW"
    message: str             # empty when valid


@dataclass(frozen=True)
class OrderResponseData:
    """Presentation-ready snapshot of an Order (eliminates 4× copy-paste)."""
    id: str
    account_id: str
    symbol: str
    side: str
    order_type: str
    quantity: int
    filled_quantity: int
    price: Optional[Decimal]
    average_fill_price: Optional[Decimal]
    status: str
    broker_order_id: Optional[str]
    rejection_reason: Optional[str]
    strategy_id: Optional[str]
    created_at: Optional[datetime]
    updated_at: Optional[datetime]
    stop_loss: Optional[Decimal] = None
    take_profit: Optional[Decimal] = None


# -- Pure Functions ---------------------------------------------

def is_order_modifiable(status: OrderStatus) -> bool:
    """Can the order be modified?"""
    return status in MODIFIABLE_STATUSES


def is_order_cancellable(status: OrderStatus) -> bool:
    """Can the order be cancelled?"""
    return status in CANCELLABLE_STATUSES


def check_price_deviation(
    requested_price: Decimal,
    market_price: Decimal,
    side: str,
    max_deviation: Decimal = MAX_PRICE_DEVIATION_PERCENT,
) -> PriceDeviationCheck:
    """Validate that *requested_price* is within *max_deviation* % of *market_price*.

    Returns a :class:`PriceDeviationCheck` with ``is_valid=True`` when the
    deviation is acceptable.  For BUY orders, the price must not be *above*
    the market by more than the threshold.  For SELL orders, it must not be
    *below* the market by more than the threshold.
    """
    if market_price <= 0:
        return PriceDeviationCheck(
            is_valid=True, deviation_percent=0.0,
            error_code="", message="",
        )

    deviation = (requested_price - market_price) / market_price * 100
    deviation_float = float(deviation)

    if side == "BUY" and deviation > max_deviation:
        return PriceDeviationCheck(
            is_valid=False,
            deviation_percent=round(deviation_float, 2),
            error_code="PRICE_TOO_HIGH",
            message=(
                f"주문 가격 {requested_price}이(가) 현재 시장가 {market_price}보다 "
                f"{deviation_float:.2f}% 높습니다. 최대 허용 편차는 {max_deviation}%입니다."
            ),
        )

    if side == "SELL" and deviation < 0 and abs(deviation) > max_deviation:
        return PriceDeviationCheck(
            is_valid=False,
            deviation_percent=round(abs(deviation_float), 2),
            error_code="PRICE_TOO_LOW",
            message=(
                f"주문 가격 {requested_price}이(가) 현재 시장가 {market_price}보다 "
                f"{abs(deviation_float):.2f}% 낮습니다. 최대 허용 편차는 {max_deviation}%입니다."
            ),
        )

    return PriceDeviationCheck(
        is_valid=True, deviation_percent=round(deviation_float, 2),
        error_code="", message="",
    )


def build_order_response_data(order: Order) -> OrderResponseData:
    """Convert a domain :class:`Order` to a presentation VO.

    Eliminates the 4× duplicated ``OrderResponse(...)`` construction in the
    router by centralising field extraction in a single place.
    """
    return OrderResponseData(
        id=str(order.id) if order.id else "",
        account_id=str(order.account_id) if order.account_id else "",
        symbol=order.symbol,
        side=order.side.value if isinstance(order.side, OrderSide) else str(order.side),
        order_type=order.order_type.value if hasattr(order.order_type, "value") else str(order.order_type),
        quantity=order.quantity,
        filled_quantity=order.filled_quantity or 0,
        price=order.price,
        average_fill_price=order.average_fill_price,
        status=order.status.value if isinstance(order.status, OrderStatus) else str(order.status),
        broker_order_id=order.broker_order_id,
        rejection_reason=order.rejection_reason,
        strategy_id=str(order.strategy_id) if order.strategy_id else None,
        created_at=order.created_at,
        updated_at=order.updated_at,
        stop_loss=getattr(order, "stop_loss", None),
        take_profit=getattr(order, "take_profit", None),
    )


# -- Circuit Breaker VO -----------------------------------------

@dataclass(frozen=True)
class CircuitBreakerCheck:
    """Snapshot of a single circuit breaker status, returned by the pure selector."""
    service_name: str
    is_open: bool
    failure_count: int
    state: str          # e.g. "OPEN", "CLOSED", "HALF_OPEN"


def find_open_circuit_breaker(
    checks: List[CircuitBreakerCheck],
) -> Optional[CircuitBreakerCheck]:
    """Return the first open breaker, or *None* if all breakers are healthy.

    This is a pure selector -- callers build ``CircuitBreakerCheck`` VOs from
    whatever resilience library they use.
    """
    for cb in checks:
        if cb.is_open:
            return cb
    return None
