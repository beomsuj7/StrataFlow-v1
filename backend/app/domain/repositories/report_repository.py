"""
Report Repository Interface

보고서 데이터 접근을 위한 추상 인터페이스.
도메인 계층 -- 인프라 의존 없음.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal
from typing import Optional

from app.domain.entities.report import (
    FeeReportItem,
    OpenPositionData,
    PnLReportItem,
)


class IReportRepository(ABC):
    """보고서 리포지토리 추상 인터페이스.

    구현체는 인프라 계층(Infrastructure Layer)에 위치한다.
    """

    @abstractmethod
    async def get_daily_pnl(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> list[PnLReportItem]:
        """일별 실현 손익을 조회한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 필터 (None이면 전체).
            start_date: 시작일 필터.
            end_date: 종료일 필터.

        Returns:
            날짜별 PnLReportItem 목록 (unrealized_pnl은 0).
        """

    @abstractmethod
    async def get_open_positions(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
    ) -> list[OpenPositionData]:
        """보유 중인 포지션 스냅샷을 조회한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 필터.

        Returns:
            미실현 손익 계산에 필요한 OpenPositionData 목록.
        """

    @abstractmethod
    async def get_monthly_fees(
        self,
        user_id: int,
        *,
        account_id: Optional[int] = None,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> list[FeeReportItem]:
        """월별 수수료/거래세 데이터를 조회한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 필터.
            start_date: 시작일 필터.
            end_date: 종료일 필터.

        Returns:
            월별 FeeReportItem 목록.
        """
