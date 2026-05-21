"""
Unit Tests -- Order Management Service

Tests: modify_order, cancel_order, get_order, list_orders,
       ownership validation, status validation, broker cancel
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional
from uuid import UUID, uuid4

import pytest

from app.domain.entities.account import Account
from app.domain.entities.order import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from shared.core.timezone import KST
from app.domain.entities.trading_order import OrderResponseData
from app.application.services.order_management_service import (
    OrderManagementService,
)
from shared.core.exceptions import OrderValidationError, RecordNotFoundError


# -- Fake Repositories ------------------------------------------

class FakeOrderRepo:
    """In-memory order repository."""

    def __init__(self, orders: List[Order] | None = None):
        self._store: Dict[str, Order] = {}
        for o in (orders or []):
            self._store[str(o.id)] = o
        self.update_calls: List[Order] = []

    async def get_by_id(self, order_id) -> Optional[Order]:
        return self._store.get(str(order_id))

    async def update(self, order: Order) -> Order:
        self._store[str(order.id)] = order
        self.update_calls.append(order)
        return order

    async def list_by_account(self, account_id) -> List[Order]:
        return [o for o in self._store.values() if str(o.account_id) == str(account_id)]


class FakeAccountRepo:
    """In-memory account repository (duck-typed)."""

    def __init__(self, accounts: List[Account] | None = None):
        self._store: Dict[str, Account] = {}
        for a in (accounts or []):
            self._store[str(a.id)] = a
        self.update_calls: List[Account] = []

    async def get_by_id(self, account_id) -> Optional[Account]:
        return self._store.get(str(account_id))

    async def update(self, account: Account) -> Account:
        self._store[str(account.id)] = account
        self.update_calls.append(account)
        return account

    async def list_by_user_id(self, user_id: str) -> List[Account]:
        return [a for a in self._store.values() if str(a.user_id) == str(user_id)]


# -- Helpers ----------------------------------------------------

_ACCOUNT_ID = uuid4()
_USER_ID = 42
_OTHER_USER_ID = 99


def _account(**overrides) -> Account:
    defaults = dict(
        id=_ACCOUNT_ID,
        account_number="1234-56",
        user_id=_USER_ID,
    )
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
        broker_order_id="BRK-001",
        order_branch="ORD-BRANCH",
        rejection_reason=None,
        strategy_id=None,
        average_fill_price=None,
        created_at=datetime(2025, 1, 1, tzinfo=KST),
        updated_at=datetime(2025, 1, 1, tzinfo=KST),
    )
    defaults.update(overrides)
    return Order(**defaults)


def _svc(
    orders=None,
    accounts=None,
    broker_cancel_fn=None,
) -> OrderManagementService:
    accts = accounts or [_account()]
    return OrderManagementService(
        order_repo=FakeOrderRepo(orders or []),
        account_repo=FakeAccountRepo(accts),
        broker_cancel_fn=broker_cancel_fn,
    )


# ===============================================================
# get_order
# ===============================================================

class TestGetOrder:
    async def test_happy_path(self):
        order = _order()
        svc = _svc(orders=[order])
        result = await svc.get_order(str(order.id), str(_USER_ID))
        assert isinstance(result, OrderResponseData)
        assert result.symbol == "005930"
        assert result.side == "BUY"

    async def test_not_found(self):
        svc = _svc()
        with pytest.raises(RecordNotFoundError):
            await svc.get_order(str(uuid4()), str(_USER_ID))

    async def test_wrong_user(self):
        order = _order()
        svc = _svc(orders=[order])
        with pytest.raises(RecordNotFoundError):
            await svc.get_order(str(order.id), str(_OTHER_USER_ID))


# ===============================================================
# list_orders
# ===============================================================

class TestListOrders:
    async def test_empty_accounts(self):
        svc = _svc(accounts=[])
        result = await svc.list_orders(str(_USER_ID))
        assert result == []

    async def test_returns_all_user_orders(self):
        o1 = _order(created_at=datetime(2025, 1, 2, tzinfo=KST))
        o2 = _order(created_at=datetime(2025, 1, 1, tzinfo=KST))
        svc = _svc(orders=[o1, o2])
        result = await svc.list_orders(str(_USER_ID))
        assert len(result) == 2
        # Sorted by created_at descending
        assert result[0].created_at > result[1].created_at

    async def test_filter_by_symbol(self):
        o1 = _order(symbol="005930")
        o2 = _order(symbol="000660")
        svc = _svc(orders=[o1, o2])
        result = await svc.list_orders(str(_USER_ID), symbol="005930")
        assert len(result) == 1
        assert result[0].symbol == "005930"

    async def test_filter_by_status(self):
        o1 = _order(status=OrderStatus.PENDING)
        o2 = _order(status=OrderStatus.FILLED)
        svc = _svc(orders=[o1, o2])
        result = await svc.list_orders(str(_USER_ID), status_filter="PENDING")
        assert len(result) == 1
        assert result[0].status == "PENDING"

    async def test_limit(self):
        orders = [
            _order(created_at=datetime(2025, 1, i + 1, tzinfo=KST))
            for i in range(5)
        ]
        svc = _svc(orders=orders)
        result = await svc.list_orders(str(_USER_ID), limit=2)
        assert len(result) == 2

    async def test_invalid_status_filter_skips(self):
        o = _order(status=OrderStatus.PENDING)
        svc = _svc(orders=[o])
        result = await svc.list_orders(str(_USER_ID), status_filter="INVALID_STATUS")
        assert result == []


# ===============================================================
# modify_order
# ===============================================================

class TestModifyOrder:
    async def test_modify_quantity(self):
        order = _order()
        svc = _svc(orders=[order])
        result = await svc.modify_order(str(order.id), str(_USER_ID), {"quantity": 20})
        assert result.quantity == 20

    async def test_modify_price(self):
        order = _order()
        svc = _svc(orders=[order])
        result = await svc.modify_order(str(order.id), str(_USER_ID), {"price": Decimal("75000")})
        assert result.price == Decimal("75000")

    async def test_not_modifiable_status(self):
        order = _order(status=OrderStatus.FILLED)
        svc = _svc(orders=[order])
        with pytest.raises(OrderValidationError):
            await svc.modify_order(str(order.id), str(_USER_ID), {"quantity": 5})

    async def test_empty_modifications(self):
        order = _order()
        svc = _svc(orders=[order])
        with pytest.raises(OrderValidationError):
            await svc.modify_order(str(order.id), str(_USER_ID), {})

    async def test_wrong_user(self):
        order = _order()
        svc = _svc(orders=[order])
        with pytest.raises(RecordNotFoundError):
            await svc.modify_order(str(order.id), str(_OTHER_USER_ID), {"quantity": 5})

    async def test_calls_repo_update(self):
        order = _order()
        fake_repo = FakeOrderRepo([order])
        acct_repo = FakeAccountRepo([_account()])
        svc = OrderManagementService(fake_repo, acct_repo)
        await svc.modify_order(str(order.id), str(_USER_ID), {"quantity": 15})
        assert len(fake_repo.update_calls) == 1


# ===============================================================
# modify_order -- Cash Adjustment (Cycle 06 / AP-32)
# ===============================================================


class TestModifyOrderCashAdjustment:
    """BUY 주문 수정 시 Account reserved_cash + Order reserved_cash_amount 재조정 검증.

    Cycle 06 fix: modify_order()가 price/quantity 변경 시 예약 현금을 조정하지 않아
    이중 지출(가격↑) 또는 영구 현금 잠금(가격↓) 발생.
    """

    async def test_price_increase_reserves_more_cash(self):
        """가격 인상(70K->80K) -> 추가 현금 예약, reserved_cash_amount 갱신."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("5000000"),  # 5M available
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            reserved_cash_amount=Decimal("700000"),  # 70K * 10
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        result = await svc.modify_order(str(order.id), str(_USER_ID), {"price": Decimal("80000")})

        # new_base = 80000 * 10 = 800,000 (+ commission ≈ small delta)
        # old_reserved = 700,000
        # delta > 0 -> account should have less available_cash
        assert acct.available_cash < Decimal("5000000")
        assert order.reserved_cash_amount is not None
        assert order.reserved_cash_amount > Decimal("700000")
        assert len(acct_repo.update_calls) == 1

    async def test_price_decrease_releases_excess(self):
        """가격 인하(70K->50K) -> 잉여 현금 반환."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("3000000"),
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            reserved_cash_amount=Decimal("700000"),
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.modify_order(str(order.id), str(_USER_ID), {"price": Decimal("50000")})

        # new_base = 50000 * 10 = 500,000 -> delta < 0 -> release ~200,000
        assert acct.available_cash > Decimal("3000000")
        assert order.reserved_cash_amount is not None
        assert order.reserved_cash_amount < Decimal("700000")
        assert len(acct_repo.update_calls) == 1

    async def test_quantity_increase_reserves_more(self):
        """수량 증가(10->20) -> 추가 현금 예약."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("5000000"),
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            reserved_cash_amount=Decimal("700000"),
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.modify_order(str(order.id), str(_USER_ID), {"quantity": 20})

        # 70000 * 20 = 1,400,000 -> delta ≈ 700K -> available decreases
        assert acct.available_cash < Decimal("5000000")
        assert order.reserved_cash_amount is not None
        assert order.reserved_cash_amount > Decimal("700000")

    async def test_insufficient_funds_raises_error(self):
        """수정 후 필요 자금 > 가용 현금 -> OrderValidationError."""
        acct = _account(
            cash_balance=Decimal("1000000"),
            available_cash=Decimal("100000"),  # very little available
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            reserved_cash_amount=Decimal("700000"),
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        with pytest.raises(OrderValidationError, match="자금이 부족"):
            await svc.modify_order(str(order.id), str(_USER_ID), {"price": Decimal("200000")})

        # Account should NOT be modified on failure
        assert acct.available_cash == Decimal("100000")
        assert len(acct_repo.update_calls) == 0

    async def test_sell_order_no_cash_adjustment(self):
        """SELL 주문 수정 시에는 현금 조정하지 않음."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("10000000"),
        )
        order = _order(
            side=OrderSide.SELL,
            quantity=10,
            price=Decimal("70000"),
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.modify_order(str(order.id), str(_USER_ID), {"price": Decimal("80000")})

        # No cash adjustment for SELL orders
        assert acct.available_cash == Decimal("10000000")
        assert len(acct_repo.update_calls) == 0

    async def test_modify_order_type_only_no_cash_change(self):
        """order_type만 변경 시에는 price/quantity 미변경 -> 현금 조정 없음."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("5000000"),
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            reserved_cash_amount=Decimal("700000"),
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.modify_order(str(order.id), str(_USER_ID), {"order_type": OrderType.MARKET})

        # order_type change alone doesn't trigger cash adjustment
        assert acct.available_cash == Decimal("5000000")
        assert len(acct_repo.update_calls) == 0

    async def test_cancel_after_modify_uses_updated_reserved(self):
        """수정 후 취소 시 -> 갱신된 reserved_cash_amount 기준으로 릴리스.

        Scenario: 70K*10=700K 예약 -> 80K로 수정 -> reserved ~800K+으로 갱신 -> 취소 -> 800K+ 릴리스
        """
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("5000000"),
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            reserved_cash_amount=Decimal("700000"),
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        order_repo = FakeOrderRepo([order])
        svc = OrderManagementService(order_repo, acct_repo)

        # Step 1: Modify price upward
        await svc.modify_order(str(order.id), str(_USER_ID), {"price": Decimal("80000")})
        available_after_modify = acct.available_cash
        reserved_after_modify = order.reserved_cash_amount

        # Step 2: Cancel order -- should release the UPDATED reserved amount
        await svc.cancel_order(str(order.id), str(_USER_ID))
        assert acct.available_cash == available_after_modify + reserved_after_modify


# ===============================================================
# cancel_order
# ===============================================================

class TestCancelOrder:
    async def test_cancel_pending(self):
        order = _order(status=OrderStatus.PENDING)
        svc = _svc(orders=[order])
        msg = await svc.cancel_order(str(order.id), str(_USER_ID))
        assert "취소" in msg
        assert str(order.id) in msg

    async def test_cancel_accepted(self):
        order = _order(status=OrderStatus.ACCEPTED)
        svc = _svc(orders=[order])
        msg = await svc.cancel_order(str(order.id), str(_USER_ID))
        assert isinstance(msg, str)

    async def test_cancel_filled_raises(self):
        order = _order(status=OrderStatus.FILLED)
        svc = _svc(orders=[order])
        with pytest.raises(OrderValidationError):
            await svc.cancel_order(str(order.id), str(_USER_ID))

    async def test_cancel_already_cancelled(self):
        order = _order(status=OrderStatus.CANCELLED)
        svc = _svc(orders=[order])
        with pytest.raises(OrderValidationError):
            await svc.cancel_order(str(order.id), str(_USER_ID))

    async def test_wrong_user(self):
        order = _order(status=OrderStatus.PENDING)
        svc = _svc(orders=[order])
        with pytest.raises(RecordNotFoundError):
            await svc.cancel_order(str(order.id), str(_OTHER_USER_ID))

    async def test_broker_cancel_called(self):
        calls = []

        async def fake_broker(*args):
            calls.append(args)
            return {}

        order = _order(
            status=OrderStatus.SUBMITTED,
            broker_order_id="BRK-001",
            order_branch="BRANCH-01",
        )
        svc = _svc(orders=[order], broker_cancel_fn=fake_broker)
        await svc.cancel_order(str(order.id), str(_USER_ID))
        assert len(calls) == 1
        assert calls[0][0] == "005930"  # symbol
        assert calls[0][1] == "BRK-001"  # broker_order_id

    async def test_broker_failure_still_cancels(self):
        """Even if broker fails, local cancel proceeds."""

        async def failing_broker(*args):
            raise RuntimeError("broker down")

        order = _order(
            status=OrderStatus.SUBMITTED,
            broker_order_id="BRK-001",
            order_branch="BRANCH-01",
        )
        svc = _svc(orders=[order], broker_cancel_fn=failing_broker)
        msg = await svc.cancel_order(str(order.id), str(_USER_ID))
        assert "취소" in msg

    async def test_no_broker_cancel_when_no_broker_id(self):
        calls = []

        async def fake_broker(*args):
            calls.append(args)
            return {}

        order = _order(status=OrderStatus.PENDING, broker_order_id=None)
        svc = _svc(orders=[order], broker_cancel_fn=fake_broker)
        await svc.cancel_order(str(order.id), str(_USER_ID))
        assert len(calls) == 0

    async def test_updates_status_to_cancelled(self):
        order = _order(status=OrderStatus.PENDING)
        fake_repo = FakeOrderRepo([order])
        acct_repo = FakeAccountRepo([_account()])
        svc = OrderManagementService(fake_repo, acct_repo)
        await svc.cancel_order(str(order.id), str(_USER_ID))
        assert fake_repo.update_calls[0].status == OrderStatus.CANCELLED

    async def test_custom_cancel_quantity(self):
        calls = []

        async def fake_broker(*args):
            calls.append(args)
            return {}

        order = _order(
            status=OrderStatus.SUBMITTED,
            quantity=100,
            filled_quantity=30,
            broker_order_id="BRK-001",
            order_branch="BRANCH-01",
        )
        svc = _svc(orders=[order], broker_cancel_fn=fake_broker)
        await svc.cancel_order(str(order.id), str(_USER_ID), quantity=50)
        assert calls[0][3] == 50  # custom quantity passed to broker


# -- Cancel Cash Release (Cycle 79) ----------------------------


class TestCancelOrderCashRelease:
    """BUY 주문 취소 시 예약된 현금(available_cash)이 반환되는지 검증.

    이전 코드에서는 cancel 시 available_cash를 복구하지 않아
    취소할수록 사용 가능 잔고가 줄어드는 '현금 누수' 버그가 있었음.
    """

    async def test_buy_cancel_releases_cash(self):
        """LIMIT BUY 취소 -> available_cash 복구."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("3000000"),  # 7M reserved by existing orders
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            filled_quantity=0,
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # 70000 * 10 = 700000 released
        assert acct.available_cash == Decimal("3700000")
        assert len(acct_repo.update_calls) == 1

    async def test_partial_fill_releases_unfilled_portion(self):
        """부분 체결된 BUY 취소 -> 미체결분만 릴리스 (비례 계산).
        
        10주 예약: 700,000
        4주 체결 -> 6주 미체결
        릴리스: 700,000 * 6/10 = 420,000
        """
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("5000000"),
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),
            filled_quantity=4,  # 4 filled, 6 unfilled
            status=OrderStatus.PARTIALLY_FILLED,  # Now cancellable
            reserved_cash_amount=Decimal("700000"),  # Base: 10 * 70000
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # Proportional: 700000 * (6 unfilled / 10 total) = 420000
        assert acct.available_cash == Decimal("5420000")


    async def test_sell_cancel_no_cash_release(self):
        """SELL 주문 취소 시에는 현금을 릴리스하지 않음."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("10000000"),
        )
        order = _order(
            side=OrderSide.SELL,
            quantity=10,
            price=Decimal("70000"),
            filled_quantity=0,
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # No change -- SELL doesn't reserve cash
        assert acct.available_cash == Decimal("10000000")
        assert len(acct_repo.update_calls) == 0

    async def test_release_capped_at_cash_balance(self):
        """릴리스 후 available_cash가 cash_balance를 초과하지 않음."""
        acct = _account(
            cash_balance=Decimal("1000000"),
            available_cash=Decimal("900000"),  # only 100K reserved
        )
        order = _order(
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("70000"),  # would release 700K
            filled_quantity=0,
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # Capped at cash_balance
        assert acct.available_cash == Decimal("1000000")

    async def test_market_buy_no_price_skips_release(self):
        """MARKET BUY(price=None) 취소 시 가격 정보 부족 -> 릴리스 스킵 (방어 코드)."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("5000000"),
        )
        order = _order(
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=10,
            price=None,  # MARKET order has no price
            average_fill_price=None,  # never filled
            filled_quantity=0,
            status=OrderStatus.PENDING,
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # Unchanged -- can't compute release amount
        assert acct.available_cash == Decimal("5000000")
        assert len(acct_repo.update_calls) == 0

    async def test_market_buy_with_estimated_price_releases_cash(self):
        """MARKET BUY with estimated price (set by PlaceOrderUseCase) -> 취소 시 현금 릴리스."""
        acct = _account(
            cash_balance=Decimal("10000000"),
            available_cash=Decimal("5000000"),
        )
        order = _order(
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=10,
            price=Decimal("70000"),  # estimated market price set at order time
            average_fill_price=None,  # never filled
            filled_quantity=0,
            status=OrderStatus.SUBMITTED,
            reserved_cash_amount=Decimal("700000"),  # Base cost (10 * 70000)
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # 700000 released (10/10 unfilled)
        assert acct.available_cash == Decimal("5700000")
        assert len(acct_repo.update_calls) == 1

    async def test_cancel_uses_reserved_cash_amount_not_recalculated_price(self):
        """AP-29: MARKET BUY cancel 시 stored reserved_cash_amount(기본비용+수수료+슬립) 사용.
        
        PlaceOrderUseCase에서 account.reserve_cash(required_funds) 호출 시:
        - required_funds = base_cost + commission + slippage
        예: 70000*10 + commission(0.3%) + slippage(0.3%) = 700000 + 4200 = 704200
        
        구 코드에서는 cancel 시 unit_price*unfilled_qty = 700000 만 계산(수수료+슬립 누수)
        새 코드에서는 order.reserved_cash_amount = 704200 을 정확히 릴리스
        """
        # Account: 1M total, 200K available (800K reserved)
        acct = _account(
            cash_balance=Decimal("1000000"),
            available_cash=Decimal("200000"),
        )
        # Order with reserved_cash_amount that includes commission+slippage
        # Base: 70000*10=700000 + commission 2100 + slippage 2100 = 704200
        order = _order(
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=10,
            price=Decimal("70000"),  # estimated price
            filled_quantity=0,
            status=OrderStatus.SUBMITTED,
            reserved_cash_amount=Decimal("704200"),  # Exact amount including fees
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # Must release EXACTLY 704200 (not 700000), including commission+slippage
        expected = Decimal("200000") + Decimal("704200")
        assert acct.available_cash == expected
        assert len(acct_repo.update_calls) == 1

    async def test_partial_fill_with_fees_releases_proportional_amount(self):
        """AP-30: PARTIALLY_FILLED 취소 시 (수수료+슬립 포함) 비례 릴리스.
        
        Scenario: 10주 BUY MARKET @ 70,000
        - Reserved: 704,200 (700K base + 2.1K commission + 2.1K slippage)
        - Filled: 6주 @ 70,100 (partially filled from market)
        - Unfilled: 4주
        - Expected release: 704,200 * (4/10) = 281,680 (not just 4*70000=280,000)
        
        This test validates Cycle 04 fix: proportional release with full fee inclusion.
        """
        acct = _account(
            cash_balance=Decimal("1000000"),
            available_cash=Decimal("300000"),
        )
        order = _order(
            side=OrderSide.BUY,
            order_type=OrderType.MARKET,
            quantity=10,
            price=Decimal("70000"),  # estimated price
            filled_quantity=6,  # 6 out of 10 filled
            status=OrderStatus.PARTIALLY_FILLED,
            reserved_cash_amount=Decimal("704200"),  # Full reservation (10 shares worth)
        )
        acct_repo = FakeAccountRepo([acct])
        svc = OrderManagementService(
            order_repo=FakeOrderRepo([order]),
            account_repo=acct_repo,
        )
        await svc.cancel_order(str(order.id), str(_USER_ID))

        # Proportional: 704200 * (4 unfilled / 10 total) = 281,680
        unfilled = 10 - 6  # 4 shares unfilled
        expected_release = Decimal("704200") * Decimal(str(unfilled)) / Decimal("10")
        expected_available = Decimal("300000") + expected_release
        assert acct.available_cash == expected_available
        assert len(acct_repo.update_calls) == 1
