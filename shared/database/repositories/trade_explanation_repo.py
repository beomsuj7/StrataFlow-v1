"""
Trade Explanation Repository

trade_explanations 테이블 전용 레포지토리.
AI 라우터에 인라인 되어 있던 DB 로직을 추출한다.
"""
from __future__ import annotations

from typing import List, Optional, Union

from sqlalchemy import select, func, desc, delete
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models.analytics import TradeExplanationModel

logger = get_logger(__name__)


class TradeExplanationRepository:
    """trade_explanations CRUD 레포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_order_id(self, order_id: Union[int, str]) -> Optional[TradeExplanationModel]:
        """주문 ID로 캐시된 설명을 조회한다. order_id 컬럼은 Integer."""
        try:
            oid = int(order_id)
        except (ValueError, TypeError):
            return None
        stmt = select(TradeExplanationModel).where(
            TradeExplanationModel.order_id == oid
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def create(self, model: TradeExplanationModel) -> TradeExplanationModel:
        """새 설명을 저장한다."""
        self._session.add(model)
        await self._session.commit()
        await self._session.refresh(model)
        return model

    async def list_recent(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> List[TradeExplanationModel]:
        """최근 설명 목록을 조회한다."""
        stmt = (
            select(TradeExplanationModel)
            .order_by(desc(TradeExplanationModel.created_at))
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count(self) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(TradeExplanationModel)
        )
        return result.scalar_one()

    async def delete_by_id(self, explanation_id: int) -> bool:
        result = await self._session.execute(
            delete(TradeExplanationModel).where(
                TradeExplanationModel.id == explanation_id
            )
        )
        await self._session.commit()
        return result.rowcount > 0
