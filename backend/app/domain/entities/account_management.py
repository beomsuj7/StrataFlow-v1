"""Account management domain value objects and pure functions.

Provides frozen VOs for balance/position views and pure validation
helpers used by the account management service layer.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

from shared.core.exceptions import AuthenticationError, RecordNotFoundError

from app.domain.entities.account import Account
from app.domain.entities.position import Position


# -- Value Objects --------------------------------------------------------------


@dataclass(frozen=True)
class AccountBalanceView:
    """Read-only snapshot of an account's balance information.

    All monetary values are :class:`~decimal.Decimal` -- never ``float``.

    Attributes:
        account_number: Account identifier.
        account_name: Human-readable account name.
        cash_balance: Total cash balance.
        available_cash: Cash available for trading.
        initial_balance: Initial deposit amount.
        is_active: Whether the account is active.
        updated_at: Last update timestamp ISO string.
        total_value: cash_balance + positions_value.
        positions_value: Sum of position market values.
        total_pnl: Total unrealized P&L across positions.
        total_pnl_pct: Total unrealized P&L percentage.
        position_count: Number of open positions.
    """

    account_number: str
    account_name: Optional[str]
    cash_balance: Decimal
    available_cash: Decimal
    initial_balance: Decimal
    is_active: bool
    updated_at: str
    total_value: Decimal = Decimal("0")
    positions_value: Decimal = Decimal("0")
    total_pnl: Decimal = Decimal("0")
    total_pnl_pct: Decimal = Decimal("0")
    position_count: int = 0


@dataclass(frozen=True)
class AccountPositionView:
    """Read-only snapshot of a single position with computed P&L.

    All monetary values are :class:`~decimal.Decimal` -- never ``float``.
    """

    id: str
    account_number: str
    symbol: str
    name: str
    quantity: int
    average_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal
    unrealized_pnl_pct: Decimal
    realized_pnl: Decimal
    total_pnl: Decimal
    total_pnl_pct: Decimal
    market_value: Decimal
    cost_basis: Decimal
    status: str
    strategy_name: Optional[str]
    created_at: str
    updated_at: str


# -- Pure Functions -------------------------------------------------------------


def validate_account_ownership(
    account: Account,
    request_user_id: int,
) -> None:
    """Verify that *request_user_id* owns *account*.

    Args:
        account: Domain account entity (must have ``user_id``).
        request_user_id: Authenticated user's database PK.

    Raises:
        AuthenticationError: If the user does not own the account.
    """
    if account.user_id is not None and account.user_id != request_user_id:
        raise AuthenticationError("이 계좌에 대한 권한이 없습니다")


def build_balance_view(
    account: Account,
    positions: Optional[list] = None,
) -> AccountBalanceView:
    """Convert a domain :class:`Account` to a read-only balance view.

    Args:
        account: Domain account entity.
        positions: Optional list of open positions to compute totals.

    Returns:
        Frozen :class:`AccountBalanceView`.
    """
    positions_value = Decimal("0")
    total_pnl = Decimal("0")
    total_cost = Decimal("0")
    position_count = 0

    if positions:
        for p in positions:
            cv = p.current_value
            if cv is not None:
                positions_value += cv
            total_cost += p.cost_basis
            pnl = p.unrealized_pnl
            if pnl is not None:
                total_pnl += pnl
            position_count += 1

    total_value = account.cash_balance + positions_value
    total_pnl_pct = (
        (total_pnl / total_cost * 100) if total_cost > 0 else Decimal("0")
    )

    return AccountBalanceView(
        account_number=account.account_number,
        account_name=account.account_name,
        cash_balance=account.cash_balance,
        available_cash=account.available_cash,
        initial_balance=account.initial_balance,
        is_active=account.is_active,
        updated_at=account.updated_at.isoformat() if account.updated_at else "",
        total_value=total_value,
        positions_value=positions_value,
        total_pnl=total_pnl,
        total_pnl_pct=round(total_pnl_pct, 2),
        position_count=position_count,
    )


def build_position_view(
    position: Position,
    account_number: str,
    stock_name: str = "",
) -> AccountPositionView:
    """Convert a domain :class:`Position` to a read-only view with P&L.

    Re-uses the ``Position`` entity's computed properties (``unrealized_pnl``,
    ``unrealized_pnl_percentage``, ``cost_basis``, ``current_value``) rather
    than duplicating the calculation inline.

    Args:
        position: Domain position entity.
        account_number: Parent account number (for display).
        stock_name: Human-readable stock name (e.g. '삼성전자').

    Returns:
        Frozen :class:`AccountPositionView`.
    """
    avg = position.average_price
    cur = position.current_price if position.current_price is not None else avg
    qty = position.quantity

    unrealized = position.unrealized_pnl
    pnl_val = unrealized if unrealized is not None else Decimal("0")

    unrealized_pct = position.unrealized_pnl_percentage
    pnl_pct_val = round(unrealized_pct, 2) if unrealized_pct is not None else Decimal("0")

    market_value = cur * abs(qty)
    cost_basis = avg * abs(qty)

    return AccountPositionView(
        id=str(position.id),
        account_number=account_number,
        symbol=position.symbol,
        name=stock_name or position.symbol,
        quantity=qty,
        average_price=avg,
        current_price=cur,
        unrealized_pnl=pnl_val,
        unrealized_pnl_pct=pnl_pct_val,
        realized_pnl=Decimal("0"),  # not tracked per-position in current schema
        total_pnl=pnl_val,
        total_pnl_pct=pnl_pct_val,
        market_value=market_value,
        cost_basis=cost_basis,
        status="CLOSED" if position.closed_at else "OPEN",
        strategy_name=position.strategy_name,
        created_at=position.opened_at.isoformat() if position.opened_at else "",
        updated_at=(position.last_updated or position.opened_at).isoformat()
        if (position.last_updated or position.opened_at)
        else "",
    )
