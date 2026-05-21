"""
Order Fill Repository

order_fills 테이블 전용 레포지토리.
주문 체결 내역 조회/생성.
"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models.trading import OrderFillModel

logger = get_logger(__name__)


class OrderFillRepository:
    """order_fills CRUD 레포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, fill_id: int) -> Optional[OrderFillModel]:
        stmt = select(OrderFillModel).where(OrderFillModel.id == fill_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def get_by_order_id(self, order_id: int) -> List[OrderFillModel]:
        """주문 ID에 대한 체결 내역을 조회한다."""
        stmt = (
            select(OrderFillModel)
            .where(OrderFillModel.order_id == order_id)
            .order_by(OrderFillModel.filled_at)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, model: OrderFillModel) -> OrderFillModel:
        self._session.add(model)
        await self._session.commit()
        await self._session.refresh(model)
        return model

    async def list_recent(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> List[OrderFillModel]:
        """최근 체결 내역를 조회한다."""
        stmt = (
            select(OrderFillModel)
            .order_by(desc(OrderFillModel.filled_at))
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, *, order_id: Optional[int] = None) -> int:
        stmt = select(func.count()).select_from(OrderFillModel)
        if order_id is not None:
            stmt = stmt.where(OrderFillModel.order_id == order_id)
        result = await self._session.execute(stmt)
        return result.scalar_one()
