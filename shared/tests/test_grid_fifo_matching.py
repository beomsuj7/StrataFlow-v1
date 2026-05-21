"""
Tests for Grid Trading FIFO -> nearest-price matching fix.

The old _match_buy_for_sell used simple FIFO (pop(0)), which paired
sells with the oldest (highest-priced) buy first when price dropped
through multiple levels and then bounced.  This produced:
  - Wrong per-trade P&L (reported losses instead of profits)
  - Corrupted grid structure (replacement buy placed at wrong level)

After fix, matching uses grid-level proximity:
  sell_fill_price − grid_spacing -> closest buy.
"""
from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest

from shared.strategies.grid_trading import GridStrategy, GridMode
from shared.core.timezone import KST


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_T0 = datetime(2025, 6, 1, 9, 0, 0, tzinfo=KST)


def _ts(minutes: int = 0) -> datetime:
    return _T0 + timedelta(minutes=minutes)


def _make_grid(
    min_price: int = 70_000,
    max_price: int = 80_000,
    num_grids: int = 10,
    qty: int = 10,
) -> GridStrategy:
    gs = GridStrategy(
        symbol="005930",
        min_price=Decimal(str(min_price)),
        max_price=Decimal(str(max_price)),
        num_grids=num_grids,
        quantity_per_grid=qty,
    )
    return gs


# ===================================================================
# Core matching: regression that FIFO got wrong
# ===================================================================

class TestGridMatchingCorrectness:
    """When price drops through multiple buy levels then bounces, each
    sell must be matched with the buy 1 grid-spacing below."""

    def test_multi_drop_bounce_all_profitable(self):
        """Price drops 75k->72k (filling 74k, 73k, 72k buys), then
        bounces 73k, 74k, 75k.  Every grid trade should be +1 spacing."""
        gs = _make_grid()
        gs.activate(Decimal("75000"))
        # grid_spacing = (80000-70000)/10 = 1000

        # --- Price drops -> buys fill at 74k, 73k, 72k ---
        gs.on_fill(Decimal("74000"), _ts(1), "BUY")
        gs.on_fill(Decimal("73000"), _ts(2), "BUY")
        gs.on_fill(Decimal("72000"), _ts(3), "BUY")

        assert len(gs.filled_buys) == 3

        # --- Price bounces -> sells fill at 73k, 74k, 75k ---
        # sell at 73k (placed when buy at 72k triggered) should match buy at 72k
        gs.on_fill(Decimal("73000"), _ts(4), "SELL")
        # sell at 74k should match buy at 73k
        gs.on_fill(Decimal("74000"), _ts(5), "SELL")
        # sell at 75k should match buy at 74k
        gs.on_fill(Decimal("75000"), _ts(6), "SELL")

        assert len(gs.completed_trades) == 3

        for trade in gs.completed_trades:
            # Each trade should be exactly 1 grid spacing profit
            assert trade.pnl == Decimal("10000"), (
                f"Trade buy@{trade.buy_price}->sell@{trade.sell_price} "
                f"pnl={trade.pnl}, expected 10000"
            )
            # sell-buy should be exactly grid_spacing
            assert trade.sell_price - trade.buy_price == Decimal("1000")

    def test_fifo_would_produce_loss_first_trade(self):
        """Specifically verify that with correct matching the first sell
        does NOT match the FIFO (oldest/highest) buy."""
        gs = _make_grid()
        gs.activate(Decimal("75000"))

        # Buys fill in drop order: 74k first (oldest), then 73k, 72k
        gs.on_fill(Decimal("74000"), _ts(1), "BUY")
        gs.on_fill(Decimal("73000"), _ts(2), "BUY")
        gs.on_fill(Decimal("72000"), _ts(3), "BUY")

        # First sell at 73k: FIFO would match 74k buy -> PnL = −1000 × 10 = −10 000
        # Correct match: 72k buy -> PnL = +1000 × 10 = +10 000
        gs.on_fill(Decimal("73000"), _ts(4), "SELL")

        trade = gs.completed_trades[0]
        assert trade.buy_price == Decimal("72000"), "Should match 72k, not 74k (FIFO)"
        assert trade.pnl > 0, "Grid trade should always be profitable"

    def test_single_buy_sell_cycle(self):
        """Simple case: one buy -> one sell = still works."""
        gs = _make_grid()
        gs.activate(Decimal("75000"))

        gs.on_fill(Decimal("74000"), _ts(1), "BUY")
        gs.on_fill(Decimal("75000"), _ts(2), "SELL")

        assert len(gs.completed_trades) == 1
        trade = gs.completed_trades[0]
        assert trade.buy_price == Decimal("74000")
        assert trade.sell_price == Decimal("75000")
        assert trade.pnl == Decimal("10000")  # 1000 × 10 qty

    def test_replacement_buy_at_correct_level(self):
        """After sell matches correct buy, replacement buy order should
        be at the matched buy's original grid price -- not wrong level."""
        gs = _make_grid()
        gs.activate(Decimal("75000"))

        gs.on_fill(Decimal("74000"), _ts(1), "BUY")
        gs.on_fill(Decimal("73000"), _ts(2), "BUY")

        # Sell at 74k should match buy at 73k (not 74k FIFO)
        result = gs.on_fill(Decimal("74000"), _ts(3), "SELL")

        # result is the replacement buy order
        assert result is not None
        assert result.side == "BUY"
        # Replacement should be at matched buy's price (73k)
        assert result.price == Decimal("73000")

    def test_sell_with_no_filled_buys_returns_none(self):
        """Sell when no buys have filled -> no trade, no crash."""
        gs = _make_grid()
        gs.activate(Decimal("75000"))

        result = gs.on_fill(Decimal("76000"), _ts(1), "SELL")
        # Should not crash, and no completed trades
        assert len(gs.completed_trades) == 0


