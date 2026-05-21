"""
Unit tests for ``backend.app.domain.entities.account_sync_data``

Tests pure functions and value objects for account synchronisation logic.
"""
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.domain.entities.account_sync_data import (
    BALANCE_THRESHOLD,
    BalanceDiff,
    ExternalPosition,
    PositionDiff,
    SyncResult,
    compute_balance_difference,
    should_update_balance,
    compute_position_diffs,
    build_sync_result,
)
from shared.core.timezone import KST


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
class TestConstants:
    def test_balance_threshold_value(self):
        assert BALANCE_THRESHOLD == Decimal("0.01")

    def test_balance_threshold_type(self):
        assert isinstance(BALANCE_THRESHOLD, Decimal)


# ------------------------------------------------------------------
# Value Object immutability
# ------------------------------------------------------------------
class TestVOImmutability:
    def test_balance_diff_frozen(self):
        bd = BalanceDiff(
            previous_cash=Decimal("100"),
            current_cash=Decimal("200"),
            difference=Decimal("100"),
            difference_pct=Decimal("100"),
        )
        with pytest.raises(AttributeError):
            bd.previous_cash = Decimal("999")

    def test_external_position_frozen(self):
        ep = ExternalPosition(
            symbol="005930",
            quantity=10,
            average_price=Decimal("50000"),
            current_price=Decimal("55000"),
        )
        with pytest.raises(AttributeError):
            ep.quantity = 99

    def test_position_diff_frozen(self):
        pd = PositionDiff(
            symbol="005930",
            local_qty=10,
            external_qty=12,
            synced=True,
            updated=True,
        )
        with pytest.raises(AttributeError):
            pd.local_qty = 999

    def test_sync_result_frozen(self):
        sr = SyncResult(
            success=True,
            balance_updated=False,
            balance_diff=None,
            positions_synced=0,
            positions_updated=0,
            position_details=[],
            warnings=[],
            errors=[],
            timestamp=datetime.now(KST),
        )
        with pytest.raises(AttributeError):
            sr.success = False


