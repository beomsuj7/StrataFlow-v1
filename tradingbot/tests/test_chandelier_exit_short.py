"""
Tests for Chandelier Exit SHORT position fixes:
  1. update_trailing_stop for shorts must use lowest_price (not highest_price).
  2. create_adaptive_stop for shorts must set initial stop ABOVE entry.
"""
from decimal import Decimal

import pytest

from tradingbot.app.services.risk_management import (
    AdaptiveStopLoss,
    AdvancedRiskManager,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_stop(
    initial_stop: Decimal,
    atr_mult: Decimal = Decimal("2.0"),
    chandelier: bool = True,
) -> AdaptiveStopLoss:
    return AdaptiveStopLoss(
        initial_stop_price=initial_stop,
        trailing_stop_price=initial_stop,
        atr_multiplier=atr_mult,
        chandelier_exit=chandelier,
    )


# ===================================================================
# update_trailing_stop -- SHORT uses lowest_price
# ===================================================================

class TestChandelierExitShort:
    """SHORT Chandelier Exit: stop = lowest_price + ATR * mult."""

    def test_short_stop_uses_lowest_price(self):
        """Stop for short should be lowest_price + ATR*2, NOT highest."""
        # Short @ 100k, ATR = 1000, mult = 2 -> initial stop = 100k + 2k = 102k
        stop = _make_stop(Decimal("102000"))

        # Price drops to 95k (favorable for short), lowest = 95k
        new = stop.update_trailing_stop(
            current_price=Decimal("95000"),
            current_atr=Decimal("1000"),
            highest_price=Decimal("100000"),  # should be ignored for shorts
            is_long=False,
            lowest_price=Decimal("95000"),
        )

        # Expected: 95000 + 2000 = 97000 (tighter than 102k)
        assert new == Decimal("97000")

    def test_short_stop_trails_down(self):
        """As price drops (profit), stop should move DOWN (tighter)."""
        stop = _make_stop(Decimal("102000"))

        # First update: lowest = 97k -> stop = 97k + 2k = 99k (< 102k -> moves)
        stop.update_trailing_stop(
            current_price=Decimal("97000"),
            current_atr=Decimal("1000"),
            highest_price=Decimal("100000"),
            is_long=False,
            lowest_price=Decimal("97000"),
        )
        assert stop.trailing_stop_price == Decimal("99000")

        # Second update: lowest = 94k -> stop = 94k + 2k = 96k (< 99k -> moves)
        stop.update_trailing_stop(
            current_price=Decimal("94000"),
            current_atr=Decimal("1000"),
            highest_price=Decimal("100000"),
            is_long=False,
            lowest_price=Decimal("94000"),
        )
        assert stop.trailing_stop_price == Decimal("96000")

    def test_short_stop_does_not_move_unfavorably(self):
        """Stop should NOT move UP when price bounces (only moves in protective direction)."""
        stop = _make_stop(Decimal("99000"))

        # Price bounces up: lowest still 97k -> stop = 97k + 2k = 99k
        # Then lowest 98k -> stop = 100k -- BUT that's worse, so min() keeps 99k
        stop.update_trailing_stop(
            current_price=Decimal("98000"),
            current_atr=Decimal("1000"),
            highest_price=Decimal("100000"),
            is_long=False,
            lowest_price=Decimal("98000"),  # 98k + 2k = 100k > 99k -> no move
        )
        assert stop.trailing_stop_price == Decimal("99000")  # Unchanged

    def test_short_should_exit_when_price_above_stop(self):
        """Short exits when price >= stop."""
        stop = _make_stop(Decimal("102000"))
        assert stop.should_exit(Decimal("103000"), is_long=False) is True
        assert stop.should_exit(Decimal("102000"), is_long=False) is True
        assert stop.should_exit(Decimal("101000"), is_long=False) is False


# ===================================================================
# Long positions -- unchanged behavior (regression)
# ===================================================================

class TestChandelierExitLongRegression:
    """Long Chandelier Exit must still work correctly."""

    def test_long_stop_uses_highest_price(self):
        """Long: stop = highest_price - ATR*2."""
        stop = _make_stop(Decimal("68000"))

        new = stop.update_trailing_stop(
            current_price=Decimal("75000"),
            current_atr=Decimal("1000"),
            highest_price=Decimal("76000"),
            is_long=True,
        )
        # 76000 - 2000 = 74000  (> 68000 -> moves up)
        assert new == Decimal("74000")

    def test_long_stop_does_not_lower(self):
        """Long stop only moves UP, never down."""
        stop = _make_stop(Decimal("74000"))

        stop.update_trailing_stop(
            current_price=Decimal("73000"),
            current_atr=Decimal("1000"),
            highest_price=Decimal("75000"),
            is_long=True,
        )
        # 75000 - 2000 = 73000 < 74000 -> stays at 74000
        assert stop.trailing_stop_price == Decimal("74000")


# ===================================================================
# create_adaptive_stop -- SHORT initial stop placement
# ===================================================================

class TestCreateAdaptiveStopShort:
    """create_adaptive_stop must place initial stop ABOVE entry for shorts."""

    def test_short_initial_stop_above_entry(self):
        """Short: initial_stop = entry + ATR * mult."""
        mgr = AdvancedRiskManager()
        stop = mgr.create_adaptive_stop(
            entry_price=Decimal("100000"),
            initial_atr=Decimal("1000"),
            atr_multiplier=Decimal("2.0"),
            is_long=False,
        )
        # 100000 + 1000*2 = 102000
        assert stop.initial_stop_price == Decimal("102000")
        assert stop.trailing_stop_price == Decimal("102000")

    def test_long_initial_stop_below_entry(self):
        """Long: initial_stop = entry - ATR * mult (unchanged)."""
        mgr = AdvancedRiskManager()
        stop = mgr.create_adaptive_stop(
            entry_price=Decimal("100000"),
            initial_atr=Decimal("1000"),
            atr_multiplier=Decimal("2.0"),
            is_long=True,
        )
        assert stop.initial_stop_price == Decimal("98000")

    def test_default_is_long(self):
        """Without is_long, default to True (backward compatible)."""
        mgr = AdvancedRiskManager()
        stop = mgr.create_adaptive_stop(
            entry_price=Decimal("100000"),
            initial_atr=Decimal("1000"),
        )
        # Default is_long=True -> stop below entry
        assert stop.initial_stop_price == Decimal("98000")
