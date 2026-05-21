"""
Pipeline Run Log Repository

파이프라인 실행 로그 조회용 레포지토리.
크롤러가 기록한 pipeline_run_logs 테이블을 백엔드에서 읽을 수 있게 한다.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.database.models.recommendation import PipelineRunLogModel

logger = get_logger(__name__)


class PipelineRunLogRepository:
    """pipeline_run_logs CRUD 레포지토리."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_runs(
        self,
        *,
        status: Optional[str] = None,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> List[PipelineRunLogModel]:
        """파이프라인 실행 로그를 조회한다 (최신순)."""
        stmt = select(PipelineRunLogModel)

        conditions = []
        if status:
            conditions.append(PipelineRunLogModel.status == status)
        if from_date:
            conditions.append(PipelineRunLogModel.run_date >= from_date)
        if to_date:
            conditions.append(PipelineRunLogModel.run_date <= to_date)

        if conditions:
            stmt = stmt.where(and_(*conditions))

        stmt = stmt.order_by(desc(PipelineRunLogModel.started_at)).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, run_id: int) -> Optional[PipelineRunLogModel]:
        result = await self._session.execute(
            select(PipelineRunLogModel).where(PipelineRunLogModel.id == run_id)
        )
        return result.scalars().first()

    async def count(
        self,
        *,
        status: Optional[str] = None,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
    ) -> int:
        stmt = select(func.count()).select_from(PipelineRunLogModel)
        conditions = []
        if status:
            conditions.append(PipelineRunLogModel.status == status)
        if from_date:
            conditions.append(PipelineRunLogModel.run_date >= from_date)
        if to_date:
            conditions.append(PipelineRunLogModel.run_date <= to_date)
        if conditions:
            stmt = stmt.where(and_(*conditions))
        result = await self._session.execute(stmt)
        return result.scalar_one()

    async def get_latest(self) -> Optional[PipelineRunLogModel]:
        result = await self._session.execute(
            select(PipelineRunLogModel)
            .order_by(desc(PipelineRunLogModel.started_at))
            .limit(1)
        )
        return result.scalars().first()
