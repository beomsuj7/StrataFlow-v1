"""Unit tests for AccountManagementService.

All infrastructure dependencies are mocked.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.application.services.account_management_service import (
    AccountManagementService,
)
from shared.core.timezone import KST
from app.domain.entities.account import Account
from app.domain.entities.account_management import (
    AccountBalanceView,
    AccountPositionView,
)
from app.domain.entities.position import Position
from shared.core.exceptions import AuthenticationError, RecordNotFoundError


# -- helpers --------------------------------------------------------------------

NOW = datetime.now(KST)
ACCT_ID = uuid4()


def _make_account(**overrides) -> Account:
    defaults = dict(
        id=ACCT_ID,
        account_number="1234-5678",
        user_id=42,
        initial_balance=Decimal("10000000"),
        cash_balance=Decimal("5000000"),
        available_cash=Decimal("4000000"),
        account_name="Test Account",
        is_active=True,
        updated_at=NOW,
    )
    defaults.update(overrides)
    return Account(**defaults)


def _make_position(**overrides) -> Position:
    defaults = dict(
        account_id=ACCT_ID,
        symbol="005930",
        quantity=10,
        average_price=Decimal("70000"),
        current_price=Decimal("75000"),
        opened_at=NOW,
        last_updated=NOW,
    )
    defaults.update(overrides)
    return Position(**defaults)


def _build_service(
    account_repo=None,
    position_repo=None,
) -> AccountManagementService:
    return AccountManagementService(
        account_repo=account_repo or AsyncMock(),
        position_repo=position_repo or AsyncMock(),
    )


# -- get_balance ----------------------------------------------------------------


class TestGetBalance:
    @pytest.mark.asyncio
    async def test_success(self):
        repo = AsyncMock()
        repo.get_by_account_number.return_value = _make_account()

        svc = _build_service(account_repo=repo)
        result = await svc.get_balance("1234-5678", user_id=42)

        assert isinstance(result, AccountBalanceView)
        assert result.account_number == "1234-5678"
        assert result.cash_balance == Decimal("5000000")

    @pytest.mark.asyncio
    async def test_not_found(self):
        repo = AsyncMock()
        repo.get_by_account_number.return_value = None

        svc = _build_service(account_repo=repo)
        with pytest.raises(RecordNotFoundError):
            await svc.get_balance("NOEXIST", user_id=42)

    @pytest.mark.asyncio
    async def test_ownership_mismatch(self):
        repo = AsyncMock()
        repo.get_by_account_number.return_value = _make_account(user_id=42)

        svc = _build_service(account_repo=repo)
        with pytest.raises(AuthenticationError, match="권한"):
            await svc.get_balance("1234-5678", user_id=99)


# -- get_positions --------------------------------------------------------------


class TestGetPositions:
    @pytest.mark.asyncio
    async def test_success(self):
        acct_repo = AsyncMock()
        acct_repo.get_by_account_number.return_value = _make_account()

        pos_repo = AsyncMock()
        pos_repo.list_by_account.return_value = [
            _make_position(symbol="005930"),
            _make_position(symbol="035420"),
        ]

        svc = _build_service(account_repo=acct_repo, position_repo=pos_repo)
        result = await svc.get_positions("1234-5678", user_id=42)

        assert len(result) == 2
        assert all(isinstance(v, AccountPositionView) for v in result)
        pos_repo.list_by_account.assert_awaited_once_with(
            account_id=ACCT_ID, include_closed=False
        )

    @pytest.mark.asyncio
    async def test_include_closed(self):
        acct_repo = AsyncMock()
        acct_repo.get_by_account_number.return_value = _make_account()

        pos_repo = AsyncMock()
        pos_repo.list_by_account.return_value = []

        svc = _build_service(account_repo=acct_repo, position_repo=pos_repo)
        await svc.get_positions("1234-5678", user_id=42, include_closed=True)

        pos_repo.list_by_account.assert_awaited_once_with(
            account_id=ACCT_ID, include_closed=True
        )

    @pytest.mark.asyncio
    async def test_not_found(self):
        acct_repo = AsyncMock()
        acct_repo.get_by_account_number.return_value = None

        svc = _build_service(account_repo=acct_repo)
        with pytest.raises(RecordNotFoundError):
            await svc.get_positions("NOEXIST", user_id=42)

    @pytest.mark.asyncio
    async def test_ownership_mismatch(self):
        acct_repo = AsyncMock()
        acct_repo.get_by_account_number.return_value = _make_account(user_id=42)

        svc = _build_service(account_repo=acct_repo)
        with pytest.raises(AuthenticationError):
            await svc.get_positions("1234-5678", user_id=99)

    @pytest.mark.asyncio
    async def test_empty_positions(self):
        acct_repo = AsyncMock()
        acct_repo.get_by_account_number.return_value = _make_account()

        pos_repo = AsyncMock()
        pos_repo.list_by_account.return_value = []

        svc = _build_service(account_repo=acct_repo, position_repo=pos_repo)
        result = await svc.get_positions("1234-5678", user_id=42)
        assert result == []


# -- verify_ownership -----------------------------------------------------------


class TestVerifyOwnership:
    @pytest.mark.asyncio
    async def test_success_returns_account(self):
        repo = AsyncMock()
        acct = _make_account()
        repo.get_by_account_number.return_value = acct

        svc = _build_service(account_repo=repo)
        result = await svc.verify_ownership("1234-5678", user_id=42)
        assert result.account_number == "1234-5678"

    @pytest.mark.asyncio
    async def test_not_found(self):
        repo = AsyncMock()
        repo.get_by_account_number.return_value = None

        svc = _build_service(account_repo=repo)
        with pytest.raises(RecordNotFoundError):
            await svc.verify_ownership("NOEXIST", user_id=42)

    @pytest.mark.asyncio
    async def test_forbidden(self):
        repo = AsyncMock()
        repo.get_by_account_number.return_value = _make_account(user_id=42)

        svc = _build_service(account_repo=repo)
        with pytest.raises(AuthenticationError):
            await svc.verify_ownership("1234-5678", user_id=99)
