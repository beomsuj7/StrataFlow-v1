"""
PositionCalculator -- Stateless Position Arithmetic
====================================================

Pure functions for computing cost-basis, P&L, and average-price
adjustments.  No side effects -- the caller is responsible for mutating
the :class:`Position` entity.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Tuple


def calculate_cost_basis(average_price: Decimal, quantity: int) -> Decimal:
    """Total cost basis = average_price × |quantity|."""
    return average_price * abs(quantity)


def calculate_current_value(current_price: Decimal, quantity: int) -> Decimal:
    """Current market value = current_price × |quantity|."""
    return current_price * abs(quantity)


def calculate_unrealized_pnl(
    average_price: Decimal,
    current_price: Decimal,
    quantity: int,
    is_long: bool,
) -> Decimal:
    """Unrealized P&L for an open position.

    * Long:  ``(current - avg) × qty``
    * Short: ``(avg - current) × |qty|``
    """
    if is_long:
        return (current_price - average_price) * quantity
    return (average_price - current_price) * abs(quantity)


def calculate_unrealized_pnl_pct(
    average_price: Decimal,
    current_price: Decimal,
    is_long: bool,
) -> Decimal:
    """Unrealized P&L expressed as a percentage of the average price."""
    if average_price == 0:
        return Decimal("0")
    if is_long:
        return (current_price - average_price) / average_price * 100
    return (average_price - current_price) / average_price * 100


def calculate_realized_pnl(
    average_price: Decimal,
    close_price: Decimal,
    quantity: int,
    is_long: bool,
) -> Decimal:
    """Realized P&L when *quantity* shares are closed at *close_price*."""
    if is_long:
        return (close_price - average_price) * quantity
    return (average_price - close_price) * quantity


def calculate_new_average_price(
    old_avg: Decimal,
    old_qty: int,
    new_price: Decimal,
    new_qty: int,
) -> Decimal:
    """Weighted-average cost after adding *new_qty* shares at *new_price*.

    Returns:
        Updated average price.

    Raises:
        ValueError: If the combined quantity would be zero.
    """
    total_cost = old_avg * abs(old_qty) + new_price * new_qty
    combined_qty = abs(old_qty) + new_qty
    if combined_qty == 0:
        raise ValueError("Combined quantity is zero -- cannot compute average price")
    return total_cost / combined_qty


def split_position(
    average_price: Decimal,
    current_price: Decimal,
    total_qty: int,
    reduce_qty: int,
    is_long: bool,
) -> Tuple[Decimal, int]:
    """Compute realized P&L and remaining quantity after partial close.

    Returns:
        ``(realized_pnl, remaining_quantity)``
    """
    if reduce_qty > abs(total_qty):
        raise ValueError("Cannot reduce by more than current quantity")
    realized = calculate_realized_pnl(average_price, current_price, reduce_qty, is_long)
    remaining = total_qty - reduce_qty if is_long else total_qty + reduce_qty
    return realized, remaining
