"""Unit tests for backend.app.application.services.export_service.ExportService.

Uses in-memory mock repository (not AsyncMock, not ABC subclass) for
deterministic testing per project conventions.
"""

from __future__ import annotations

import pytest
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional

from app.domain.entities.export_data import (
    AccountBalances,
    DailyPnlRow,
    OrderExportRow,
    PositionAggregates,
    PositionExportRow,
    PortfolioSummary,
    RawDailyStats,
    RawPositionData,
    TradeExportRow,
)
from app.application.services.export_service import ExportService


# -- Mock Repository -----------------------------------------------------------


class MockExportRepository:
    """In-memory mock implementing IExportRepository contract."""

    def __init__(self):
        self.orders: List[OrderExportRow] = []
        self.trades: List[TradeExportRow] = []
        self.positions: List[RawPositionData] = []
        self.balances: AccountBalances = AccountBalances()
        self.aggregates: PositionAggregates = PositionAggregates()
        self.daily_stats: List[RawDailyStats] = []

    async def get_user_orders(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
        symbol: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[OrderExportRow]:
        result = self.orders
        if symbol:
            result = [o for o in result if o.symbol == symbol]
        if status:
            result = [o for o in result if o.status == status]
        return result

    async def get_user_trades(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
        symbol: Optional[str] = None,
    ) -> List[TradeExportRow]:
        result = self.trades
        if symbol:
            result = [t for t in result if t.symbol == symbol]
        return result

    async def get_user_open_positions(
        self,
        user_id: int,
    ) -> List[RawPositionData]:
        return self.positions

    async def get_user_account_balances(
        self,
        user_id: int,
    ) -> AccountBalances:
        return self.balances

    async def get_user_position_aggregates(
        self,
        user_id: int,
    ) -> PositionAggregates:
        return self.aggregates

    async def get_user_daily_trade_stats(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
    ) -> List[RawDailyStats]:
        return self.daily_stats


# -- Fixtures ------------------------------------------------------------------


@pytest.fixture
def mock_repo():
    return MockExportRepository()


@pytest.fixture
def service(mock_repo):
    return ExportService(repo=mock_repo)


def _make_order(order_id: str = "uuid-1", symbol: str = "005930", status: str = "FILLED") -> OrderExportRow:
    return OrderExportRow(
        order_id=order_id, symbol=symbol, order_type="LIMIT", side="BUY",
        quantity=100, filled_quantity=100, price=Decimal("70000"),
        average_fill_price=Decimal("70000"), status=status,
        created_at=datetime(2026, 1, 15), filled_at=datetime(2026, 1, 15),
    )


def _make_trade(trade_id: str = "fill-1", symbol: str = "005930") -> TradeExportRow:
    return TradeExportRow(
        trade_id=trade_id, order_id="order-1", symbol=symbol,
        side="BUY", quantity=100, price=Decimal("70000"),
        commission=Decimal("350"), executed_at=datetime(2026, 1, 15),
    )


# -- get_order_export_data -----------------------------------------------------


class TestGetOrderExportData:
    async def test_returns_all_orders(self, service, mock_repo):
        mock_repo.orders = [_make_order("o1"), _make_order("o2")]
        result = await service.get_order_export_data(user_id=1)
        assert len(result) == 2

    async def test_with_symbol_filter(self, service, mock_repo):
        mock_repo.orders = [
            _make_order("o1", symbol="005930"),
            _make_order("o2", symbol="AAPL"),
        ]
        result = await service.get_order_export_data(user_id=1, symbol="AAPL")
        assert len(result) == 1
        assert result[0].symbol == "AAPL"

    async def test_with_status_filter(self, service, mock_repo):
        mock_repo.orders = [
            _make_order("o1", status="FILLED"),
            _make_order("o2", status="CANCELLED"),
        ]
        result = await service.get_order_export_data(user_id=1, status="CANCELLED")
        assert len(result) == 1
        assert result[0].status == "CANCELLED"

    async def test_default_date_range(self, service, mock_repo):
        """Service should resolve None dates to defaults without error."""
        mock_repo.orders = [_make_order()]
        result = await service.get_order_export_data(user_id=1)
        assert len(result) == 1


# -- get_trade_export_data -----------------------------------------------------


class TestGetTradeExportData:
    async def test_returns_all_trades(self, service, mock_repo):
        mock_repo.trades = [_make_trade("f1"), _make_trade("f2")]
        result = await service.get_trade_export_data(user_id=1)
        assert len(result) == 2

    async def test_with_symbol_filter(self, service, mock_repo):
        mock_repo.trades = [
            _make_trade("f1", symbol="005930"),
            _make_trade("f2", symbol="AAPL"),
        ]
        result = await service.get_trade_export_data(user_id=1, symbol="005930")
        assert len(result) == 1
        assert result[0].symbol == "005930"


# -- get_position_export_data -------------------------------------------------


class TestGetPositionExportData:
    async def test_returns_computed_positions(self, service, mock_repo):
        mock_repo.positions = [
            RawPositionData(
                symbol="005930", quantity=100,
                average_price=Decimal("50000"),
                current_price=Decimal("55000"),
                opened_at=datetime(2026, 1, 1),
                strategy_name="Bot1",
            ),
        ]
        result = await service.get_position_export_data(user_id=1)
        assert len(result) == 1
        assert isinstance(result[0], PositionExportRow)
        assert result[0].market_value == Decimal("5500000")
        assert result[0].pnl == Decimal("500000")

    async def test_empty_positions(self, service, mock_repo):
        mock_repo.positions = []
        result = await service.get_position_export_data(user_id=1)
        assert result == []


# -- get_portfolio_summary -----------------------------------------------------


class TestGetPortfolioSummary:
    async def test_computes_summary(self, service, mock_repo):
        mock_repo.balances = AccountBalances(
            cash_balance=Decimal("5000000"),
            initial_balance=Decimal("10000000"),
        )
        mock_repo.aggregates = PositionAggregates(
            position_value=Decimal("6000000"),
            cost_basis=Decimal("5500000"),
        )
        result = await service.get_portfolio_summary(user_id=1)
        assert isinstance(result, PortfolioSummary)
        assert result.total_equity == Decimal("11000000")
        assert result.pnl == Decimal("1000000")
        assert result.pnl_pct == 10.0

    async def test_no_account(self, service, mock_repo):
        """Default zero balances should still produce a valid summary."""
        result = await service.get_portfolio_summary(user_id=1)
        assert result.total_equity == Decimal("0")
        assert result.pnl == Decimal("0")
        assert result.pnl_pct == 0.0


# -- get_pnl_report_data -----------------------------------------------------


class TestGetPnlReportData:
    async def test_returns_cumulative_pnl(self, service, mock_repo):
        mock_repo.daily_stats = [
            RawDailyStats(
                date="2026-01-15", trade_count=3,
                total_trade_value=Decimal("100000"),
                total_commission=Decimal("100"),
            ),
            RawDailyStats(
                date="2026-01-16", trade_count=5,
                total_trade_value=Decimal("200000"),
                total_commission=Decimal("200"),
            ),
        ]
        result = await service.get_pnl_report_data(user_id=1)
        assert len(result) == 2
        assert isinstance(result[0], DailyPnlRow)
        assert result[0].cumulative_value == Decimal("99900")
        assert result[1].cumulative_value == Decimal("299700")

    async def test_empty_stats(self, service, mock_repo):
        mock_repo.daily_stats = []
        result = await service.get_pnl_report_data(user_id=1)
        assert result == []

    async def test_explicit_date_range(self, service, mock_repo):
        mock_repo.daily_stats = [
            RawDailyStats(
                date="2026-02-01", trade_count=1,
                total_trade_value=Decimal("500"),
                total_commission=Decimal("5"),
            ),
        ]
        result = await service.get_pnl_report_data(
            user_id=1,
            start_date=datetime(2026, 2, 1),
            end_date=datetime(2026, 2, 28),
        )
        assert len(result) == 1
        assert result[0].cumulative_value == Decimal("495")
