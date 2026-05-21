"""
Strategy Query Repository -- SQLAlchemy Implementation

Infrastructure layer implementing :class:`IStrategyQueryRepository`.
Provides account resolution, order-fill retrieval, and account-scoped
strategy listing.
"""
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.strategy import (
    Strategy,
    StrategyParameter,
    StrategyPerformance,
    StrategyStatus,
    StrategyType,
)
from app.domain.entities.strategy_computation import OrderFillData
from app.domain.repositories.strategy_query_repository import IStrategyQueryRepository
from shared.core.logger import get_logger
from shared.database.models import AccountModel, OrderFillModel, OrderModel
from shared.database.models.enums import OrderSideDB
from shared.database.models.strategy import StrategyModel

logger = get_logger(__name__)


class StrategyQueryRepository(IStrategyQueryRepository):
    """Concrete SQLAlchemy implementation of supplementary strategy queries."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- Account resolution -------------------------------------------------

    async def get_account_id_for_user(self, user_id: str) -> Optional[int]:
        """Return the first database account ID for *user_id*."""
        stmt = select(AccountModel.id).where(AccountModel.user_id == user_id)
        result = await self._session.execute(stmt)
        row = result.first()
        return row[0] if row else None

    async def get_account_ids_for_user(self, user_id: str) -> List[int]:
        """Return all database account IDs for *user_id*."""
        stmt = select(AccountModel.id).where(AccountModel.user_id == user_id)
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    # -- Order fills --------------------------------------------------------

    async def get_order_fills_for_strategy(
        self, strategy_id: str,
    ) -> List[OrderFillData]:
        """Fetch chronologically-ordered fills for *strategy_id*.

        ``strategy_id`` is the strategy **UUID** (string).  The query
        joins through :class:`StrategyModel` so that the comparison
        is ``StrategyModel.uuid == strategy_id`` (varchar = varchar)
        instead of ``OrderModel.strategy_id == strategy_id``
        (integer = varchar) which would raise a PostgreSQL type error.
        """
        stmt = (
            select(
                OrderModel.order_side,
                OrderFillModel.fill_price,
                OrderFillModel.fill_quantity,
                OrderFillModel.filled_at,
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(StrategyModel, OrderModel.strategy_id == StrategyModel.id)
            .where(StrategyModel.uuid == strategy_id)
            .where(OrderFillModel.fill_price.is_not(None))
            .order_by(OrderFillModel.filled_at)
        )
        result = await self._session.execute(stmt)
        rows = result.fetchall()

        fills: List[OrderFillData] = []
        for row in rows:
            side = "BUY" if row.order_side == OrderSideDB.BUY else "SELL"
            fills.append(
                OrderFillData(
                    order_side=side,
                    symbol="",  # symbol not in the join -- acceptable
                    quantity=Decimal(str(row.fill_quantity or 0)),
                    price=Decimal(str(row.fill_price or 0)),
                    filled_at=row.filled_at,
                )
            )
        return fills

    # -- Account-scoped strategy listing ------------------------------------

    async def count_active_strategies_for_account(
        self, account_id: int,
    ) -> int:
        """Count ACTIVE strategies for a specific account."""
        stmt = (
            select(func.count())
            .select_from(StrategyModel)
            .where(
                StrategyModel.account_id == account_id,
                StrategyModel.status == "ACTIVE",
            )
        )
        result = await self._session.execute(stmt)
        return result.scalar_one()

    async def get_account_id_for_strategy(
        self, strategy_id: str,
    ) -> Optional[int]:
        """Return the account_id that owns the given strategy."""
        stmt = (
            select(StrategyModel.account_id)
            .where(StrategyModel.uuid == strategy_id)
        )
        result = await self._session.execute(stmt)
        row = result.first()
        return row[0] if row else None

    async def list_strategies_by_account_ids(
        self,
        account_ids: List[int],
        status_filter: Optional[StrategyStatus] = None,
    ) -> List[Strategy]:
        """List strategies owned by the given account IDs."""
        if not account_ids:
            return []

        stmt = (
            select(StrategyModel)
            .where(StrategyModel.account_id.in_(account_ids))
        )

        if status_filter is not None:
            stmt = stmt.where(StrategyModel.status == status_filter.value)

        stmt = stmt.order_by(desc(StrategyModel.created_at)).limit(1000)

        result = await self._session.execute(stmt)
        models = result.scalars().all()
        return [self._model_to_entity(m) for m in models]

    # -- Internal helper ----------------------------------------------------

    @staticmethod
    def _model_to_entity(model: StrategyModel) -> Strategy:
        """Convert an ORM *StrategyModel* to a domain *Strategy* entity."""
        parameters: List[StrategyParameter] = []
        if model.parameters:
            params_data = model.parameters if isinstance(model.parameters, list) else []
            parameters = [
                StrategyParameter(
                    name=p["name"],
                    value=p["value"],
                    data_type=p["data_type"],
                    description=p.get("description"),
                    min_value=p.get("min_value"),
                    max_value=p.get("max_value"),
                )
                for p in params_data
            ]

        target_symbols = model.symbols if model.symbols else []
        risk_mgmt = model.risk_management or {}

        performance = StrategyPerformance(
            total_trades=model.total_trades or 0,
            winning_trades=model.winning_trades or 0,
            losing_trades=model.losing_trades or 0,
            total_pnl=model.total_pnl or Decimal("0"),
            win_rate=model.win_rate or Decimal("0"),
            sharpe_ratio=model.sharpe_ratio,
            max_drawdown=model.max_drawdown or Decimal("0"),
            last_calculated=model.updated_at,
        )

        return Strategy(
            id=UUID(model.uuid),
            name=model.name,
            description=model.description,
            strategy_type=StrategyType[model.strategy_type],
            parameters=parameters,
            target_symbols=target_symbols,
            max_position_size=risk_mgmt.get("max_position_size"),
            max_daily_loss=risk_mgmt.get("max_daily_loss"),
            max_drawdown_limit=risk_mgmt.get("max_drawdown_limit"),
            position_sizing_method=risk_mgmt.get("position_sizing_method", "FIXED"),
            status=StrategyStatus[model.status],
            is_enabled=model.is_enabled,
            performance=performance,
            created_at=model.created_at,
            updated_at=model.updated_at,
            last_executed=model.last_run_at,
        )

    # -- Watchlist resolution -----------------------------------------------

    async def get_watchlist_symbols_for_account(
        self, account_id: int,
    ) -> List[str]:
        """Return default watchlist symbols for the account's owner.

        Resolution: account → user_id → default watchlist → symbols.
        """
        from sqlalchemy import text as sa_text

        # Get user_id from account
        user_row = (await self._session.execute(
            select(AccountModel.user_id).where(AccountModel.id == account_id)
        )).first()

        if not user_row or user_row[0] is None:
            return []

        user_id = user_row[0]

        # Get default watchlist symbols for this user
        result = await self._session.execute(sa_text(
            "SELECT wi.symbol FROM watchlist_items wi "
            "JOIN watchlists w ON w.watchlist_id = wi.watchlist_id "
            "WHERE w.user_id = :user_id AND w.is_default = true "
            "ORDER BY wi.sort_order, wi.added_at"
        ), {"user_id": user_id})

        return [row[0] for row in result.fetchall()]
