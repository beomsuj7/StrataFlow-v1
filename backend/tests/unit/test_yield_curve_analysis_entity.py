"""
Tests for yield_curve_analysis domain entity.

Pure-function / frozen-VO tests -- zero I/O, zero mocks.
"""
from __future__ import annotations

import math

import pytest

from app.domain.entities.yield_curve_analysis import (
    DEFAULT_COUNTRY,
    DEFAULT_INSTRUMENT_TYPE,
    DEFAULT_SPREAD_DAYS,
    MAX_SPREAD_DAYS,
    MIN_SPREAD_DAYS,
    SIMULATED_DAILY_CHANGE,
    SIMULATED_YIELDS,
    SPREAD_DAILY_DECAY,
    SPREAD_INITIAL_VALUE,
    SPREAD_ROUND_DIGITS,
    STANDARD_MATURITIES,
    TENOR_DB_KEYS,
    CurvePoint,
    SpreadEntry,
    YieldCurveData,
    build_curve_points_from_tenors,
    build_simulated_curve,
    build_simulated_historical_spreads,
    build_spread_entry,
    build_yield_curve_data,
    compute_historical_spreads,
    compute_spread,
    compute_spread_from_row,
    curve_point_to_dict,
    format_date,
    is_curve_inverted,
    safe_float,
    spread_entries_to_dicts,
    spread_entry_to_dict,
    yield_curve_data_to_dict,
)
from shared.core.timezone import KST


# ===================================================================
# Constants
# ===================================================================

class TestConstants:
    def test_standard_maturities_is_tuple(self):
        assert isinstance(STANDARD_MATURITIES, tuple)

    def test_standard_maturities_count(self):
        assert len(STANDARD_MATURITIES) == 11

    def test_standard_maturities_includes_7y(self):
        assert "7Y" in STANDARD_MATURITIES

    def test_tenor_db_keys_is_tuple(self):
        assert isinstance(TENOR_DB_KEYS, tuple)

    def test_tenor_db_keys_count(self):
        assert len(TENOR_DB_KEYS) == 10

    def test_tenor_db_keys_excludes_7y(self):
        assert "7Y" not in TENOR_DB_KEYS

    def test_default_country(self):
        assert DEFAULT_COUNTRY == "KOR"

    def test_default_instrument_type(self):
        assert DEFAULT_INSTRUMENT_TYPE == "TREASURY"

    def test_spread_days_range(self):
        assert MIN_SPREAD_DAYS == 1
        assert DEFAULT_SPREAD_DAYS == 30
        assert MAX_SPREAD_DAYS == 365

    def test_simulated_yields_count(self):
        assert len(SIMULATED_YIELDS) == 11

    def test_simulated_daily_change(self):
        assert SIMULATED_DAILY_CHANGE == 0.5

    def test_spread_initial_value(self):
        assert SPREAD_INITIAL_VALUE == 0.25

    def test_spread_daily_decay(self):
        assert SPREAD_DAILY_DECAY == 0.005

    def test_spread_round_digits(self):
        assert SPREAD_ROUND_DIGITS == 4


# ===================================================================
# Frozen Value Objects
# ===================================================================

class TestCurvePoint:
    def test_create_with_defaults(self):
        p = CurvePoint(maturity="10Y", yield_rate=3.55)
        assert p.maturity == "10Y"
        assert p.yield_rate == 3.55
        assert p.change_from_prev_day is None

    def test_create_with_change(self):
        p = CurvePoint(maturity="2Y", yield_rate=3.40, change_from_prev_day=-0.5)
        assert p.change_from_prev_day == -0.5

    def test_frozen(self):
        p = CurvePoint(maturity="5Y", yield_rate=3.42)
        with pytest.raises(AttributeError):
            p.yield_rate = 9.99  # type: ignore[misc]

    def test_equality(self):
        a = CurvePoint(maturity="1M", yield_rate=3.20)
        b = CurvePoint(maturity="1M", yield_rate=3.20)
        assert a == b

    def test_inequality(self):
        a = CurvePoint(maturity="1M", yield_rate=3.20)
        b = CurvePoint(maturity="1M", yield_rate=3.25)
        assert a != b


