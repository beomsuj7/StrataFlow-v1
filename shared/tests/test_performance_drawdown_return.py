"""
Tests for PerformanceAnalyzer fixes:
  1. Drawdown must always consider initial_capital as potential peak.
  2. Short trade return_pct must use entry proceeds as denominator.
"""
from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest

from shared.backtesting.events import (
    EventType,
    FillEvent,
    OrderDirection,
    PortfolioUpdateEvent,
)
from shared.core.timezone import KST
from shared.backtesting.performance import PerformanceAnalyzer


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_T0 = datetime(2025, 1, 2, 9, 0, 0, tzinfo=KST)


def _ts(day_offset: int = 0) -> datetime:
    return _T0 + timedelta(days=day_offset)


def _make_snapshot(
    equity: float,
    cash: float | None = None,
    timestamp: datetime | None = None,
) -> PortfolioUpdateEvent:
    """Minimal PortfolioUpdateEvent for testing record_snapshot."""
    return PortfolioUpdateEvent(
        event_type=EventType.PORTFOLIO_UPDATE,
        timestamp=timestamp or _T0,
        equity=Decimal(str(equity)),
        cash=Decimal(str(cash if cash is not None else equity)),
        positions_value=Decimal("0"),
        num_positions=0,
    )


def _make_fill(
    symbol: str,
    direction: OrderDirection,
    qty: int,
    price: float,
    timestamp: datetime | None = None,
    commission: float = 0.0,
) -> FillEvent:
    return FillEvent(
        event_type=EventType.FILL,
        timestamp=timestamp or _T0,
        symbol=symbol,
        direction=direction,
        quantity=qty,
        fill_price=Decimal(str(price)),
        commission=Decimal(str(commission)),
    )


# ===================================================================
# Drawdown: initial_capital must always be considered as peak
# ===================================================================

