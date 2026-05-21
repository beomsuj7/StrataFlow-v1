"""
Stock Query Domain Entity Tests

stock_query 도메인 엔티티의 검증.계산.VO 로직을 단위 테스트한다.
"""
from decimal import Decimal
from typing import Optional

import pytest

from app.domain.entities.stock_query import (
    SYMBOL_LENGTH,
    VALID_REPORT_TYPES,
    StockPriceChange,
    StockQuoteDetail,
    StockSearchResultData,
    StockSummaryData,
    TechnicalIndicatorsData,
    compute_relevance_score,
    compute_sma,
    validate_report_type,
    validate_symbol,
)
from shared.core.exceptions import ValidationError


# ============================================================================
# validate_symbol
# ============================================================================


class TestValidateSymbol:
    """종목코드 유효성 검증."""

    def test_valid_6digit(self):
        """6자리 숫자 코드 통과."""
        validate_symbol("005930")  # 삼성전자

    def test_valid_all_zeros(self):
        validate_symbol("000000")

    def test_too_short(self):
        with pytest.raises(ValidationError):
            validate_symbol("12345")

    def test_too_long(self):
        with pytest.raises(ValidationError):
            validate_symbol("1234567")

    def test_non_digit(self):
        with pytest.raises(ValidationError):
            validate_symbol("00593A")

    def test_empty(self):
        with pytest.raises(ValidationError):
            validate_symbol("")

    def test_whitespace(self):
        with pytest.raises(ValidationError):
            validate_symbol("  0059")


# ============================================================================
# validate_report_type
# ============================================================================


class TestValidateReportType:
    """보고서 유형 검증."""

    def test_none_returns_none(self):
        assert validate_report_type(None) is None

    def test_quarterly_upper(self):
        assert validate_report_type("QUARTERLY") == "QUARTERLY"

    def test_annual_lower(self):
        assert validate_report_type("annual") == "ANNUAL"

    def test_mixed_case(self):
        assert validate_report_type("Quarterly") == "QUARTERLY"

    def test_invalid_raises(self):
        with pytest.raises(ValidationError):
            validate_report_type("MONTHLY")

    def test_empty_string_raises(self):
        with pytest.raises(ValidationError):
            validate_report_type("")


# ============================================================================
# StockPriceChange
# ============================================================================


class TestStockPriceChange:
    """가격 변동 계산."""

    def test_normal_increase(self):
        pc = StockPriceChange.compute(Decimal("55000"), Decimal("50000"))
        assert pc.change == Decimal("5000")
        assert abs(pc.change_percent - 10.0) < 0.001

    def test_normal_decrease(self):
        pc = StockPriceChange.compute(Decimal("45000"), Decimal("50000"))
        assert pc.change == Decimal("-5000")
        assert abs(pc.change_percent - (-10.0)) < 0.001

    def test_no_change(self):
        pc = StockPriceChange.compute(Decimal("50000"), Decimal("50000"))
        assert pc.change == Decimal("0")
        assert pc.change_percent == 0.0

    def test_none_current(self):
        pc = StockPriceChange.compute(None, Decimal("50000"))
        assert pc.change == Decimal("0")
        assert pc.change_percent == 0.0

    def test_none_previous(self):
        pc = StockPriceChange.compute(Decimal("50000"), None)
        assert pc.change == Decimal("0")
        assert pc.change_percent == 0.0

    def test_both_none(self):
        pc = StockPriceChange.compute(None, None)
        assert pc.change == Decimal("0")
        assert pc.change_percent == 0.0

    def test_zero_previous(self):
        """전일 종가 0 -> 기본값 반환 (ZeroDivision 방지)."""
        pc = StockPriceChange.compute(Decimal("100"), Decimal("0"))
        assert pc.change == Decimal("0")
        assert pc.change_percent == 0.0

    def test_frozen(self):
        pc = StockPriceChange(change=Decimal("1"), change_percent=2.0)
        with pytest.raises(AttributeError):
            pc.change = 99  # type: ignore[misc]


# ============================================================================
# StockSummaryData
# ============================================================================


