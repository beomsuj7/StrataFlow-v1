"""
Account Sync -- Domain Value Objects and Pure Functions

Extracts business rules from the AccountSyncService into testable,
infrastructure-free units.  All monetary values use ``Decimal``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# --- Constants ---------------------------------------------------
BALANCE_THRESHOLD = Decimal("0.01")
"""Minimum cash difference (absolute) to trigger a balance update."""


# --- Value Objects (frozen) --------------------------------------
@dataclass(frozen=True, slots=True)
class BalanceDiff:
    """Result of comparing local and external cash balances."""

    previous_cash: Decimal
    current_cash: Decimal
    difference: Decimal
    difference_pct: Decimal


@dataclass(frozen=True, slots=True)
class ExternalPosition:
    """A single position returned from the external broker API."""

    symbol: str
    quantity: int
    average_price: Decimal
    current_price: Decimal


@dataclass(frozen=True, slots=True)
class PositionDiff:
    """Comparison of a single position between local and external sources."""

    symbol: str
    local_qty: int
    external_qty: int
    synced: bool
    updated: bool


@dataclass(frozen=True, slots=True)
class SyncResult:
    """Aggregate outcome of a full account sync operation."""

    success: bool
    balance_updated: bool
    balance_diff: Optional[BalanceDiff]
    positions_synced: int
    positions_updated: int
    position_details: List[PositionDiff]
    warnings: List[str]
    errors: List[str]
    timestamp: datetime


# --- Pure Functions ----------------------------------------------
def compute_balance_difference(
    previous_cash: Decimal,
    current_cash: Decimal,
) -> BalanceDiff:
    """Compute the difference between previous and current cash balances."""
    difference = current_cash - previous_cash
    if previous_cash > 0:
        difference_pct = difference / previous_cash * 100
    else:
        difference_pct = Decimal(0)
    return BalanceDiff(
        previous_cash=previous_cash,
        current_cash=current_cash,
        difference=difference,
        difference_pct=difference_pct,
    )


def should_update_balance(diff: BalanceDiff) -> bool:
    """Decide whether the balance difference warrants a DB update."""
    return abs(diff.difference) > BALANCE_THRESHOLD


def compute_position_diffs(
    local_positions: Dict[str, int],
    external_positions: Dict[str, int],
) -> Tuple[List[PositionDiff], List[str]]:
    """Compare local and external position maps, returning diffs and warnings.

    Parameters
    ----------
    local_positions:
        ``{symbol: quantity}`` from the local database.
    external_positions:
        ``{symbol: quantity}`` from the broker API.

    Returns
    -------
    tuple of (list[PositionDiff], list[str])
        Position diffs and any warning messages (e.g. externally-closed
        positions, unexpected new positions).
    """
    warnings: List[str] = []
    diffs: List[PositionDiff] = []
    all_symbols = set(local_positions.keys()) | set(external_positions.keys())

    for symbol in sorted(all_symbols):
        local_qty = local_positions.get(symbol, 0)
        external_qty = external_positions.get(symbol, 0)
        updated = local_qty != external_qty

        if updated:
            if local_qty > 0 and external_qty == 0:
                warnings.append(f"Position {symbol} closed externally")
            elif local_qty == 0 and external_qty > 0:
                warnings.append(
                    f"New position {symbol} detected externally (qty: {external_qty})"
                )

        diffs.append(
            PositionDiff(
                symbol=symbol,
                local_qty=local_qty,
                external_qty=external_qty,
                synced=True,
                updated=updated,
            )
        )

    return diffs, warnings


def build_sync_result(
    *,
    success: bool,
    balance_updated: bool,
    balance_diff: Optional[BalanceDiff],
    position_diffs: List[PositionDiff],
    warnings: List[str],
    errors: List[str],
) -> SyncResult:
    """Assemble a ``SyncResult`` value object from computed pieces."""
    positions_updated = sum(1 for d in position_diffs if d.updated)
    return SyncResult(
        success=success,
        balance_updated=balance_updated,
        balance_diff=balance_diff,
        positions_synced=len(position_diffs),
        positions_updated=positions_updated,
        position_details=position_diffs,
        warnings=list(warnings),
        errors=list(errors),
        timestamp=_now_kst(),
    )
