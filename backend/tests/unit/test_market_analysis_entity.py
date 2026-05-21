"""
Unit Tests -- Market Analysis Domain Entities & Pure Functions

Tests all pure functions in backend.app.domain.entities.market_analysis
with no I/O, no mocks needed.
"""
from __future__ import annotations

import pytest
from datetime import datetime, timezone
from decimal import Decimal

from app.domain.entities.market_analysis import (
    KRX_SECTORS,
    MIN_CORRELATION_SYMBOLS,
    MAX_CORRELATION_SYMBOLS,
    MIN_COINTEGRATION_DATA_POINTS,
    MIN_SCANNER_DATA_POINTS,
    HeatmapStockEntry,
    SectorHeatmap,
    MarketHeatmapResult,
    CorrelationMatrixResult,
    CointegrationInput,
    CointegrationAnalysisResult,
    ScannerFilter,
    ScannerHit,
    ScannerResult,
    compute_daily_change_pct,
    compute_sector_avg_change,
    build_heatmap_stock_entry,
    build_sector_heatmap,
    build_market_heatmap,
    build_identity_matrix,
    build_correlation_result,
    validate_correlation_symbols,
    validate_cointegration_input,
    build_cointegration_insufficient_data,
    build_cointegration_result,
    parse_scanner_filter,
    compute_change_n_days,
    compute_sma_simple,
    build_scanner_hit,
    apply_scanner_filters,
    sort_scanner_hits,
)
from shared.core.exceptions import ValidationError


# ===============================================================
# Heatmap Pure Functions
# ===============================================================

class TestComputeDailyChangePct:
    def test_normal_increase(self):
        assert compute_daily_change_pct([Decimal("100"), Decimal("110")]) == 10.0

    def test_normal_decrease(self):
        assert compute_daily_change_pct([Decimal("100"), Decimal("90")]) == -10.0

    def test_insufficient_data(self):
        assert compute_daily_change_pct([Decimal("100")]) == 0.0

    def test_empty_list(self):
        assert compute_daily_change_pct([]) == 0.0

    def test_zero_denominator(self):
        assert compute_daily_change_pct([Decimal("0"), Decimal("50")]) == 0.0

    def test_multi_day_uses_last_two(self):
        assert compute_daily_change_pct([Decimal("80"), Decimal("90"), Decimal("100"), Decimal("110")]) == 10.0

    def test_rounding(self):
        # 100 -> 103.33 = 3.33%
        result = compute_daily_change_pct([Decimal("100"), Decimal("103.333")])
        assert result == 3.33


class TestComputeSectorAvgChange:
    def test_all_valid(self):
        entries = [
            HeatmapStockEntry(symbol="A", price=Decimal("100"), change_pct=5.0),
            HeatmapStockEntry(symbol="B", price=Decimal("200"), change_pct=10.0),
        ]
        assert compute_sector_avg_change(entries) == 7.5

    def test_some_none_prices(self):
        entries = [
            HeatmapStockEntry(symbol="A", price=Decimal("100"), change_pct=5.0),
            HeatmapStockEntry(symbol="B", price=None, change_pct=0.0),
        ]
        assert compute_sector_avg_change(entries) == 5.0

    def test_all_none_prices(self):
        entries = [
            HeatmapStockEntry(symbol="A", price=None, change_pct=0.0),
        ]
        assert compute_sector_avg_change(entries) == 0.0

    def test_empty(self):
        assert compute_sector_avg_change([]) == 0.0


class TestBuildHeatmapStockEntry:
    def test_sufficient_data(self):
        entry = build_heatmap_stock_entry("005930", [Decimal("90"), Decimal("100")])
        assert entry.symbol == "005930"
        assert entry.price == Decimal("100")
        assert entry.change_pct == pytest.approx(11.11, abs=0.01)

    def test_insufficient_data(self):
        entry = build_heatmap_stock_entry("005930", [Decimal("100")])
        assert entry.price is None
        assert entry.change_pct == 0.0

    def test_empty_data(self):
        entry = build_heatmap_stock_entry("005930", [])
        assert entry.price is None


class TestBuildSectorHeatmap:
    def test_basic(self):
        price_map = {"A": [Decimal("100"), Decimal("110")], "B": [Decimal("200"), Decimal("190")]}
        sector = build_sector_heatmap("Tech", ["A", "B"], price_map)
        assert sector.sector_name == "Tech"
        assert len(sector.stocks) == 2
        assert sector.stocks[0].change_pct == 10.0
        assert sector.stocks[1].change_pct == -5.0
        assert sector.avg_change_pct == 2.5


class TestBuildMarketHeatmap:
    def test_uses_krx_sectors_by_default(self):
        price_map = {}  # all empty
        result = build_market_heatmap(price_map)
        assert isinstance(result, MarketHeatmapResult)
        assert len(result.sectors) == len(KRX_SECTORS)
        assert result.market_status == "open"
        assert result.timestamp  # non-empty

    def test_custom_sectors(self):
        custom = {"Test": ["SYM1"]}
        price_map = {"SYM1": [Decimal("100"), Decimal("105")]}
        result = build_market_heatmap(price_map, sectors=custom)
        assert len(result.sectors) == 1
        assert result.sectors[0].stocks[0].change_pct == 5.0


