"""
Balance History Repository

잔고 변동 이력을 조회하는 레포지토리.
BalanceHistoryModel (shared/database/models/trading.py) 기반으로
계좌별 잔고 추이 데이터를 제공한다.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select, func, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class BalanceHistoryRepository:
    """잔고 변동 이력 조회 레포지토리."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_balance_history(
        self,
        account_id: Optional[int] = None,
        days_back: int = 90,
        limit: int = 1000,
    ) -> List[Dict[str, Any]]:
        """
        잔고 변동 이력 조회.

        최근 N일간의 잔고 변동을 시간순으로 반환한다.
        account_id 미지정 시 모든 계좌의 이력을 반환한다.

        Args:
            account_id: 계좌 ID 필터 (None이면 전체)
            days_back: 조회 기간 (일)
            limit: 최대 레코드 수

        Returns:
            list of dicts with keys:
              id, account_id, timestamp, cash_balance, available_cash,
              equity, old_balance, new_balance, delta, reason
        """
        from shared.database.models.trading import BalanceHistoryModel

        cutoff = datetime.now(KST).replace(tzinfo=None) - timedelta(days=days_back)

        conditions = [BalanceHistoryModel.timestamp >= cutoff]
        if account_id is not None:
            conditions.append(BalanceHistoryModel.account_id == account_id)

        stmt = (
            select(BalanceHistoryModel)
            .where(and_(*conditions))
            .order_by(BalanceHistoryModel.timestamp.asc())
            .limit(limit)
        )

        result = await self._session.execute(stmt)
        rows = result.scalars().all()

        return [
            {
                "id": r.id,
                "account_id": r.account_id,
                "timestamp": r.timestamp.isoformat() if r.timestamp else "",
                "cash_balance": float(r.cash_balance) if r.cash_balance is not None else 0.0,
                "available_cash": float(r.available_cash) if r.available_cash is not None else 0.0,
                "equity": float(r.equity) if r.equity is not None else None,
                "old_balance": float(r.old_balance) if r.old_balance is not None else 0.0,
                "new_balance": float(r.new_balance) if r.new_balance is not None else 0.0,
                "delta": float(r.delta) if r.delta is not None else 0.0,
                "reason": r.reason or "",
            }
            for r in rows
        ]

    async def get_daily_equity_curve(
        self,
        account_id: Optional[int] = None,
        days_back: int = 90,
    ) -> List[Dict[str, Any]]:
        """
        일별 에쿼티 커브 데이터 조회.

        각 날짜의 마지막 잔고 스냅샷을 반환하여
        일별 자산 가치 추이(에쿼티 커브)를 구성한다.

        Args:
            account_id: 계좌 ID 필터
            days_back: 조회 기간 (일)

        Returns:
            list of dicts with keys:
              date, cash_balance, equity, new_balance
        """
        from shared.database.models.trading import BalanceHistoryModel

        cutoff = datetime.now(KST).replace(tzinfo=None) - timedelta(days=days_back)

        conditions = [BalanceHistoryModel.timestamp >= cutoff]
        if account_id is not None:
            conditions.append(BalanceHistoryModel.account_id == account_id)

        # Get the last record of each day using a window function approach
        # Subquery: get max timestamp per date
        date_col = func.date(BalanceHistoryModel.timestamp).label("date")

        # Get the max id for each day (last entry=highest id within the day)
        subq = (
            select(
                func.max(BalanceHistoryModel.id).label("max_id"),
            )
            .where(and_(*conditions))
            .group_by(date_col)
            .subquery()
        )

        stmt = (
            select(BalanceHistoryModel)
            .join(subq, BalanceHistoryModel.id == subq.c.max_id)
            .order_by(BalanceHistoryModel.timestamp.asc())
        )

        result = await self._session.execute(stmt)
        rows = result.scalars().all()

        return [
            {
                "date": r.timestamp.strftime("%Y-%m-%d") if r.timestamp else "",
                "cash_balance": float(r.cash_balance) if r.cash_balance is not None else 0.0,
                "equity": float(r.equity) if r.equity is not None else float(r.new_balance) if r.new_balance is not None else 0.0,
                "new_balance": float(r.new_balance) if r.new_balance is not None else 0.0,
            }
            for r in rows
        ]