class TestYieldCurveData:
    def test_create_minimal(self):
        d = YieldCurveData(
            country="KOR",
            instrument_type="TREASURY",
            timestamp="2024-01-01T00:00:00",
            curve=(),
        )
        assert d.country == "KOR"
        assert d.spread_10y_2y is None
        assert d.is_inverted is False
        assert d.curve == ()

    def test_create_full(self):
        pts = (CurvePoint("2Y", 3.40), CurvePoint("10Y", 3.55))
        d = YieldCurveData(
            country="USA",
            instrument_type="CORPORATE",
            timestamp="2024-06-01",
            curve=pts,
            spread_10y_2y=0.15,
            is_inverted=False,
        )
        assert len(d.curve) == 2
        assert d.spread_10y_2y == 0.15

    def test_frozen(self):
        d = YieldCurveData(
            country="KOR",
            instrument_type="TREASURY",
            timestamp="now",
            curve=(),
        )
        with pytest.raises(AttributeError):
            d.country = "USA"  # type: ignore[misc]


class TestSpreadEntry:
    def test_create(self):
        s = SpreadEntry(date="2024-01-15", spread_10y_2y=0.15, is_inverted=False)
        assert s.date == "2024-01-15"
        assert s.spread_10y_2y == 0.15
        assert s.is_inverted is False

    def test_inverted(self):
        s = SpreadEntry(date="2024-02-01", spread_10y_2y=-0.05, is_inverted=True)
        assert s.is_inverted is True

    def test_frozen(self):
        s = SpreadEntry(date="d", spread_10y_2y=0.0, is_inverted=False)
        with pytest.raises(AttributeError):
            s.date = "new"  # type: ignore[misc]

    def test_equality(self):
        a = SpreadEntry(date="d", spread_10y_2y=0.1, is_inverted=False)
        b = SpreadEntry(date="d", spread_10y_2y=0.1, is_inverted=False)
        assert a == b


# ===================================================================
# safe_float
# ===================================================================

class TestSafeFloat:
    def test_none(self):
        assert safe_float(None) is None

    def test_int(self):
        assert safe_float(3) == 3.0

    def test_float(self):
        assert safe_float(3.14) == 3.14

    def test_string_numeric(self):
        assert safe_float("2.5") == 2.5

    def test_string_non_numeric(self):
        assert safe_float("abc") is None

    def test_decimal(self):
        from decimal import Decimal
        assert safe_float(Decimal("3.45")) == 3.45

    def test_bool(self):
        assert safe_float(True) == 1.0

    def test_empty_string(self):
        assert safe_float("") is None


# ===================================================================
# format_date
# ===================================================================

class TestFormatDate:
    def test_with_isoformat(self):
        from datetime import date
        assert format_date(date(2024, 1, 15)) == "2024-01-15"

    def test_with_datetime(self):
        from datetime import datetime, timezone
        dt = datetime(2024, 6, 1, 12, 0, tzinfo=KST)
        assert "2024-06-01" in format_date(dt)

    def test_with_string(self):
        assert format_date("2024-03-01") == "2024-03-01"

    def test_with_int(self):
        assert format_date(42) == "42"


# ===================================================================
# build_curve_points_from_tenors
# ===================================================================

class TestBuildCurvePointsFromTenors:
    def test_all_present(self):
        data = {"1M": 3.20, "3M": 3.35, "10Y": 3.55}
        pts = build_curve_points_from_tenors(data)
        assert len(pts) == 3
        assert pts[0].maturity == "1M"
        assert pts[0].yield_rate == 3.20

    def test_skips_none(self):
        data = {"1M": 3.20, "3M": None, "10Y": 3.55}
        pts = build_curve_points_from_tenors(data)
        assert len(pts) == 2
        maturities = {p.maturity for p in pts}
        assert "3M" not in maturities

    def test_empty_dict(self):
        assert build_curve_points_from_tenors({}) == ()

    def test_all_none(self):
        data = {"1M": None, "3M": None}
        assert build_curve_points_from_tenors(data) == ()

    def test_returns_tuple(self):
        pts = build_curve_points_from_tenors({"5Y": 3.42})
        assert isinstance(pts, tuple)

    def test_change_from_prev_day_is_none(self):
        pts = build_curve_points_from_tenors({"2Y": 3.40})
        assert pts[0].change_from_prev_day is None


