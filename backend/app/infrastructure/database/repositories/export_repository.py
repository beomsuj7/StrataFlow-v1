"""SQLAlchemy implementation of the export data repository."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.export_data import (
    AccountBalances,
    OrderExportRow,
    PositionAggregates,
    RawDailyStats,
    RawPositionData,
    TradeExportRow,
)
from app.domain.repositories.export_repository import IExportRepository
from shared.database.models import (
    AccountModel,
    OrderFillModel,
    OrderModel,
    PositionModel,
)


class ExportRepository(IExportRepository):
    """Concrete export repository backed by SQLAlchemy async session.

    Args:
        session: Async database session.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- orders -------------------------------------------------------------

    async def get_user_orders(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
        symbol: Optional[str] = None,
        status: Optional[str] = None,
    ) -> List[OrderExportRow]:
        """Fetch order history scoped to all accounts owned by *user_id*."""
        query = (
            select(OrderModel)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
            .where(OrderModel.created_at >= start_dt)
            .where(OrderModel.created_at <= end_dt)
        )
        if symbol:
            query = query.where(OrderModel.symbol == symbol)
        if status:
            query = query.where(OrderModel.status == status)
        query = query.order_by(desc(OrderModel.created_at))

        result = await self._session.execute(query)
        orders = result.scalars().all()

        return [
            OrderExportRow(
                order_id=str(o.uuid) if o.uuid else "",
                symbol=o.symbol or "",
                order_type=str(o.order_type) if o.order_type else "",
                side=str(o.order_side) if o.order_side else "",
                quantity=o.quantity or 0,
                filled_quantity=o.filled_quantity or 0,
                price=(
                    Decimal(str(o.price)) if o.price is not None else None
                ),
                average_fill_price=(
                    Decimal(str(o.average_fill_price))
                    if o.average_fill_price is not None
                    else None
                ),
                status=str(o.status) if o.status else "",
                created_at=o.created_at,
                filled_at=o.filled_at,
            )
            for o in orders
        ]

    # -- trades (fills) -----------------------------------------------------

    async def get_user_trades(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
        symbol: Optional[str] = None,
    ) -> List[TradeExportRow]:
        """Fetch order-fill history scoped to *user_id*'s accounts."""
        query = (
            select(OrderFillModel, OrderModel)
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
            .where(OrderFillModel.filled_at >= start_dt)
            .where(OrderFillModel.filled_at <= end_dt)
        )
        if symbol:
            query = query.where(OrderModel.symbol == symbol)
        query = query.order_by(desc(OrderFillModel.filled_at))

        result = await self._session.execute(query)
        rows = result.all()

        return [
            TradeExportRow(
                trade_id=fill.external_fill_id or str(fill.id),
                order_id=str(order.uuid) if order.uuid else "",
                symbol=order.symbol or "",
                side=str(order.order_side) if order.order_side else "",
                quantity=fill.fill_quantity or 0,
                price=(
                    Decimal(str(fill.fill_price))
                    if fill.fill_price is not None
                    else Decimal("0")
                ),
                commission=(
                    Decimal(str(fill.commission))
                    if fill.commission is not None
                    else Decimal("0")
                ),
                executed_at=fill.filled_at,
            )
            for fill, order in rows
        ]

    # -- positions ----------------------------------------------------------

    async def get_user_open_positions(
        self,
        user_id: int,
    ) -> List[RawPositionData]:
        """Fetch open positions scoped to *user_id*'s accounts."""
        query = (
            select(PositionModel)
            .join(AccountModel, PositionModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
            .where(PositionModel.quantity > 0)
            .where(PositionModel.closed_at.is_(None))
        )
        result = await self._session.execute(query)
        positions = result.scalars().all()

        return [
            RawPositionData(
                symbol=pos.symbol or "",
                quantity=pos.quantity or 0,
                average_price=(
                    Decimal(str(pos.average_price))
                    if pos.average_price is not None
                    else Decimal("0")
                ),
                current_price=(
                    Decimal(str(pos.current_price))
                    if pos.current_price is not None
                    else Decimal("0")
                ),
                opened_at=pos.opened_at,
                strategy_name=pos.strategy_name or "",
            )
            for pos in positions
        ]

    # -- account balances ---------------------------------------------------

    async def get_user_account_balances(
        self,
        user_id: int,
    ) -> AccountBalances:
        """Fetch the first active account's balances for *user_id*."""
        result = await self._session.execute(
            select(AccountModel)
            .where(AccountModel.user_id == user_id)
            .where(AccountModel.is_active == True)  # noqa: E712
            .limit(1)
        )
        account = result.scalar_one_or_none()
        if account is None:
            return AccountBalances()

        return AccountBalances(
            cash_balance=(
                Decimal(str(account.cash_balance))
                if account.cash_balance is not None
                else Decimal("0")
            ),
            initial_balance=(
                Decimal(str(account.initial_balance))
                if account.initial_balance is not None
                else Decimal("0")
            ),
        )

    # -- position aggregates ------------------------------------------------

    async def get_user_position_aggregates(
        self,
        user_id: int,
    ) -> PositionAggregates:
        """Aggregate position values for *user_id*."""
        result = await self._session.execute(
            select(
                func.sum(
                    PositionModel.current_price * PositionModel.quantity
                ).label("position_value"),
                func.sum(
                    PositionModel.average_price * PositionModel.quantity
                ).label("cost_basis"),
            )
            .join(AccountModel, PositionModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
            .where(PositionModel.quantity > 0)
            .where(PositionModel.closed_at.is_(None))
        )
        row = result.first()
        if row is None:
            return PositionAggregates()

        return PositionAggregates(
            position_value=(
                Decimal(str(row.position_value))
                if row.position_value is not None
                else Decimal("0")
            ),
            cost_basis=(
                Decimal(str(row.cost_basis))
                if row.cost_basis is not None
                else Decimal("0")
            ),
        )

    # -- daily trade stats --------------------------------------------------

    async def get_user_daily_trade_stats(
        self,
        user_id: int,
        start_dt: datetime,
        end_dt: datetime,
    ) -> List[RawDailyStats]:
        """Aggregate per-day trade statistics from order fills."""
        query = (
            select(
                func.date(OrderFillModel.filled_at).label("date"),
                func.sum(
                    OrderFillModel.fill_quantity * OrderFillModel.fill_price
                ).label("total_value"),
                func.sum(OrderFillModel.commission).label("total_commission"),
                func.count(OrderFillModel.id).label("trade_count"),
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
            .where(OrderFillModel.filled_at >= start_dt)
            .where(OrderFillModel.filled_at <= end_dt)
            .group_by(func.date(OrderFillModel.filled_at))
            .order_by(func.date(OrderFillModel.filled_at))
        )

        result = await self._session.execute(query)
        rows = result.all()

        return [
            RawDailyStats(
                date=str(row.date),
                trade_count=row.trade_count or 0,
                total_trade_value=(
                    Decimal(str(row.total_value))
                    if row.total_value is not None
                    else Decimal("0")
                ),
                total_commission=(
                    Decimal(str(row.total_commission))
                    if row.total_commission is not None
                    else Decimal("0")
                ),
            )
            for row in rows
        ]
