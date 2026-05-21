"""
Portfolio Repository Interface

포트폴리오 데이터 액세스의 추상 인터페이스.
도메인 계층에서 인프라스트럭처에 대한 의존성 역전(DIP)을 보장한다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, List, Optional

from app.domain.entities.portfolio import PortfolioPositionData


# ============================================================================
# QUERY PARAMETERS
# ============================================================================

@dataclass(frozen=True)
class TradeMarkerData:
    """거래 마커 데이터.

    Attributes:
        timestamp: 체결 시각 (Unix).
        price: 체결 가격.
        trade_type: 'buy' 또는 'sell'.
        size: 체결 수량.
        profit: 매도 시 손익 (선택).
    """

    timestamp: int
    price: Decimal
    trade_type: str
    size: int
    profit: Optional[Decimal] = None


# ============================================================================
# REPOSITORY INTERFACE
# ============================================================================

class IPortfolioRepository(ABC):
    """포트폴리오 데이터 저장소 인터페이스."""

    @abstractmethod
    async def get_positions(
        self, user_id: int, account_id: Optional[str] = None,
    ) -> List[PortfolioPositionData]:
        """사용자의 열린 포지션 목록을 조회한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 ID 필터 (선택).

        Returns:
            PortfolioPositionData 목록.
        """
        ...

    @abstractmethod
    async def get_day_open_prices(
        self, symbols: List[str],
    ) -> Dict[str, Decimal]:
        """당일 첫 체결가를 종목별로 조회한다.

        Args:
            symbols: 종목 코드 목록.

        Returns:
            {종목코드: 당일시가} 딕셔너리.
        """
        ...

    @abstractmethod
    async def get_trade_markers(
        self,
        user_id: int,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100,
    ) -> List[TradeMarkerData]:
        """거래 마커 데이터를 조회한다.

        Args:
            user_id: 사용자 ID.
            symbol: 종목 코드.
            start_date: 시작일 (YYYY-MM-DD).
            end_date: 종료일 (YYYY-MM-DD).
            limit: 최대 건수.

        Returns:
            TradeMarkerData 목록.
        """
        ...

    @abstractmethod
    async def get_fill_prices_by_date(
        self,
        symbols: List[str],
        lookback_days: int,
    ) -> Dict[str, List[Decimal]]:
        """기간 내 날짜별 체결가를 조회한다.

        Args:
            symbols: 종목 코드 목록.
            lookback_days: 조회 기간 (일).

        Returns:
            {날짜문자열: [체결가목록]} 딕셔너리.
        """
        ...
