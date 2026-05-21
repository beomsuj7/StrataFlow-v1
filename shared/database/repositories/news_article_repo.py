"""
News Article Repository

news_articles 테이블 전용 레포지토리.
라우터에 인라인 되어 있던 뉴스 조회 로직을 추출한다.
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import select, func, desc, and_
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models.news import NewsArticleModel

logger = get_logger(__name__)


class NewsArticleRepository:
    """news_articles CRUD 레포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, article_id: int) -> Optional[NewsArticleModel]:
        stmt = select(NewsArticleModel).where(NewsArticleModel.id == article_id)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def get_by_symbol(
        self,
        symbol: str,
        *,
        source: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[NewsArticleModel]:
        """종목별 뉴스 목록을 조회한다."""
        conditions = [NewsArticleModel.symbol == symbol]
        if source:
            conditions.append(NewsArticleModel.source == source)
        if category:
            conditions.append(NewsArticleModel.category == category)

        stmt = (
            select(NewsArticleModel)
            .where(and_(*conditions))
            .order_by(desc(NewsArticleModel.published_at))
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_disclosures(
        self,
        symbol: str,
        *,
        limit: int = 20,
    ) -> List[NewsArticleModel]:
        """종목의 공시(disclosure) 뉴스를 조회한다."""
        return await self.get_by_symbol(
            symbol, source="DART", category="disclosure", limit=limit
        )

    async def list_recent(
        self,
        *,
        category: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[NewsArticleModel]:
        """최근 뉴스 목록을 조회한다."""
        stmt = select(NewsArticleModel)
        if category:
            stmt = stmt.where(NewsArticleModel.category == category)
        stmt = (
            stmt.order_by(desc(NewsArticleModel.published_at))
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_date_range(
        self,
        start_date: datetime,
        end_date: datetime,
        *,
        symbol: Optional[str] = None,
        limit: int = 100,
    ) -> List[NewsArticleModel]:
        """기간별 뉴스를 조회한다."""
        conditions = [
            NewsArticleModel.published_at >= start_date,
            NewsArticleModel.published_at <= end_date,
        ]
        if symbol:
            conditions.append(NewsArticleModel.symbol == symbol)

        stmt = (
            select(NewsArticleModel)
            .where(and_(*conditions))
            .order_by(desc(NewsArticleModel.published_at))
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count(self, *, symbol: Optional[str] = None) -> int:
        stmt = select(func.count()).select_from(NewsArticleModel)
        if symbol:
            stmt = stmt.where(NewsArticleModel.symbol == symbol)
        result = await self._session.execute(stmt)
        return result.scalar_one()
