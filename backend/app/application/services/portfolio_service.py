"""
Portfolio Application Service

유스케이스 오케스트레이션 -- 포트폴리오 요약, 거래 마커, 위험 분석을 담당한다.
Router(Presentation)와 Repository(Infrastructure) 사이를 중재한다.
"""
from __future__ import annotations

import time
from decimal import Decimal
from typing import Dict, List, Optional

from shared.core.logger import get_logger
from app.domain.entities.portfolio import (
    PortfolioPositionData,
    PortfolioRiskCalculator,
    PortfolioSummary,
    RiskMetrics,
)
from app.domain.repositories.portfolio_repository import (
    IPortfolioRepository,
    TradeMarkerData,
)

logger = get_logger(__name__)


class PortfolioService:
    """포트폴리오 Application Service.

    모든 비즈니스 워크플로우를 오케스트레이션하며,
    도메인 엔티티/서비스의 비즈니스 규칙을 활용하고
    리포지토리를 통해 데이터를 조회한다.

    Args:
        repository: IPortfolioRepository 구현체 (DI로 주입).
    """

    def __init__(self, repository: IPortfolioRepository) -> None:
        self._repository = repository

    # ------------------------------------------------------------------
    # PORTFOLIO SUMMARY
    # ------------------------------------------------------------------

    async def get_portfolio_summary(
        self,
        user_id: int,
        account_id: Optional[str] = None,
    ) -> PortfolioSummary:
        """종합 포트폴리오 요약을 반환한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 ID 필터 (선택).

        Returns:
            PortfolioSummary.
        """
        positions = await self._repository.get_positions(user_id, account_id)

        if not positions:
            return PortfolioSummary(timestamp=int(time.time()))

        total_value = sum((p.position_value for p in positions), Decimal("0"))
        total_cost = sum((p.position_cost for p in positions), Decimal("0"))
        total_pl = total_value - total_cost
        total_pl_pct = ((total_value / total_cost) - 1) * 100 if total_cost > 0 else Decimal("0")

        # 당일 손익
        symbols = [p.symbol for p in positions]
        day_open_prices = await self._repository.get_day_open_prices(symbols)
        day_pl = PortfolioRiskCalculator.calculate_day_pl(positions, day_open_prices)

        # 당일 수익률: 분모 = 당일 시가 기준 평가액 (매입원가가 아닌 장 시작 가치)
        day_open_value = sum(
            (day_open_prices.get(p.symbol, p.current_price) * p.quantity
             for p in positions),
            Decimal("0"),
        )
        day_pl_pct = (day_pl / day_open_value * 100) if day_open_value > 0 else Decimal("0")

        return PortfolioSummary(
            total_value=round(total_value, 2),
            total_cost=round(total_cost, 2),
            total_pl=round(total_pl, 2),
            total_pl_percent=round(total_pl_pct, 2),
            day_pl=round(day_pl, 2),
            day_pl_percent=round(day_pl_pct, 2),
            positions=positions,
            timestamp=int(time.time()),
        )

    # ------------------------------------------------------------------
    # TRADE MARKERS
    # ------------------------------------------------------------------

    async def get_trade_markers(
        self,
        user_id: int,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100,
    ) -> List[TradeMarkerData]:
        """거래 마커 데이터를 반환한다.

        Args:
            user_id: 사용자 ID.
            symbol: 종목 코드.
            start_date: 시작일 (YYYY-MM-DD).
            end_date: 종료일 (YYYY-MM-DD).
            limit: 최대 건수.

        Returns:
            TradeMarkerData 목록.
        """
        return await self._repository.get_trade_markers(
            user_id, symbol, start_date, end_date, limit,
        )

    # ------------------------------------------------------------------
    # RISK METRICS
    # ------------------------------------------------------------------

    async def get_risk_metrics(
        self,
        user_id: int,
        account_id: Optional[str] = None,
        lookback_days: int = 30,
    ) -> RiskMetrics:
        """포트폴리오 위험 지표를 계산한다.

        Args:
            user_id: 사용자 ID.
            account_id: 계좌 ID 필터 (선택).
            lookback_days: 수익률 계산 기간 (일).

        Returns:
            RiskMetrics.
        """
        positions = await self._repository.get_positions(user_id, account_id)

        if not positions:
            return RiskMetrics(timestamp=int(time.time()))

        position_values = [float(p.position_value) for p in positions]
        total_exposure = sum(position_values)
        symbols = [p.symbol for p in positions]

        # 일별 체결가 -> 일별 수익률
        date_prices = await self._repository.get_fill_prices_by_date(
            symbols, lookback_days,
        )
        daily_returns = PortfolioRiskCalculator.compute_daily_returns_from_prices(
            date_prices,
        )

        return PortfolioRiskCalculator.calculate_all(
            position_values=position_values,
            daily_returns=daily_returns,
            position_count=len(positions),
            total_exposure=total_exposure,
            timestamp=int(time.time()),
        )
