"""
Order Management Application Service

Handles order CRUD operations: modify, cancel, get, list.
Delegates to ``IOrderRepository`` and ``IAccountRepository`` (DI).

``create_order`` stays in the router for now (uses ``PlaceOrderUseCase``
plus idempotency/circuit-breaker middleware that are router-level concerns).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Awaitable, Callable, List, Optional

from shared.core.exceptions import (
    OrderValidationError,
    RecordNotFoundError,
)
from shared.core.timezone import KST
from shared.core.logger import get_logger

from app.domain.entities.order import Order, OrderSide, OrderStatus, OrderType
from app.domain.entities.trading_order import (
    CANCEL_BROKER_ORDER_TYPE,
    OrderResponseData,
    build_order_response_data,
    is_order_cancellable,
    is_order_modifiable,
)
from app.domain.repositories.order_repository import IOrderRepository

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# Type alias: async function that cancels an order at the broker
BrokerCancelFn = Callable[
    [str, str, str, int, str],  # symbol, broker_order_id, order_branch, qty, order_type
    Awaitable[dict],
]


class OrderManagementService:
    """Application-layer service for order management (modify/cancel/get/list)."""

    def __init__(
        self,
        order_repo: IOrderRepository,
        account_repo,                     # IAccountRepository (duck-typed to avoid circular import)
        broker_cancel_fn: Optional[BrokerCancelFn] = None,
    ) -> None:
        self._order_repo = order_repo
        self._account_repo = account_repo
        self._broker_cancel_fn = broker_cancel_fn

    # -- Modify ---------------------------------------------

    async def modify_order(
        self,
        order_id: str,
        user_id: str,
        modifications: dict,
    ) -> OrderResponseData:
        """Modify a pending order.

        Raises:
            RecordNotFoundError - order missing or not owned
            OrderValidationError - not modifiable or empty update
        """
        order = await self._get_owned_order(order_id, user_id)

        if not is_order_modifiable(order.status):
            raise OrderValidationError(
                f"대기 중인 주문만 수정할 수 있습니다. 현재 상태: {order.status.value}",
            )

        if not modifications:
            raise OrderValidationError(
                "수정할 항목이 없습니다. quantity, price, order_type 중 하나 이상을 지정하세요.",
            )

        # Apply validated fields
        if "quantity" in modifications:
            order.quantity = modifications["quantity"]
        if "price" in modifications:
            order.price = modifications["price"]
        if "order_type" in modifications:
            order.order_type = modifications["order_type"]

        # Adjust reserved cash for BUY orders when price/quantity changed
        if order.side == OrderSide.BUY and (
            "quantity" in modifications or "price" in modifications
        ):
            await self._adjust_reserved_cash_on_modify(order)

        order.updated_at = _now_kst()
        updated = await self._order_repo.update(order)

        logger.info("Order modified", order_id=order_id, updates=list(modifications.keys()))
        return build_order_response_data(updated)

    # -- Cancel ---------------------------------------------

    async def cancel_order(
        self,
        order_id: str,
        user_id: str,
        quantity: Optional[int] = None,
    ) -> str:
        """Cancel a pending/submitted/accepted order.

        Returns a human-readable success message.

        Raises:
            RecordNotFoundError - order missing or not owned
            OrderValidationError - not cancellable
        """
        order = await self._get_owned_order(order_id, user_id)

        if not is_order_cancellable(order.status):
            raise OrderValidationError(
                f"{order.status.value} 상태의 주문은 취소할 수 없습니다",
            )

        # Call broker if possible
        if order.broker_order_id and order.order_branch and self._broker_cancel_fn:
            cancel_qty = quantity if quantity else order.quantity - (order.filled_quantity or 0)
            try:
                await self._broker_cancel_fn(
                    order.symbol,
                    order.broker_order_id,
                    order.order_branch,
                    cancel_qty,
                    CANCEL_BROKER_ORDER_TYPE,
                )
                logger.info("Order cancelled at broker", order_id=order_id)
            except Exception as broker_err:
                logger.error(
                    "Failed to cancel order at broker, proceeding with local cancel",
                    order_id=order_id,
                    error=str(broker_err),
                )

        # Update domain entity
        order.status = OrderStatus.CANCELLED
        order.rejection_reason = "Cancelled by user"
        order.cancelled_at = _now_kst()
        await self._order_repo.update(order)

        # Release reserved cash for BUY orders (prevents cash leak)
        # For PARTIALLY_FILLED orders: release cash proportional to unfilled qty
        if order.side == OrderSide.BUY:
            unfilled_qty = order.quantity - (order.filled_quantity or 0)
            if unfilled_qty > 0:
                from decimal import Decimal as _Decimal

                release_amount: Optional[_Decimal] = None

                if order.reserved_cash_amount:
                    # Proportional release: (unfilled / total) * reserved_amount
                    release_amount = order.reserved_cash_amount * _Decimal(str(unfilled_qty)) / _Decimal(str(order.quantity))
                elif order.price is not None:
                    # Fallback for legacy orders without reserved_cash_amount:
                    # use unit_price * unfilled_qty (best-effort, may miss commission/slip)
                    release_amount = order.price * _Decimal(str(unfilled_qty))

                if release_amount and release_amount > 0:
                    account = await self._account_repo.get_by_id(order.account_id)
                    if account:
                        account.release_reserved_cash(release_amount)
                        await self._account_repo.update(account)
                        logger.info(
                            "Released reserved cash on cancel",
                            order_id=order_id,
                            reserved_amount=str(order.reserved_cash_amount),
                            unfilled_qty=unfilled_qty,
                            total_qty=order.quantity,
                            released_amount=str(release_amount),
                        )

        logger.info("Order cancelled", order_id=order_id)
        return f"주문 {order_id}이(가) 취소되었습니다"

    # -- Get -------------------------------------------------

    async def get_order(
        self,
        order_id: str,
        user_id: str,
    ) -> OrderResponseData:
        """Retrieve a single order by ID.

        Raises RecordNotFoundError if missing or not owned.
        """
        order = await self._get_owned_order(order_id, user_id)
        return build_order_response_data(order)

    # -- List ------------------------------------------------

    async def list_orders(
        self,
        user_id: str,
        symbol: Optional[str] = None,
        status_filter: Optional[str] = None,
        limit: int = 100,
    ) -> List[OrderResponseData]:
        """List orders for the current user with optional filters."""
        accounts = await self._account_repo.list_by_user_id(str(user_id))
        if not accounts:
            return []

        all_orders: List[Order] = []
        for account in accounts:
            orders = await self._order_repo.list_by_account(account.id)

            if symbol:
                orders = [o for o in orders if o.symbol == symbol]

            if status_filter:
                try:
                    target_status = OrderStatus[status_filter.upper()]
                    orders = [o for o in orders if o.status == target_status]
                except KeyError:
                    logger.warning("Invalid order status filter", status=status_filter)
                    continue

            all_orders.extend(orders)

        all_orders.sort(key=lambda o: o.created_at, reverse=True)
        return [build_order_response_data(o) for o in all_orders[:limit]]

    # -- Private helpers ----------------------------------------

    async def _adjust_reserved_cash_on_modify(self, order: Order) -> None:
        """Recalculate and adjust reserved cash when a BUY order's price/quantity changes.

        Uses delta-based adjustment: reserve additional cash if new cost > old,
        or release excess if new cost < old.  Updates ``order.reserved_cash_amount``.
        """
        from decimal import Decimal as _Decimal

        old_reserved = order.reserved_cash_amount
        if old_reserved is None or order.price is None:
            # Legacy order or MARKET without price -- cannot adjust safely.
            # At minimum, set reserved_cash_amount if price is available.
            if order.price is not None:
                from shared.core.config import settings

                base_cost = order.price * _Decimal(str(order.quantity))
                commission = base_cost * _Decimal(str(settings.strategy_commission_rate))
                slippage = (
                    base_cost * _Decimal(str(settings.strategy_slippage))
                    if order.order_type == OrderType.MARKET
                    else _Decimal("0")
                )
                order.reserved_cash_amount = base_cost + commission + slippage
            return

        from shared.core.config import settings

        # Calculate new required funds (same formula as PlaceOrderUseCase)
        base_cost = order.price * _Decimal(str(order.quantity))
        commission_rate = _Decimal(str(settings.strategy_commission_rate))
        commission = base_cost * commission_rate
        slippage = (
            base_cost * _Decimal(str(settings.strategy_slippage))
            if order.order_type == OrderType.MARKET
            else _Decimal("0")
        )
        new_required = base_cost + commission + slippage

        delta = new_required - old_reserved
        if delta == _Decimal("0"):
            return

        account = await self._account_repo.get_by_id(order.account_id)
        if not account:
            return

        if delta > _Decimal("0"):
            # Need more cash -- validate sufficiency
            if delta > account.available_cash:
                raise OrderValidationError(
                    f"수정된 주문에 필요한 추가 자금이 부족합니다. "
                    f"추가 필요: {delta}, 가용: {account.available_cash}",
                )
            account.reserve_cash(delta)
        else:
            # Release excess (delta is negative, so negate)
            account.release_reserved_cash(-delta)

        order.reserved_cash_amount = new_required
        await self._account_repo.update(account)
        logger.info(
            "Adjusted reserved cash on order modify",
            order_id=str(order.id),
            old_reserved=str(old_reserved),
            new_reserved=str(new_required),
            delta=str(delta),
        )

    async def _get_owned_order(self, order_id: str, user_id: str) -> Order:
        """Fetch order and verify ownership.  Raises RecordNotFoundError."""
        order = await self._order_repo.get_by_id(order_id)
        if not order:
            raise RecordNotFoundError("order", order_id)

        account = await self._account_repo.get_by_id(order.account_id)
        if not account or str(account.user_id) != str(user_id):
            # Do NOT reveal the order exists to unauthorized users
            raise RecordNotFoundError("order", order_id)

        return order


# ======================================================================
# KIS Broker Cancel Function Factory
# ======================================================================

def create_kis_broker_cancel_fn() -> BrokerCancelFn:
    """Return an async callable matching ``BrokerCancelFn`` that
    forwards cancel requests to KIS ``order_rvsecncl``.
    """
    import asyncio

    async def _cancel(
        symbol: str,
        broker_order_id: str,
        order_branch: str,
        qty: int,
        order_type: str,
    ) -> dict:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        result = await asyncio.to_thread(
            dsf.order_rvsecncl,
            ord_dvsn="00",
            rvse_cncl_dvsn_cd="02",  # 02 = cancel
            orgn_odno=broker_order_id,
            pdno=symbol,
            qty=str(qty),
            unpr="0",
        )
        ka.smart_sleep()
        return {"result": result, "status": "cancelled"}

    return _cancel