# ===================================================================
# compute_spread / is_curve_inverted
# ===================================================================

class TestComputeSpread:
    def test_both_present(self):
        assert compute_spread(3.55, 3.40) == pytest.approx(0.15)

    def test_negative_spread(self):
        assert compute_spread(3.0, 3.5) == pytest.approx(-0.5)

    def test_rate_10y_none(self):
        assert compute_spread(None, 3.40) is None

    def test_rate_2y_none(self):
        assert compute_spread(3.55, None) is None

    def test_both_none(self):
        assert compute_spread(None, None) is None

    def test_zero_spread(self):
        assert compute_spread(3.5, 3.5) == pytest.approx(0.0)


class TestIsCurveInverted:
    def test_positive_spread(self):
        assert is_curve_inverted(0.15) is False

    def test_negative_spread(self):
        assert is_curve_inverted(-0.05) is True

    def test_zero_spread(self):
        assert is_curve_inverted(0.0) is False

    def test_none_spread(self):
        assert is_curve_inverted(None) is False


# ===================================================================
# build_yield_curve_data
# ===================================================================

class TestBuildYieldCurveData:
    def test_minimal(self):
        d = build_yield_curve_data("KOR", "TREASURY", "now", ())
        assert d.country == "KOR"
        assert d.curve == ()
        assert d.spread_10y_2y is None
        assert d.is_inverted is False

    def test_full(self):
        pts = (CurvePoint("10Y", 3.55),)
        d = build_yield_curve_data("USA", "CORPORATE", "ts", pts, 0.15, False)
        assert d.instrument_type == "CORPORATE"
        assert d.spread_10y_2y == 0.15

    def test_inverted(self):
        d = build_yield_curve_data("KOR", "TREASURY", "ts", (), -0.1, True)
        assert d.is_inverted is True


# ===================================================================
# build_simulated_curve
# ===================================================================

class TestBuildSimulatedCurve:
    def test_returns_yield_curve_data(self):
        d = build_simulated_curve("KOR", "TREASURY", "2024-01-01T00:00:00Z")
        assert isinstance(d, YieldCurveData)

    def test_has_11_points(self):
        d = build_simulated_curve("KOR", "TREASURY", "now")
        assert len(d.curve) == 11

    def test_country_passthrough(self):
        d = build_simulated_curve("USA", "CORPORATE", "now")
        assert d.country == "USA"
        assert d.instrument_type == "CORPORATE"

    def test_timestamp_passthrough(self):
        d = build_simulated_curve("KOR", "TREASURY", "my-ts")
        assert d.timestamp == "my-ts"

    def test_spread_is_positive(self):
        d = build_simulated_curve("KOR", "TREASURY", "now")
        assert d.spread_10y_2y is not None
        assert d.spread_10y_2y > 0

    def test_not_inverted(self):
        d = build_simulated_curve("KOR", "TREASURY", "now")
        assert d.is_inverted is False

    def test_daily_change_set(self):
        d = build_simulated_curve("KOR", "TREASURY", "now")
        for p in d.curve:
            assert p.change_from_prev_day == SIMULATED_DAILY_CHANGE

    def test_uses_simulated_yields(self):
        d = build_simulated_curve("KOR", "TREASURY", "now")
        for p in d.curve:
            assert p.yield_rate == SIMULATED_YIELDS[p.maturity]


# ===================================================================
# build_spread_entry / build_simulated_historical_spreads
# ===================================================================

