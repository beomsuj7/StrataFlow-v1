"""
Tests for backend.app.domain.entities.volatility_analysis

Covers: constants validation, 3 VOs, 14 pure functions, edge cases.
"""
from __future__ import annotations

import math
import dataclasses
from decimal import Decimal

import pytest

from app.domain.entities.volatility_analysis import (
    # Constants
    TRADING_DAYS_PER_YEAR,
    DEFAULT_PERIOD_DAYS,
    MIN_PERIOD_DAYS,
    MAX_PERIOD_DAYS,
    LOW_VOL_THRESHOLD,
    MODERATE_VOL_THRESHOLD,
    HIGH_VOL_THRESHOLD,
    SIMULATED_BASE_VOL,
    SIMULATED_VOL_RANGE,
    SIMULATED_MIN_PRICE,
    SIMULATED_MAX_PRICE,
    SIMULATED_CURRENT_PRICE,
    SIMULATED_AVG_DAILY_RETURN,
    PERCENTILE_VERY_LOW,
    PERCENTILE_LOW,
    PERCENTILE_AVERAGE,
    PERCENTILE_HIGH,
    DEFAULT_PERCENTILE,
    DEFAULT_MARKET_SAMPLE_LIMIT,
    MIN_RETURNS_REQUIRED,
    MIN_PRICES_REQUIRED,
    DATE_BUFFER_DAYS,
    # VOs
    VolatilityMetrics,
    PercentileRanking,
    BatchVolatilityItem,
    # Pure functions
    compute_daily_returns,
    compute_volatility_stats,
    interpret_volatility,
    compute_price_range_percent,
    build_volatility_metrics,
    build_simulated_metrics,
    metrics_to_dict,
    classify_percentile_rank,
    compute_percentile,
    build_percentile_ranking,
    build_percentile_response,
    build_insufficient_percentile_response,
    build_batch_item,
    build_failed_batch_item,
    sort_by_annualized_vol,
)


# ================================================================
# Constants
# ================================================================

class TestConstants:
    def test_trading_days_per_year(self):
        assert TRADING_DAYS_PER_YEAR == 252

    def test_default_period_days(self):
        assert DEFAULT_PERIOD_DAYS == 30

    def test_min_max_period_days(self):
        assert MIN_PERIOD_DAYS == 5
        assert MAX_PERIOD_DAYS == 252

    def test_volatility_thresholds_ascending(self):
        assert LOW_VOL_THRESHOLD < MODERATE_VOL_THRESHOLD < HIGH_VOL_THRESHOLD

    def test_simulated_prices_consistent(self):
        assert SIMULATED_MIN_PRICE < SIMULATED_CURRENT_PRICE < SIMULATED_MAX_PRICE

    def test_percentile_thresholds_ascending(self):
        assert PERCENTILE_VERY_LOW < PERCENTILE_LOW < PERCENTILE_AVERAGE < PERCENTILE_HIGH

    def test_default_percentile_is_median(self):
        assert DEFAULT_PERCENTILE == 50.0

    def test_date_buffer_days_positive(self):
        assert DATE_BUFFER_DAYS > 0

    def test_min_prices_required(self):
        assert MIN_PRICES_REQUIRED == 2


# ================================================================
# Value Objects
# ================================================================

class TestVolatilityMetrics:
    def test_frozen(self):
        m = VolatilityMetrics(
            symbol="005930", historical_volatility=1.5, annualized_volatility=23.8,
            period_days=30, average_daily_return=0.05, return_std_dev=1.5,
            min_price=Decimal("50000"), max_price=Decimal("70000"), current_price=Decimal("60000"),
            price_range_percent=40.0, interpretation="Moderate (Normal)",
            timestamp="2024-01-01T00:00:00+00:00",
        )
        with pytest.raises(dataclasses.FrozenInstanceError):
            m.symbol = "other"

    def test_all_fields_accessible(self):
        m = VolatilityMetrics(
            symbol="S", historical_volatility=1.0, annualized_volatility=20.0,
            period_days=10, average_daily_return=0.01, return_std_dev=1.0,
            min_price=Decimal("100"), max_price=Decimal("200"), current_price=Decimal("150"),
            price_range_percent=100.0, interpretation="Moderate (Normal)",
            timestamp="ts",
        )
        assert m.symbol == "S"
        assert m.current_price == Decimal("150")


