"""
Earnings Summary Repository

earnings_summaries 테이블 전용 레포지토리.
EarningsSummarizer에 인라인 되어 있던 DB 로직을 추출한다.
"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy import select, func, and_, desc, delete
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models.analytics import EarningsSummaryModel

logger = get_logger(__name__)


class EarningsSummaryRepository:
    """earnings_summaries CRUD 레포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_symbol_quarter(
        self,
        symbol: str,
        fiscal_year: int,
        fiscal_quarter: int,
    ) -> Optional[EarningsSummaryModel]:
        """특정 종목/분기의 실적 요약을 조회한다."""
        stmt = select(EarningsSummaryModel).where(
            and_(
                EarningsSummaryModel.symbol == symbol,
                EarningsSummaryModel.fiscal_year == fiscal_year,
                EarningsSummaryModel.fiscal_quarter == fiscal_quarter,
            )
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def upsert(self, model: EarningsSummaryModel) -> EarningsSummaryModel:
        """실적 요약을 생성하거나 갱신한다."""
        existing = await self.get_by_symbol_quarter(
            model.symbol, model.fiscal_year, model.fiscal_quarter
        )
        if existing:
            existing.summary_text = model.summary_text
            existing.source = model.source
            existing.llm_model = model.llm_model
            existing.prompt_version = model.prompt_version
            existing.tokens_used = model.tokens_used
            existing.generated_at = model.generated_at
            await self._session.commit()
            await self._session.refresh(existing)
            return existing

        self._session.add(model)
        await self._session.commit()
        await self._session.refresh(model)
        return model

    async def list_by_symbol(
        self,
        symbol: str,
        limit: int = 10,
    ) -> List[EarningsSummaryModel]:
        """특정 종목의 실적 요약 목록을 조회한다."""
        stmt = (
            select(EarningsSummaryModel)
            .where(EarningsSummaryModel.symbol == symbol)
            .order_by(
                desc(EarningsSummaryModel.fiscal_year),
                desc(EarningsSummaryModel.fiscal_quarter),
            )
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def list_recent(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> List[EarningsSummaryModel]:
        """최근 생성된 실적 요약 목록을 조회한다."""
        stmt = (
            select(EarningsSummaryModel)
            .order_by(desc(EarningsSummaryModel.created_at))
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def count(self) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(EarningsSummaryModel)
        )
        return result.scalar_one()

    async def delete_by_id(self, summary_id: int) -> bool:
        result = await self._session.execute(
            delete(EarningsSummaryModel).where(
                EarningsSummaryModel.id == summary_id
            )
        )
        await self._session.commit()
        return result.rowcount > 0
