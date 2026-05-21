"""Unit tests for backend.app.domain.entities.export_data.

Tests cover:
- All frozen value objects (creation, immutability).
- Pure computation functions with edge cases.
"""

from __future__ import annotations

import pytest
from datetime import datetime, timedelta
from decimal import Decimal

from app.domain.entities.export_data import (
    DEFAULT_EXPORT_DAYS,
    MAX_COLUMN_WIDTH,
    ExportFormat,
    OrderExportRow,
    TradeExportRow,
    RawPositionData,
    PositionExportRow,
    AccountBalances,
    PositionAggregates,
    PortfolioSummary,
    RawDailyStats,
    DailyPnlRow,
    compute_position_export_row,
    compute_portfolio_summary,
    build_cumulative_pnl,
    resolve_date_range,
)


# -- Constants ------------------------------------------------------------------


class TestConstants:
    def test_default_export_days(self):
        assert DEFAULT_EXPORT_DAYS == 30

    def test_max_column_width(self):
        assert MAX_COLUMN_WIDTH == 50


# -- ExportFormat ---------------------------------------------------------------


class TestExportFormat:
    def test_csv_value(self):
        assert ExportFormat.CSV == "csv"

    def test_excel_value(self):
        assert ExportFormat.EXCEL == "excel"

    def test_json_value(self):
        assert ExportFormat.JSON == "json"


# -- OrderExportRow -------------------------------------------------------------


class TestOrderExportRow:
    def test_create_full(self):
        now = datetime.now()
        row = OrderExportRow(
            order_id="uuid-1",
            symbol="005930",
            order_type="LIMIT",
            side="BUY",
            quantity=100,
            filled_quantity=50,
            price=Decimal("70000"),
            average_fill_price=Decimal("69500"),
            status="PARTIALLY_FILLED",
            created_at=now,
            filled_at=now,
        )
        assert row.order_id == "uuid-1"
        assert row.symbol == "005930"
        assert row.quantity == 100
        assert row.filled_quantity == 50
        assert row.price == Decimal("70000")

    def test_nullable_fields(self):
        row = OrderExportRow(
            order_id="uuid-2",
            symbol="AAPL",
            order_type="MARKET",
            side="SELL",
            quantity=10,
            filled_quantity=10,
            price=None,
            average_fill_price=None,
            status="FILLED",
            created_at=None,
            filled_at=None,
        )
        assert row.price is None
        assert row.average_fill_price is None
        assert row.created_at is None

    def test_frozen(self):
        row = OrderExportRow(
            order_id="x", symbol="X", order_type="M", side="B",
            quantity=1, filled_quantity=0, price=None,
            average_fill_price=None, status="NEW",
            created_at=None, filled_at=None,
        )
        with pytest.raises(AttributeError):
            row.symbol = "Y"  # type: ignore[misc]


# -- TradeExportRow -------------------------------------------------------------


class TestTradeExportRow:
    def test_create(self):
        now = datetime.now()
        row = TradeExportRow(
            trade_id="fill-1",
            order_id="order-uuid-1",
            symbol="005930",
            side="BUY",
            quantity=100,
            price=Decimal("70000"),
            commission=Decimal("350"),
            executed_at=now,
        )
        assert row.trade_id == "fill-1"
        assert row.price == Decimal("70000")
        assert row.commission == Decimal("350")
        assert row.executed_at == now

    def test_frozen(self):
        row = TradeExportRow(
            trade_id="1", order_id="o", symbol="X", side="S",
            quantity=1, price=Decimal("1"), commission=Decimal("0"),
            executed_at=None,
        )
        with pytest.raises(AttributeError):
            row.price = Decimal("2")  # type: ignore[misc]


# -- RawPositionData ------------------------------------------------------------


class TestRawPositionData:
    def test_create(self):
        now = datetime.now()
        raw = RawPositionData(
            symbol="005930",
            quantity=100,
            average_price=Decimal("65000"),
            current_price=Decimal("70000"),
            opened_at=now,
            strategy_name="MomentumBot",
        )
        assert raw.symbol == "005930"
        assert raw.quantity == 100
        assert raw.strategy_name == "MomentumBot"

    def test_frozen(self):
        raw = RawPositionData(
            symbol="X", quantity=1, average_price=Decimal("1"),
            current_price=Decimal("1"), opened_at=None, strategy_name="",
        )
        with pytest.raises(AttributeError):
            raw.quantity = 2  # type: ignore[misc]


# -- PositionExportRow ----------------------------------------------------------


class TestPositionExportRow:
    def test_frozen(self):
        row = PositionExportRow(
            symbol="X", quantity=1, average_price=Decimal("1"),
            current_price=Decimal("2"), market_value=Decimal("2"),
            cost_value=Decimal("1"), pnl=Decimal("1"), pnl_pct=100.0,
            opened_at=None, strategy="",
        )
        with pytest.raises(AttributeError):
            row.pnl = Decimal("0")  # type: ignore[misc]


