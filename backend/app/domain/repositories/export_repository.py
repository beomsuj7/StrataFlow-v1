"""Export data repository interface.

Defines the abstract contract for fetching exportable trading data scoped
to an authenticated user.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional

from app.domain.entities.export_data import (
    AccountBalances,
    OrderExportRow,
    PositionAggregates,
    RawDailyStats,
    RawPositionData,
    TradeExportRow,
)


class IExportRepository(ABC):
    """Abstract repository for export-oriented data access.

    Every method scopes data to the caller's *user_id* to enforce
    ownership boundaries.
    """

    @abstractmethod
    async def get_user_orders(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
        symbol: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[OrderExportRow]:
        """Fetch order history for the given user.

        Args:
            user_id: Authenticated user ID.
            start_dt: Inclusive start of date range.
            end_dt: Inclusive end of date range.
            symbol: Optional symbol filter.
            status: Optional status filter.

        Returns:
            Order rows ordered by *created_at* descending.
        """

    @abstractmethod
    async def get_user_trades(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
        symbol: Optional[str] = None,
    ) -> List[TradeExportRow]:
        """Fetch trade (order-fill) history for the given user.

        Args:
            user_id: Authenticated user ID.
            start_dt: Inclusive start of date range.
            end_dt: Inclusive end of date range.
            symbol: Optional symbol filter.

        Returns:
            Trade rows ordered by *executed_at* descending.
        """

    @abstractmethod
    async def get_user_open_positions(
        self,
        user_id: int,
    ) -> List[RawPositionData]:
        """Fetch currently-open positions for the given user.

        Args:
            user_id: Authenticated user ID.

        Returns:
            Raw position data suitable for P&L computation.
        """

    @abstractmethod
    async def get_user_account_balances(
        self,
        user_id: int,
    ) -> AccountBalances:
        """Fetch the user's active-account cash and initial balances.

        Args:
            user_id: Authenticated user ID.

        Returns:
            Account balances; zero-valued when no active account exists.
        """

    @abstractmethod
    async def get_user_position_aggregates(
        self,
        user_id: int,
    ) -> PositionAggregates:
        """Fetch aggregated position value and cost basis for the user.

        Args:
            user_id: Authenticated user ID.

        Returns:
            Aggregated values; zero-valued when no open positions exist.
        """

    @abstractmethod
    async def get_user_daily_trade_stats(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
    ) -> List[RawDailyStats]:
        """Fetch daily aggregated trade statistics for the user.

        Args:
            user_id: Authenticated user ID.
            start_dt: Inclusive start of date range.
            end_dt: Inclusive end of date range.

        Returns:
            Daily stats ordered by *date* ascending.
        """
