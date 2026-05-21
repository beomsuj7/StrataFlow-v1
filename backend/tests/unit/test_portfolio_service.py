"""
Portfolio Application Service Tests

PortfolioService의 비즈니스 워크플로우를 In-Memory 목 리포지토리로 검증한다.
"""
import time
from decimal import Decimal
from typing import Dict, List, Optional

import pytest

from app.domain.entities.portfolio import (
    PortfolioPositionData,
    PortfolioSummary,
    RiskMetrics,
)
from app.domain.repositories.portfolio_repository import (
    IPortfolioRepository,
    TradeMarkerData,
)
from app.application.services.portfolio_service import PortfolioService


# ============================================================================
# IN-MEMORY MOCK REPOSITORY
# ============================================================================


class InMemoryPortfolioRepository:
    """테스트용 In-Memory 포트폴리오 리포지토리.

    ABC를 상속하지 않고 동일 인터페이스를 구현한다.
    """

    def __init__(self) -> None:
        self.positions: List[PortfolioPositionData] = []
        self.day_open_prices: Dict[str, Decimal] = {}
        self.trade_markers: List[TradeMarkerData] = []
        self.fill_prices_by_date: Dict[str, List[Decimal]] = {}

    async def get_positions(
        self, user_id: int, account_id: Optional[str] = None,
    ) -> List[PortfolioPositionData]:
        return list(self.positions)

    async def get_day_open_prices(
        self, symbols: List[str],
    ) -> Dict[str, Decimal]:
        return {s: p for s, p in self.day_open_prices.items() if s in symbols}

    async def get_trade_markers(
        self,
        user_id: int,
        symbol: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100,
    ) -> List[TradeMarkerData]:
        result = [m for m in self.trade_markers if m.trade_type in ("buy", "sell")]
        return result[:limit]

    async def get_fill_prices_by_date(
        self,
        symbols: List[str],
        lookback_days: int,
    ) -> Dict[str, List[Decimal]]:
        return dict(self.fill_prices_by_date)


# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def repo() -> InMemoryPortfolioRepository:
    return InMemoryPortfolioRepository()


@pytest.fixture
def service(repo: InMemoryPortfolioRepository) -> PortfolioService:
    return PortfolioService(repo)


def _make_position(
    symbol: str = "005930",
    symbol_name: str = "삼성전자",
    quantity: int = 10,
    avg_price: Decimal = Decimal("60000"),
    current_price: Decimal = Decimal("70000"),
    realized_pl: Decimal = Decimal("0"),
) -> PortfolioPositionData:
    return PortfolioPositionData(
        symbol=symbol,
        symbol_name=symbol_name,
        quantity=quantity,
        avg_price=avg_price,
        current_price=current_price,
        realized_pl=realized_pl,
    )


# ============================================================================
# get_portfolio_summary
# ============================================================================