# -- AccountBalances ------------------------------------------------------------


class TestAccountBalances:
    def test_defaults_to_zero(self):
        ab = AccountBalances()
        assert ab.cash_balance == Decimal("0")
        assert ab.initial_balance == Decimal("0")

    def test_custom_values(self):
        ab = AccountBalances(
            cash_balance=Decimal("5000000"),
            initial_balance=Decimal("10000000"),
        )
        assert ab.cash_balance == Decimal("5000000")
        assert ab.initial_balance == Decimal("10000000")

    def test_frozen(self):
        ab = AccountBalances()
        with pytest.raises(AttributeError):
            ab.cash_balance = Decimal("1")  # type: ignore[misc]


# -- PositionAggregates --------------------------------------------------------


class TestPositionAggregates:
    def test_defaults_to_zero(self):
        pa = PositionAggregates()
        assert pa.position_value == Decimal("0")
        assert pa.cost_basis == Decimal("0")

    def test_custom_values(self):
        pa = PositionAggregates(
            position_value=Decimal("50000000"),
            cost_basis=Decimal("45000000"),
        )
        assert pa.position_value == Decimal("50000000")

    def test_frozen(self):
        pa = PositionAggregates()
        with pytest.raises(AttributeError):
            pa.position_value = Decimal("1")  # type: ignore[misc]


# -- PortfolioSummary ----------------------------------------------------------


class TestPortfolioSummary:
    def test_frozen(self):
        ps = PortfolioSummary(
            total_equity=Decimal("100"), cash=Decimal("50"),
            position_value=Decimal("50"), cost_basis=Decimal("45"),
            pnl=Decimal("5"), pnl_pct=5.0,
        )
        with pytest.raises(AttributeError):
            ps.pnl = Decimal("0")  # type: ignore[misc]


# -- RawDailyStats -------------------------------------------------------------


class TestRawDailyStats:
    def test_create(self):
        rds = RawDailyStats(
            date="2026-01-15",
            trade_count=5,
            total_trade_value=Decimal("350000"),
            total_commission=Decimal("175"),
        )
        assert rds.date == "2026-01-15"
        assert rds.trade_count == 5

    def test_frozen(self):
        rds = RawDailyStats(
            date="2026-01-15", trade_count=1,
            total_trade_value=Decimal("1"), total_commission=Decimal("0"),
        )
        with pytest.raises(AttributeError):
            rds.trade_count = 2  # type: ignore[misc]


# -- DailyPnlRow --------------------------------------------------------------


class TestDailyPnlRow:
    def test_frozen(self):
        row = DailyPnlRow(
            date="2026-01-15", trade_count=3,
            total_trade_value=Decimal("100"),
            total_commission=Decimal("5"),
            cumulative_value=Decimal("95"),
        )
        with pytest.raises(AttributeError):
            row.cumulative_value = Decimal("0")  # type: ignore[misc]


# -- compute_position_export_row -----------------------------------------------


class TestComputePositionExportRow:
    def test_normal_position(self):
        raw = RawPositionData(
            symbol="005930", quantity=100,
            average_price=Decimal("50000"), current_price=Decimal("55000"),
            opened_at=datetime(2026, 1, 1), strategy_name="Bot1",
        )
        result = compute_position_export_row(raw)
        assert result.market_value == Decimal("5500000")
        assert result.cost_value == Decimal("5000000")
        assert result.pnl == Decimal("500000")
        assert result.pnl_pct == 10.0
        assert result.strategy == "Bot1"

    def test_zero_average_price(self):
        raw = RawPositionData(
            symbol="X", quantity=10,
            average_price=Decimal("0"), current_price=Decimal("100"),
            opened_at=None, strategy_name="",
        )
        result = compute_position_export_row(raw)
        assert result.pnl_pct == 0.0
        assert result.market_value == Decimal("1000")
        assert result.cost_value == Decimal("0")

    def test_zero_quantity(self):
        raw = RawPositionData(
            symbol="X", quantity=0,
            average_price=Decimal("100"), current_price=Decimal("120"),
            opened_at=None, strategy_name="",
        )
        result = compute_position_export_row(raw)
        assert result.market_value == Decimal("0")
        assert result.cost_value == Decimal("0")
        assert result.pnl == Decimal("0")

    def test_loss_position(self):
        raw = RawPositionData(
            symbol="TEST", quantity=50,
            average_price=Decimal("10000"), current_price=Decimal("8000"),
            opened_at=None, strategy_name="",
        )
        result = compute_position_export_row(raw)
        assert result.pnl == Decimal("-100000")
        assert result.pnl_pct == -20.0


# -- compute_portfolio_summary -------------------------------------------------


