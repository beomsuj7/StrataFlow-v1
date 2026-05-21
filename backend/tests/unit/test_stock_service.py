"""
Stock Application Service Tests

StockService의 비즈니스 워크플로우를 In-Memory 목 리포지토리로 검증한다.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional

import pytest

from app.domain.entities.stock_query import (
    StockQuoteDetail,
    StockSearchResultData,
    StockSummaryData,
    TechnicalIndicatorsData,
)
from app.application.services.stock_service import StockService
from shared.core.exceptions import RecordNotFoundError, ValidationError


# ============================================================================
# IN-MEMORY MOCK REPOSITORY
# ============================================================================


class InMemoryStockQueryRepository:
    """테스트용 In-Memory 리포지토리.

    ABC를 상속하지 않아 isinstance 교차 모듈 문제를 회피한다.
    """

    def __init__(self) -> None:
        self.summaries: Dict[str, StockSummaryData] = {}
        self.quotes: Dict[str, StockQuoteDetail] = {}
        self.raw_prices: Dict[str, List[Decimal]] = {}
        self.timestamps: Dict[str, str] = {}
        self.search_results: List[StockSearchResultData] = []
        self.financials: Dict[str, List[dict]] = {}

    # --- helpers ---

    def add_summary(self, data: StockSummaryData) -> None:
        self.summaries[data.symbol] = data

    def add_quote(self, data: StockQuoteDetail) -> None:
        self.quotes[data.symbol] = data

    def set_prices(self, symbol: str, prices: List[Decimal]) -> None:
        self.raw_prices[symbol] = prices

    def set_timestamp(self, symbol: str, ts: str) -> None:
        self.timestamps[symbol] = ts

    def set_financials(self, symbol: str, items: List[dict]) -> None:
        self.financials[symbol] = items

    # --- interface methods ---

    async def get_summaries(
        self, symbols: list[str],
    ) -> list[StockSummaryData]:
        return [
            self.summaries[s] for s in symbols if s in self.summaries
        ]

    async def get_quote(self, symbol: str) -> Optional[StockQuoteDetail]:
        return self.quotes.get(symbol)

    async def get_indicators_raw_prices(
        self, symbol: str, limit: int = 200,
    ) -> list[Decimal]:
        return self.raw_prices.get(symbol, [])[:limit]

    async def get_latest_indicator_timestamp(
        self, symbol: str,
    ) -> Optional[str]:
        return self.timestamps.get(symbol)

    async def search(
        self, query: str, limit: int = 10,
    ) -> list[StockSearchResultData]:
        return list(self.search_results[:limit])

    async def get_financials(
        self,
        symbol: str,
        *,
        report_type: Optional[str] = None,
        limit: int = 8,
    ) -> list[dict]:
        items = self.financials.get(symbol, [])
        if report_type:
            items = [
                i for i in items
                if i.get("report_type") == report_type
            ]
        return items[:limit]


# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def repo() -> InMemoryStockQueryRepository:
    return InMemoryStockQueryRepository()


@pytest.fixture
def service(repo: InMemoryStockQueryRepository) -> StockService:
    return StockService(repo)  # type: ignore[arg-type]


# ============================================================================
# get_summaries
# ============================================================================


class TestGetSummaries:
    """종목 요약 조회."""

    async def test_returns_existing(self, service, repo):
        repo.add_summary(
            StockSummaryData(
                symbol="005930",
                name="삼성전자",
                current_price=Decimal("70000"),
                previous_close=Decimal("68000"),
                volume=5000,
            ),
        )
        results = await service.get_summaries(["005930"])
        assert len(results) == 1
        assert results[0].symbol == "005930"

    async def test_placeholder_for_missing(self, service, repo):
        repo.add_summary(
            StockSummaryData(symbol="005930", name="삼성전자"),
        )
        results = await service.get_summaries(["005930", "000660"])
        assert len(results) == 2
        missing = [r for r in results if r.symbol == "000660"]
        assert len(missing) == 1
        assert missing[0].name == "Stock 000660"

    async def test_all_missing_placeholders(self, service, repo):
        results = await service.get_summaries(["005930", "000660"])
        assert len(results) == 2
        assert all(r.name.startswith("Stock ") for r in results)

    async def test_invalid_symbol_raises(self, service):
        with pytest.raises(ValidationError):
            await service.get_summaries(["BAD"])

    async def test_empty_list(self, service):
        results = await service.get_summaries([])
        assert results == []


# ============================================================================
# get_quote
# ============================================================================


class TestGetQuote:
    """종목 상세 시세 조회."""

    async def test_returns_quote(self, service, repo):
        repo.add_quote(
            StockQuoteDetail(
                symbol="005930",
                name="삼성전자",
                current_price=Decimal("70000"),
                previous_close=Decimal("68000"),
                volume=5000,
            ),
        )
        quote = await service.get_quote("005930")
        assert quote.symbol == "005930"
        assert quote.current_price == Decimal("70000")

    async def test_not_found_raises(self, service, repo):
        with pytest.raises(RecordNotFoundError):
            await service.get_quote("005930")

    async def test_invalid_symbol_raises(self, service):
        with pytest.raises(ValidationError):
            await service.get_quote("BAD")


# ============================================================================
# get_indicators
# ============================================================================


class TestGetIndicators:
    """기술적 지표 계산."""

    async def test_all_smas(self, service, repo):
        prices = [Decimal(str(i)) for i in range(1, 201)]  # 200 prices
        repo.set_prices("005930", prices)
        repo.set_timestamp("005930", "2025-01-01T00:00:00")

        result = await service.get_indicators("005930")

        assert result.symbol == "005930"
        assert result.timestamp == "2025-01-01T00:00:00"
        assert result.sma_5 is not None
        assert result.sma_20 is not None
        assert result.sma_60 is not None

    async def test_sma_values_correct(self, service, repo):
        # 10 prices -> sma_5 yes, sma_20 no
        prices = [Decimal("100")] * 10
        repo.set_prices("005930", prices)
        repo.set_timestamp("005930", "t")

        result = await service.get_indicators("005930")
        assert result.sma_5 == Decimal("100")
        assert result.sma_20 is None
        assert result.sma_60 is None

    async def test_no_prices(self, service, repo):
        result = await service.get_indicators("005930")
        assert result.sma_5 is None
        assert result.sma_20 is None
        assert result.sma_60 is None

    async def test_fallback_timestamp(self, service, repo):
        """타임스탬프 없으면 현재 시각으로 대체."""
        result = await service.get_indicators("005930")
        assert result.timestamp is not None
        # Verify it's an ISO timestamp string
        assert "T" in result.timestamp

    async def test_invalid_symbol_raises(self, service):
        with pytest.raises(ValidationError):
            await service.get_indicators("BAD")


# ============================================================================
# search
# ============================================================================


class TestSearch:
    """종목 검색 + 관련성 점수."""

    async def test_sorted_by_relevance(self, service, repo):
        repo.search_results = [
            StockSearchResultData(
                symbol="005930", name="삼성전자", volume=2_000_000,
            ),
            StockSearchResultData(
                symbol="009999", name="기타종목",
            ),
        ]

        scored = await service.search("005930")
        assert len(scored) == 2
        # 첫 번째가 더 높은 점수
        assert scored[0][1] >= scored[1][1]
        assert scored[0][0].symbol == "005930"

    async def test_empty_results(self, service, repo):
        scored = await service.search("NOMATCH")
        assert scored == []

    async def test_scores_rounded(self, service, repo):
        repo.search_results = [
            StockSearchResultData(symbol="005930", name="삼성전자"),
        ]
        scored = await service.search("005930")
        # 점수가 소수점 둘째 자리로 반올림
        score = scored[0][1]
        assert score == round(score, 2)


# ============================================================================
# get_financials
# ============================================================================


class TestGetFinancials:
    """재무제표 조회."""

    async def test_returns_all(self, service, repo):
        repo.set_financials("005930", [
            {"report_type": "QUARTERLY", "revenue": 100},
            {"report_type": "QUARTERLY", "revenue": 200},
            {"report_type": "ANNUAL", "revenue": 500},
        ])

        result = await service.get_financials("005930")
        assert len(result) == 3

    async def test_filter_by_report_type(self, service, repo):
        repo.set_financials("005930", [
            {"report_type": "QUARTERLY", "revenue": 100},
            {"report_type": "ANNUAL", "revenue": 500},
        ])

        result = await service.get_financials(
            "005930", report_type="quarterly",
        )
        assert len(result) == 1
        assert result[0]["report_type"] == "QUARTERLY"

    async def test_empty_raises_not_found(self, service, repo):
        with pytest.raises(RecordNotFoundError):
            await service.get_financials("005930")

    async def test_invalid_symbol_raises(self, service):
        with pytest.raises(ValidationError):
            await service.get_financials("BAD")

    async def test_invalid_report_type_raises(self, service, repo):
        repo.set_financials("005930", [{"x": 1}])
        with pytest.raises(ValidationError):
            await service.get_financials(
                "005930", report_type="MONTHLY",
            )

    async def test_limit_applied(self, service, repo):
        repo.set_financials("005930", [
            {"report_type": "QUARTERLY", "q": i} for i in range(20)
        ])
        result = await service.get_financials("005930", limit=3)
        assert len(result) == 3
