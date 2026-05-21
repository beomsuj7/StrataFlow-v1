"""
Test suite for Portfolio entry-cost PnL fix (Cycle 56)

Verifies that realized_pnl and unrealized_pnl correctly include
entry-side transaction costs (commission, slippage, exchange_fee, tax).

Before fix:
  - avg_entry_price = fill.fill_price (raw, no costs)
  - realized_pnl overestimated by entry-side costs on every round-trip
  - unrealized_pnl overestimated by entry_costs on all open positions

After fix:
  - Position.entry_costs tracks cumulative entry-side costs
  - realized_pnl subtracts proportional entry_costs on close
  - unrealized_pnl subtracts entry_costs in update_market_value

Tests:
1. Long round-trip: realized_pnl includes buy-side costs
2. Short round-trip: realized_pnl includes sell-side entry costs
3. Unrealized PnL for open long subtracts entry_costs
4. Multiple buys accumulate entry_costs correctly
5. Partial close uses proportional entry_costs
6. Cash still tracked correctly (not affected by fix)
7. Zero-cost trade (no commission) works as before
8. entry_costs field defaults to zero
"""
import pytest
from decimal import Decimal
from datetime import datetime

from shared.backtesting.portfolio import Portfolio, Position
from shared.backtesting.events import FillEvent, OrderDirection, EventType


def _make_fill(
    symbol: str,
    direction: OrderDirection,
    quantity: int,
    fill_price: Decimal,
    commission: Decimal = Decimal("0"),
    slippage: Decimal = Decimal("0"),
    exchange_fee: Decimal = Decimal("0"),
    transaction_tax: Decimal = Decimal("0"),
    ts: datetime = None,
) -> FillEvent:
    """Create a FillEvent for testing."""
    return FillEvent(
        event_type=EventType.FILL,
        timestamp=ts or datetime(2025, 1, 15, 9, 0),
        symbol=symbol,
        direction=direction,
        quantity=quantity,
        fill_price=fill_price,
        commission=commission,
        slippage=slippage,
        exchange_fee=exchange_fee,
        transaction_tax=transaction_tax,
    )


class TestLongRoundTripPnL:
    """Verify long round-trip realized_pnl includes buy-side costs."""

    def test_long_realized_pnl_subtracts_buy_costs(self):
        """
        Buy 100 @ 1000 with 150 commission -> total outlay = 100,150
        Sell 100 @ 1100 with 165 commission -> proceeds = 109,835
        realized_pnl should be 109,835 - 100,000 - 150 = 9,685
        (NOT 109,835 - 100,000 = 9,835 as before)
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        buy_fill = _make_fill(
            "005930", OrderDirection.BUY, 100,
            Decimal("1000"), commission=Decimal("150"),
        )
        portfolio.update_from_fill(buy_fill)

        sell_fill = _make_fill(
            "005930", OrderDirection.SELL, 100,
            Decimal("1100"), commission=Decimal("165"),
        )
        portfolio.update_from_fill(sell_fill)

        # proceeds = 100 * 1100 - 165 = 109835
        # cost_basis = 100 * 1000 = 100000
        # entry_cost_share = 150
        # net_pnl = 109835 - 100000 - 150 = 9685
        assert portfolio.realized_pnl == Decimal("9685")

    def test_long_realized_pnl_regression_not_overestimated(self):
        """
        The old code would compute: proceeds - cost_basis = 109835 - 100000 = 9835.
        The new code must return a LOWER value that includes buy costs.
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        buy_fill = _make_fill(
            "005930", OrderDirection.BUY, 100,
            Decimal("1000"), commission=Decimal("150"),
        )
        portfolio.update_from_fill(buy_fill)

        sell_fill = _make_fill(
            "005930", OrderDirection.SELL, 100,
            Decimal("1100"), commission=Decimal("165"),
        )
        portfolio.update_from_fill(sell_fill)

        old_wrong_pnl = Decimal("9835")  # proceeds(109835) - cost_basis(100000)
        assert portfolio.realized_pnl < old_wrong_pnl
        assert portfolio.realized_pnl == old_wrong_pnl - Decimal("150")


