"""
Stock Query Repository Interface

주식 조회 전용 리포지토리 인터페이스.
기존 IStockRepository와 분리하여 읽기 전용 쿼리를 담당한다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Optional

from app.domain.entities.stock_query import (
    StockQuoteDetail,
    StockSearchResultData,
    StockSummaryData,
    TechnicalIndicatorsData,
)


class IStockQueryRepository(ABC):
    """주식 조회 리포지토리 추상 인터페이스."""

    @abstractmethod
    async def get_summaries(
        self, symbols: list[str],
    ) -> list[StockSummaryData]:
        """여러 종목의 요약 정보를 조회한다.

        Args:
            symbols: 종목코드 리스트.

        Returns:
            종목별 StockSummaryData 리스트.
        """

    @abstractmethod
    async def get_quote(self, symbol: str) -> Optional[StockQuoteDetail]:
        """종목 상세 시세를 조회한다.

        Args:
            symbol: 종목코드.

        Returns:
            StockQuoteDetail 또는 None.
        """

    @abstractmethod
    async def get_indicators_raw_prices(
        self, symbol: str, limit: int = 200,
    ) -> list[Decimal]:
        """기술적 지표 계산용 종가 데이터를 조회한다.

        Args:
            symbol: 종목코드.
            limit: 최대 봉 수.

        Returns:
            시간순(오래된->최신) 종가 리스트.
        """

    @abstractmethod
    async def get_latest_indicator_timestamp(
        self, symbol: str,
    ) -> Optional[str]:
        """가장 최근 market_data 타임스탬프를 반환한다."""

    @abstractmethod
    async def search(
        self, query: str, limit: int = 10,
    ) -> list[StockSearchResultData]:
        """종목을 검색한다.

        Args:
            query: 검색어 (종목코드 또는 이름).
            limit: 최대 결과 수.

        Returns:
            StockSearchResultData 리스트.
        """

    @abstractmethod
    async def get_financials(
        self,
        symbol: str,
        *,
        report_type: Optional[str] = None,
        limit: int = 8,
    ) -> list[dict]:
        """종목 재무제표를 조회한다.

        Args:
            symbol: 종목코드.
            report_type: 'QUARTERLY' 또는 'ANNUAL'.
            limit: 최대 결과 수.

        Returns:
            재무제표 딕셔너리 리스트 (JSON 직렬화용).
        """
