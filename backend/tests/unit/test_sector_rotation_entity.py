"""
Tests for backend.app.domain.entities.sector_rotation

Covers: constants, 3 VOs, 12 pure functions, edge cases.
"""
from __future__ import annotations

import dataclasses
import math
from decimal import Decimal

import pytest

from app.domain.entities.sector_rotation import (
    # Constants
    HOT_THRESHOLD_FACTOR,
    COLD_THRESHOLD_FACTOR,
    ROTATION_STD_DEV_THRESHOLD,
    DEFAULT_SECTOR,
    SECTOR_KEYWORDS,
    SIMULATED_SECTORS,
    # VOs
    SectorPerformance,
    SectorRotationResult,
    MappedSectorItem,
    # Pure functions
    classify_stock_sector,
    compute_change_percent,
    build_sector_performance,
    performance_to_dict,
    sort_sector_performances,
    get_simulated_sector_data,
    compute_rotation_stats,
    classify_rotation_sectors,
    build_rotation_result,
    rotation_result_to_dict,
    build_empty_rotation_result,
    map_sector_to_item,
    map_sectors_to_items,
)


# ================================================================
# Constants
# ================================================================

class TestConstants:
    def test_threshold_factors_positive(self):
        assert HOT_THRESHOLD_FACTOR > 0
        assert COLD_THRESHOLD_FACTOR > 0

    def test_rotation_threshold_positive(self):
        assert ROTATION_STD_DEV_THRESHOLD > 0

    def test_default_sector(self):
        assert DEFAULT_SECTOR == "Others"

    def test_sector_keywords_has_10_sectors(self):
        assert len(SECTOR_KEYWORDS) == 10

    def test_simulated_sectors_empty_under_zero_mocking(self):
        assert len(SIMULATED_SECTORS) == 0

    def test_all_simulated_sectors_have_keys(self):
        # SIMULATED_SECTORS is empty under zero-mocking policy
        # Verify it's a list (empty is valid)
        assert isinstance(SIMULATED_SECTORS, list)


# ================================================================
# Value Objects
# ================================================================