class TestShortRoundTripPnL:
    """Verify short round-trip realized_pnl includes sell-side entry costs."""

    def test_short_realized_pnl_subtracts_entry_costs(self):
        """
        Short sell 100 @ 1000 with 200 commission -> proceeds = 99,800 to cash
        Cover buy 100 @ 900 with 135 commission -> cost = 90,135 from cash
        realized_pnl should include the 200 entry cost:
          cost_basis = 100 * 1000 = 100,000
          cover_cost = 100 * 900 = 90,000
          net_pnl = 100,000 - 90,000 - 135(cover) - 200(entry) = 9,665
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        sell_fill = _make_fill(
            "005930", OrderDirection.SELL, 100,
            Decimal("1000"), commission=Decimal("200"),
        )
        portfolio.update_from_fill(sell_fill)

        buy_fill = _make_fill(
            "005930", OrderDirection.BUY, 100,
            Decimal("900"), commission=Decimal("135"),
        )
        portfolio.update_from_fill(buy_fill)

        assert portfolio.realized_pnl == Decimal("9665")


class TestUnrealizedPnLWithEntryCosts:
    """Verify unrealized_pnl subtracts entry_costs for open positions."""

    def test_unrealized_pnl_includes_entry_costs(self):
        """
        Buy 100 @ 1000 with 150 commission.
        Market price stays at 1000 -> unrealized_pnl should be -150 (not 0).
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        buy_fill = _make_fill(
            "005930", OrderDirection.BUY, 100,
            Decimal("1000"), commission=Decimal("150"),
        )
        portfolio.update_from_fill(buy_fill)

        pos = portfolio.get_position("005930")
        pos.update_market_value(Decimal("1000"))

        assert pos.unrealized_pnl == Decimal("-150")

    def test_unrealized_pnl_profitable_after_costs(self):
        """
        Buy 100 @ 1000 with 150 commission. Price rises to 1100.
        unrealized_pnl = (1100*100) - (1000*100) - 150 = 9850
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        buy_fill = _make_fill(
            "005930", OrderDirection.BUY, 100,
            Decimal("1000"), commission=Decimal("150"),
        )
        portfolio.update_from_fill(buy_fill)

        pos = portfolio.get_position("005930")
        pos.update_market_value(Decimal("1100"))

        assert pos.unrealized_pnl == Decimal("9850")


class TestMultipleBuysEntryCosts:
    """Verify entry_costs accumulate across multiple buys."""

    def test_entry_costs_accumulate_on_add(self):
        """
        Buy 50 @ 1000, commission=100.
        Buy 50 @ 1100, commission=110.
        entry_costs should be 210.
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        fill1 = _make_fill(
            "005930", OrderDirection.BUY, 50,
            Decimal("1000"), commission=Decimal("100"),
        )
        portfolio.update_from_fill(fill1)

        fill2 = _make_fill(
            "005930", OrderDirection.BUY, 50,
            Decimal("1100"), commission=Decimal("110"),
        )
        portfolio.update_from_fill(fill2)

        pos = portfolio.get_position("005930")
        assert pos.entry_costs == Decimal("210")
        assert pos.quantity == 100

    def test_accumulated_costs_reflected_in_close(self):
        """
        Two buys (total entry_costs=210), then sell all.
        realized_pnl must subtract the full 210.
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        fill1 = _make_fill("005930", OrderDirection.BUY, 50, Decimal("1000"), commission=Decimal("100"))
        portfolio.update_from_fill(fill1)
        fill2 = _make_fill("005930", OrderDirection.BUY, 50, Decimal("1100"), commission=Decimal("110"))
        portfolio.update_from_fill(fill2)

        # avg_entry_price = (50*1000 + 50*1100) / 100 = 1050
        # Sell all at 1200, commission=180
        sell_fill = _make_fill("005930", OrderDirection.SELL, 100, Decimal("1200"), commission=Decimal("180"))
        portfolio.update_from_fill(sell_fill)

        # proceeds = 100*1200 - 180 = 119820
        # cost_basis = 100*1050 = 105000
        # entry_cost_share = 210 (all of it)
        # net_pnl = 119820 - 105000 - 210 = 14610
        assert portfolio.realized_pnl == Decimal("14610")


class TestPartialClose:
    """Verify partial close uses proportional entry_costs."""

    def test_partial_sell_uses_proportional_entry_costs(self):
        """
        Buy 100 @ 1000, commission=200.
        Sell 50 @ 1100, commission=82.
        -> entry_cost_share = 200 * (50/100) = 100
        """
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        buy_fill = _make_fill("005930", OrderDirection.BUY, 100, Decimal("1000"), commission=Decimal("200"))
        portfolio.update_from_fill(buy_fill)

        sell_fill = _make_fill("005930", OrderDirection.SELL, 50, Decimal("1100"), commission=Decimal("82"))
        portfolio.update_from_fill(sell_fill)

        # proceeds = 50*1100 - 82 = 54918
        # cost_basis = 50*1000 = 50000
        # entry_cost_share = 200 * 50/100 = 100
        # net_pnl = 54918 - 50000 - 100 = 4818
        assert portfolio.realized_pnl == Decimal("4818")

        # Remaining position should have 100 entry_costs left
        pos = portfolio.get_position("005930")
        assert pos is not None
        assert pos.quantity == 50
        assert pos.entry_costs == Decimal("100")


class TestCashTracking:
    """Verify cash flow is unaffected by the entry_costs fix."""

    def test_cash_correct_after_long_round_trip(self):
        """Cash must match: initial - buy_net_value + sell_net_value."""
        initial = Decimal("10000000")
        portfolio = Portfolio(initial_capital=initial)

        buy_fill = _make_fill("005930", OrderDirection.BUY, 100, Decimal("1000"), commission=Decimal("150"))
        portfolio.update_from_fill(buy_fill)
        # cash -= 100*1000 + 150 = 100150
        assert portfolio.cash == initial - Decimal("100150")

        sell_fill = _make_fill("005930", OrderDirection.SELL, 100, Decimal("1100"), commission=Decimal("165"))
        portfolio.update_from_fill(sell_fill)
        # cash += 100*1100 - 165 = 109835
        assert portfolio.cash == initial - Decimal("100150") + Decimal("109835")


class TestZeroCostTrade:
    """Verify trades with zero commission still work."""

    def test_zero_commission_round_trip(self):
        """No commission -> realized_pnl = raw price gain only."""
        portfolio = Portfolio(initial_capital=Decimal("10000000"))

        buy_fill = _make_fill("005930", OrderDirection.BUY, 100, Decimal("1000"))
        portfolio.update_from_fill(buy_fill)

        sell_fill = _make_fill("005930", OrderDirection.SELL, 100, Decimal("1100"))
        portfolio.update_from_fill(sell_fill)

        # proceeds = 110000, cost_basis = 100000, entry_costs = 0
        assert portfolio.realized_pnl == Decimal("10000")


class TestPositionEntryCostsDefault:
    """Verify Position.entry_costs defaults to zero."""

    def test_default_entry_costs(self):
        pos = Position(
            symbol="005930",
            quantity=100,
            avg_entry_price=Decimal("70000"),
            entry_time=datetime(2025, 1, 15),
        )
        assert pos.entry_costs == Decimal("0")
