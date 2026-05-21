"""
Unit Tests -- Market Analysis Service

Tests MarketAnalysisService with mocked IMarketAnalysisRepository
and injected analysis callables.
"""
from __future__ import annotations

import pytest
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock

from app.domain.entities.market_analysis import (
    CointegrationAnalysisResult,
    CorrelationMatrixResult,
    MarketHeatmapResult,
    ScannerResult,
)
from app.domain.repositories.market_analysis_repository import IMarketAnalysisRepository
from app.application.services.market_analysis_service import MarketAnalysisService
from shared.core.exceptions import ValidationError


# -- Fixtures ---------------------------------------------------

class FakeRepo(IMarketAnalysisRepository):
    """In-memory fake."""

    def __init__(
        self,
        prices: Optional[Dict[str, List[Decimal]]] = None,
        symbols: Optional[List[str]] = None,
    ) -> None:
        self._prices = prices or {}
        self._symbols = symbols or []

    async def fetch_close_prices(
        self, symbols: List[str], period_days: int, timeframe: str = "1d",
    ) -> Dict[str, List[Decimal]]:
        return {s: self._prices.get(s, []) for s in symbols}

    async def fetch_available_symbols(
        self, period_days: int, min_data_points: int, timeframe: str = "1d",
    ) -> List[str]:
        return self._symbols


def _make_corr_df_mock(valid_prices, **kwargs):
    """Mock calculate_correlation_matrix returning a DataFrame-like."""
    import pandas as pd  # noqa: local usage only

    symbols = list(valid_prices.keys())
    n = len(symbols)
    data = {s: [1.0 if i == j else 0.5 for i in range(n)] for j, s in enumerate(symbols)}
    return pd.DataFrame(data, index=symbols)


@dataclass
class FakeCointegrationResult:
    symbol1: str
    symbol2: str
    is_cointegrated: bool = True
    test_statistic: float = -3.5
    p_value: float = 0.01
    critical_values: Dict[str, float] = None
    hedge_ratio: float = 1.0
    spread_mean: float = 0.1
    spread_std: float = 0.5
    half_life: Optional[float] = 10.0

    def __post_init__(self):
        if self.critical_values is None:
            self.critical_values = {"1%": -3.43, "5%": -2.86}


class FakeCointegrationTester:
    """Fake that captures constructor args."""

    def __init__(self, significance_level: float = 0.05):
        self.significance_level = significance_level

    def test_pair(self, sym1, arr1, sym2, arr2):
        return FakeCointegrationResult(symbol1=sym1, symbol2=sym2)


@pytest.fixture
def make_service():
    """Factory for MarketAnalysisService with configurable fakes."""

    def _factory(
        prices: Optional[Dict[str, List[Decimal]]] = None,
        symbols: Optional[List[str]] = None,
        corr_calc=None,
        coint_factory=None,
    ):
        repo = FakeRepo(prices=prices, symbols=symbols)
        return MarketAnalysisService(
            repo=repo,
            correlation_calculator=corr_calc or _make_corr_df_mock,
            cointegration_tester_factory=coint_factory or FakeCointegrationTester,
        )

    return _factory


# ===============================================================
# Heatmap
# ===============================================================

class TestGetHeatmap:
    @pytest.mark.asyncio
    async def test_returns_heatmap_result(self, make_service):
        svc = make_service(prices={"005930": [Decimal("100"), Decimal("110")]})
        result = await svc.get_heatmap()
        assert isinstance(result, MarketHeatmapResult)
        assert len(result.sectors) == 8  # KRX_SECTORS count
        assert result.market_status == "open"

    @pytest.mark.asyncio
    async def test_empty_prices(self, make_service):
        svc = make_service(prices={})
        result = await svc.get_heatmap()
        # All sectors present, all stocks have None price
        assert len(result.sectors) == 8
        for sector in result.sectors:
            for stock in sector.stocks:
                assert stock.price is None


# ===============================================================
# Correlation Matrix
# ===============================================================

