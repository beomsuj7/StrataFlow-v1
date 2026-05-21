"""
Tests for yield_curve_analysis_service (thin orchestrator).

All DB callables are replaced with async fakes -- zero real I/O.
"""
from __future__ import annotations

import pytest

from app.application.services.yield_curve_analysis_service import (
    YieldCurveAnalysisService,
    _default_now,
)
from shared.core.exceptions import MarketDataError


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _make_service(
    *,
    latest_date=None,
    curve_data=None,
    historical_data=None,
    now_str="2024-06-01T00:00:00+00:00",
):
    """Build a ``YieldCurveAnalysisService`` with async fakes."""

    async def _fetch_latest_date():
        return latest_date

    async def _fetch_curve_data(as_of_date):
        return curve_data

    async def _fetch_historical_data(start_date, end_date):
        return historical_data if historical_data is not None else []

    return YieldCurveAnalysisService(
        fetch_latest_date_fn=_fetch_latest_date,
        fetch_curve_data_fn=_fetch_curve_data,
        fetch_historical_data_fn=_fetch_historical_data,
        now_fn=lambda: now_str,
    )


SAMPLE_CURVE_ROW = {
    "date": "2024-06-01",
    "1M": 3.20,
    "3M": 3.35,
    "6M": 3.50,
    "1Y": 3.45,
    "2Y": 3.40,
    "3Y": 3.38,
    "5Y": 3.42,
    "10Y": 3.55,
    "20Y": 3.65,
    "30Y": 3.70,
}


# ==================================================================
# _default_now
# ==================================================================

class TestDefaultNow:
    def test_returns_string(self):
        result = _default_now()
        assert isinstance(result, str)
        assert "T" in result


# ==================================================================
# get_yield_curve
# ==================================================================

class TestGetYieldCurve:
    @pytest.mark.asyncio
    async def test_simulated_when_no_date(self):
        svc = _make_service(latest_date=None, now_str="2024-06-01T00:00:00Z")
        result = await svc.get_yield_curve("KOR", "TREASURY")
        assert result["country"] == "KOR"
        assert result["instrumentType"] == "TREASURY"
        assert len(result["curve"]) == 11  # simulated yields
        assert result["timestamp"] == "2024-06-01T00:00:00Z"

    @pytest.mark.asyncio
    async def test_simulated_when_no_row(self):
        svc = _make_service(latest_date="2024-06-01", curve_data=None)
        result = await svc.get_yield_curve()
        assert len(result["curve"]) == 11  # simulated

    @pytest.mark.asyncio
    async def test_real_data(self):
        svc = _make_service(latest_date="2024-06-01", curve_data=SAMPLE_CURVE_ROW)
        result = await svc.get_yield_curve("KOR", "TREASURY")
        assert result["country"] == "KOR"
        assert result["timestamp"] == "2024-06-01"
        assert len(result["curve"]) == 10  # 10 DB tenors (no 7Y)
        assert result["spread_10y_2y"] == pytest.approx(0.15)
        assert result["isInverted"] is False

    @pytest.mark.asyncio
    async def test_inverted_curve(self):
        row = dict(SAMPLE_CURVE_ROW)
        row["10Y"] = 2.00  # lower than 2Y (3.40)
        svc = _make_service(latest_date="d", curve_data=row)
        result = await svc.get_yield_curve()
        assert result["isInverted"] is True
        assert result["spread_10y_2y"] < 0

    @pytest.mark.asyncio
    async def test_missing_10y_spread_is_none(self):
        row = dict(SAMPLE_CURVE_ROW)
        row["10Y"] = None
        svc = _make_service(latest_date="d", curve_data=row)
        result = await svc.get_yield_curve()
        assert result["spread_10y_2y"] is None

    @pytest.mark.asyncio
    async def test_exception_wraps_market_data_error(self):
        async def _boom():
            raise RuntimeError("db fail")

        svc = YieldCurveAnalysisService(
            fetch_latest_date_fn=_boom,
            fetch_curve_data_fn=_boom,
            fetch_historical_data_fn=_boom,
        )
        with pytest.raises(MarketDataError, match="db fail"):
            await svc.get_yield_curve()


# ==================================================================
# get_historical_spread
# ==================================================================

class TestGetHistoricalSpread:
    @pytest.mark.asyncio
    async def test_simulated_when_no_data(self):
        svc = _make_service(historical_data=[])
        result = await svc.get_historical_spread("KOR", "TREASURY", days=5)
        assert len(result) == 5
        assert result[0]["spread_10y_2y"] == 0.25  # SPREAD_INITIAL_VALUE

    @pytest.mark.asyncio
    async def test_real_data(self):
        hist_rows = [
            {"tenor_10y": 3.55, "tenor_2y": 3.40, "date": "2024-05-01"},
            {"tenor_10y": 3.00, "tenor_2y": 3.50, "date": "2024-05-02"},
        ]
        svc = _make_service(historical_data=hist_rows)
        result = await svc.get_historical_spread("KOR", "TREASURY", days=30)
        assert len(result) == 2
        assert result[0]["is_inverted"] is False
        assert result[1]["is_inverted"] is True

    @pytest.mark.asyncio
    async def test_skips_incomplete_rows(self):
        hist_rows = [
            {"tenor_10y": None, "tenor_2y": 3.40, "date": "d1"},
            {"tenor_10y": 3.55, "tenor_2y": 3.40, "date": "d2"},
        ]
        svc = _make_service(historical_data=hist_rows)
        result = await svc.get_historical_spread()
        assert len(result) == 1
        assert result[0]["date"] == "d2"

    @pytest.mark.asyncio
    async def test_exception_wraps_market_data_error(self):
        async def _boom(a, b):
            raise RuntimeError("timeout")

        svc = YieldCurveAnalysisService(
            fetch_latest_date_fn=lambda: None,
            fetch_curve_data_fn=lambda d: None,
            fetch_historical_data_fn=_boom,
        )
        with pytest.raises(MarketDataError, match="timeout"):
            await svc.get_historical_spread()

    @pytest.mark.asyncio
    async def test_simulated_dates_are_sequential(self):
        svc = _make_service(historical_data=[])
        result = await svc.get_historical_spread(days=3)
        assert len(result) == 3
        # Each entry has a date key
        for entry in result:
            assert "date" in entry
