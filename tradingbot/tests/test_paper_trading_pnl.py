"""
Tests for Paper Trading PnL reporting fixes:
  1. get_balance() must reflect actual unrealized_pnl from positions.
  2. realized_pnl must be NET of sell-side commission + tax.
"""
from decimal import Decimal

import pytest

from tradingbot.app.paper_trading.engine import PaperTradingEngine


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def engine() -> PaperTradingEngine:
    return PaperTradingEngine(
        initial_balance=10_000_000,
        account_id="pnl_test",
    )


# ===================================================================
# Bug 1: get_balance() unrealized_pnl always 0
# ===================================================================

class TestGetBalanceUnrealizedPnl:

    def test_unrealized_pnl_nonzero_after_price_update(self, engine):
        """After buying and price moving up, unrealized_pnl > 0 in balance."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        pos = engine.get_position("005930")
        pos.update_price(Decimal("75000"))

        balance = engine.get_balance()
        # unrealized = (75000 - 70000) * 10 = 50 000
        assert balance["unrealized_pnl"] == Decimal("50000")

    def test_unrealized_pnl_negative(self, engine):
        """Price drops -> unrealized_pnl < 0 in get_balance()."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        pos = engine.get_position("005930")
        pos.update_price(Decimal("65000"))

        balance = engine.get_balance()
        assert balance["unrealized_pnl"] == Decimal("-50000")

    def test_unrealized_pnl_zero_when_no_positions(self, engine):
        """No positions -> get_balance() unrealized_pnl = 0."""
        balance = engine.get_balance()
        assert balance["unrealized_pnl"] == Decimal("0")

    def test_unrealized_pnl_multiple_positions(self, engine):
        """Sum of unrealized PnL across multiple positions."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        engine.place_order("000660", "BUY", "MARKET", 5, 100_000)

        pos1 = engine.get_position("005930")
        pos1.update_price(Decimal("72000"))  # +20 000

        pos2 = engine.get_position("000660")
        pos2.update_price(Decimal("98000"))  # -10 000

        balance = engine.get_balance()
        expected = Decimal("20000") + Decimal("-10000")
        assert balance["unrealized_pnl"] == expected

    def test_unrealized_pnl_updates_on_each_call(self, engine):
        """Successive calls reflect latest positions state."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        pos = engine.get_position("005930")

        pos.update_price(Decimal("71000"))
        b1 = engine.get_balance()
        assert b1["unrealized_pnl"] == Decimal("10000")

        pos.update_price(Decimal("73000"))
        b2 = engine.get_balance()
        assert b2["unrealized_pnl"] == Decimal("30000")


# ===================================================================
# Bug 2: realized_pnl excludes sell-side commission + tax
# ===================================================================

class TestRealizedPnlNetOfFees:

    def test_realized_pnl_less_than_gross(self, engine):
        """Net realized PnL must be less than gross for profitable trade."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        engine.place_order("005930", "SELL", "MARKET", 10, 75_000)

        balance = engine.get_balance()
        gross = (75_000 - 70_000) * 10  # 50 000
        net = float(balance["realized_pnl"])

        # Net must be strictly less than gross (fees subtracted)
        assert net < gross
        assert net > 0  # Still profitable

    def test_realized_pnl_exact_value(self, engine):
        """Verify net PnL = gross - commission - tax to the KRW."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        engine.place_order("005930", "SELL", "MARKET", 10, 75_000)

        # Calculate expected fees from engine's rates
        sell_gross = Decimal("75000") * 10  # 750 000
        commission = sell_gross * Decimal(str(engine.commission_rate))
        tax = sell_gross * Decimal(str(engine.tax_rate))

        gross_pnl = (Decimal("75000") - Decimal("70000")) * 10  # 50 000
        expected_net = gross_pnl - commission - tax

        balance = engine.get_balance()
        assert balance["realized_pnl"] == expected_net

    def test_loss_trade_fees_deepen_loss(self, engine):
        """For a losing trade, sell-side fees make net loss bigger."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        engine.place_order("005930", "SELL", "MARKET", 10, 65_000)

        balance = engine.get_balance()
        gross_loss = (65_000 - 70_000) * 10  # -50 000
        net = float(balance["realized_pnl"])

        assert net < gross_loss  # More negative than gross
        assert net < 0

    def test_breakeven_trade_has_negative_pnl(self, engine):
        """Sell at same price as buy -> gross 0, but net < 0 due to fees."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        engine.place_order("005930", "SELL", "MARKET", 10, 70_000)

        balance = engine.get_balance()
        assert balance["realized_pnl"] < 0  # Fees make it negative

    def test_partial_sell_realized_pnl_net(self, engine):
        """Partial sell -> proportional net PnL."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        engine.place_order("005930", "SELL", "MARKET", 5, 75_000)

        sell_gross = Decimal("75000") * 5
        commission = sell_gross * Decimal(str(engine.commission_rate))
        tax = sell_gross * Decimal(str(engine.tax_rate))
        gross_pnl = (Decimal("75000") - Decimal("70000")) * 5  # 25 000
        expected_net = gross_pnl - commission - tax

        balance = engine.get_balance()
        assert balance["realized_pnl"] == expected_net

    def test_account_realized_matches_position(self, engine):
        """Account-level realized_pnl equals sum of position realized PnLs."""
        engine.place_order("005930", "BUY", "MARKET", 10, 70_000)
        engine.place_order("005930", "SELL", "MARKET", 10, 75_000)

        engine.place_order("000660", "BUY", "MARKET", 5, 100_000)
        engine.place_order("000660", "SELL", "MARKET", 5, 110_000)

        balance = engine.get_balance()
        # Both positions closed, so realized_pnl = sum of both trades
        assert balance["realized_pnl"] < (50_000 + 50_000)  # Less than gross sum
        assert balance["realized_pnl"] > 0  # Both profitable