class TestStockSummaryData:
    """종목 요약 VO."""

    def test_price_change_property(self):
        s = StockSummaryData(
            symbol="005930",
            name="삼성전자",
            current_price=Decimal("70000"),
            previous_close=Decimal("68000"),
            volume=1000,
        )
        pc = s.price_change
        assert pc.change == Decimal("2000")
        assert abs(pc.change_percent - 2.941) < 0.01

    def test_price_change_no_prices(self):
        s = StockSummaryData(symbol="000000", name="Unknown")
        assert s.price_change.change == Decimal("0")

    def test_frozen(self):
        s = StockSummaryData(symbol="005930", name="삼성전자")
        with pytest.raises(AttributeError):
            s.name = "other"  # type: ignore[misc]

    def test_defaults(self):
        s = StockSummaryData(symbol="005930", name="삼성전자")
        assert s.current_price is None
        assert s.previous_close is None
        assert s.volume == 0
        assert s.market_cap is None


# ============================================================================
# StockQuoteDetail
# ============================================================================


class TestStockQuoteDetail:
    """종목 상세 시세 VO."""

    def test_price_change_property(self):
        q = StockQuoteDetail(
            symbol="005930",
            name="삼성전자",
            current_price=Decimal("70000"),
            previous_close=Decimal("68000"),
        )
        pc = q.price_change
        assert pc.change == Decimal("2000")
        assert abs(pc.change_percent - 2.941) < 0.01

    def test_price_change_zero_current(self):
        q = StockQuoteDetail(symbol="005930", name="삼성전자")
        assert q.price_change.change == Decimal("0")

    def test_frozen(self):
        q = StockQuoteDetail(symbol="005930", name="삼성전자")
        with pytest.raises(AttributeError):
            q.symbol = "other"  # type: ignore[misc]

    def test_all_defaults(self):
        q = StockQuoteDetail(symbol="005930", name="삼성전자")
        assert q.current_price == Decimal("0")
        assert q.volume == 0
        assert q.week_52_high == Decimal("0")
        assert q.last_updated is None


# ============================================================================
# TechnicalIndicatorsData
# ============================================================================


class TestTechnicalIndicatorsData:
    """기술적 지표 VO."""

    def test_creation(self):
        t = TechnicalIndicatorsData(
            symbol="005930",
            timestamp="2025-01-01T00:00:00",
            sma_5=Decimal("70000"),
            sma_20=Decimal("69000"),
            sma_60=Decimal("68000"),
        )
        assert t.symbol == "005930"
        assert t.sma_5 == Decimal("70000")
        assert t.sma_20 == Decimal("69000")
        assert t.sma_60 == Decimal("68000")

    def test_defaults_none(self):
        t = TechnicalIndicatorsData(symbol="005930", timestamp="t")
        assert t.sma_5 is None
        assert t.sma_20 is None
        assert t.sma_60 is None

    def test_frozen(self):
        t = TechnicalIndicatorsData(symbol="005930", timestamp="t")
        with pytest.raises(AttributeError):
            t.sma_5 = Decimal("1")  # type: ignore[misc]


# ============================================================================
# StockSearchResultData
# ============================================================================


class TestStockSearchResultData:
    """종목 검색 결과 VO."""

    def test_creation(self):
        r = StockSearchResultData(
            symbol="005930",
            name="삼성전자",
            market="KOSPI",
            stock_type="common",
            volume=5_000_000,
            is_tradable=True,
        )
        assert r.symbol == "005930"
        assert r.market == "KOSPI"

    def test_defaults(self):
        r = StockSearchResultData(symbol="005930", name="삼성전자")
        assert r.market == ""
        assert r.stock_type == "common"
        assert r.volume == 0
        assert r.is_tradable is True

    def test_frozen(self):
        r = StockSearchResultData(symbol="005930", name="삼성전자")
        with pytest.raises(AttributeError):
            r.symbol = "xxxx"  # type: ignore[misc]


# ============================================================================
# compute_relevance_score
# ============================================================================