# ===============================================================
# Correlation Pure Functions
# ===============================================================

class TestValidateCorrelationSymbols:
    def test_valid_pair(self):
        result = validate_correlation_symbols("aapl, msft")
        assert result == ["AAPL", "MSFT"]

    def test_strip_whitespace(self):
        result = validate_correlation_symbols(" a , b ,  c ")
        assert result == ["A", "B", "C"]

    def test_too_few(self):
        with pytest.raises(ValidationError, match="At least 2"):
            validate_correlation_symbols("AAPL")

    def test_empty_string(self):
        with pytest.raises(ValidationError, match="At least 2"):
            validate_correlation_symbols("")

    def test_too_many(self):
        syms = ",".join([f"SYM{i}" for i in range(21)])
        with pytest.raises(ValidationError, match="Maximum"):
            validate_correlation_symbols(syms)

    def test_exactly_20(self):
        syms = ",".join([f"SYM{i}" for i in range(20)])
        result = validate_correlation_symbols(syms)
        assert len(result) == 20


class TestBuildIdentityMatrix:
    def test_shape(self):
        result = build_identity_matrix(["A", "B", "C"], 90, "test note")
        assert len(result.matrix) == 3
        assert all(len(row) == 3 for row in result.matrix)
        assert result.matrix[0][0] == 1.0
        assert result.matrix[0][1] == 0.0
        assert result.data_points == 0
        assert result.note == "test note"


class TestBuildCorrelationResult:
    def test_rounding(self):
        raw = [[1.00001, 0.55555], [0.55555, 1.00001]]
        result = build_correlation_result(["A", "B"], raw, 90, 50)
        assert result.matrix[0][0] == 1.0
        assert result.matrix[0][1] == 0.5556 or result.matrix[0][1] == 0.5555
        assert result.data_points == 50
        assert result.note is None


# ===============================================================
# Cointegration Pure Functions
# ===============================================================

class TestValidateCointegrationInput:
    def test_valid(self):
        result = validate_cointegration_input({"symbols": ["a", "b"], "period_days": 120})
        assert result.symbols == ["A", "B"]
        assert result.period_days == 120
        assert result.significance_level == 0.05

    def test_defaults(self):
        result = validate_cointegration_input({"symbols": ["x", "y"]})
        assert result.period_days == 90
        assert result.significance_level == 0.05

    def test_trims_to_pair(self):
        result = validate_cointegration_input({"symbols": ["a", "b", "c"]})
        assert len(result.symbols) == 2

    def test_too_few_symbols(self):
        with pytest.raises(ValidationError, match="At least 2"):
            validate_cointegration_input({"symbols": ["a"]})

    def test_empty_symbols(self):
        with pytest.raises(ValidationError, match="At least 2"):
            validate_cointegration_input({"symbols": []})


class TestBuildCointegrationInsufficientData:
    def test_fields(self):
        result = build_cointegration_insufficient_data(["A", "B"], 90, 10)
        assert result.is_cointegrated is False
        assert result.p_value == 1.0
        assert result.data_points == 10
        assert "Insufficient" in (result.note or "")


class TestBuildCointegrationResult:
    def test_from_mock_result(self):
        class MockResult:
            symbol1 = "A"
            symbol2 = "B"
            is_cointegrated = True
            test_statistic = -3.456789
            p_value = 0.0123456
            critical_values = {"1%": -3.43, "5%": -2.86}
            hedge_ratio = 1.234567
            half_life = 5.678
            spread_mean = 0.1234
            spread_std = 0.5678

        result = build_cointegration_result(MockResult(), 90, 50)
        assert result.symbols == ["A", "B"]
        assert result.is_cointegrated is True
        assert result.test_statistic == -3.4568
        assert result.p_value == 0.012346
        assert result.hedge_ratio == 1.2346
        assert result.half_life_days == 5.68
        assert result.data_points == 50

    def test_none_hedge_ratio(self):
        class MockResult:
            symbol1 = "X"
            symbol2 = "Y"
            is_cointegrated = False
            test_statistic = -1.0
            p_value = 0.5
            critical_values = {}
            hedge_ratio = None
            half_life = None
            spread_mean = 0.0
            spread_std = 0.0

        result = build_cointegration_result(MockResult(), 90, 25)
        assert result.hedge_ratio is None
        assert result.half_life_days is None


# ===============================================================
# Scanner Pure Functions
# ===============================================================

class TestParseScannerFilter:
    def test_empty(self):
        f = parse_scanner_filter({})
        assert f.min_change_pct is None
        assert f.trend is None

    def test_with_values(self):
        f = parse_scanner_filter({"min_change_pct": 5.0, "trend": "up"})
        assert f.min_change_pct == 5.0
        assert f.trend == "up"