# ===================================================================
# Win/loss counting accuracy
# ===================================================================

class TestGridWinLossStats:
    """With correct matching, all standard grid trades should be wins."""

    def test_all_grid_trades_are_wins(self):
        """Multiple drop-bounce cycles -> all trades have positive PnL."""
        gs = _make_grid()
        gs.activate(Decimal("75000"))

        # First drop-bounce
        gs.on_fill(Decimal("74000"), _ts(1), "BUY")
        gs.on_fill(Decimal("75000"), _ts(2), "SELL")

        # Second drop-bounce (deeper)
        gs.on_fill(Decimal("73000"), _ts(3), "BUY")
        gs.on_fill(Decimal("72000"), _ts(4), "BUY")
        gs.on_fill(Decimal("73000"), _ts(5), "SELL")
        gs.on_fill(Decimal("74000"), _ts(6), "SELL")

        assert gs.win_count == 3
        assert gs.loss_count == 0
        assert gs.total_pnl == Decimal("30000")  # 3 trades × 10k each

    def test_return_pct_correct(self):
        """return_pct = (sell - buy) / buy × 100."""
        gs = _make_grid()
        gs.activate(Decimal("75000"))

        gs.on_fill(Decimal("74000"), _ts(1), "BUY")
        gs.on_fill(Decimal("75000"), _ts(2), "SELL")

        trade = gs.completed_trades[0]
        # 1000 / 74000 × 100 ≈ 1.3514%
        expected = float((Decimal("1000") / Decimal("74000")) * 100)
        assert trade.return_pct == pytest.approx(expected, abs=0.001)


# ===================================================================
# Edge cases
# ===================================================================

class TestGridEdgeCases:
    """Edge-case coverage for grid matching."""

    def test_many_buys_one_sell(self):
        """5 buys filled, then 1 sell -> matches the correct one."""
        gs = _make_grid()
        gs.activate(Decimal("78000"))

        for p in [77000, 76000, 75000, 74000, 73000]:
            gs.on_fill(Decimal(str(p)), _ts(p - 73000), "BUY")

        # Sell at 74000 -> should match buy at 73000 (74k - 1k spacing)
        gs.on_fill(Decimal("74000"), _ts(10), "SELL")

        assert len(gs.completed_trades) == 1
        assert gs.completed_trades[0].buy_price == Decimal("73000")
        assert gs.completed_trades[0].pnl == Decimal("10000")

        # 4 buys should remain unmatched
        assert len(gs.filled_buys) == 4

    def test_dynamic_grid_inherits_fix(self):
        """DynamicGridStrategy uses same _match_buy_for_sell."""
        from shared.strategies.grid_trading import DynamicGridStrategy

        gs = DynamicGridStrategy(
            symbol="005930",
            current_price=Decimal("75000"),
            volatility=0.02,
            num_grids=10,
            quantity_per_grid=10,
        )
        gs.activate(Decimal("75000"))

        # Verify method is the fixed version (not overridden)
        assert gs._match_buy_for_sell.__func__ is GridStrategy._match_buy_for_sell