class TestPercentileRanking:
    def test_frozen(self):
        r = PercentileRanking(percentile=55.0, rank="Average (40-60%)", sample_size=50, market_avg_volatility=30.0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            r.percentile = 99.0

    def test_fields(self):
        r = PercentileRanking(percentile=75.0, rank="High (60-80%)", sample_size=100, market_avg_volatility=28.5)
        assert r.sample_size == 100
        assert r.market_avg_volatility == 28.5


class TestBatchVolatilityItem:
    def test_defaults(self):
        item = BatchVolatilityItem(symbol="AAA")
        assert item.volatility == 0.0
        assert item.annualized_volatility == 0.0
        assert item.period_days == DEFAULT_PERIOD_DAYS
        assert item.timestamp == ""

    def test_frozen(self):
        item = BatchVolatilityItem(symbol="X", volatility=5.0)
        with pytest.raises(dataclasses.FrozenInstanceError):
            item.volatility = 10.0


# ================================================================
# compute_daily_returns
# ================================================================

class TestComputeDailyReturns:
    def test_basic_two_prices(self):
        returns = compute_daily_returns([100.0, 110.0])
        assert len(returns) == 1
        assert returns[0] == pytest.approx(0.1)

    def test_three_prices(self):
        returns = compute_daily_returns([100.0, 110.0, 99.0])
        assert len(returns) == 2
        assert returns[0] == pytest.approx(0.1)
        assert returns[1] == pytest.approx(-0.1, abs=0.001)

    def test_single_price_empty(self):
        assert compute_daily_returns([100.0]) == []

    def test_empty_prices_empty(self):
        assert compute_daily_returns([]) == []

    def test_constant_prices_zero_returns(self):
        returns = compute_daily_returns([50.0, 50.0, 50.0])
        assert all(r == 0.0 for r in returns)

    def test_negative_return(self):
        returns = compute_daily_returns([200.0, 100.0])
        assert returns[0] == pytest.approx(-0.5)


# ================================================================
# compute_volatility_stats
# ================================================================

class TestComputeVolatilityStats:
    def test_single_return(self):
        avg, std, ann = compute_volatility_stats([0.01])
        assert avg == pytest.approx(1.0)
        assert std == pytest.approx(0.0)  # single return -> zero variance
        assert ann == pytest.approx(0.0)

    def test_identical_returns(self):
        avg, std, ann = compute_volatility_stats([0.01, 0.01, 0.01])
        assert std == pytest.approx(0.0)
        assert ann == pytest.approx(0.0)

    def test_varied_returns(self):
        avg, std, ann = compute_volatility_stats([0.01, -0.01, 0.02, -0.02])
        assert avg == pytest.approx(0.0)
        assert std > 0
        assert ann > 0

    def test_annualization_factor(self):
        # annualized = std_dev * sqrt(252) * 100
        returns = [0.02, -0.02]
        avg, std, ann = compute_volatility_stats(returns)
        expected_ann = std / 100 * math.sqrt(TRADING_DAYS_PER_YEAR) * 100
        assert ann == pytest.approx(expected_ann)

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="empty returns"):
            compute_volatility_stats([])


# ================================================================
# interpret_volatility
# ================================================================

class TestInterpretVolatility:
    @pytest.mark.parametrize("vol,expected", [
        (0.0, "Low (Stable)"),
        (14.9, "Low (Stable)"),
        (15.0, "Moderate (Normal)"),
        (29.9, "Moderate (Normal)"),
        (30.0, "High (Volatile)"),
        (49.9, "High (Volatile)"),
        (50.0, "Very High (Extreme)"),
        (100.0, "Very High (Extreme)"),
    ])
    def test_interpretation(self, vol, expected):
        assert interpret_volatility(vol) == expected