class TestBuildSpreadEntry:
    def test_index_zero(self):
        e = build_spread_entry(0, "2024-01-01")
        assert e.spread_10y_2y == SPREAD_INITIAL_VALUE
        assert e.is_inverted is False

    def test_index_50(self):
        e = build_spread_entry(50, "2024-02-20")
        expected = round(SPREAD_INITIAL_VALUE - 50 * SPREAD_DAILY_DECAY, SPREAD_ROUND_DIGITS)
        assert e.spread_10y_2y == expected

    def test_becomes_inverted(self):
        # index where spread goes negative: 0.25 / 0.005 = 50
        e = build_spread_entry(51, "d")
        assert e.is_inverted is True

    def test_date_passthrough(self):
        e = build_spread_entry(0, "my-date")
        assert e.date == "my-date"


class TestBuildSimulatedHistoricalSpreads:
    def test_empty_dates(self):
        assert build_simulated_historical_spreads([]) == ()

    def test_single_date(self):
        result = build_simulated_historical_spreads(["2024-01-01"])
        assert len(result) == 1
        assert result[0].date == "2024-01-01"

    def test_length_matches_dates(self):
        dates = ["d1", "d2", "d3"]
        result = build_simulated_historical_spreads(dates)
        assert len(result) == 3

    def test_returns_tuple(self):
        result = build_simulated_historical_spreads(["a"])
        assert isinstance(result, tuple)

    def test_first_entry_spread(self):
        result = build_simulated_historical_spreads(["x"])
        assert result[0].spread_10y_2y == SPREAD_INITIAL_VALUE

    def test_decreasing_spread(self):
        dates = [f"d{i}" for i in range(10)]
        result = build_simulated_historical_spreads(dates)
        for i in range(1, len(result)):
            assert result[i].spread_10y_2y < result[i - 1].spread_10y_2y


# ===================================================================
# compute_spread_from_row / compute_historical_spreads
# ===================================================================

class TestComputeSpreadFromRow:
    def test_both_present(self):
        e = compute_spread_from_row(3.55, 3.40, "2024-01-15")
        assert e is not None
        assert e.spread_10y_2y == round(3.55 - 3.40, SPREAD_ROUND_DIGITS)
        assert e.is_inverted is False
        assert e.date == "2024-01-15"

    def test_inverted(self):
        e = compute_spread_from_row(3.0, 3.5, "d")
        assert e is not None
        assert e.is_inverted is True

    def test_tenor_10y_none(self):
        assert compute_spread_from_row(None, 3.40, "d") is None

    def test_tenor_2y_none(self):
        assert compute_spread_from_row(3.55, None, "d") is None

    def test_both_none(self):
        assert compute_spread_from_row(None, None, "d") is None

    def test_decimal_values(self):
        from decimal import Decimal
        e = compute_spread_from_row(Decimal("3.55"), Decimal("3.40"), "d")
        assert e is not None
        assert e.spread_10y_2y == pytest.approx(0.15, abs=0.001)

    def test_string_values(self):
        e = compute_spread_from_row("3.55", "3.40", "d")
        assert e is not None
        assert e.spread_10y_2y == pytest.approx(0.15, abs=0.001)


class TestComputeHistoricalSpreads:
    def test_empty_rows(self):
        assert compute_historical_spreads([]) == ()

    def test_single_valid_row(self):
        rows = [{"tenor_10y": 3.55, "tenor_2y": 3.40, "date": "d"}]
        result = compute_historical_spreads(rows)
        assert len(result) == 1

    def test_skips_incomplete_rows(self):
        rows = [
            {"tenor_10y": 3.55, "tenor_2y": None, "date": "d1"},
            {"tenor_10y": None, "tenor_2y": 3.40, "date": "d2"},
            {"tenor_10y": 3.55, "tenor_2y": 3.40, "date": "d3"},
        ]
        result = compute_historical_spreads(rows)
        assert len(result) == 1
        assert result[0].date == "d3"

    def test_returns_tuple(self):
        assert isinstance(compute_historical_spreads([]), tuple)

    def test_missing_date_key_defaults(self):
        rows = [{"tenor_10y": 3.55, "tenor_2y": 3.40}]
        result = compute_historical_spreads(rows)
        assert result[0].date == ""

    def test_multiple_rows(self):
        rows = [
            {"tenor_10y": 3.55, "tenor_2y": 3.40, "date": "d1"},
            {"tenor_10y": 3.00, "tenor_2y": 3.50, "date": "d2"},
        ]
        result = compute_historical_spreads(rows)
        assert len(result) == 2
        assert result[0].is_inverted is False
        assert result[1].is_inverted is True


