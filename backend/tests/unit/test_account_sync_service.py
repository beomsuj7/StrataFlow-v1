"""
Unit tests for ``backend.app.application.services.account_sync.AccountSyncService``

All infrastructure dependencies are faked via simple in-memory implementations.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID, uuid4

import pytest

from app.domain.entities.account import Account
from app.domain.entities.position import Position
from app.domain.entities.account_sync_data import (
    ExternalPosition,
    SyncResult,
)
from app.application.services.account_sync import AccountSyncService


# ------------------------------------------------------------------
# Fakes
# ------------------------------------------------------------------

class FakeAccountRepo:
    """In-memory fake implementing IAccountRepository contract."""

    def __init__(self, accounts: Optional[List[Account]] = None):
        self._accounts = {a.account_number: a for a in (accounts or [])}

    async def get_by_account_number(self, account_number: str) -> Optional[Account]:
        return self._accounts.get(account_number)

    async def update(self, account: Account) -> Account:
        self._accounts[account.account_number] = account
        return account

    # unused stubs
    async def create(self, account): return account
    async def get_by_id(self, account_id): return None
    async def list_all(self, skip=0, limit=100): return []
    async def list_active(self, skip=0, limit=100): return []
    async def delete(self, account_id): return False


class FakePositionRepo:
    """In-memory fake implementing IPositionRepository contract."""

    def __init__(self, positions: Optional[List[Position]] = None):
        self._positions = list(positions or [])

    async def list_by_account(
        self, account_id: UUID, include_closed: bool = False, skip: int = 0, limit: int = 100
    ) -> List[Position]:
        return [
            p for p in self._positions
            if p.account_id == account_id and (include_closed or p.closed_at is None)
        ]

    async def update(self, position: Position) -> Position:
        for i, p in enumerate(self._positions):
            if p.id == position.id:
                self._positions[i] = position
                break
        return position

    # unused stubs
    async def create(self, position): return position
    async def get_by_id(self, position_id): return None
    async def get_by_account_and_symbol(self, account_id, symbol): return None
    async def list_open_positions(self, account_id=None, skip=0, limit=100): return []
    async def delete(self, position_id): return False


def _make_account(
    account_number: str = "50123456-01",
    cash_balance: Decimal = Decimal("10000000"),
) -> Account:
    return Account(
        account_number=account_number,
        cash_balance=cash_balance,
        available_cash=cash_balance,
        initial_balance=cash_balance,
    )


def _make_position(
    account_id: UUID,
    symbol: str = "005930",
    quantity: int = 10,
) -> Position:
    return Position(
        account_id=account_id,
        symbol=symbol,
        quantity=quantity,
        average_price=Decimal("50000"),
        current_price=Decimal("55000"),
    )


def _build_service(
    accounts=None,
    positions=None,
    balance: Decimal = Decimal("10000000"),
    external_positions=None,
    fetch_balance_raises=None,
    fetch_positions_raises=None,
):
    account_repo = FakeAccountRepo(accounts or [])
    position_repo = FakePositionRepo(positions or [])

    async def fetch_balance() -> Decimal:
        if fetch_balance_raises:
            raise fetch_balance_raises
        return balance

    async def fetch_positions() -> List[ExternalPosition]:
        if fetch_positions_raises:
            raise fetch_positions_raises
        return external_positions or []

    svc = AccountSyncService(
        account_repo=account_repo,
        position_repo=position_repo,
        fetch_balance_fn=fetch_balance,
        fetch_positions_fn=fetch_positions,
    )
    return svc, account_repo, position_repo


# ------------------------------------------------------------------
# Account Not Found
# ------------------------------------------------------------------
class TestAccountNotFound:
    @pytest.mark.asyncio
    async def test_returns_failure_when_account_missing(self):
        svc, _, _ = _build_service()
        result = await svc.sync_account("NONEXISTENT")
        assert result.success is False
        assert any("not found" in e for e in result.errors)

    @pytest.mark.asyncio
    async def test_balance_not_updated_on_missing_account(self):
        svc, _, _ = _build_service()
        result = await svc.sync_account("NONEXISTENT")
        assert result.balance_updated is False


# ------------------------------------------------------------------
# Balance Sync
# ------------------------------------------------------------------
class TestBalanceSync:
    @pytest.mark.asyncio
    async def test_balance_updated_when_difference_above_threshold(self):
        acct = _make_account(cash_balance=Decimal("10000000"))
        svc, repo, _ = _build_service(
            accounts=[acct], balance=Decimal("10500000")
        )
        result = await svc.sync_account(acct.account_number)
        assert result.success is True
        assert result.balance_updated is True
        assert result.balance_diff is not None
        assert result.balance_diff.difference == Decimal("500000")

    @pytest.mark.asyncio
    async def test_balance_not_updated_when_difference_below_threshold(self):
        acct = _make_account(cash_balance=Decimal("10000000"))
        svc, repo, _ = _build_service(
            accounts=[acct], balance=Decimal("10000000.005")
        )
        result = await svc.sync_account(acct.account_number)
        assert result.success is True
        assert result.balance_updated is False

    @pytest.mark.asyncio
    async def test_account_entity_updated_in_repo(self):
        acct = _make_account(cash_balance=Decimal("10000000"))
        # No reserved cash -> available_cash should equal new balance
        svc, repo, _ = _build_service(
            accounts=[acct], balance=Decimal("15000000")
        )
        await svc.sync_account(acct.account_number)
        updated = await repo.get_by_account_number(acct.account_number)
        assert updated.cash_balance == Decimal("15000000")
        assert updated.available_cash == Decimal("15000000")

    @pytest.mark.asyncio
    async def test_zero_previous_balance(self):
        acct = _make_account(cash_balance=Decimal("0"))
        svc, _, _ = _build_service(
            accounts=[acct], balance=Decimal("1000")
        )
        result = await svc.sync_account(acct.account_number)
        assert result.balance_updated is True
        assert result.balance_diff.difference_pct == Decimal("0")


# ------------------------------------------------------------------
# Position Sync
# ------------------------------------------------------------------
class TestPositionSync:
    @pytest.mark.asyncio
    async def test_positions_synced_when_matching(self):
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        ext = [ExternalPosition(symbol="005930", quantity=10, average_price=Decimal("50000"), current_price=Decimal("55000"))]
        svc, _, _ = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        result = await svc.sync_account(acct.account_number)
        assert result.positions_synced == 1
        assert result.positions_updated == 0

    @pytest.mark.asyncio
    async def test_position_quantity_updated(self):
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        ext = [ExternalPosition(symbol="005930", quantity=15, average_price=Decimal("50000"), current_price=Decimal("55000"))]
        svc, _, p_repo = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        result = await svc.sync_account(acct.account_number)
        assert result.positions_updated == 1
        # Verify the position was actually updated in the repo
        updated = await p_repo.list_by_account(acct.id)
        assert updated[0].quantity == 15

    @pytest.mark.asyncio
    async def test_position_closed_externally(self):
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        ext = [ExternalPosition(symbol="005930", quantity=0, average_price=Decimal("0"), current_price=Decimal("0"))]
        svc, _, p_repo = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        result = await svc.sync_account(acct.account_number)
        assert result.positions_updated == 1
        assert any("closed externally" in w for w in result.warnings)

    @pytest.mark.asyncio
    async def test_new_external_position_detected(self):
        acct = _make_account()
        ext = [ExternalPosition(symbol="005930", quantity=5, average_price=Decimal("50000"), current_price=Decimal("55000"))]
        svc, _, _ = _build_service(
            accounts=[acct], external_positions=ext
        )
        result = await svc.sync_account(acct.account_number)
        assert any("detected externally" in w for w in result.warnings)

    @pytest.mark.asyncio
    async def test_skip_positions_when_disabled(self):
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        ext = [ExternalPosition(symbol="005930", quantity=15, average_price=Decimal("50000"), current_price=Decimal("55000"))]
        svc, _, _ = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        result = await svc.sync_account(acct.account_number, sync_positions=False)
        assert result.positions_synced == 0
        assert result.positions_updated == 0


# ------------------------------------------------------------------
# Error Handling
# ------------------------------------------------------------------
class TestErrorHandling:
    @pytest.mark.asyncio
    async def test_balance_fetch_failure_returns_failure(self):
        acct = _make_account()
        svc, _, _ = _build_service(
            accounts=[acct],
            fetch_balance_raises=RuntimeError("KIS timeout"),
        )
        result = await svc.sync_account(acct.account_number)
        assert result.success is False
        assert any("KIS timeout" in e for e in result.errors)

    @pytest.mark.asyncio
    async def test_position_fetch_failure_graceful(self):
        acct = _make_account()
        svc, _, _ = _build_service(
            accounts=[acct],
            balance=Decimal("10000000"),
            fetch_positions_raises=RuntimeError("pos error"),
        )
        result = await svc.sync_account(acct.account_number)
        # Balance sync should succeed, position sync warns
        assert result.success is True
        assert any("Position sync error" in w for w in result.warnings)

    @pytest.mark.asyncio
    async def test_errors_list_populated_on_failure(self):
        svc, _, _ = _build_service()
        result = await svc.sync_account("MISSING")
        assert len(result.errors) >= 1


# ------------------------------------------------------------------
# SyncResult Structure
# ------------------------------------------------------------------
class TestSyncResultStructure:
    @pytest.mark.asyncio
    async def test_returns_sync_result_type(self):
        acct = _make_account()
        svc, _, _ = _build_service(accounts=[acct])
        result = await svc.sync_account(acct.account_number)
        assert isinstance(result, SyncResult)

    @pytest.mark.asyncio
    async def test_timestamp_is_kst(self):
        acct = _make_account()
        svc, _, _ = _build_service(accounts=[acct])
        result = await svc.sync_account(acct.account_number)
        # _now_kst() returns timezone-aware KST datetime
        assert result.timestamp.tzinfo is not None

    @pytest.mark.asyncio
    async def test_multiple_positions_correct_counts(self):
        acct = _make_account()
        p1 = _make_position(acct.id, symbol="AAA", quantity=10)
        p2 = _make_position(acct.id, symbol="BBB", quantity=20)
        ext = [
            ExternalPosition(symbol="AAA", quantity=10, average_price=Decimal("100"), current_price=Decimal("110")),
            ExternalPosition(symbol="BBB", quantity=25, average_price=Decimal("200"), current_price=Decimal("210")),
            ExternalPosition(symbol="CCC", quantity=5, average_price=Decimal("300"), current_price=Decimal("310")),
        ]
        svc, _, _ = _build_service(
            accounts=[acct], positions=[p1, p2], external_positions=ext
        )
        result = await svc.sync_account(acct.account_number)
        assert result.positions_synced == 3  # AAA, BBB, CCC
        assert result.positions_updated == 2  # BBB changed, CCC new


# ------------------------------------------------------------------
# Position Price Updates (Cycle 80)
# ------------------------------------------------------------------
class TestSyncPositionPriceUpdate:
    """Verify that _sync_positions propagates current_price from broker data."""

    @pytest.mark.asyncio
    async def test_current_price_updated_even_when_quantity_unchanged(self):
        """When quantity matches, current_price should still be refreshed from broker."""
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        pos.current_price = Decimal("50000")  # stale local price

        ext = [ExternalPosition(
            symbol="005930", quantity=10,
            average_price=Decimal("50000"), current_price=Decimal("62000"),
        )]
        svc, _, p_repo = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        await svc.sync_account(acct.account_number)

        updated = await p_repo.list_by_account(acct.id)
        assert updated[0].current_price == Decimal("62000")

    @pytest.mark.asyncio
    async def test_current_price_set_from_none(self):
        """When local current_price is None, broker price should be written."""
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=5)
        pos.current_price = None  # never had a price

        ext = [ExternalPosition(
            symbol="005930", quantity=5,
            average_price=Decimal("50000"), current_price=Decimal("55000"),
        )]
        svc, _, p_repo = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        await svc.sync_account(acct.account_number)

        updated = await p_repo.list_by_account(acct.id)
        assert updated[0].current_price == Decimal("55000")

    @pytest.mark.asyncio
    async def test_average_price_updated_on_quantity_change(self):
        """When quantity changes (partial fill), average_price from broker should be used."""
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        pos.average_price = Decimal("50000")

        ext = [ExternalPosition(
            symbol="005930", quantity=15,
            average_price=Decimal("52000"), current_price=Decimal("60000"),
        )]
        svc, _, p_repo = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        await svc.sync_account(acct.account_number)

        updated = await p_repo.list_by_account(acct.id)
        assert updated[0].quantity == 15
        assert updated[0].average_price == Decimal("52000")
        assert updated[0].current_price == Decimal("60000")

    @pytest.mark.asyncio
    async def test_unrealized_pnl_correct_after_sync(self):
        """End-to-end: after sync, Position.unrealized_pnl reflects broker price."""
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        pos.current_price = None  # no price -> unrealized_pnl was None
        pos.average_price = Decimal("50000")

        ext = [ExternalPosition(
            symbol="005930", quantity=10,
            average_price=Decimal("50000"), current_price=Decimal("60000"),
        )]
        svc, _, p_repo = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        await svc.sync_account(acct.account_number)

        updated = (await p_repo.list_by_account(acct.id))[0]
        # (60000 - 50000) * 10 = 100000
        assert updated.unrealized_pnl == Decimal("100000")

    @pytest.mark.asyncio
    async def test_no_save_when_price_already_matches(self):
        """When current_price already matches and qty unchanged, no repo.update call."""
        acct = _make_account()
        pos = _make_position(acct.id, symbol="005930", quantity=10)
        pos.current_price = Decimal("55000")
        original_updated = pos.last_updated

        ext = [ExternalPosition(
            symbol="005930", quantity=10,
            average_price=Decimal("50000"), current_price=Decimal("55000"),
        )]
        svc, _, p_repo = _build_service(
            accounts=[acct], positions=[pos], external_positions=ext
        )
        await svc.sync_account(acct.account_number)

        updated = (await p_repo.list_by_account(acct.id))[0]
        # last_updated should NOT have changed
        assert updated.last_updated == original_updated


# ------------------------------------------------------------------
# Reserved Cash Preservation (Cycle 04 -- AP-30 Double-Spending Fix)
# ------------------------------------------------------------------
class TestSyncPreservesReservedCash:
    """Verify that sync_account does NOT wipe reserved cash for pending orders.

    Before fix: ``available_cash = external_balance`` -> reserved_cash=0 -> double-spend.
    After fix: ``available_cash = external_balance - reserved`` -> reservations survive.
    """

    @pytest.mark.asyncio
    async def test_reserved_cash_preserved_after_balance_sync(self):
        """Pending BUY order reserved 200K. Sync must keep that reservation."""
        acct = _make_account(cash_balance=Decimal("10000000"))
        # Simulate a pending BUY order that reserved 200,000
        acct.reserve_cash(Decimal("200000"))
        assert acct.reserved_cash == Decimal("200000")
        assert acct.available_cash == Decimal("9800000")

        # Broker reports slightly different balance (e.g. dividends credit)
        svc, repo, _ = _build_service(
            accounts=[acct], balance=Decimal("10050000")
        )
        result = await svc.sync_account(acct.account_number)

        updated = await repo.get_by_account_number(acct.account_number)
        assert result.balance_updated is True
        assert updated.cash_balance == Decimal("10050000")
        # reserved 200K must survive: 10,050,000 - 200,000 = 9,850,000
        assert updated.available_cash == Decimal("9850000")
        assert updated.reserved_cash == Decimal("200000")

    @pytest.mark.asyncio
    async def test_no_reservations_sets_available_equal_to_balance(self):
        """When no pending orders, available should equal cash_balance after sync."""
        acct = _make_account(cash_balance=Decimal("10000000"))
        assert acct.reserved_cash == Decimal("0")

        svc, repo, _ = _build_service(
            accounts=[acct], balance=Decimal("12000000")
        )
        await svc.sync_account(acct.account_number)

        updated = await repo.get_by_account_number(acct.account_number)
        assert updated.cash_balance == Decimal("12000000")
        assert updated.available_cash == Decimal("12000000")

    @pytest.mark.asyncio
    async def test_available_cash_clamped_to_zero_when_balance_drops_below_reserved(self):
        """Edge case: broker balance drops below the reserved amount.

        Example: 10M cash, 8M reserved -> broker reports 5M.
        available_cash = max(0, 5M - 8M) = 0 (not -3M).
        """
        acct = _make_account(cash_balance=Decimal("10000000"))
        acct.reserve_cash(Decimal("8000000"))
        assert acct.available_cash == Decimal("2000000")

        svc, repo, _ = _build_service(
            accounts=[acct], balance=Decimal("5000000")
        )
        await svc.sync_account(acct.account_number)

        updated = await repo.get_by_account_number(acct.account_number)
        assert updated.cash_balance == Decimal("5000000")
        # Clamped to 0, not negative
        assert updated.available_cash == Decimal("0")

    @pytest.mark.asyncio
    async def test_multiple_reservations_accumulated(self):
        """Multiple pending orders -> total reserved must survive sync."""
        acct = _make_account(cash_balance=Decimal("10000000"))
        acct.reserve_cash(Decimal("100000"))  # Order 1
        acct.reserve_cash(Decimal("250000"))  # Order 2
        acct.reserve_cash(Decimal("350000"))  # Order 3
        total_reserved = Decimal("700000")
        assert acct.reserved_cash == total_reserved

        svc, repo, _ = _build_service(
            accounts=[acct], balance=Decimal("10100000")
        )
        await svc.sync_account(acct.account_number)

        updated = await repo.get_by_account_number(acct.account_number)
        assert updated.cash_balance == Decimal("10100000")
        assert updated.available_cash == Decimal("10100000") - total_reserved
        assert updated.reserved_cash == total_reserved