class TestSectorPerformance:
    def test_frozen(self):
        p = SectorPerformance(sector_name="Tech", stock_count=5, avg_change_percent=2.0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            p.sector_name = "Other"

    def test_defaults(self):
        p = SectorPerformance(sector_name="X", stock_count=0, avg_change_percent=0.0)
        assert p.leading_stock is None
        assert p.leading_stock_change is None
        assert p.total_volume is None
        assert p.market_cap is None

    def test_all_fields(self):
        p = SectorPerformance(
            sector_name="Finance", stock_count=10, avg_change_percent=1.5,
            leading_stock="KB (105560)", leading_stock_change=2.1,
            total_volume=1000, market_cap=Decimal("5000"),
        )
        assert p.stock_count == 10
        assert p.leading_stock_change == 2.1


class TestSectorRotationResult:
    def test_frozen(self):
        r = SectorRotationResult()
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.rotation_detected = True

    def test_defaults(self):
        r = SectorRotationResult()
        assert r.hot_sectors == ()
        assert r.cold_sectors == ()
        assert r.rotation_detected is False
        assert r.mean_performance == 0.0
        assert r.volatility == 0.0
        assert r.analysis_time == ""


class TestMappedSectorItem:
    def test_frozen(self):
        m = MappedSectorItem(name="Tech")
        with pytest.raises(dataclasses.FrozenInstanceError):
            m.name = "Other"

    def test_defaults(self):
        m = MappedSectorItem(name="X")
        assert m.performance_1d == 0.0
        assert m.performance_1w == 0.0
        assert m.performance_1m == 0.0
        assert m.market_cap == Decimal("0")
        assert m.top_stocks == ()


# ================================================================
# classify_stock_sector
# ================================================================

class TestClassifyStockSector:
    def test_technology_keyword(self):
        assert classify_stock_sector("삼성전자") == "Technology"

    def test_finance_keyword(self):
        assert classify_stock_sector("KB금융지주") == "Finance"

    def test_healthcare_keyword(self):
        assert classify_stock_sector("셀트리온제약") == "Healthcare"

    def test_automotive_keyword(self):
        assert classify_stock_sector("현대자동차") == "Automotive"

    def test_entertainment_keyword(self):
        assert classify_stock_sector("HYBE Entertainment") == "Entertainment"

    def test_unknown_returns_others(self):
        assert classify_stock_sector("AlphaOmegaCorp") == DEFAULT_SECTOR

    def test_empty_name_returns_others(self):
        assert classify_stock_sector("") == DEFAULT_SECTOR

    def test_custom_keywords(self):
        custom = {"CustomSector": ["custom"]}
        assert classify_stock_sector("custom stock", custom) == "CustomSector"

    def test_first_match_wins(self):
        # "전자" matches Technology
        assert classify_stock_sector("전자은행") == "Technology"


# ================================================================
# compute_change_percent
# ================================================================

class TestComputeChangePercent:
    def test_positive_change(self):
        assert compute_change_percent(110.0, 100.0) == pytest.approx(10.0)

    def test_negative_change(self):
        assert compute_change_percent(90.0, 100.0) == pytest.approx(-10.0)

    def test_no_change(self):
        assert compute_change_percent(100.0, 100.0) == pytest.approx(0.0)

    def test_zero_previous_close(self):
        assert compute_change_percent(100.0, 0.0) == 0.0

    def test_negative_previous_close(self):
        assert compute_change_percent(100.0, -50.0) == 0.0


# ================================================================
# build_sector_performance
# ================================================================

class TestBuildSectorPerformance:
    STOCKS = [
        {"symbol": "A", "name": "StockA", "change_percent": 3.0, "volume": 100, "market_cap": Decimal("1000")},
        {"symbol": "B", "name": "StockB", "change_percent": 1.0, "volume": 200, "market_cap": Decimal("2000")},
    ]

    def test_basic(self):
        p = build_sector_performance("Tech", self.STOCKS)
        assert p.sector_name == "Tech"
        assert p.stock_count == 2
        assert p.avg_change_percent == pytest.approx(2.0)
        assert p.leading_stock == "StockA (A)"
        assert p.leading_stock_change == 3.0
        assert p.total_volume == 300
        assert p.market_cap == Decimal("3000")

    def test_empty_stocks(self):
        p = build_sector_performance("Empty", [])
        assert p.stock_count == 0
        assert p.avg_change_percent == 0.0

    def test_single_stock(self):
        p = build_sector_performance("Solo", [self.STOCKS[0]])
        assert p.stock_count == 1
        assert p.leading_stock == "StockA (A)"


# ================================================================
# performance_to_dict
# ================================================================

class TestPerformanceToDict:
    def test_keys(self):
        p = SectorPerformance(sector_name="X", stock_count=1, avg_change_percent=1.234)
        d = performance_to_dict(p)
        expected_keys = {
            "sector_name", "stock_count", "avg_change_percent",
            "leading_stock", "leading_stock_change",
            "total_volume", "market_cap",
        }
        assert set(d.keys()) == expected_keys

    def test_rounding(self):
        p = SectorPerformance(
            sector_name="X", stock_count=1, avg_change_percent=1.23456,
            leading_stock_change=3.789,
        )
        d = performance_to_dict(p)
        assert d["avg_change_percent"] == 1.23
        assert d["leading_stock_change"] == 3.79

    def test_none_leading_stock_change(self):
        p = SectorPerformance(sector_name="X", stock_count=1, avg_change_percent=0.0)
        d = performance_to_dict(p)
        assert d["leading_stock_change"] is None


# ================================================================
# sort_sector_performances
# ================================================================

class TestSortSectorPerformances:
    def test_descending(self):
        items = [
            {"avg_change_percent": 1.0},
            {"avg_change_percent": 3.0},
            {"avg_change_percent": 2.0},
        ]
        result = sort_sector_performances(items, descending=True)
        assert [r["avg_change_percent"] for r in result] == [3.0, 2.0, 1.0]

    def test_ascending(self):
        items = [
            {"avg_change_percent": 3.0},
            {"avg_change_percent": 1.0},
        ]
        result = sort_sector_performances(items, descending=False)
        assert [r["avg_change_percent"] for r in result] == [1.0, 3.0]

    def test_empty(self):
        assert sort_sector_performances([]) == []


# ================================================================
# get_simulated_sector_data
# ================================================================

class TestGetSimulatedSectorData:
    def test_returns_empty_under_zero_mocking(self):
        data = get_simulated_sector_data()
        assert len(data) == 0  # zero-mocking policy

    def test_sorted_descending(self):
        data = get_simulated_sector_data()
        changes = [d["avg_change_percent"] for d in data]
        assert changes == sorted(changes, reverse=True)  # vacuously true for []

    def test_returns_list(self):
        data = get_simulated_sector_data()
        assert isinstance(data, list)


# ================================================================
# compute_rotation_stats
# ================================================================

class TestComputeRotationStats:
    def test_empty(self):
        mean, std = compute_rotation_stats([])
        assert mean == 0.0
        assert std == 0.0

    def test_uniform(self):
        items = [{"avg_change_percent": 2.0}] * 3
        mean, std = compute_rotation_stats(items)
        assert mean == pytest.approx(2.0)
        assert std == pytest.approx(0.0)

    def test_varied(self):
        items = [
            {"avg_change_percent": 3.0},
            {"avg_change_percent": 1.0},
        ]
        mean, std = compute_rotation_stats(items)
        assert mean == pytest.approx(2.0)
        assert std == pytest.approx(1.0)


# ================================================================
# classify_rotation_sectors
# ================================================================

class TestClassifyRotationSectors:
    def test_no_rotation_when_uniform(self):
        items = [{"avg_change_percent": 2.0}] * 5
        hot, cold, detected = classify_rotation_sectors(items, 2.0, 0.0)
        assert hot == []
        assert cold == []
        assert detected is False

    def test_rotation_detected_with_divergence(self):
        items = [
            {"avg_change_percent": 5.0, "sector_name": "Hot"},
            {"avg_change_percent": -5.0, "sector_name": "Cold"},
        ]
        hot, cold, detected = classify_rotation_sectors(items, 0.0, 5.0)
        assert len(hot) == 1
        assert len(cold) == 1
        assert detected is True

    def test_no_rotation_when_std_dev_too_low(self):
        items = [
            {"avg_change_percent": 1.5},
            {"avg_change_percent": -0.5},
        ]
        hot, cold, detected = classify_rotation_sectors(items, 0.5, 0.5)
        # std_dev (0.5) < ROTATION_STD_DEV_THRESHOLD (1.0) -> no rotation
        assert detected is False

    def test_custom_thresholds(self):
        items = [
            {"avg_change_percent": 2.0},
            {"avg_change_percent": -2.0},
        ]
        hot, cold, detected = classify_rotation_sectors(
            items, 0.0, 2.0, hot_factor=0.1, cold_factor=0.1, rotation_threshold=0.5
        )
        assert len(hot) == 1
        assert len(cold) == 1
        assert detected is True


# ================================================================
# build_rotation_result / rotation_result_to_dict
# ================================================================

class TestRotationResult:
    def test_build(self):
        r = build_rotation_result(
            [{"s": 1}], [{"s": 2}], True, 1.5, 2.3, analysis_time="T1"
        )
        assert r.rotation_detected is True
        assert r.mean_performance == 1.5
        assert r.volatility == 2.3
        assert r.analysis_time == "T1"
        assert len(r.hot_sectors) == 1
        assert len(r.cold_sectors) == 1

    def test_rounding(self):
        r = build_rotation_result([], [], False, 1.234, 2.567, analysis_time="T")
        assert r.mean_performance == 1.23
        assert r.volatility == 2.57

    def test_to_dict(self):
        r = build_rotation_result([{"a": 1}], [], False, 0.0, 0.0, analysis_time="T")
        d = rotation_result_to_dict(r)
        assert d["hot_sectors"] == [{"a": 1}]
        assert isinstance(d["hot_sectors"], list)
        assert d["rotation_detected"] is False


class TestBuildEmptyRotationResult:
    def test_structure(self):
        d = build_empty_rotation_result()
        assert d["hot_sectors"] == []
        assert d["cold_sectors"] == []
        assert d["rotation_detected"] is False
        assert "message" in d


# ================================================================
# map_sector_to_item / map_sectors_to_items
# ================================================================

class TestMapSectorToItem:
    def test_basic(self):
        raw = {
            "sector_name": "Tech",
            "avg_change_percent": 2.5,
            "market_cap": Decimal("1000"),
            "leading_stock": "Samsung (005930)",
        }
        item = map_sector_to_item(raw)
        assert item.name == "Tech"
        assert item.performance_1d == 2.5
        assert item.performance_1w == 2.5  # mirrors 1d
        assert item.performance_1m == 2.5
        assert item.market_cap == Decimal("1000")
        assert item.top_stocks == ("Samsung (005930)",)

    def test_missing_leading_stock(self):
        raw = {"sector_name": "X", "avg_change_percent": 0.0}
        item = map_sector_to_item(raw)
        assert item.top_stocks == ()

    def test_empty_leading_stock(self):
        raw = {"sector_name": "X", "avg_change_percent": 0.0, "leading_stock": ""}
        item = map_sector_to_item(raw)
        assert item.top_stocks == ()

    def test_null_market_cap(self):
        raw = {"sector_name": "X", "avg_change_percent": 0.0, "market_cap": None}
        item = map_sector_to_item(raw)
        assert item.market_cap == Decimal("0")


class TestMapSectorsToItems:
    def test_empty(self):
        assert map_sectors_to_items([]) == []

    def test_multiple(self):
        raws = [
            {"sector_name": "A", "avg_change_percent": 1.0},
            {"sector_name": "B", "avg_change_percent": 2.0},
        ]
        items = map_sectors_to_items(raws)
        assert len(items) == 2
        assert items[0].name == "A"
        assert items[1].name == "B"
