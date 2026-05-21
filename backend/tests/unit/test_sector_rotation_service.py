"""
Tests for backend.app.application.services.sector_rotation_service

Tests ``SectorRotationService`` with fully-stubbed DI callables.
"""
from __future__ import annotations

import pytest
from decimal import Decimal

from app.application.services.sector_rotation_service import (
    SectorRotationService,
    _default_now,
)
from app.domain.entities.sector_rotation import (
    DEFAULT_SECTOR,
    MappedSectorItem,
)


# -- Helpers ----------------------------------------------------

FIXED_TS = "2024-06-15T12:00:00+00:00"

SAMPLE_STOCKS = [
    {
        "symbol": "005930",
        "name": "삼성전자",
        "current_price": 70000.0,
        "previous_close": 68000.0,
        "volume": 1_000_000,
        "market_cap": Decimal("500000000000"),
    },
    {
        "symbol": "105560",
        "name": "KB금융지주",
        "current_price": 55000.0,
        "previous_close": 56000.0,
        "volume": 500_000,
        "market_cap": Decimal("100000000000"),
    },
    {
        "symbol": "068270",
        "name": "셀트리온제약",
        "current_price": 200000.0,
        "previous_close": 190000.0,
        "volume": 300_000,
        "market_cap": Decimal("80000000000"),
    },
]


def _make_service(
    *,
    stocks: list | None = None,
    now_fn=None,
) -> SectorRotationService:
    _stocks = stocks if stocks is not None else []

    async def fetch_tradable_stocks():
        return _stocks

    return SectorRotationService(
        fetch_tradable_stocks_fn=fetch_tradable_stocks,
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
# get_sector_performance
# ================================================================

class TestGetSectorPerformance:
    @pytest.mark.asyncio
    async def test_returns_sectors_from_stocks(self):
        svc = _make_service(stocks=SAMPLE_STOCKS)
        result = await svc.get_sector_performance()
        assert isinstance(result, list)
        assert len(result) > 0
        # Each result should have sector_name
        for r in result:
            assert "sector_name" in r

    @pytest.mark.asyncio
    async def test_sorted_descending(self):
        svc = _make_service(stocks=SAMPLE_STOCKS)
        result = await svc.get_sector_performance()
        changes = [r["avg_change_percent"] for r in result]
        assert changes == sorted(changes, reverse=True)

    @pytest.mark.asyncio
    async def test_empty_stocks_returns_empty(self):
        svc = _make_service(stocks=[])
        result = await svc.get_sector_performance()
        assert result == []  # no simulated data under zero-mocking policy

    @pytest.mark.asyncio
    async def test_classification_works(self):
        svc = _make_service(stocks=SAMPLE_STOCKS)
        result = await svc.get_sector_performance()
        sector_names = [r["sector_name"] for r in result]
        assert "Technology" in sector_names  # 삼성전자 -> Technology
        assert "Finance" in sector_names     # KB금융 -> Finance
        assert "Healthcare" in sector_names  # 셀트리온 -> Healthcare


# ================================================================
# get_rotation_signals
# ================================================================

class TestGetRotationSignals:
    @pytest.mark.asyncio
    async def test_returns_rotation_dict(self):
        svc = _make_service(stocks=SAMPLE_STOCKS)
        result = await svc.get_rotation_signals()
        assert "hot_sectors" in result
        assert "cold_sectors" in result
        assert "rotation_detected" in result
        assert "analysis_time" in result

    @pytest.mark.asyncio
    async def test_empty_stocks_returns_empty_rotation(self):
        svc = _make_service(stocks=[])
        result = await svc.get_rotation_signals()
        assert result["rotation_detected"] is False
        assert result["hot_sectors"] == []
        assert result["cold_sectors"] == []

    @pytest.mark.asyncio
    async def test_analysis_time_uses_now_fn(self):
        svc = _make_service(stocks=SAMPLE_STOCKS, now_fn=lambda: "CUSTOM_TS")
        result = await svc.get_rotation_signals()
        assert result["analysis_time"] == "CUSTOM_TS"

    @pytest.mark.asyncio
    async def test_high_divergence_detects_rotation(self):
        # Create stocks that will classify into different sectors
        # with very different price changes
        diverging_stocks = [
            {"symbol": "A", "name": "삼성전자테크", "current_price": 200.0,
             "previous_close": 100.0, "volume": 100, "market_cap": Decimal("1000")},  # +100%
            {"symbol": "B", "name": "KB은행금융", "current_price": 50.0,
             "previous_close": 100.0, "volume": 100, "market_cap": Decimal("1000")},  # -50%
        ]
        svc = _make_service(stocks=diverging_stocks)
        result = await svc.get_rotation_signals()
        # With such extreme divergence, rotation should be detected
        assert result["rotation_detected"] is True


# ================================================================
# get_mapped_performance
# ================================================================

class TestGetMappedPerformance:
    @pytest.mark.asyncio
    async def test_returns_items_and_timestamp(self):
        svc = _make_service(stocks=SAMPLE_STOCKS)
        items, ts = await svc.get_mapped_performance()
        assert isinstance(items, list)
        assert all(isinstance(i, MappedSectorItem) for i in items)
        assert ts == FIXED_TS

    @pytest.mark.asyncio
    async def test_items_have_names(self):
        svc = _make_service(stocks=SAMPLE_STOCKS)
        items, _ = await svc.get_mapped_performance()
        names = [i.name for i in items]
        assert "Technology" in names

    @pytest.mark.asyncio
    async def test_empty_stocks_returns_empty_items(self):
        svc = _make_service(stocks=[])
        items, _ = await svc.get_mapped_performance()
        assert items == []  # no simulated data under zero-mocking policy
