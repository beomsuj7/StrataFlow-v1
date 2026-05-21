"""
Tests for backend.app.application.services.volatility_analysis_service

Tests ``VolatilityAnalysisService`` with fully-stubbed DI callables.
"""
from __future__ import annotations

import dataclasses
import pytest

from app.application.services.volatility_analysis_service import (
    VolatilityAnalysisService,
    _default_now,
)
from app.domain.entities.volatility_analysis import (
    DEFAULT_PERIOD_DAYS,
    SIMULATED_BASE_VOL,
    SIMULATED_VOL_RANGE,
    BatchVolatilityItem,
)
from shared.core.exceptions import MarketDataError


# -- Helpers ----------------------------------------------------

FIXED_TS = "2024-06-15T12:00:00+00:00"

SAMPLE_PRICES = [100.0, 105.0, 103.0, 108.0, 110.0]


def _make_service(
    *,
    prices: dict | None = None,
    exists: dict | None = None,
    tradable: list | None = None,
    now_fn=None,
) -> VolatilityAnalysisService:
    """Build a service with simple dict-based stubs."""
    _prices = prices or {}
    _exists = exists or {}
    _tradable = tradable or []

    async def fetch_prices(symbol: str, period_days: int):
        return _prices.get(symbol, [])

    async def check_stock_exists(symbol: str):
        return _exists.get(symbol, False)

    async def fetch_tradable_symbols(limit: int):
        return _tradable[:limit]

    return VolatilityAnalysisService(
        fetch_prices_fn=fetch_prices,
        check_stock_exists_fn=check_stock_exists,
        fetch_tradable_symbols_fn=fetch_tradable_symbols,
        now_fn=now_fn or (lambda: FIXED_TS),
    )


# ================================================================
# default_now
# ================================================================

class TestDefaultNow:
    def test_returns_iso_string(self):
        ts = _default_now()
        assert isinstance(ts, str)
        assert "T" in ts


# ================================================================
# get_volatility
# ================================================================

class TestGetVolatility:
    @pytest.mark.asyncio
    async def test_returns_metrics_dict(self):
        svc = _make_service(
            prices={"005930": SAMPLE_PRICES},
            exists={"005930": True},
        )
        result = await svc.get_volatility("005930", 30)
        assert result["symbol"] == "005930"
        assert "annualized_volatility" in result
        assert "volatility_interpretation" in result
        assert result["timestamp"] == FIXED_TS

    @pytest.mark.asyncio
    async def test_raises_when_stock_not_found(self):
        svc = _make_service(exists={"X": False})
        with pytest.raises(MarketDataError, match="Stock X not found"):
            await svc.get_volatility("X", 30)

    @pytest.mark.asyncio
    async def test_raises_when_insufficient_prices(self):
        svc = _make_service(prices={"A": [100.0]}, exists={"A": True})
        with pytest.raises(MarketDataError, match="Insufficient price data for A"):
            await svc.get_volatility("A", 30)

    @pytest.mark.asyncio
    async def test_custom_now_fn(self):
        svc = _make_service(
            prices={"S": SAMPLE_PRICES},
            exists={"S": True},
            now_fn=lambda: "CUSTOM_TS",
        )
        result = await svc.get_volatility("S", 30)
        assert result["timestamp"] == "CUSTOM_TS"


# ================================================================
# compare_volatility
# ================================================================