# ===================================================================
# Serialisation: curve_point_to_dict
# ===================================================================

class TestCurvePointToDict:
    def test_basic(self):
        p = CurvePoint("10Y", 3.55)
        d = curve_point_to_dict(p)
        assert d == {"maturity": "10Y", "yieldRate": 3.55, "changeFromPrevDay": None}

    def test_with_change(self):
        p = CurvePoint("2Y", 3.40, change_from_prev_day=-0.3)
        d = curve_point_to_dict(p)
        assert d["changeFromPrevDay"] == -0.3

    def test_keys(self):
        d = curve_point_to_dict(CurvePoint("1M", 3.20))
        assert set(d.keys()) == {"maturity", "yieldRate", "changeFromPrevDay"}


# ===================================================================
# Serialisation: yield_curve_data_to_dict
# ===================================================================

class TestYieldCurveDataToDict:
    def test_empty_curve(self):
        data = YieldCurveData("KOR", "TREASURY", "ts", ())
        d = yield_curve_data_to_dict(data)
        assert d["country"] == "KOR"
        assert d["instrumentType"] == "TREASURY"
        assert d["timestamp"] == "ts"
        assert d["curve"] == []
        assert d["spread_10y_2y"] is None
        assert d["isInverted"] is False

    def test_with_curve_points(self):
        pts = (CurvePoint("2Y", 3.40), CurvePoint("10Y", 3.55))
        data = YieldCurveData("KOR", "T", "ts", pts, 0.15, False)
        d = yield_curve_data_to_dict(data)
        assert len(d["curve"]) == 2
        assert d["curve"][0]["maturity"] == "2Y"

    def test_inverted_flag(self):
        data = YieldCurveData("KOR", "T", "ts", (), -0.1, True)
        d = yield_curve_data_to_dict(data)
        assert d["isInverted"] is True

    def test_keys(self):
        data = YieldCurveData("K", "T", "ts", ())
        d = yield_curve_data_to_dict(data)
        assert set(d.keys()) == {
            "country", "instrumentType", "timestamp",
            "curve", "spread_10y_2y", "isInverted",
        }


# ===================================================================
# Serialisation: spread_entry_to_dict / spread_entries_to_dicts
# ===================================================================

class TestSpreadEntryToDict:
    def test_basic(self):
        e = SpreadEntry("2024-01-15", 0.15, False)
        d = spread_entry_to_dict(e)
        assert d == {"date": "2024-01-15", "spread_10y_2y": 0.15, "is_inverted": False}

    def test_inverted(self):
        d = spread_entry_to_dict(SpreadEntry("d", -0.05, True))
        assert d["is_inverted"] is True

    def test_keys(self):
        d = spread_entry_to_dict(SpreadEntry("d", 0.0, False))
        assert set(d.keys()) == {"date", "spread_10y_2y", "is_inverted"}


class TestSpreadEntriesToDicts:
    def test_empty(self):
        assert spread_entries_to_dicts([]) == []

    def test_single(self):
        entries = [SpreadEntry("d", 0.1, False)]
        result = spread_entries_to_dicts(entries)
        assert len(result) == 1
        assert result[0]["date"] == "d"

    def test_multiple(self):
        entries = [
            SpreadEntry("d1", 0.2, False),
            SpreadEntry("d2", -0.1, True),
        ]
        result = spread_entries_to_dicts(entries)
        assert len(result) == 2
        assert result[1]["is_inverted"] is True

    def test_preserves_order(self):
        entries = [SpreadEntry(f"d{i}", float(i), False) for i in range(5)]
        result = spread_entries_to_dicts(entries)
        for i, d in enumerate(result):
            assert d["date"] == f"d{i}"