# ------------------------------------------------------------------
# compute_balance_difference
# ------------------------------------------------------------------
class TestComputeBalanceDifference:
    def test_positive_difference(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1500"))
        assert bd.difference == Decimal("500")
        assert bd.difference_pct == Decimal("50.0")

    def test_negative_difference(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("800"))
        assert bd.difference == Decimal("-200")
        assert bd.difference_pct == Decimal("-20.0")

    def test_zero_difference(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1000"))
        assert bd.difference == Decimal("0")
        assert bd.difference_pct == Decimal("0.0")

    def test_zero_previous_no_division_error(self):
        bd = compute_balance_difference(Decimal("0"), Decimal("500"))
        assert bd.difference == Decimal("500")
        assert bd.difference_pct == Decimal("0")

    def test_preserves_previous_and_current(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1234"))
        assert bd.previous_cash == Decimal("1000")
        assert bd.current_cash == Decimal("1234")

    def test_large_values(self):
        bd = compute_balance_difference(Decimal("10000000"), Decimal("15000000"))
        assert bd.difference == Decimal("5000000")
        assert bd.difference_pct == Decimal("50.0")


# ------------------------------------------------------------------
# should_update_balance
# ------------------------------------------------------------------
class TestShouldUpdateBalance:
    def test_difference_above_threshold(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1000.02"))
        assert should_update_balance(bd) is True

    def test_difference_exactly_at_threshold(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1000.01"))
        assert should_update_balance(bd) is False  # NOT > threshold

    def test_difference_below_threshold(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1000.005"))
        assert should_update_balance(bd) is False

    def test_zero_difference(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1000"))
        assert should_update_balance(bd) is False

    def test_negative_difference_above_threshold(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("999.98"))
        assert should_update_balance(bd) is True


# ------------------------------------------------------------------
# compute_position_diffs
# ------------------------------------------------------------------
class TestComputePositionDiffs:
    def test_matching_positions(self):
        local = {"005930": 10, "000660": 5}
        external = {"005930": 10, "000660": 5}
        diffs, warnings = compute_position_diffs(local, external)
        assert len(diffs) == 2
        assert all(d.updated is False for d in diffs)
        assert warnings == []

    def test_quantity_mismatch(self):
        local = {"005930": 10}
        external = {"005930": 15}
        diffs, warnings = compute_position_diffs(local, external)
        assert len(diffs) == 1
        assert diffs[0].local_qty == 10
        assert diffs[0].external_qty == 15
        assert diffs[0].updated is True
        assert warnings == []

    def test_position_closed_externally(self):
        local = {"005930": 10}
        external = {"005930": 0}
        diffs, warnings = compute_position_diffs(local, external)
        assert len(diffs) == 1
        assert diffs[0].updated is True
        assert any("closed externally" in w for w in warnings)

    def test_new_position_detected_externally(self):
        local = {}
        external = {"005930": 5}
        diffs, warnings = compute_position_diffs(local, external)
        assert len(diffs) == 1
        assert diffs[0].local_qty == 0
        assert diffs[0].external_qty == 5
        assert any("detected externally" in w for w in warnings)

    def test_empty_both(self):
        diffs, warnings = compute_position_diffs({}, {})
        assert diffs == []
        assert warnings == []

    def test_local_only_position(self):
        local = {"005930": 10}
        external = {}
        diffs, warnings = compute_position_diffs(local, external)
        assert len(diffs) == 1
        assert diffs[0].local_qty == 10
        assert diffs[0].external_qty == 0
        assert diffs[0].updated is True
        # local has non-zero, external is 0 -> closed externally warning
        assert any("closed externally" in w for w in warnings)

    def test_multiple_mixed_positions(self):
        local = {"AAA": 10, "BBB": 20, "CCC": 5}
        external = {"AAA": 10, "BBB": 25, "DDD": 7}
        diffs, warnings = compute_position_diffs(local, external)
        assert len(diffs) == 4  # AAA, BBB, CCC, DDD
        symbols = {d.symbol: d for d in diffs}
        assert symbols["AAA"].updated is False
        assert symbols["BBB"].updated is True
        assert symbols["CCC"].updated is True  # gone externally
        assert symbols["DDD"].updated is True  # new externally

    def test_results_sorted_by_symbol(self):
        local = {"CCC": 1, "AAA": 2, "BBB": 3}
        external = {"CCC": 1, "AAA": 2, "BBB": 3}
        diffs, _ = compute_position_diffs(local, external)
        symbols = [d.symbol for d in diffs]
        assert symbols == sorted(symbols)

    def test_synced_always_true(self):
        local = {"A": 1}
        external = {"A": 5}
        diffs, _ = compute_position_diffs(local, external)
        assert all(d.synced is True for d in diffs)


# ------------------------------------------------------------------
# build_sync_result
# ------------------------------------------------------------------
class TestBuildSyncResult:
    def test_success_no_positions(self):
        sr = build_sync_result(
            success=True,
            balance_updated=True,
            balance_diff=compute_balance_difference(Decimal("100"), Decimal("200")),
            position_diffs=[],
            warnings=[],
            errors=[],
        )
        assert sr.success is True
        assert sr.balance_updated is True
        assert sr.positions_synced == 0
        assert sr.positions_updated == 0
        assert isinstance(sr.timestamp, datetime)

    def test_failure_with_errors(self):
        sr = build_sync_result(
            success=False,
            balance_updated=False,
            balance_diff=None,
            position_diffs=[],
            warnings=["warn"],
            errors=["err"],
        )
        assert sr.success is False
        assert sr.errors == ["err"]
        assert sr.warnings == ["warn"]

    def test_counts_updated_positions(self):
        diffs = [
            PositionDiff(symbol="A", local_qty=10, external_qty=10, synced=True, updated=False),
            PositionDiff(symbol="B", local_qty=10, external_qty=20, synced=True, updated=True),
            PositionDiff(symbol="C", local_qty=5, external_qty=0, synced=True, updated=True),
        ]
        sr = build_sync_result(
            success=True,
            balance_updated=False,
            balance_diff=None,
            position_diffs=diffs,
            warnings=[],
            errors=[],
        )
        assert sr.positions_synced == 3
        assert sr.positions_updated == 2

    def test_balance_diff_included(self):
        bd = compute_balance_difference(Decimal("1000"), Decimal("1500"))
        sr = build_sync_result(
            success=True,
            balance_updated=True,
            balance_diff=bd,
            position_diffs=[],
            warnings=[],
            errors=[],
        )
        assert sr.balance_diff is bd

    def test_all_unchanged_zero_updated(self):
        diffs = [
            PositionDiff(symbol="A", local_qty=10, external_qty=10, synced=True, updated=False),
        ]
        sr = build_sync_result(
            success=True,
            balance_updated=False,
            balance_diff=None,
            position_diffs=diffs,
            warnings=[],
            errors=[],
        )
        assert sr.positions_updated == 0