class TestCompareVolatility:
    @pytest.mark.asyncio
    async def test_returns_sorted_descending(self):
        svc = _make_service(
            prices={
                "A": [100.0, 110.0, 120.0],  # bigger moves
                "B": [100.0, 100.5, 101.0],  # smaller moves
            },
            exists={"A": True, "B": True},
        )
        result = await svc.compare_volatility(["A", "B"], 30)
        assert len(result) == 2
        assert result[0]["annualized_volatility"] >= result[1]["annualized_volatility"]

    @pytest.mark.asyncio
    async def test_skips_failed_symbols(self):
        # Force an error by using a bad fetch_prices
        async def _bad_fetch(sym, days):
            if sym == "BAD":
                raise RuntimeError("fail")
            return SAMPLE_PRICES

        async def _all_exist(sym):
            return True

        svc = VolatilityAnalysisService(
            fetch_prices_fn=_bad_fetch,
            check_stock_exists_fn=_all_exist,
            fetch_tradable_symbols_fn=lambda limit: [],
            now_fn=lambda: FIXED_TS,
        )
        result = await svc.compare_volatility(["GOOD", "BAD"], 30)
        # GOOD should succeed; BAD should be skipped
        assert len(result) == 1
        assert result[0]["symbol"] == "GOOD"

    @pytest.mark.asyncio
    async def test_empty_symbols(self):
        svc = _make_service()
        result = await svc.compare_volatility([], 30)
        assert result == []


# ================================================================
# get_percentile
# ================================================================

class TestGetPercentile:
    @pytest.mark.asyncio
    async def test_returns_percentile_fields(self):
        svc = _make_service(
            prices={
                "TARGET": [100.0, 110.0, 120.0],
                "S1": [100.0, 101.0, 102.0],
                "S2": [100.0, 130.0, 160.0],
            },
            exists={"TARGET": True, "S1": True, "S2": True},
            tradable=["S1", "S2"],
        )
        result = await svc.get_percentile("TARGET", 30)
        assert "percentile" in result
        assert "rank" in result
        assert "sample_size" in result
        assert result["symbol"] == "TARGET"

    @pytest.mark.asyncio
    async def test_empty_tradable_uses_default(self):
        svc = _make_service(
            prices={"T": SAMPLE_PRICES},
            exists={"T": True},
            tradable=[],
        )
        result = await svc.get_percentile("T", 30)
        # No market data -> default percentile 50
        assert result["percentile"] == 50.0
        assert result["rank"] == "N/A"


# ================================================================
# batch_volatility
# ================================================================

class TestBatchVolatility:
    @pytest.mark.asyncio
    async def test_returns_batch_items(self):
        svc = _make_service(
            prices={"A": SAMPLE_PRICES, "B": SAMPLE_PRICES},
            exists={"A": True, "B": True},
        )
        items = await svc.batch_volatility(["A", "B"], 30)
        assert len(items) == 2
        assert all(isinstance(i, BatchVolatilityItem) for i in items)
        assert all(i.timestamp == FIXED_TS for i in items)

    @pytest.mark.asyncio
    async def test_failed_symbol_gets_zero_item(self):
        call_count = 0

        async def _exploding_fetch(sym, days):
            nonlocal call_count
            call_count += 1
            raise RuntimeError("boom")

        async def _all_exist(sym):
            return True

        svc = VolatilityAnalysisService(
            fetch_prices_fn=_exploding_fetch,
            check_stock_exists_fn=_all_exist,
            fetch_tradable_symbols_fn=lambda limit: [],
            now_fn=lambda: FIXED_TS,
        )
        items = await svc.batch_volatility(["X"], 30)
        assert len(items) == 1
        assert items[0].volatility == 0.0
        assert items[0].annualized_volatility == 0.0

    @pytest.mark.asyncio
    async def test_nonexistent_stock_gets_failed_item(self):
        svc = _make_service(exists={"MISSING": False})
        items = await svc.batch_volatility(["MISSING"], 30)
        assert len(items) == 1
        # No simulated data -- falls back to zero-valued failed item
        assert items[0].annualized_volatility == 0.0
        assert items[0].volatility == 0.0

    @pytest.mark.asyncio
    async def test_empty_symbols(self):
        svc = _make_service()
        items = await svc.batch_volatility([], 30)
        assert items == []

    @pytest.mark.asyncio
    async def test_batch_item_dataclass_asdict(self):
        svc = _make_service(
            prices={"S": SAMPLE_PRICES},
            exists={"S": True},
        )
        items = await svc.batch_volatility(["S"], 30)
        d = dataclasses.asdict(items[0])
        assert "symbol" in d
        assert "volatility" in d
        assert "annualized_volatility" in d