class TestComputePortfolioSummary:
    def test_normal(self):
        balances = AccountBalances(
            cash_balance=Decimal("5000000"),
            initial_balance=Decimal("10000000"),
        )
        aggregates = PositionAggregates(
            position_value=Decimal("6000000"),
            cost_basis=Decimal("5500000"),
        )
        result = compute_portfolio_summary(balances, aggregates)
        assert result.total_equity == Decimal("11000000")
        assert result.cash == Decimal("5000000")
        assert result.pnl == Decimal("1000000")
        assert result.pnl_pct == 10.0

    def test_zero_initial_balance(self):
        balances = AccountBalances(
            cash_balance=Decimal("100"),
            initial_balance=Decimal("0"),
        )
        aggregates = PositionAggregates()
        result = compute_portfolio_summary(balances, aggregates)
        assert result.pnl_pct == 0.0
        assert result.total_equity == Decimal("100")

    def test_no_positions(self):
        balances = AccountBalances(
            cash_balance=Decimal("10000000"),
            initial_balance=Decimal("10000000"),
        )
        aggregates = PositionAggregates()
        result = compute_portfolio_summary(balances, aggregates)
        assert result.position_value == Decimal("0")
        assert result.pnl == Decimal("0")
        assert result.pnl_pct == 0.0

    def test_loss(self):
        balances = AccountBalances(
            cash_balance=Decimal("3000000"),
            initial_balance=Decimal("10000000"),
        )
        aggregates = PositionAggregates(
            position_value=Decimal("5000000"),
            cost_basis=Decimal("7000000"),
        )
        result = compute_portfolio_summary(balances, aggregates)
        assert result.total_equity == Decimal("8000000")
        assert result.pnl == Decimal("-2000000")
        assert result.pnl_pct == -20.0


# -- build_cumulative_pnl -----------------------------------------------------


class TestBuildCumulativePnl:
    def test_empty(self):
        assert build_cumulative_pnl([]) == []

    def test_single_day(self):
        stats = [
            RawDailyStats(
                date="2026-01-15",
                trade_count=3,
                total_trade_value=Decimal("1000000"),
                total_commission=Decimal("500"),
            ),
        ]
        result = build_cumulative_pnl(stats)
        assert len(result) == 1
        assert result[0].cumulative_value == Decimal("999500")
        assert result[0].date == "2026-01-15"

    def test_multiple_days(self):
        stats = [
            RawDailyStats(
                date="2026-01-15", trade_count=2,
                total_trade_value=Decimal("100000"),
                total_commission=Decimal("100"),
            ),
            RawDailyStats(
                date="2026-01-16", trade_count=5,
                total_trade_value=Decimal("200000"),
                total_commission=Decimal("200"),
            ),
            RawDailyStats(
                date="2026-01-17", trade_count=1,
                total_trade_value=Decimal("50000"),
                total_commission=Decimal("50"),
            ),
        ]
        result = build_cumulative_pnl(stats)
        assert len(result) == 3
        # Day 1: 100000 - 100 = 99900
        assert result[0].cumulative_value == Decimal("99900")
        # Day 2: 99900 + (200000 - 200) = 299700
        assert result[1].cumulative_value == Decimal("299700")
        # Day 3: 299700 + (50000 - 50) = 349650
        assert result[2].cumulative_value == Decimal("349650")

    def test_zero_commission(self):
        stats = [
            RawDailyStats(
                date="2026-01-15", trade_count=1,
                total_trade_value=Decimal("500"),
                total_commission=Decimal("0"),
            ),
        ]
        result = build_cumulative_pnl(stats)
        assert result[0].cumulative_value == Decimal("500")


# -- resolve_date_range --------------------------------------------------------


class TestResolveDateRange:
    def test_both_provided(self):
        start = datetime(2026, 1, 1)
        end = datetime(2026, 2, 1)
        s, e = resolve_date_range(start, end)
        assert s == start
        assert e == end

    def test_defaults_when_none(self):
        s, e = resolve_date_range()
        assert (e - s).days == DEFAULT_EXPORT_DAYS
        # end should be approximately now
        assert abs((e - datetime.now()).total_seconds()) < 2

    def test_start_after_end_raises(self):
        from shared.core.exceptions import ValidationError

        start = datetime(2026, 3, 1)
        end = datetime(2026, 1, 1)
        with pytest.raises(ValidationError):
            resolve_date_range(start, end)

    def test_equal_dates_raises(self):
        from shared.core.exceptions import ValidationError

        dt = datetime(2026, 1, 15, 12, 0, 0)
        with pytest.raises(ValidationError):
            resolve_date_range(dt, dt)

    def test_custom_default_days(self):
        end = datetime(2026, 6, 1)
        s, e = resolve_date_range(end_date=end, default_days=7)
        assert e == end
        assert (e - s).days == 7

    def test_only_start_provided(self):
        start = datetime(2026, 1, 1)
        s, e = resolve_date_range(start_date=start)
        assert s == start
        # end defaults to approximately now
        assert abs((e - datetime.now()).total_seconds()) < 2