class TestDrawdownInitialCapitalPeak:
    """Drawdown must be measured from max(initial_capital, equity_curve)."""

    def test_first_snapshot_below_initial_capital(self):
        """If the very first equity is below initial capital, drawdown should
        be measured from initial_capital (10 000 000), not from the snapshot."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        # First snapshot: equity already dropped to 9.5M
        snap = _make_snapshot(9_500_000, timestamp=_ts(0))
        analyzer.record_snapshot(snap, _ts(0))

        point = analyzer.equity_curve[-1]
        # drawdown = 9.5M - 10M = -500 000
        assert point["drawdown"] == pytest.approx(-500_000, abs=1)
        # drawdown_pct = -500_000 / 10M * 100 = -5%
        assert point["drawdown_pct"] == pytest.approx(-5.0, abs=0.01)

    def test_second_snapshot_still_below_initial_capital(self):
        """Multiple snapshots below initial capital: peak stays at initial."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        analyzer.record_snapshot(_make_snapshot(9_500_000, timestamp=_ts(0)), _ts(0))
        analyzer.record_snapshot(_make_snapshot(9_200_000, timestamp=_ts(1)), _ts(1))

        point = analyzer.equity_curve[-1]
        # drawdown from 10M -> 9.2M = -800 000 = -8%
        assert point["drawdown"] == pytest.approx(-800_000, abs=1)
        assert point["drawdown_pct"] == pytest.approx(-8.0, abs=0.01)

    def test_equity_exceeds_initial_then_drops(self):
        """When equity goes above initial_capital, peak should follow."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        analyzer.record_snapshot(_make_snapshot(11_000_000, timestamp=_ts(0)), _ts(0))
        analyzer.record_snapshot(_make_snapshot(10_500_000, timestamp=_ts(1)), _ts(1))

        point = analyzer.equity_curve[-1]
        # peak = 11M (from curve, which > initial), drawdown = 10.5M - 11M = -500k
        assert point["drawdown"] == pytest.approx(-500_000, abs=1)
        assert point["drawdown_pct"] == pytest.approx(-500_000 / 11_000_000 * 100, abs=0.01)

    def test_no_drawdown_when_equity_at_initial(self):
        """If equity == initial_capital, drawdown is 0."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        analyzer.record_snapshot(_make_snapshot(10_000_000, timestamp=_ts(0)), _ts(0))

        point = analyzer.equity_curve[-1]
        assert point["drawdown"] == 0.0
        assert point["drawdown_pct"] == 0.0

    def test_max_drawdown_in_metrics(self):
        """calculate_metrics max_drawdown_pct reflects initial_capital peak."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        # Sequence: drops to 9M then recovers slightly
        for i, eq in enumerate([9_000_000, 9_100_000, 9_500_000]):
            analyzer.record_snapshot(_make_snapshot(eq, timestamp=_ts(i)), _ts(i))

        metrics = analyzer.calculate_metrics()
        # worst drawdown: 9M vs 10M = -10%
        assert metrics["max_drawdown_pct"] == pytest.approx(-10.0, abs=0.01)


# ===================================================================
# Short trade return_pct: denominator = entry proceeds
# ===================================================================

class TestShortReturnPercentage:
    """Short trade return_pct must use entry (sell) proceeds as denominator."""

    def test_short_profitable_return(self):
        """Short at 100 000, cover at 50 000 -> 50% return, not 100%."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        # Open short: SELL 10 @ 100 000
        sell = _make_fill("005930", OrderDirection.SELL, 10, 100_000, timestamp=_ts(0))
        analyzer.record_fill(sell)

        # Cover: BUY 10 @ 50 000
        buy = _make_fill("005930", OrderDirection.BUY, 10, 50_000, timestamp=_ts(1))
        analyzer.record_fill(buy)

        assert len(analyzer.closed_trades) == 1
        trade = analyzer.closed_trades[0]

        # PnL = (100k - 50k) * 10 = 500 000
        assert trade.pnl == Decimal("500000")

        # return = 500k / (100k * 10) * 100 = 50%  (NOT 100%)
        assert trade.return_pct == pytest.approx(50.0, abs=0.01)

    def test_short_losing_return(self):
        """Short at 100 000, cover at 200 000 -> −100% return, not −50%."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        sell = _make_fill("005930", OrderDirection.SELL, 10, 100_000, timestamp=_ts(0))
        analyzer.record_fill(sell)

        buy = _make_fill("005930", OrderDirection.BUY, 10, 200_000, timestamp=_ts(1))
        analyzer.record_fill(buy)

        trade = analyzer.closed_trades[0]

        # PnL = (100k - 200k) * 10 = -1 000 000
        assert trade.pnl == Decimal("-1000000")

        # return = -1M / (100k * 10) * 100 = -100%  (NOT -50%)
        assert trade.return_pct == pytest.approx(-100.0, abs=0.01)

    def test_short_small_profit_return(self):
        """Short at 50 000, cover at 48 000 -> 4% return."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        sell = _make_fill("005930", OrderDirection.SELL, 100, 50_000, timestamp=_ts(0))
        analyzer.record_fill(sell)

        buy = _make_fill("005930", OrderDirection.BUY, 100, 48_000, timestamp=_ts(1))
        analyzer.record_fill(buy)

        trade = analyzer.closed_trades[0]
        # gross_pnl = (50k - 48k) * 100 = 200 000
        # proceeds = 50k * 100 = 5M
        # return = 200k / 5M * 100 = 4%
        assert trade.return_pct == pytest.approx(4.0, abs=0.01)

    def test_long_return_unchanged(self):
        """Long trade return_pct is still cost_basis-based (unchanged)."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        buy = _make_fill("005930", OrderDirection.BUY, 10, 70_000, timestamp=_ts(0))
        analyzer.record_fill(buy)

        sell = _make_fill("005930", OrderDirection.SELL, 10, 77_000, timestamp=_ts(1))
        analyzer.record_fill(sell)

        trade = analyzer.closed_trades[0]
        # return = (77k - 70k) * 10 / (70k * 10) * 100 = 10%
        assert trade.return_pct == pytest.approx(10.0, abs=0.01)

    def test_short_with_commission_pnl(self):
        """Short trade net PnL subtracts costs; return_pct uses gross/proceeds."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        sell = _make_fill(
            "005930", OrderDirection.SELL, 10, 100_000,
            timestamp=_ts(0), commission=150,
        )
        analyzer.record_fill(sell)

        buy = _make_fill(
            "005930", OrderDirection.BUY, 10, 80_000,
            timestamp=_ts(1), commission=120,
        )
        analyzer.record_fill(buy)

        trade = analyzer.closed_trades[0]
        # gross = (100k - 80k) * 10 = 200 000
        # net = 200_000 - 120 (cover commission) - 150 (entry commission proportional, 10/10=all)
        assert float(trade.pnl) == pytest.approx(200_000 - 120 - 150, abs=1)

        # return_pct = gross / proceeds * 100 = 200k / 1M * 100 = 20%
        assert trade.return_pct == pytest.approx(20.0, abs=0.01)

    def test_partial_short_cover(self):
        """Cover half of a short -> return_pct correct for partial."""
        analyzer = PerformanceAnalyzer(initial_capital=Decimal("10000000"))

        sell = _make_fill("005930", OrderDirection.SELL, 100, 50_000, timestamp=_ts(0))
        analyzer.record_fill(sell)

        # Cover 50 of 100
        buy = _make_fill("005930", OrderDirection.BUY, 50, 45_000, timestamp=_ts(1))
        analyzer.record_fill(buy)

        trade = analyzer.closed_trades[0]
        # gross_pnl = (50k - 45k) * 50 = 250 000
        # proceeds = 50k * 50 = 2.5M
        # return = 250k / 2.5M * 100 = 10%
        assert trade.return_pct == pytest.approx(10.0, abs=0.01)

        # Position still open with 50 shares
        assert "005930" in analyzer.open_positions