class TestGetPortfolioSummary:
    """get_portfolio_summary 테스트."""

    @pytest.mark.asyncio
    async def test_empty_portfolio(self, service: PortfolioService):
        """포지션 없으면 빈 요약 반환."""
        summary = await service.get_portfolio_summary(user_id=1)
        assert summary.total_value == Decimal("0")
        assert summary.positions == []
        assert summary.timestamp > 0

    @pytest.mark.asyncio
    async def test_single_position(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """단일 포지션 요약."""
        repo.positions = [_make_position()]
        summary = await service.get_portfolio_summary(user_id=1)
        assert summary.total_value == Decimal("700000")  # 70000 * 10
        assert summary.total_cost == Decimal("600000")  # 60000 * 10
        assert summary.total_pl == Decimal("100000")
        assert len(summary.positions) == 1

    @pytest.mark.asyncio
    async def test_multiple_positions(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """다수 포지션 합산."""
        repo.positions = [
            _make_position(symbol="005930", quantity=10, avg_price=Decimal("60000"), current_price=Decimal("70000")),
            _make_position(symbol="000660", symbol_name="SK하이닉스", quantity=5, avg_price=Decimal("100000"), current_price=Decimal("120000")),
        ]
        summary = await service.get_portfolio_summary(user_id=1)
        # 700000 + 600000 = 1300000
        assert summary.total_value == Decimal("1300000")
        # 600000 + 500000 = 1100000
        assert summary.total_cost == Decimal("1100000")
        assert summary.total_pl == Decimal("200000")
        assert len(summary.positions) == 2

    @pytest.mark.asyncio
    async def test_day_pl_calculation(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """당일 손익 계산."""
        repo.positions = [
            _make_position(symbol="005930", quantity=10, current_price=Decimal("70000")),
        ]
        repo.day_open_prices = {"005930": Decimal("68000")}
        summary = await service.get_portfolio_summary(user_id=1)
        # (70000 - 68000) * 10 = 20000
        assert summary.day_pl == Decimal("20000")

    @pytest.mark.asyncio
    async def test_day_pl_no_open_price(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """시가 없으면 당일 손익 0."""
        repo.positions = [_make_position()]
        repo.day_open_prices = {}
        summary = await service.get_portfolio_summary(user_id=1)
        assert summary.day_pl == Decimal("0")

    @pytest.mark.asyncio
    async def test_total_pl_percent(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """총 손익률 계산."""
        repo.positions = [
            _make_position(quantity=10, avg_price=Decimal("50000"), current_price=Decimal("60000")),
        ]
        summary = await service.get_portfolio_summary(user_id=1)
        # (600000/500000 - 1)*100 = 20.0%
        assert abs(summary.total_pl_percent - Decimal("20")) < Decimal("0.01")


# ============================================================================
# get_trade_markers
# ============================================================================


class TestGetTradeMarkers:
    """get_trade_markers 테스트."""

    @pytest.mark.asyncio
    async def test_returns_markers(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """마커 데이터 반환."""
        repo.trade_markers = [
            TradeMarkerData(timestamp=1000, price=Decimal("70000"), trade_type="buy", size=10),
            TradeMarkerData(timestamp=2000, price=Decimal("75000"), trade_type="sell", size=5, profit=Decimal("25000")),
        ]
        markers = await service.get_trade_markers(user_id=1, symbol="005930")
        assert len(markers) == 2
        assert markers[0].trade_type == "buy"
        assert markers[1].profit == Decimal("25000")

    @pytest.mark.asyncio
    async def test_empty_markers(self, service: PortfolioService):
        """마커 없으면 빈 목록."""
        markers = await service.get_trade_markers(user_id=1, symbol="005930")
        assert markers == []

    @pytest.mark.asyncio
    async def test_limit(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """limit 파라미터 적용."""
        repo.trade_markers = [
            TradeMarkerData(timestamp=i, price=Decimal("70000"), trade_type="buy", size=1)
            for i in range(10)
        ]
        markers = await service.get_trade_markers(user_id=1, symbol="005930", limit=3)
        assert len(markers) == 3


# ============================================================================
# get_risk_metrics
# ============================================================================


class TestGetRiskMetrics:
    """get_risk_metrics 테스트."""

    @pytest.mark.asyncio
    async def test_empty_portfolio(self, service: PortfolioService):
        """포지션 없으면 빈 RiskMetrics."""
        risk = await service.get_risk_metrics(user_id=1)
        assert risk.position_count == 0
        assert risk.var_95 == 0.0
        assert risk.timestamp > 0

    @pytest.mark.asyncio
    async def test_with_positions_no_fills(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """포지션 있지만 체결 이력 없음 -> 위험 지표 0 (데이터 부족)."""
        repo.positions = [_make_position()]
        risk = await service.get_risk_metrics(user_id=1)
        assert risk.position_count == 1
        assert risk.total_exposure == 700_000
        assert risk.concentration_risk == 1.0  # single position HHI
        assert risk.var_95 == 0.0  # no daily returns

    @pytest.mark.asyncio
    async def test_with_full_data(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """충분한 데이터로 위험 지표 계산."""
        repo.positions = [
            _make_position(symbol="005930", quantity=10, current_price=Decimal("70000")),
            _make_position(symbol="000660", symbol_name="SK하이닉스", quantity=5, current_price=Decimal("120000")),
        ]
        repo.fill_prices_by_date = {
            "2024-01-01": [Decimal("100")],
            "2024-01-02": [Decimal("102")],
            "2024-01-03": [Decimal("101")],
            "2024-01-04": [Decimal("105")],
            "2024-01-05": [Decimal("103")],
            "2024-01-06": [Decimal("107")],
        }
        risk = await service.get_risk_metrics(user_id=1)
        assert risk.position_count == 2
        assert risk.total_exposure == 1_300_000  # 700000 + 600000
        assert risk.volatility > 0
        assert risk.var_95 >= 0
        assert risk.var_99 >= risk.var_95
        assert 0 < risk.concentration_risk < 1

    @pytest.mark.asyncio
    async def test_concentration_single_position(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """단일 포지션 -> HHI = 1.0."""
        repo.positions = [_make_position()]
        risk = await service.get_risk_metrics(user_id=1)
        assert risk.concentration_risk == 1.0
        assert risk.largest_position_pct == 100.0

    @pytest.mark.asyncio
    async def test_lookback_days_passed(
        self, repo: InMemoryPortfolioRepository, service: PortfolioService,
    ):
        """lookback_days 파라미터 전달 확인."""
        repo.positions = [_make_position()]
        # Just verify no error with custom lookback
        risk = await service.get_risk_metrics(user_id=1, lookback_days=60)
        assert risk.position_count == 1
