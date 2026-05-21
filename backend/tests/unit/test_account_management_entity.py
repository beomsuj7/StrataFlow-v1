"""Unit tests for backend.app.domain.entities.account_management module.

Tests cover:
- Frozen VO immutability (AccountBalanceView, AccountPositionView)
- validate_account_ownership: matching, mismatched, None user_id
- build_balance_view: field mapping from Account entity
- build_position_view: P&L calculations re-use Position properties
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.entities.account import Account
from app.domain.entities.account_management import (
    AccountBalanceView,
    AccountPositionView,
    build_balance_view,
    build_position_view,
    validate_account_ownership,
)
from shared.core.timezone import KST
from app.domain.entities.position import Position
from shared.core.exceptions import AuthenticationError


# -- helpers --------------------------------------------------------------------

NOW = datetime.now(KST)


def _make_account(**overrides) -> Account:
    defaults = dict(
        account_number="1234-5678",
        user_id=42,
        initial_balance=Decimal("10000000"),
        cash_balance=Decimal("5000000"),
        available_cash=Decimal("4000000"),
        account_name="My Account",
        is_active=True,
        updated_at=NOW,
    )
    defaults.update(overrides)
    return Account(**defaults)


def _make_position(**overrides) -> Position:
    defaults = dict(
        account_id=uuid4(),
        symbol="005930",
        quantity=10,
        average_price=Decimal("70000"),
        current_price=Decimal("75000"),
        opened_at=NOW,
        last_updated=NOW,
        strategy_name="MA_Cross",
    )
    defaults.update(overrides)
    return Position(**defaults)


# -- Value Object frozen tests -------------------------------------------------


class TestAccountBalanceView:
    def test_frozen(self):
        v = AccountBalanceView(
            account_number="123",
            account_name="Test",
            cash_balance=Decimal("1000"),
            available_cash=Decimal("800"),
            initial_balance=Decimal("5000"),
            is_active=True,
            updated_at="2025-01-01T00:00:00",
        )
        with pytest.raises(AttributeError):
            v.cash_balance = Decimal("9999")  # type: ignore[misc]

    def test_fields(self):
        v = AccountBalanceView(
            account_number="123",
            account_name="Test",
            cash_balance=Decimal("1000"),
            available_cash=Decimal("800"),
            initial_balance=Decimal("5000"),
            is_active=True,
            updated_at="2025-01-01T00:00:00",
        )
        assert v.account_number == "123"
        assert v.cash_balance == Decimal("1000")


class TestAccountPositionView:
    def test_frozen(self):
        v = AccountPositionView(
            id="uuid",
            account_number="123",
            symbol="005930",
            name="삼성전자",
            quantity=10,
            average_price=Decimal("70000"),
            current_price=Decimal("75000"),
            unrealized_pnl=Decimal("50000"),
            unrealized_pnl_pct=Decimal("7.14"),
            realized_pnl=Decimal("0"),
            total_pnl=Decimal("50000"),
            total_pnl_pct=Decimal("7.14"),
            market_value=Decimal("750000"),
            cost_basis=Decimal("700000"),
            status="OPEN",
            strategy_name=None,
            created_at="",
            updated_at="",
        )
        with pytest.raises(AttributeError):
            v.symbol = "OTHER"  # type: ignore[misc]


# -- validate_account_ownership ------------------------------------------------


class TestValidateAccountOwnership:
    def test_matching_user(self):
        acct = _make_account(user_id=42)
        validate_account_ownership(acct, 42)  # no exception

    def test_mismatched_user(self):
        acct = _make_account(user_id=42)
        with pytest.raises(AuthenticationError, match="권한"):
            validate_account_ownership(acct, 99)

    def test_none_user_id_allows_access(self):
        """If account has no user_id set, ownership check is skipped."""
        acct = _make_account(user_id=None)
        validate_account_ownership(acct, 99)  # no exception


# -- build_balance_view --------------------------------------------------------


class TestBuildBalanceView:
    def test_fields_mapped_correctly(self):
        acct = _make_account()
        view = build_balance_view(acct)

        assert isinstance(view, AccountBalanceView)
        assert view.account_number == "1234-5678"
        assert view.account_name == "My Account"
        assert view.cash_balance == Decimal("5000000")
        assert view.available_cash == Decimal("4000000")
        assert view.initial_balance == Decimal("10000000")
        assert view.is_active is True
        assert NOW.isoformat() in view.updated_at

    def test_none_updated_at(self):
        acct = _make_account(updated_at=None)
        view = build_balance_view(acct)
        assert view.updated_at == ""


# -- build_position_view ------------------------------------------------------


class TestBuildPositionView:
    def test_open_position_with_price(self):
        pos = _make_position()
        view = build_position_view(pos, "1234-5678")

        assert isinstance(view, AccountPositionView)
        assert view.symbol == "005930"
        assert view.quantity == 10
        assert view.average_price == Decimal("70000")
        assert view.current_price == Decimal("75000")
        assert view.unrealized_pnl == Decimal("50000")  # (75000-70000)*10
        assert view.unrealized_pnl_pct == pytest.approx(Decimal("7.14"), abs=Decimal("0.01"))
        assert view.cost_basis == Decimal("700000")
        assert view.market_value == Decimal("750000")
        assert view.status == "OPEN"
        assert view.strategy_name == "MA_Cross"

    def test_position_without_current_price(self):
        pos = _make_position(current_price=None)
        view = build_position_view(pos, "1234-5678")

        # Falls back to average_price
        assert view.current_price == Decimal("70000")
        assert view.unrealized_pnl == Decimal("0")
        assert view.market_value == Decimal("700000")

    def test_closed_position(self):
        pos = _make_position(closed_at=NOW)
        view = build_position_view(pos, "1234-5678")
        assert view.status == "CLOSED"

    def test_negative_pnl(self):
        pos = _make_position(
            average_price=Decimal("80000"),
            current_price=Decimal("75000"),
        )
        view = build_position_view(pos, "1234-5678")
        assert view.unrealized_pnl == Decimal("-50000")  # (75000-80000)*10
        assert view.unrealized_pnl_pct < 0

    def test_position_id_is_string(self):
        pos = _make_position()
        view = build_position_view(pos, "1234")
        assert isinstance(view.id, str)
        assert view.account_number == "1234"