# ================================================================
# compute_price_range_percent
# ================================================================

class TestComputePriceRangePercent:
    def test_normal(self):
        assert compute_price_range_percent(Decimal("100"), Decimal("150")) == 50.0

    def test_zero_min(self):
        assert compute_price_range_percent(Decimal("0"), Decimal("100")) == 0.0

    def test_negative_min(self):
        assert compute_price_range_percent(Decimal("-10"), Decimal("100")) == 0.0

    def test_same_prices(self):
        assert compute_price_range_percent(Decimal("50"), Decimal("50")) == 0.0


# ================================================================
# build_volatility_metrics
# ================================================================

class TestBuildVolatilityMetrics:
    def test_basic(self):
        prices = [100.0, 105.0, 110.0, 108.0, 112.0]
        m = build_volatility_metrics("005930", prices, 30, timestamp="T1")
        assert m.symbol == "005930"
        assert m.period_days == len(prices) - 1  # number of returns
        assert m.timestamp == "T1"
        assert m.min_price == Decimal("100")
        assert m.max_price == Decimal("112")
        assert m.current_price == Decimal("112")
        assert m.interpretation in (
            "Low (Stable)", "Moderate (Normal)", "High (Volatile)", "Very High (Extreme)"
        )

    def test_insufficient_data_raises(self):
        with pytest.raises(ValueError, match="Insufficient"):
            build_volatility_metrics("X", [100.0], 30, timestamp="T")

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="Insufficient"):
            build_volatility_metrics("X", [], 30, timestamp="T")

    def test_price_range_computed(self):
        m = build_volatility_metrics("A", [100.0, 200.0], 30, timestamp="T")
        assert m.price_range_percent == 100.0


# ================================================================
# build_simulated_metrics
# ================================================================

class TestBuildSimulatedMetrics:
    """build_simulated_metrics raises ValueError under zero-mocking policy."""

    def test_raises_for_any_symbol(self):
        with pytest.raises(ValueError, match="Simulated volatility for 005930 is disabled"):
            build_simulated_metrics("005930", 30, timestamp="T")

    def test_raises_for_different_symbols(self):
        with pytest.raises(ValueError, match="Simulated volatility .* is disabled"):
            build_simulated_metrics("AAA", 30, timestamp="T")

    def test_raises_for_any_period(self):
        with pytest.raises(ValueError, match="Simulated volatility for S is disabled"):
            build_simulated_metrics("S", 60, timestamp="T")


# ================================================================
# metrics_to_dict
# ================================================================

class TestMetricsToDict:
    def test_keys_present(self):
        m = build_volatility_metrics("S", [100.0, 105.0, 110.0, 108.0, 112.0], 30, timestamp="T")
        d = metrics_to_dict(m)
        expected_keys = {
            "symbol", "historical_volatility", "annualized_volatility",
            "period_days", "average_daily_return", "return_std_dev",
            "min_price", "max_price", "current_price",
            "price_range_percent", "volatility_interpretation", "timestamp",
        }
        assert set(d.keys()) == expected_keys

    def test_interpretation_mapped(self):
        m = build_volatility_metrics("S", [100.0, 105.0, 110.0, 108.0, 112.0], 30, timestamp="T")
        d = metrics_to_dict(m)
        assert d["volatility_interpretation"] == m.interpretation


# ================================================================
# classify_percentile_rank
# ================================================================

class TestClassifyPercentileRank:
    @pytest.mark.parametrize("pct,expected_substr", [
        (0.0, "Very Low"),
        (19.9, "Very Low"),
        (20.0, "Low"),
        (39.9, "Low"),
        (40.0, "Average"),
        (59.9, "Average"),
        (60.0, "High"),
        (79.9, "High"),
        (80.0, "Very High"),
        (100.0, "Very High"),
    ])
    def test_classification(self, pct, expected_substr):
        assert expected_substr in classify_percentile_rank(pct)