class TestComputeRelevanceScore:
    """관련성 점수 계산 로직."""

    def _make(
        self,
        symbol: str = "005930",
        name: str = "삼성전자",
        volume: int = 0,
        is_tradable: bool = True,
    ) -> StockSearchResultData:
        return StockSearchResultData(
            symbol=symbol,
            name=name,
            volume=volume,
            is_tradable=is_tradable,
        )

    def test_exact_symbol_match(self):
        r = self._make(symbol="005930")
        score = compute_relevance_score(r, "005930")
        # 1.0 (exact) + 0.05 (tradable) = 1.05 -> capped at 1.0
        assert score == 1.0

    def test_symbol_starts_with(self):
        r = self._make(symbol="005930")
        score = compute_relevance_score(r, "00593")
        # 0.8 + 0.05 = 0.85
        assert abs(score - 0.85) < 0.01

    def test_symbol_contains(self):
        r = self._make(symbol="005930")
        score = compute_relevance_score(r, "593")
        # 0.5 + 0.05 = 0.55
        assert abs(score - 0.55) < 0.01

    def test_exact_name_match(self):
        r = self._make(name="삼성전자")
        score = compute_relevance_score(r, "삼성전자")
        # 0.9 + 0.05 = 0.95
        assert abs(score - 0.95) < 0.01

    def test_name_starts_with(self):
        r = self._make(name="삼성전자")
        score = compute_relevance_score(r, "삼성")
        # 0.7 + 0.05 = 0.75
        assert abs(score - 0.75) < 0.01

    def test_name_contains(self):
        r = self._make(name="삼성전자")
        score = compute_relevance_score(r, "전자")
        # 0.4 + 0.05 = 0.45
        assert abs(score - 0.45) < 0.01

    def test_no_match(self):
        r = self._make(symbol="005930", name="삼성전자")
        score = compute_relevance_score(r, "ZZZZZ")
        # 0.0 + 0.05 = 0.05
        assert abs(score - 0.05) < 0.01

    def test_high_volume_boost(self):
        r = self._make(symbol="005930", volume=2_000_000)
        score = compute_relevance_score(r, "005930")
        # 1.0 + 0.1 + 0.05 = 1.15 -> capped 1.0
        assert score == 1.0

    def test_medium_volume_boost(self):
        r = self._make(symbol="999999", name="X", volume=600_000)
        score = compute_relevance_score(r, "Z")
        # 0.0 + 0.05(vol) + 0.05(tradable) = 0.1
        assert abs(score - 0.1) < 0.01

    def test_not_tradable_no_boost(self):
        r = self._make(
            symbol="999999", name="something", volume=0, is_tradable=False,
        )
        score = compute_relevance_score(r, "ZZZZ")
        # 0.0 + 0 = 0.0
        assert score == 0.0

    def test_case_insensitive(self):
        r = self._make(symbol="ABCDEF", name="Test Corp")
        score1 = compute_relevance_score(r, "abcdef")
        score2 = compute_relevance_score(r, "ABCDEF")
        assert score1 == score2


# ============================================================================
# compute_sma
# ============================================================================


class TestComputeSma:
    """SMA 계산."""

    def test_exact_period(self):
        prices = [Decimal("100"), Decimal("200"), Decimal("300"), Decimal("400"), Decimal("500")]
        assert compute_sma(prices, 5) == Decimal("300")

    def test_longer_list(self):
        prices = [Decimal("10"), Decimal("20"), Decimal("30"), Decimal("40"), Decimal("50"), Decimal("60")]
        # last 3: 40, 50, 60 -> 50
        assert compute_sma(prices, 3) == Decimal("50")

    def test_insufficient_data(self):
        prices = [Decimal("100"), Decimal("200")]
        assert compute_sma(prices, 5) is None

    def test_empty(self):
        assert compute_sma([], 1) is None

    def test_period_1(self):
        prices = [Decimal("42")]
        assert compute_sma(prices, 1) == Decimal("42")

    def test_large_period(self):
        prices = [Decimal(str(p)) for p in range(1, 101)]  # 1..100
        sma = compute_sma(prices, 100)
        assert sma == Decimal("50.5")


# ============================================================================
# CONSTANTS
# ============================================================================


class TestConstants:
    """상수 값 확인."""

    def test_symbol_length(self):
        assert SYMBOL_LENGTH == 6

    def test_valid_report_types(self):
        assert VALID_REPORT_TYPES == {"QUARTERLY", "ANNUAL"}