class TestGetCorrelationMatrix:
    @pytest.mark.asyncio
    async def test_valid_pair(self, make_service):
        prices = {
            "A": [Decimal("1"), Decimal("2"), Decimal("3"), Decimal("4"), Decimal("5")],
            "B": [Decimal("5"), Decimal("4"), Decimal("3"), Decimal("2"), Decimal("1")],
        }
        svc = make_service(prices=prices)
        result = await svc.get_correlation_matrix("A,B", 90)
        assert isinstance(result, CorrelationMatrixResult)
        assert len(result.matrix) == 2
        assert result.data_points == 5

    @pytest.mark.asyncio
    async def test_insufficient_data_returns_identity(self, make_service):
        prices = {"A": [Decimal("1")], "B": [Decimal("2")]}  # too few
        svc = make_service(prices=prices)
        result = await svc.get_correlation_matrix("A,B", 90)
        assert result.matrix[0][0] == 1.0
        assert result.matrix[0][1] == 0.0
        assert "Insufficient" in (result.note or "")

    @pytest.mark.asyncio
    async def test_too_few_symbols_raises(self, make_service):
        svc = make_service()
        with pytest.raises(ValidationError, match="At least 2"):
            await svc.get_correlation_matrix("A", 90)

    @pytest.mark.asyncio
    async def test_corr_calc_returns_none(self, make_service):
        prices = {
            "A": [Decimal("1"), Decimal("2"), Decimal("3"), Decimal("4"), Decimal("5")],
            "B": [Decimal("5"), Decimal("4"), Decimal("3"), Decimal("2"), Decimal("1")],
        }
        svc = make_service(prices=prices, corr_calc=lambda *a, **kw: None)
        result = await svc.get_correlation_matrix("A,B", 90)
        assert "failed" in (result.note or "").lower()


# ===============================================================
# Cointegration
# ===============================================================

class TestAnalyzeCointegration:
    @pytest.mark.asyncio
    async def test_valid_pair(self, make_service):
        prices = {
            "A": [Decimal(str(i)) for i in range(30)],
            "B": [Decimal(str(i)) for i in range(30)],
        }
        svc = make_service(prices=prices)
        result = await svc.analyze_cointegration({"symbols": ["A", "B"]})
        assert isinstance(result, CointegrationAnalysisResult)
        assert result.symbols == ["A", "B"]
        assert result.is_cointegrated is True

    @pytest.mark.asyncio
    async def test_insufficient_data(self, make_service):
        prices = {"A": [Decimal("1"), Decimal("2")], "B": [Decimal("3"), Decimal("4")]}
        svc = make_service(prices=prices)
        result = await svc.analyze_cointegration({"symbols": ["A", "B"]})
        assert result.is_cointegrated is False
        assert result.p_value == 1.0
        assert "Insufficient" in (result.note or "")

    @pytest.mark.asyncio
    async def test_too_few_symbols_raises(self, make_service):
        svc = make_service()
        with pytest.raises(ValidationError, match="At least 2"):
            await svc.analyze_cointegration({"symbols": ["A"]})


# ===============================================================
# Scanner
# ===============================================================

class TestScanStocks:
    @pytest.mark.asyncio
    async def test_no_available_symbols(self, make_service):
        svc = make_service(symbols=[])
        result = await svc.scan_stocks({})
        assert isinstance(result, ScannerResult)
        assert result.total == 0
        assert "No stocks" in (result.note or "")

    @pytest.mark.asyncio
    async def test_basic_scan(self, make_service):
        prices = {
            "SYM1": [Decimal("100"), Decimal("101"), Decimal("102"), Decimal("103"), Decimal("104"), Decimal("110")],
            "SYM2": [Decimal("200"), Decimal("201"), Decimal("202"), Decimal("203"), Decimal("204"), Decimal("190")],
        }
        svc = make_service(prices=prices, symbols=["SYM1", "SYM2"])
        result = await svc.scan_stocks({})
        assert result.total == 2
        assert len(result.matches) == 2
        # Most volatile first (by abs change)
        assert abs(result.matches[0].change_5d_pct) >= abs(result.matches[1].change_5d_pct)

    @pytest.mark.asyncio
    async def test_scan_with_filter(self, make_service):
        prices = {
            "SYM1": [Decimal("100"), Decimal("100"), Decimal("100"), Decimal("100"), Decimal("100"), Decimal("110")],  # +10%
            "SYM2": [Decimal("200"), Decimal("200"), Decimal("200"), Decimal("200"), Decimal("200"), Decimal("201")],  # +0.5%
        }
        svc = make_service(prices=prices, symbols=["SYM1", "SYM2"])
        result = await svc.scan_stocks({"min_change_pct": 5.0})
        assert result.total == 1
        assert result.matches[0].symbol == "SYM1"

    @pytest.mark.asyncio
    async def test_scan_respects_limit(self, make_service):
        prices = {
            f"SYM{i}": [Decimal("100"), Decimal("101"), Decimal("102"), Decimal("103"), Decimal("104"), Decimal(str(105 + i))]
            for i in range(10)
        }
        svc = make_service(prices=prices, symbols=[f"SYM{i}" for i in range(10)])
        result = await svc.scan_stocks({}, limit=3)
        assert len(result.matches) == 3
        assert result.total == 10