# ================================================================
# compute_percentile
# ================================================================

class TestComputePercentile:
    def test_empty_returns_default(self):
        assert compute_percentile(25.0, []) == DEFAULT_PERCENTILE

    def test_lowest(self):
        assert compute_percentile(1.0, [10.0, 20.0, 30.0]) == 0.0

    def test_highest(self):
        assert compute_percentile(100.0, [10.0, 20.0, 30.0]) == 100.0

    def test_middle(self):
        pct = compute_percentile(15.0, [10.0, 20.0, 30.0])
        # 1 out of 3 is lower -> 33.3%
        assert pct == pytest.approx(33.3, abs=0.1)


# ================================================================
# build_percentile_ranking
# ================================================================

class TestBuildPercentileRanking:
    def test_empty_market(self):
        r = build_percentile_ranking(25.0, [])
        assert r.percentile == DEFAULT_PERCENTILE
        assert r.rank == "N/A"
        assert r.sample_size == 0

    def test_normal(self):
        r = build_percentile_ranking(25.0, [10.0, 20.0, 30.0, 40.0, 50.0])
        assert r.sample_size == 5
        assert r.market_avg_volatility == 30.0
        assert 0 <= r.percentile <= 100

    def test_rank_matches_percentile(self):
        r = build_percentile_ranking(100.0, [10.0, 20.0, 30.0])
        assert "Very High" in r.rank


# ================================================================
# build_percentile_response / build_insufficient_percentile_response
# ================================================================

class TestPercentileResponse:
    def test_merge(self):
        base = {"symbol": "S", "annualized_volatility": 25.0}
        ranking = PercentileRanking(
            percentile=60.0, rank="Average (40-60%)", sample_size=10, market_avg_volatility=28.0
        )
        resp = build_percentile_response(base, ranking)
        assert resp["symbol"] == "S"
        assert resp["percentile"] == 60.0
        assert resp["rank"] == "Average (40-60%)"

    def test_insufficient(self):
        base = {"symbol": "S"}
        resp = build_insufficient_percentile_response(base)
        assert resp["percentile"] == DEFAULT_PERCENTILE
        assert resp["rank"] == "N/A"


# ================================================================
# build_batch_item / build_failed_batch_item
# ================================================================

class TestBatchItemBuilders:
    def test_build_batch_item(self):
        m = build_volatility_metrics("S", [100.0, 105.0, 110.0, 108.0, 112.0], 30, timestamp="T1")
        item = build_batch_item("S", m)
        assert item.symbol == "S"
        assert item.volatility == m.historical_volatility
        assert item.annualized_volatility == m.annualized_volatility
        assert item.timestamp == "T1"

    def test_build_failed_batch_item(self):
        item = build_failed_batch_item("FAIL", 30, timestamp="T2")
        assert item.symbol == "FAIL"
        assert item.volatility == 0.0
        assert item.annualized_volatility == 0.0
        assert item.period_days == 30
        assert item.timestamp == "T2"


# ================================================================
# sort_by_annualized_vol
# ================================================================

class TestSortByAnnualizedVol:
    def test_descending(self):
        items = [
            {"annualized_volatility": 10},
            {"annualized_volatility": 30},
            {"annualized_volatility": 20},
        ]
        result = sort_by_annualized_vol(items, descending=True)
        assert [r["annualized_volatility"] for r in result] == [30, 20, 10]

    def test_ascending(self):
        items = [
            {"annualized_volatility": 30},
            {"annualized_volatility": 10},
        ]
        result = sort_by_annualized_vol(items, descending=False)
        assert [r["annualized_volatility"] for r in result] == [10, 30]

    def test_empty(self):
        assert sort_by_annualized_vol([]) == []

    def test_missing_key_defaults_zero(self):
        items = [{"annualized_volatility": 10}, {"other": 5}]
        result = sort_by_annualized_vol(items, descending=True)
        assert result[0]["annualized_volatility"] == 10
