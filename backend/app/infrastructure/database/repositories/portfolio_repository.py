"""
Portfolio Repository -- SQLAlchemy 구현

Infrastructure 계층: IPortfolioRepository 인터페이스의 DB 구현체.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)
from decimal import Decimal
from typing import Dict, List, Optional

import sqlalchemy as sa
from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models import (
    AccountModel,
    OrderFillModel,
    OrderModel,
    PositionModel,
    StockModel,
)
from shared.database.models.enums import OrderSideDB
from app.domain.entities.portfolio import PortfolioPositionData
from app.domain.repositories.portfolio_repository import (
    IPortfolioRepository,
    TradeMarkerData,
)

logger = get_logger(__name__)


class PortfolioRepository(IPortfolioRepository):
    """IPortfolioRepository의 SQLAlchemy 구현체.

    Args:
        session: 비동기 SQLAlchemy 세션.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # POSITIONS
    # ------------------------------------------------------------------

    async def get_positions(
        self, user_id: int, account_id: Optional[str] = None,
    ) -> List[PortfolioPositionData]:
        """사용자의 열린 포지션 + 종목명 + 실현손익을 일괄 조회한다."""
        # 1) 열린 포지션
        query = (
            select(PositionModel)
            .join(AccountModel, PositionModel.account_id == AccountModel.id)
            .where(PositionModel.quantity > 0)
            .where(PositionModel.closed_at.is_(None))
            .where(AccountModel.user_id == user_id)
        )
        if account_id:
            query = query.where(PositionModel.account_id == account_id)

        result = await self._session.execute(query)
        positions = result.scalars().all()

        if not positions:
            return []

        symbols = [p.symbol for p in positions]

        # 2) 종목명 일괄 조회 (N+1 방지)
        stock_result = await self._session.execute(
            select(StockModel.symbol, StockModel.name).where(
                StockModel.symbol.in_(symbols)
            )
        )
        stock_names = {r.symbol: r.name for r in stock_result.fetchall()}

        # 3) 실현 손익 일괄 조회 (N+1 방지)
        #
        # BUG FIX: 기존 쿼리는 PositionModel.average_price(현재 평균매입가)를
        # 사용했으나, 추가 매수 시 average_price가 변경되어 과거 매도 건의
        # 실현손익이 소급 왜곡되었음. 또한 closed_at 필터 누락으로 동일
        # (symbol, account_id)의 청산 포지션과 CROSS JOIN 팬아웃 발생.
        #
        # 수정: BUY fill 가중평균을 cost basis로 사용하고, PositionModel
        # 조인을 제거하여 팬아웃과 가변 상태 의존을 동시에 해결함.
        buy_avg_subq = (
            select(
                OrderModel.symbol.label("symbol"),
                OrderModel.account_id.label("account_id"),
                (
                    func.sum(OrderFillModel.fill_price * OrderFillModel.fill_quantity)
                    / func.nullif(func.sum(OrderFillModel.fill_quantity), 0)
                ).label("avg_buy_price"),
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(OrderModel.order_side == OrderSideDB.BUY)
            .where(OrderModel.symbol.in_(symbols))
            .where(AccountModel.user_id == user_id)
            .group_by(OrderModel.symbol, OrderModel.account_id)
            .subquery()
        )

        realized_result = await self._session.execute(
            select(
                OrderModel.symbol,
                func.sum(
                    (OrderFillModel.fill_price - buy_avg_subq.c.avg_buy_price)
                    * OrderFillModel.fill_quantity
                ).label("realized_pl"),
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .join(
                buy_avg_subq,
                sa.and_(
                    buy_avg_subq.c.symbol == OrderModel.symbol,
                    buy_avg_subq.c.account_id == OrderModel.account_id,
                ),
            )
            .where(OrderModel.symbol.in_(symbols))
            .where(OrderModel.order_side == OrderSideDB.SELL)
            .where(AccountModel.user_id == user_id)
            .group_by(OrderModel.symbol)
        )
        realized_pls = {
            r.symbol: Decimal(str(r.realized_pl or 0)) for r in realized_result.fetchall()
        }

        # 4) 조합
        result_list: List[PortfolioPositionData] = []
        for pos in positions:
            cur_price = Decimal(str(pos.current_price or pos.average_price or 0))
            avg_price = Decimal(str(pos.average_price or 0))
            qty = int(pos.quantity or 0)
            result_list.append(
                PortfolioPositionData(
                    symbol=pos.symbol,
                    symbol_name=stock_names.get(pos.symbol, pos.symbol),
                    quantity=qty,
                    avg_price=avg_price,
                    current_price=cur_price,
                    realized_pl=round(realized_pls.get(pos.symbol, Decimal("0")), 2),
                )
            )
        return result_list

    # ------------------------------------------------------------------
    # DAY OPEN PRICES
    # ------------------------------------------------------------------

    async def get_day_open_prices(
        self, symbols: List[str],
    ) -> Dict[str, Decimal]:
        """당일 첫 체결가를 종목별로 조회한다."""
        if not symbols:
            return {}

        today_start = _now_kst().replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        earliest_fill_subq = (
            select(
                OrderModel.symbol.label("symbol"),
                func.min(OrderFillModel.filled_at).label("min_filled_at"),
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .where(OrderModel.symbol.in_(symbols))
            .where(OrderFillModel.filled_at >= today_start)
            .group_by(OrderModel.symbol)
            .subquery()
        )

        day_open_query = (
            select(earliest_fill_subq.c.symbol, OrderFillModel.fill_price)
            .join(
                OrderFillModel,
                OrderFillModel.filled_at == earliest_fill_subq.c.min_filled_at,
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .where(OrderModel.symbol == earliest_fill_subq.c.symbol)
        )

        result = await self._session.execute(day_open_query)
        return {row.symbol: row.fill_price for row in result}

    # ------------------------------------------------------------------
    # TRADE MARKERS
    # ------------------------------------------------------------------

    async def get_trade_markers(
        self,
        user_id: int,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100,
    ) -> List[TradeMarkerData]:
        """거래 마커 데이터를 조회한다.

        매도 건의 실현손익(profit)은 해당 계좌.종목의 BUY fill 가중평균가
        (cost basis)로 계산한다.  이전 코드에서는 ``order.price``(매도 주문의
        지정가)를 사용해 슬리피지만 표시하거나 시장가 주문에서 profit 이
        항상 None 이 되는 버그가 있었음.
        """
        # -- 1. BUY 체결 가중평균 단가 (계좌별) --------------
        buy_avg_result = await self._session.execute(
            select(
                OrderModel.account_id,
                (
                    func.sum(OrderFillModel.fill_price * OrderFillModel.fill_quantity)
                    / func.nullif(func.sum(OrderFillModel.fill_quantity), 0)
                ).label("avg_buy_price"),
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(OrderModel.symbol == symbol)
            .where(OrderModel.order_side == OrderSideDB.BUY)
            .where(AccountModel.user_id == user_id)
            .group_by(OrderModel.account_id)
        )
        buy_avg_by_account: Dict[int, Decimal] = {
            row.account_id: Decimal(str(row.avg_buy_price))
            for row in buy_avg_result.fetchall()
            if row.avg_buy_price is not None
        }

        # -- 2. 체결 주문 조회 --------------------------------
        query = (
            select(OrderModel)
            .join(AccountModel, OrderModel.account_id == AccountModel.id)
            .where(OrderModel.symbol == symbol)
            .where(OrderModel.filled_quantity > 0)
            .where(AccountModel.user_id == user_id)
            .order_by(desc(OrderModel.filled_at))
        )

        if start_date:
            query = query.where(
                OrderModel.filled_at >= datetime.strptime(start_date, "%Y-%m-%d")
            )
        if end_date:
            query = query.where(
                OrderModel.filled_at <= datetime.strptime(end_date, "%Y-%m-%d")
            )
        query = query.limit(limit)

        result = await self._session.execute(query)
        orders = result.scalars().all()

        # -- 3. 마커 생성 ------------------------------------
        markers: List[TradeMarkerData] = []
        for order in orders:
            if order.filled_at and order.average_fill_price:
                trade_type = (
                    "buy" if order.order_side == OrderSideDB.BUY else "sell"
                )
                fill_price = order.average_fill_price
                fill_qty = int(order.filled_quantity or order.quantity)

                profit = None
                if trade_type == "sell":
                    cost_basis = buy_avg_by_account.get(order.account_id)
                    if cost_basis is not None:
                        profit = round(
                            (fill_price - cost_basis) * fill_qty, 2
                        )

                markers.append(
                    TradeMarkerData(
                        timestamp=int(order.filled_at.timestamp()),
                        price=fill_price,
                        trade_type=trade_type,
                        size=fill_qty,
                        profit=profit,
                    )
                )
        return markers

    # ------------------------------------------------------------------
    # FILL PRICES (for risk calculation)
    # ------------------------------------------------------------------

    async def get_fill_prices_by_date(
        self,
        symbols: List[str],
        lookback_days: int,
    ) -> Dict[str, List[Decimal]]:
        """기간 내 날짜별 체결가를 조회한다."""
        if not symbols:
            return {}

        cutoff = _now_kst() - timedelta(days=lookback_days)

        result = await self._session.execute(
            select(
                OrderModel.symbol,
                OrderFillModel.fill_price,
                OrderFillModel.filled_at,
            )
            .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
            .where(OrderModel.symbol.in_(symbols))
            .where(OrderFillModel.filled_at >= cutoff)
            .order_by(OrderFillModel.filled_at)
        )

        date_prices: Dict[str, List[Decimal]] = {}
        for row in result.fetchall():
            if row.filled_at:
                day_key = row.filled_at.strftime("%Y-%m-%d")
                date_prices.setdefault(day_key, []).append(row.fill_price)

        return date_prices
