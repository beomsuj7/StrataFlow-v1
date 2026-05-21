"""
Report Repository -- SQLAlchemy Implementation

보고서 리포지토리 인터페이스의 PostgreSQL/SQLAlchemy 구현체.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import case, cast, func, select, Date
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models import (
    AccountModel,
    OrderFillModel,
    OrderModel,
    PositionModel,
)
from shared.database.models.enums import OrderSideDB

from app.domain.entities.report import (
    FeeReportItem,
    OpenPositionData,
    PnLReportItem,
)
from app.domain.repositories.report_repository import IReportRepository


class ReportRepository(IReportRepository):
    """보고서 리포지토리 SQLAlchemy 구현체."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # get_daily_pnl
    # ------------------------------------------------------------------

    async def get_daily_pnl(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> list[PnLReportItem]:
        """일별 실현 손익을 조회한다."""
        trade_date_col = cast(OrderFillModel.filled_at, Date).label("trade_date")

        query = (
            select(
                trade_date_col,
                func.sum(
                    case(
                        (
                            OrderModel.order_side == OrderSideDB.SELL.value,
                            OrderFillModel.fill_price * OrderFillModel.fill_quantity,
                        ),
                        else_=-(
                            OrderFillModel.fill_price * OrderFillModel.fill_quantity
                        ),
                    )
                ).label("realized_pnl"),
                func.count(OrderFillModel.id).label("trade_count"),
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
        )

        if account_id is not None:
            query = query.where(AccountModel.id == account_id)
        if start_date is not None:
            query = query.where(
                cast(OrderFillModel.filled_at, Date) >= start_date
            )
        if end_date is not None:
            query = query.where(
                cast(OrderFillModel.filled_at, Date) <= end_date
            )

        query = query.group_by(trade_date_col).order_by(trade_date_col)

        result = await self._session.execute(query)
        rows = result.all()

        return [
            PnLReportItem(
                trade_date=row.trade_date,
                realized_pnl=Decimal(str(row.realized_pnl or 0)),
                trade_count=row.trade_count,
            )
            for row in rows
        ]

    # ------------------------------------------------------------------
    # get_open_positions
    # ------------------------------------------------------------------

    async def get_open_positions(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
    ) -> list[OpenPositionData]:
        """보유 중인 포지션 스냅샷을 조회한다."""
        query = (
            select(PositionModel)
            .join(AccountModel, PositionModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
            .where(PositionModel.quantity > 0)
        )

        if account_id is not None:
            query = query.where(AccountModel.id == account_id)

        result = await self._session.execute(query)
        positions = result.scalars().all()

        return [
            OpenPositionData(
                current_price=Decimal(
                    str(pos.current_price or pos.average_price or 0)
                ),
                average_price=Decimal(str(pos.average_price or 0)),
                quantity=int(pos.quantity or 0),
            )
            for pos in positions
        ]

    # ------------------------------------------------------------------
    # get_monthly_fees
    # ------------------------------------------------------------------

    async def get_monthly_fees(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> list[FeeReportItem]:
        """월별 수수료/거래세 데이터를 조회한다."""
        month_col = func.to_char(
            OrderFillModel.filled_at, "YYYY-MM"
        ).label("month")

        query = (
            select(
                month_col,
                func.sum(OrderFillModel.commission).label("commission"),
                func.sum(
                    case(
                        (
                            OrderModel.order_side == OrderSideDB.SELL.value,
                            OrderFillModel.fill_price
                            * OrderFillModel.fill_quantity,
                        ),
                        else_=0,
                    )
                ).label("sell_value"),
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(AccountModel.user_id == user_id)
            .group_by(month_col)
            .order_by(month_col)
        )

        if account_id is not None:
            query = query.where(AccountModel.id == account_id)
        if start_date is not None:
            query = query.where(
                cast(OrderFillModel.filled_at, Date) >= start_date
            )
        if end_date is not None:
            query = query.where(
                cast(OrderFillModel.filled_at, Date) <= end_date
            )

        result = await self._session.execute(query)
        rows = result.all()

        return [
            FeeReportItem(
                month=row.month,
                commission=Decimal(str(row.commission or 0)),
                sell_value=Decimal(str(row.sell_value or 0)),
            )
            for row in rows
        ]
