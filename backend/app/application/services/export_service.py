"""Export data application service.

Orchestrates data retrieval through the repository and applies domain
computation (position P&L, portfolio summary, cumulative P&L) before
returning result value objects to the presentation layer.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from app.domain.entities.export_data import (
    DailyPnlRow,
    OrderExportRow,
    PortfolioSummary,
    PositionExportRow,
    TradeExportRow,
    build_cumulative_pnl,
    compute_portfolio_summary,
    compute_position_export_row,
    resolve_date_range,
)
from app.domain.repositories.export_repository import IExportRepository


class ExportService:
    """Application service for data-export operations.

    Args:
        repo: Export data repository implementation.
    """

    def __init__(self, repo: IExportRepository) -> None:
        self._repo = repo

    async def get_order_export_data(
        self,
        user_id: int,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        symbol: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[OrderExportRow]:
        """Fetch order export data for the given user.

        Args:
            user_id: Authenticated user ID.
            start_date: Start of date range (default: 30 days ago).
            end_date: End of date range (default: now).
            symbol: Optional symbol filter.
            status: Optional status filter.

        Returns:
            List of order export rows.
        """
        start_dt, end_dt = resolve_date_range(start_date, end_date)
        return await self._repo.get_user_orders(
            user_id, start_dt, end_dt, symbol, status
        )

    async def get_trade_export_data(
        self,
        user_id: int,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        symbol: Optional[str] = None,
    ) -> List[TradeExportRow]:
        """Fetch trade (fill) export data for the given user.

        Args:
            user_id: Authenticated user ID.
            start_date: Start of date range (default: 30 days ago).
            end_date: End of date range (default: now).
            symbol: Optional symbol filter.

        Returns:
            List of trade export rows.
        """
        start_dt, end_dt = resolve_date_range(start_date, end_date)
        return await self._repo.get_user_trades(
            user_id, start_dt, end_dt, symbol
        )

    async def get_position_export_data(
        self,
        user_id: int,
    ) -> List[PositionExportRow]:
        """Fetch open positions with computed P&L metrics.

        Args:
            user_id: Authenticated user ID.

        Returns:
            List of position export rows with P&L.
        """
        raw_positions = await self._repo.get_user_open_positions(user_id)
        return [compute_position_export_row(p) for p in raw_positions]

    async def get_portfolio_summary(
        self,
        user_id: int,
    ) -> PortfolioSummary:
        """Compute the portfolio summary for the given user.

        Args:
            user_id: Authenticated user ID.

        Returns:
            Portfolio summary with equity and P&L computation.
        """
        balances = await self._repo.get_user_account_balances(user_id)
        aggregates = await self._repo.get_user_position_aggregates(user_id)
        return compute_portfolio_summary(balances, aggregates)

    async def get_pnl_report_data(
        self,
        user_id: int,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[DailyPnlRow]:
        """Fetch P&L report with cumulative values.

        Args:
            user_id: Authenticated user ID.
            start_date: Start of date range (default: 30 days ago).
            end_date: End of date range (default: now).

        Returns:
            List of daily P&L rows with cumulative values.
        """
        start_dt, end_dt = resolve_date_range(start_date, end_date)
        raw_stats = await self._repo.get_user_daily_trade_stats(
            user_id, start_dt, end_dt
        )
        return build_cumulative_pnl(raw_stats)
