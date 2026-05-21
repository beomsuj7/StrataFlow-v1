"""Export domain entities and pure computation functions.

This module contains:

- Frozen value objects for each export data type (orders, trades, positions,
  portfolio summary, daily P&L).
- Intermediate VOs returned by the repository before domain computation.
- Pure functions for position P&L, portfolio summary, cumulative P&L, and
  date-range resolution.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import List, Optional, Tuple

from shared.core.exceptions import ValidationError


# -- Constants ------------------------------------------------------------------

DEFAULT_EXPORT_DAYS: int = 30
"""Default lookback window (days) when the caller omits *start_date*."""

MAX_COLUMN_WIDTH: int = 50
"""Maximum column width for auto-fitted Excel exports."""


# -- Enums ----------------------------------------------------------------------


class ExportFormat(str, Enum):
    """Supported data export file formats."""

    CSV = "csv"
    EXCEL = "excel"
    JSON = "json"


# -- Final Value Objects --------------------------------------------------------


@dataclass(frozen=True)
class OrderExportRow:
    """Single row in an order-history export.

    Attributes:
        order_id: Unique order identifier (UUID string).
        symbol: Stock / instrument symbol.
        order_type: Order type (MARKET, LIMIT, …).
        side: Order side (BUY, SELL).
        quantity: Ordered quantity.
        filled_quantity: Quantity already filled.
        price: Limit price (``None`` for market orders).
        average_fill_price: Weighted-average execution price.
        status: Current order status.
        created_at: Order-creation timestamp.
        filled_at: Fill timestamp (``None`` when not yet filled).
    """

    order_id: str
    symbol: str
    order_type: str
    side: str
    quantity: int
    filled_quantity: int
    price: Optional[Decimal]
    average_fill_price: Optional[Decimal]
    status: str
    created_at: Optional[datetime]
    filled_at: Optional[datetime]


@dataclass(frozen=True)
class TradeExportRow:
    """Single row in a trade (order-fill) export.

    Attributes:
        trade_id: External fill ID or internal ID string.
        order_id: Parent-order UUID.
        symbol: Stock / instrument symbol.
        side: Trade side (BUY, SELL).
        quantity: Filled quantity.
        price: Execution price.
        commission: Commission charged on this fill.
        executed_at: Execution timestamp.
    """

    trade_id: str
    order_id: str
    symbol: str
    side: str
    quantity: int
    price: Decimal
    commission: Decimal
    executed_at: Optional[datetime]


# -- Intermediate VOs (repo -> service) -----------------------------------------


@dataclass(frozen=True)
class RawPositionData:
    """Raw position data before P&L computation.

    Attributes:
        symbol: Stock / instrument symbol.
        quantity: Position size (shares).
        average_price: Average entry price.
        current_price: Latest market price.
        opened_at: Position-open timestamp.
        strategy_name: Owning-strategy name (empty string if none).
    """

    symbol: str
    quantity: int
    average_price: Decimal
    current_price: Decimal
    opened_at: Optional[datetime]
    strategy_name: str


@dataclass(frozen=True)
class PositionExportRow:
    """Position export row with computed P&L metrics.

    Attributes:
        symbol: Stock / instrument symbol.
        quantity: Position size.
        average_price: Average entry price.
        current_price: Latest market price.
        market_value: ``current_price × quantity``.
        cost_value: ``average_price × quantity``.
        pnl: Unrealised profit / loss.
        pnl_pct: P&L as a percentage.
        opened_at: Position-open timestamp.
        strategy: Strategy name.
    """

    symbol: str
    quantity: int
    average_price: Decimal
    current_price: Decimal
    market_value: Decimal
    cost_value: Decimal
    pnl: Decimal
    pnl_pct: float
    opened_at: Optional[datetime]
    strategy: str


@dataclass(frozen=True)
class AccountBalances:
    """User-account balance snapshot.

    Attributes:
        cash_balance: Available cash.
        initial_balance: Opening deposit.
    """

    cash_balance: Decimal = Decimal("0")
    initial_balance: Decimal = Decimal("0")


@dataclass(frozen=True)
class PositionAggregates:
    """Aggregated position values across all open positions.

    Attributes:
        position_value: ``Σ(current_price × quantity)``.
        cost_basis: ``Σ(average_price × quantity)``.
    """

    position_value: Decimal = Decimal("0")
    cost_basis: Decimal = Decimal("0")


@dataclass(frozen=True)
class PortfolioSummary:
    """Single-row portfolio summary for export.

    Attributes:
        total_equity: cash + position_value.
        cash: Available cash.
        position_value: Total position market value.
        cost_basis: Total position cost basis.
        pnl: total_equity − initial_balance.
        pnl_pct: P&L as a percentage of initial balance.
    """

    total_equity: Decimal
    cash: Decimal
    position_value: Decimal
    cost_basis: Decimal
    pnl: Decimal
    pnl_pct: float


@dataclass(frozen=True)
class RawDailyStats:
    """Raw daily trade statistics from the database.

    Attributes:
        date: Trade date as a string (``YYYY-MM-DD``).
        trade_count: Number of fills on this date.
        total_trade_value: ``Σ(fill_quantity × fill_price)``.
        total_commission: ``Σ(commission)``.
    """

    date: str
    trade_count: int
    total_trade_value: Decimal
    total_commission: Decimal


@dataclass(frozen=True)
class DailyPnlRow:
    """Daily P&L report row with running cumulative value.

    Attributes:
        date: Trade date string.
        trade_count: Number of fills.
        total_trade_value: Day's total trade value.
        total_commission: Day's total commission.
        cumulative_value: Running ``Σ(trade_value − commission)``.
    """

    date: str
    trade_count: int
    total_trade_value: Decimal
    total_commission: Decimal
    cumulative_value: Decimal


# -- Pure Functions -------------------------------------------------------------


def compute_position_export_row(raw: RawPositionData) -> PositionExportRow:
    """Derive P&L metrics for a single open position.

    Args:
        raw: Raw position data from the repository.

    Returns:
        Fully-computed :class:`PositionExportRow`.
    """
    market_value = raw.current_price * raw.quantity
    cost_value = raw.average_price * raw.quantity
    pnl = market_value - cost_value
    pnl_pct = (
        float((raw.current_price / raw.average_price - 1) * 100)
        if raw.average_price > 0
        else 0.0
    )
    return PositionExportRow(
        symbol=raw.symbol,
        quantity=raw.quantity,
        average_price=raw.average_price,
        current_price=raw.current_price,
        market_value=market_value,
        cost_value=cost_value,
        pnl=pnl,
        pnl_pct=round(pnl_pct, 2),
        opened_at=raw.opened_at,
        strategy=raw.strategy_name,
    )


def compute_portfolio_summary(
    balances: AccountBalances,
    aggregates: PositionAggregates,
) -> PortfolioSummary:
    """Compute the portfolio summary from account and position data.

    Args:
        balances: Account cash / initial balances.
        aggregates: Aggregated position values.

    Returns:
        Fully-computed :class:`PortfolioSummary`.
    """
    total_equity = balances.cash_balance + aggregates.position_value
    pnl = total_equity - balances.initial_balance
    pnl_pct = (
        float(pnl / balances.initial_balance * 100)
        if balances.initial_balance > 0
        else 0.0
    )
    return PortfolioSummary(
        total_equity=total_equity,
        cash=balances.cash_balance,
        position_value=aggregates.position_value,
        cost_basis=aggregates.cost_basis,
        pnl=pnl,
        pnl_pct=round(pnl_pct, 2),
    )


def build_cumulative_pnl(raw_stats: List[RawDailyStats]) -> List[DailyPnlRow]:
    """Build daily P&L rows with a running cumulative net value.

    The cumulative value equals ``Σ(total_trade_value − total_commission)``
    computed sequentially over the input rows.

    Args:
        raw_stats: Daily stats ordered chronologically.

    Returns:
        List of :class:`DailyPnlRow` with ``cumulative_value`` populated.
    """
    rows: List[DailyPnlRow] = []
    cumulative = Decimal("0")
    for stat in raw_stats:
        cumulative += stat.total_trade_value - stat.total_commission
        rows.append(
            DailyPnlRow(
                date=stat.date,
                trade_count=stat.trade_count,
                total_trade_value=stat.total_trade_value,
                total_commission=stat.total_commission,
                cumulative_value=cumulative,
            )
        )
    return rows


def resolve_date_range(
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
    default_days: int = DEFAULT_EXPORT_DAYS,
) -> Tuple[datetime, datetime]:
    """Resolve an export date range with sensible defaults.

    Args:
        start_date: Explicit start (default: *default_days* before *end_date*).
        end_date: Explicit end (default: ``datetime.now()``).
        default_days: Fallback lookback window in days.

    Returns:
        ``(start_datetime, end_datetime)`` tuple.

    Raises:
        ValidationError: If *start_date* ≥ *end_date*.
    """
    end_dt = end_date or datetime.now()
    start_dt = start_date or (end_dt - timedelta(days=default_days))
    if start_dt >= end_dt:
        raise ValidationError(
            f"start_date ({start_dt.isoformat()}) must be before "
            f"end_date ({end_dt.isoformat()})"
        )
    return start_dt, end_dt