class TestComputeChangeNDays:
    def test_5day_change(self):
        # prices[-5] = 101.0, current = 110.0 -> (110-101)/101*100 = 8.91
        prices = [Decimal("100"), Decimal("101"), Decimal("102"), Decimal("103"), Decimal("104"), Decimal("110")]
        assert compute_change_n_days(prices, 5) == 8.91

    def test_fewer_than_n(self):
        prices = [Decimal("100"), Decimal("110")]
        assert compute_change_n_days(prices, 5) == 10.0

    def test_zero_prev(self):
        prices = [Decimal("0"), Decimal("100")]
        assert compute_change_n_days(prices, 5) == 0.0


class TestComputeSmaSimple:
    def test_exact_period(self):
        prices = [Decimal("10"), Decimal("20"), Decimal("30")]
        assert compute_sma_simple(prices, 3) == Decimal("20")

    def test_exceeds_period(self):
        prices = [Decimal("5"), Decimal("10"), Decimal("15"), Decimal("20"), Decimal("25")]
        # SMA of last 3: [15, 20, 25] = 20
        assert compute_sma_simple(prices, 3) == Decimal("20")

    def test_fewer_than_period(self):
        prices = [Decimal("10"), Decimal("20")]
        assert compute_sma_simple(prices, 10) == Decimal("15")

    def test_empty(self):
        assert compute_sma_simple([], 10) == Decimal("0")


class TestBuildScannerHit:
    def test_sufficient_data(self):
        prices = [Decimal("100"), Decimal("101"), Decimal("102"), Decimal("103"), Decimal("104"), Decimal("110")]
        hit = build_scanner_hit("SYM1", prices)
        assert hit is not None
        assert hit.symbol == "SYM1"
        assert hit.price == Decimal("110")
        assert hit.data_points == 6

    def test_insufficient_data(self):
        prices = [Decimal("100"), Decimal("101")]
        hit = build_scanner_hit("SYM2", prices)
        assert hit is None


class TestApplyScannerFilters:
    @pytest.fixture
    def sample_hits(self):
        return [
            ScannerHit(symbol="A", price=Decimal("100"), change_5d_pct=10.0, sma_10=Decimal("95"), above_sma=True, data_points=30),
            ScannerHit(symbol="B", price=Decimal("100"), change_5d_pct=-5.0, sma_10=Decimal("105"), above_sma=False, data_points=30),
            ScannerHit(symbol="C", price=Decimal("100"), change_5d_pct=3.0, sma_10=Decimal("99"), above_sma=True, data_points=30),
        ]

    def test_no_filter(self, sample_hits):
        f = ScannerFilter()
        result = apply_scanner_filters(sample_hits, f)
        assert len(result) == 3

    def test_min_change_filter(self, sample_hits):
        f = ScannerFilter(min_change_pct=5.0)
        result = apply_scanner_filters(sample_hits, f)
        assert len(result) == 1
        assert result[0].symbol == "A"

    def test_max_change_filter(self, sample_hits):
        f = ScannerFilter(max_change_pct=5.0)
        result = apply_scanner_filters(sample_hits, f)
        assert len(result) == 2
        assert {h.symbol for h in result} == {"B", "C"}

    def test_trend_up(self, sample_hits):
        f = ScannerFilter(trend="up")
        result = apply_scanner_filters(sample_hits, f)
        assert len(result) == 2
        assert {h.symbol for h in result} == {"A", "C"}

    def test_trend_down(self, sample_hits):
        f = ScannerFilter(trend="down")
        result = apply_scanner_filters(sample_hits, f)
        assert len(result) == 1
        assert result[0].symbol == "B"


class TestSortScannerHits:
    def test_sort_by_abs_change(self):
        hits = [
            ScannerHit(symbol="A", price=Decimal("100"), change_5d_pct=3.0, sma_10=Decimal("90"), above_sma=True, data_points=10),
            ScannerHit(symbol="B", price=Decimal("100"), change_5d_pct=-10.0, sma_10=Decimal("110"), above_sma=False, data_points=10),
            ScannerHit(symbol="C", price=Decimal("100"), change_5d_pct=5.0, sma_10=Decimal("95"), above_sma=True, data_points=10),
        ]
        sorted_hits = sort_scanner_hits(hits)
        assert [h.symbol for h in sorted_hits] == ["B", "C", "A"]


# ===============================================================
# Value Object Immutability Tests
# ===============================================================

class TestFrozenVOs:
    def test_heatmap_entry_frozen(self):
        entry = HeatmapStockEntry(symbol="A", price=Decimal("100"), change_pct=5.0)
        with pytest.raises(AttributeError):
            entry.price = Decimal("200")

    def test_scanner_hit_frozen(self):
        hit = ScannerHit(symbol="A", price=Decimal("100"), change_5d_pct=5.0, sma_10=Decimal("90"), above_sma=True, data_points=10)
        with pytest.raises(AttributeError):
            hit.price = Decimal("200")

    def test_scanner_filter_frozen(self):
        f = ScannerFilter(min_change_pct=5.0)
        with pytest.raises(AttributeError):
            f.min_change_pct = 10.0
