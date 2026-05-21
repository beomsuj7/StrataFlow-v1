"""
Yield Curve Repository

yield_curves 테이블 전용 레포지토리.
금리 이력 조회/저장을 위한 CRUD.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import select, func, desc, delete
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models.market import YieldCurveModel

logger = get_logger(__name__)


class YieldCurveRepository:
    """yield_curves CRUD 레포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_date(self, date: datetime) -> Optional[YieldCurveModel]:
        """특정 날짜의 금리 커브를 조회한다."""
        stmt = select(YieldCurveModel).where(
            func.date(YieldCurveModel.date) == func.date(date)
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def upsert(self, model: YieldCurveModel) -> YieldCurveModel:
        """금리 커브를 생성하거나 갱신한다 (날짜별 unique)."""
        existing = await self.get_by_date(model.date)
        if existing:
            for col in [
                "tenor_1m", "tenor_3m", "tenor_6m", "tenor_1y",
                "tenor_2y", "tenor_3y", "tenor_5y", "tenor_10y",
                "tenor_20y", "tenor_30y", "source",
            ]:
                val = getattr(model, col, None)
                if val is not None:
                    setattr(existing, col, val)
            await self._session.commit()
            await self._session.refresh(existing)
            return existing

        self._session.add(model)
        await self._session.commit()
        await self._session.refresh(model)
        return model

    async def list_recent(
        self,
        *,
        limit: int = 30,
        offset: int = 0,
    ) -> List[YieldCurveModel]:
        """최근 금리 커브 목록을 조회한다."""
        stmt = (
            select(YieldCurveModel)
            .order_by(desc(YieldCurveModel.date))
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_range(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> List[YieldCurveModel]:
        """기간별 금리 커브를 조회한다."""
        stmt = (
            select(YieldCurveModel)
            .where(
                YieldCurveModel.date >= start_date,
                YieldCurveModel.date <= end_date,
            )
            .order_by(YieldCurveModel.date)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_latest(self) -> Optional[YieldCurveModel]:
        """가장 최근 금리 커브를 조회한다."""
        stmt = (
            select(YieldCurveModel)
            .order_by(desc(YieldCurveModel.date))
            .limit(1)
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def count(self) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(YieldCurveModel)
        )
        return result.scalar_one()

    async def delete_by_id(self, record_id: int) -> bool:
        result = await self._session.execute(
            delete(YieldCurveModel).where(YieldCurveModel.id == record_id)
        )
        await self._session.commit()
        return result.rowcount > 0
