"""
Portfolio Domain Entities & Value Objects

포트폴리오 요약, 포지션, 위험 지표를 표현하는 순수 도메인 객체.
외부 의존성 없이 비즈니스 불변식(invariants)을 보장한다.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional


# ============================================================================
# CONSTANTS
# ============================================================================

TRADING_DAYS_PER_YEAR = 252
RISK_FREE_RATE_KRW = 0.035  # 연 3.5% (한국 국고채 기준)
VAR_95_Z = 1.645
VAR_99_Z = 2.326


# ============================================================================
# VALUE OBJECTS
# ============================================================================

@dataclass(frozen=True)
class PortfolioPositionData:
    """개별 포지션 데이터.

    Attributes:
        symbol: 종목 코드.
        symbol_name: 종목명.
        quantity: 보유 수량.
        avg_price: 평균 매입가.
        current_price: 현재가.
        realized_pl: 실현 손익.
    """

    symbol: str
    symbol_name: str = ""
    quantity: int = 0
    avg_price: Decimal = Decimal("0")
    current_price: Decimal = Decimal("0")
    realized_pl: Decimal = Decimal("0")

    @property
    def position_value(self) -> Decimal:
        """현재 시가 평가액."""
        return self.current_price * self.quantity

    @property
    def position_cost(self) -> Decimal:
        """매입 원가."""
        return self.avg_price * self.quantity

    @property
    def unrealized_pl(self) -> Decimal:
        """미실현 손익."""
        return self.position_value - self.position_cost

    @property
    def profit_loss_percent(self) -> Decimal:
        """손익률 (%)."""
        if self.avg_price <= 0:
            return Decimal("0")
        return ((self.current_price / self.avg_price) - 1) * 100


@dataclass(frozen=True)
class PortfolioSummary:
    """포트폴리오 요약 결과.

    Attributes:
        total_value: 총 평가액.
        total_cost: 총 매입 원가.
        total_pl: 총 미실현 손익.
        total_pl_percent: 총 손익률 (%).
        day_pl: 당일 손익.
        day_pl_percent: 당일 손익률 (%).
        positions: 포지션 목록.
        timestamp: 타임스탬프.
    """

    total_value: Decimal = Decimal("0")
    total_cost: Decimal = Decimal("0")
    total_pl: Decimal = Decimal("0")
    total_pl_percent: Decimal = Decimal("0")
    day_pl: Decimal = Decimal("0")
    day_pl_percent: Decimal = Decimal("0")
    positions: List[PortfolioPositionData] = field(default_factory=list)
    timestamp: int = 0


@dataclass(frozen=True)
class RiskMetrics:
    """포트폴리오 위험 지표.

    Attributes:
        var_95: VaR (95% 신뢰수준, 1일).
        var_99: VaR (99% 신뢰수준, 1일).
        beta: KOSPI 대비 베타.
        sharpe_ratio: 샤프 비율 (연환산).
        sortino_ratio: 소르티노 비율 (하방 위험).
        max_drawdown: 최대 낙폭 (%).
        volatility: 연환산 변동성 (%).
        concentration_risk: HHI 집중도 (0~1).
        correlation_avg: 평균 상관관계.
        position_count: 보유 포지션 수.
        total_exposure: 총 익스포져.
        largest_position_pct: 최대 포지션 비중 (%).
        timestamp: 타임스탬프.
    """

    var_95: float = 0.0
    var_99: float = 0.0
    beta: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    volatility: float = 0.0
    concentration_risk: float = 0.0
    correlation_avg: float = 0.0
    position_count: int = 0
    total_exposure: float = 0.0
    largest_position_pct: float = 0.0
    timestamp: int = 0


# ============================================================================
# DOMAIN SERVICE -- RISK CALCULATOR
# ============================================================================

class PortfolioRiskCalculator:
    """포트폴리오 위험 지표 계산 도메인 서비스.

    순수 수학 함수만 포함하며 외부 의존성이 없다.
    모든 메서드는 정적 메서드로 테스트 가능성을 극대화한다.
    """

    @staticmethod
    def calculate_hhi(position_values: List[float]) -> float:
        """Herfindahl-Hirschman Index (HHI) 집중도 계산.

        Args:
            position_values: 각 포지션의 시가 평가액.

        Returns:
            HHI (0~1). 1에 가까울수록 집중.
        """
        total = sum(position_values)
        if total <= 0:
            return 0.0
        weights = [v / total for v in position_values]
        return sum(w ** 2 for w in weights)

    @staticmethod
    def calculate_largest_position_pct(position_values: List[float]) -> float:
        """최대 포지션 비중 (%).

        Args:
            position_values: 각 포지션의 시가 평가액.

        Returns:
            최대 비중 (%).
        """
        total = sum(position_values)
        if total <= 0 or not position_values:
            return 0.0
        return (max(position_values) / total) * 100

    @staticmethod
    def calculate_volatility(daily_returns: List[float]) -> float:
        """연환산 변동성 (%) 계산.

        Args:
            daily_returns: 일별 수익률.

        Returns:
            연환산 변동성 (%). 데이터 부족 시 0.0.
        """
        if len(daily_returns) < 5:
            return 0.0
        mean = sum(daily_returns) / len(daily_returns)
        variance = sum((r - mean) ** 2 for r in daily_returns) / len(daily_returns)
        # 부동소수점 오차로 인한 미세 분산을 0으로 간주
        if variance < 1e-20:
            return 0.0
        std_dev = math.sqrt(variance)
        return std_dev * math.sqrt(TRADING_DAYS_PER_YEAR) * 100

    @staticmethod
    def calculate_var(
        daily_returns: List[float],
        total_exposure: float,
        confidence: float = 0.95,
    ) -> float:
        """Value at Risk (VaR) -- 파라메트릭 정규분포 가정.

        Args:
            daily_returns: 일별 수익률.
            total_exposure: 총 포트폴리오 익스포져.
            confidence: 신뢰수준 (0.95 또는 0.99).

        Returns:
            VaR 금액 (양수). 데이터 부족 시 0.0.
        """
        if len(daily_returns) < 5:
            return 0.0
        z = VAR_95_Z if confidence <= 0.95 else VAR_99_Z
        mean = sum(daily_returns) / len(daily_returns)
        variance = sum((r - mean) ** 2 for r in daily_returns) / len(daily_returns)
        std_dev = math.sqrt(variance) if variance > 0 else 0.0
        var = total_exposure * (mean - z * std_dev) * -1
        return max(var, 0.0)

    @staticmethod
    def calculate_sharpe(daily_returns: List[float]) -> float:
        """Sharpe Ratio (연환산).

        Args:
            daily_returns: 일별 수익률.

        Returns:
            Sharpe ratio. 데이터 부족 시 0.0.
        """
        if len(daily_returns) < 5:
            return 0.0
        mean = sum(daily_returns) / len(daily_returns)
        variance = sum((r - mean) ** 2 for r in daily_returns) / len(daily_returns)
        # 부동소수점 오차로 인한 미세 분산을 0으로 간주
        if variance < 1e-20:
            return 0.0
        std_dev = math.sqrt(variance)
        if std_dev <= 0:
            return 0.0
        risk_free_daily = RISK_FREE_RATE_KRW / TRADING_DAYS_PER_YEAR
        excess_return = mean - risk_free_daily
        return round((excess_return / std_dev) * math.sqrt(TRADING_DAYS_PER_YEAR), 4)

    @staticmethod
    def calculate_sortino(daily_returns: List[float]) -> float:
        """Sortino Ratio (연환산, 하방 편차 기준).

        Args:
            daily_returns: 일별 수익률.

        Returns:
            Sortino ratio. 하방 수익률 없으면 0.0.
        """
        if len(daily_returns) < 5:
            return 0.0
        mean = sum(daily_returns) / len(daily_returns)
        risk_free_daily = RISK_FREE_RATE_KRW / TRADING_DAYS_PER_YEAR
        excess_return = mean - risk_free_daily

        downside_returns = [r for r in daily_returns if r < 0]
        if not downside_returns:
            return 0.0
        downside_var = sum(r ** 2 for r in downside_returns) / len(downside_returns)
        downside_dev = math.sqrt(downside_var)
        if downside_dev <= 0:
            return 0.0
        return round((excess_return / downside_dev) * math.sqrt(TRADING_DAYS_PER_YEAR), 4)

    @staticmethod
    def calculate_max_drawdown(daily_returns: List[float]) -> float:
        """최대 낙폭 (%) 계산.

        Args:
            daily_returns: 일별 수익률.

        Returns:
            최대 낙폭 (%). 데이터 부족 시 0.0.
        """
        if len(daily_returns) < 2:
            return 0.0
        cumulative = 1.0
        peak = 1.0
        max_dd = 0.0
        for r in daily_returns:
            cumulative *= (1 + r)
            if cumulative > peak:
                peak = cumulative
            drawdown = (peak - cumulative) / peak if peak > 0 else 0.0
            if drawdown > max_dd:
                max_dd = drawdown
        return max_dd * 100

    @staticmethod
    def calculate_beta(
        daily_returns: List[float],
        position_count: int,
    ) -> float:
        """베타 추정치 (간이).

        실제 KOSPI 데이터 없이 분산 기반 근사치를 사용한다.

        Args:
            daily_returns: 일별 수익률.
            position_count: 포지션 수.

        Returns:
            베타 추정치.
        """
        if len(daily_returns) < 5:
            return 0.0
        mean = sum(daily_returns) / len(daily_returns)
        variance = sum((r - mean) ** 2 for r in daily_returns) / len(daily_returns)
        std_dev = math.sqrt(variance) if variance > 0 else 0.0
        if position_count <= 3:
            return round(1.0 + (std_dev * 0.1), 4)
        return round(1.0, 4)

    @staticmethod
    def calculate_correlation_avg(position_count: int) -> float:
        """평균 상관관계 플레이스홀더.

        종목별 수익률 시계열 없이 포지션 수 기반 근사치.

        Args:
            position_count: 포지션 수.

        Returns:
            평균 상관관계 근사치.
        """
        return round(1.0 / max(position_count, 1), 4)

    @classmethod
    def calculate_all(
        cls,
        position_values: List[float],
        daily_returns: List[float],
        position_count: int,
        total_exposure: float,
        timestamp: int = 0,
    ) -> RiskMetrics:
        """모든 위험 지표를 일괄 계산한다.

        Args:
            position_values: 각 포지션 시가 평가액.
            daily_returns: 일별 수익률.
            position_count: 포지션 수.
            total_exposure: 총 익스포져.
            timestamp: 타임스탬프.

        Returns:
            RiskMetrics 인스턴스.
        """
        return RiskMetrics(
            var_95=round(cls.calculate_var(daily_returns, total_exposure, 0.95), 2),
            var_99=round(cls.calculate_var(daily_returns, total_exposure, 0.99), 2),
            beta=cls.calculate_beta(daily_returns, position_count),
            sharpe_ratio=cls.calculate_sharpe(daily_returns),
            sortino_ratio=cls.calculate_sortino(daily_returns),
            max_drawdown=round(cls.calculate_max_drawdown(daily_returns), 2),
            volatility=round(cls.calculate_volatility(daily_returns), 2),
            concentration_risk=round(cls.calculate_hhi(position_values), 4),
            correlation_avg=cls.calculate_correlation_avg(position_count),
            position_count=position_count,
            total_exposure=round(total_exposure, 2),
            largest_position_pct=round(cls.calculate_largest_position_pct(position_values), 2),
            timestamp=timestamp,
        )

    @staticmethod
    def compute_daily_returns_from_prices(
        date_prices: Dict[str, List[Decimal]],
    ) -> List[float]:
        """날짜별 가격 목록에서 일별 수익률을 계산한다.

        Args:
            date_prices: {날짜문자열: [가격목록]} 딕셔너리.

        Returns:
            일별 수익률 목록.
        """
        sorted_days = sorted(date_prices.keys())
        daily_returns: List[float] = []
        prev_avg: Optional[Decimal] = None
        for day in sorted_days:
            prices = date_prices[day]
            avg_price = sum(prices) / len(prices) if prices else Decimal("0")
            if prev_avg is not None and prev_avg > 0:
                daily_returns.append(float((avg_price - prev_avg) / prev_avg))
            prev_avg = avg_price
        return daily_returns

    @staticmethod
    def calculate_day_pl(
        positions: List[PortfolioPositionData],
        day_open_prices: Dict[str, Decimal],
    ) -> Decimal:
        """당일 손익을 계산한다.

        Args:
            positions: 포지션 데이터 목록.
            day_open_prices: {종목코드: 당일시가} 딕셔너리.

        Returns:
            당일 손익 합계 (Decimal).
        """
        day_pl = Decimal("0")
        for pos in positions:
            open_price = day_open_prices.get(pos.symbol)
            if open_price is not None:
                day_pl += (pos.current_price - open_price) * pos.quantity
        return day_pl
