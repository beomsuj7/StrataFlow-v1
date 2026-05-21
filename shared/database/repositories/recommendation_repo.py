"""
Stock Recommendation Repository

stock_recommendations 테이블에 대한 통합 레포지토리.
크롤러 파이프라인이 기록한 일간 추천 종목을 백엔드에서 조회한다.
"""
from __future__ import annotations

from datetime import date
from typing import List, Optional

from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models.recommendation import StockRecommendationModel

logger = get_logger(__name__)


class StockRecommendationRepository:
    """stock_recommendations CRUD 레포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_latest(self, limit: int = 30) -> List[StockRecommendationModel]:
        """최신 실행일의 추천 종목을 반환한다."""
        # Find latest run_date
        sub = select(func.max(StockRecommendationModel.run_date)).scalar_subquery()
        stmt = (
            select(StockRecommendationModel)
            .where(StockRecommendationModel.run_date == sub)
            .order_by(StockRecommendationModel.rank)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_date(
        self,
        run_date: date,
        limit: int = 30,
    ) -> List[StockRecommendationModel]:
        """특정 날짜의 추천 종목을 조회한다."""
        stmt = (
            select(StockRecommendationModel)
            .where(StockRecommendationModel.run_date == run_date)
            .order_by(StockRecommendationModel.rank)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_history(
        self,
        *,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        symbol: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[StockRecommendationModel]:
        """추천 종목 이력을 조회한다 (최신순)."""
        stmt = select(StockRecommendationModel)
        conditions = []
        if from_date:
            conditions.append(StockRecommendationModel.run_date >= from_date)
        if to_date:
            conditions.append(StockRecommendationModel.run_date <= to_date)
        if symbol:
            conditions.append(StockRecommendationModel.symbol == symbol.upper())
        if conditions:
            stmt = stmt.where(and_(*conditions))
        stmt = stmt.order_by(
            desc(StockRecommendationModel.run_date),
            StockRecommendationModel.rank,
        ).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_available_dates(self, limit: int = 30) -> List[date]:
        """추천 종목이 존재하는 날짜 목록을 반환한다 (최신순)."""
        stmt = (
            select(StockRecommendationModel.run_date)
            .distinct()
            .order_by(desc(StockRecommendationModel.run_date))
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return [row[0] for row in result.all()]

    async def count(
        self,
        *,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> int:
        stmt = select(func.count()).select_from(StockRecommendationModel)
        conditions = []
        if from_date:
            conditions.append(StockRecommendationModel.run_date >= from_date)
        if to_date:
            conditions.append(StockRecommendationModel.run_date <= to_date)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        result = await self._session.execute(stmt)
        return result.scalar_one()
