"""
Market Overview Endpoints

Thin router -- all business logic lives in MarketOverviewService.
Endpoints: /overview, /indices, /gainers, /losers, /active, /sentiment
"""
from __future__ import annotations

from dataclasses import asdict
from typing import List, Literal

from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from app.api.dependencies import get_market_overview_service
from app.api.schemas import (
    MarketOverviewResponse,
    MarketIndexResponse,
    MarketSentimentResponse,
    StockSummaryResponse,
)
from app.application.services.market_overview_service import MarketOverviewService

logger = get_logger(__name__)

router = APIRouter()


# -- Helpers ----------------------------------------------------

def _index_to_response(idx) -> dict:
    return dict(
        name=idx.name, code=idx.code, value=idx.value,
        change=idx.change, changePercent=idx.change_percent,
        timestamp=idx.timestamp,
    )


def _mover_to_response(m) -> dict:
    return dict(
        symbol=m.symbol, name=m.name, price=m.price,
        change=m.change, changePercent=m.change_percent,
        volume=m.volume, marketCap=m.market_cap,
        stockType=m.stock_type, market=m.market,
    )


def _sentiment_to_response(s) -> dict:
    return dict(
        overall=s.overall, bullishPercent=s.bullish_percent,
        bearishPercent=s.bearish_percent, neutralPercent=s.neutral_percent,
        fearGreedIndex=s.fear_greed_index, updatedAt=s.updated_at,
    )


# -- Endpoints --------------------------------------------------

@router.get("/overview", response_model=MarketOverviewResponse, summary="Get market overview")
async def get_market_overview(
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get comprehensive market overview."""
    data = await svc.get_overview()
    return MarketOverviewResponse(
        indices=[_index_to_response(i) for i in data.indices],
        topGainers=[_mover_to_response(m) for m in data.top_gainers],
        topLosers=[_mover_to_response(m) for m in data.top_losers],
        mostActive=[_mover_to_response(m) for m in data.most_active],
        sentiment=_sentiment_to_response(data.sentiment),
        updatedAt=data.updated_at,
    )


@router.get("/indices", response_model=List[MarketIndexResponse], summary="Get market indices")
async def get_market_indices(
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get current values for major indices."""
    indices = await svc.get_indices()
    return [_index_to_response(i) for i in indices]


@router.get("/gainers", response_model=List[StockSummaryResponse], summary="Get top gainers")
async def get_top_gainers(
    limit: int = Query(10, ge=1, le=100),
    period: Literal["1d", "1w", "1m"] = Query("1d", description="Period: 1d (day), 1w (week), 1m (month)"),
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get stocks with highest percentage gains for the given period."""
    return [_mover_to_response(m) for m in await svc.get_top_gainers(limit, period)]


@router.get("/losers", response_model=List[StockSummaryResponse], summary="Get top losers")
async def get_top_losers(
    limit: int = Query(10, ge=1, le=100),
    period: Literal["1d", "1w", "1m"] = Query("1d", description="Period: 1d (day), 1w (week), 1m (month)"),
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get stocks with highest percentage losses for the given period."""
    return [_mover_to_response(m) for m in await svc.get_top_losers(limit, period)]


@router.get("/active", response_model=List[StockSummaryResponse], summary="Get most active stocks")
async def get_most_active(
    limit: int = Query(10, ge=1, le=100),
    period: Literal["1d", "1w", "1m"] = Query("1d", description="Period: 1d (day), 1w (week), 1m (month)"),
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get most actively traded stocks for the given period."""
    return [_mover_to_response(m) for m in await svc.get_most_active(limit, period)]


@router.get("/sentiment", response_model=MarketSentimentResponse, summary="Get market sentiment")
async def get_market_sentiment(
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get overall market sentiment analysis."""
    sentiment = await svc.get_sentiment()
    return _sentiment_to_response(sentiment)


# -- KIS-enriched real-time endpoints ----------------------------

@router.get("/kis/rankings", summary="KIS cached ranking data (from Crawler)")
async def get_kis_cached_rankings(
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get pre-collected KIS ranking data from Redis cache (populated by Crawler)."""
    data = await svc.get_cached_rankings()
    if data:
        return data
    return {"message": "KIS ranking cache not available yet"}


@router.get("/kis/investor", summary="KIS cached investor/program data")
async def get_kis_cached_investor(
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get pre-collected investor/program trading data from Redis cache."""
    data = await svc.get_cached_investor_data()
    if data:
        return data
    return {"message": "KIS investor cache not available yet"}


@router.get("/kis/market-info", summary="KIS cached index/market info")
async def get_kis_cached_market_info(
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get KIS index prices (KOSPI/KOSDAQ) and market info from Redis cache."""
    data = await svc.get_cached_market_info()
    if data:
        return data
    return {"message": "KIS market info cache not available yet"}


@router.get("/kis/gainers", summary="KIS top gainers (real-time)")
async def get_kis_gainers(
    limit: int = Query(10, ge=1, le=50),
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get top gainers from KIS fluctuation ranking (live or cached)."""
    data = await svc.get_kis_top_gainers(limit)
    if data is not None:
        return data
    # Fallback to cached rankings
    cached = await svc.get_cached_rankings()
    if cached and cached.get("fluctuation"):
        return cached["fluctuation"][:limit]
    return []


@router.get("/kis/losers", summary="KIS top losers (real-time)")
async def get_kis_losers(
    limit: int = Query(10, ge=1, le=50),
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get top losers from KIS fluctuation ranking (live or cached)."""
    data = await svc.get_kis_top_losers(limit)
    if data is not None:
        return data
    cached = await svc.get_cached_rankings()
    if cached and cached.get("fluctuation"):
        return cached["fluctuation"][:limit]
    return []


@router.get("/kis/active", summary="KIS most active (real-time)")
async def get_kis_active(
    limit: int = Query(10, ge=1, le=50),
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get most active stocks from KIS volume ranking (live or cached)."""
    data = await svc.get_kis_most_active(limit)
    if data is not None:
        return data
    cached = await svc.get_cached_rankings()
    if cached and cached.get("volume"):
        return cached["volume"][:limit]
    return []


@router.get("/kis/market-cap", summary="KIS market cap leaders")
async def get_kis_market_cap(
    limit: int = Query(10, ge=1, le=50),
    svc: MarketOverviewService = Depends(get_market_overview_service),
):
    """Get market cap leaders from KIS ranking (live or cached)."""
    data = await svc.get_kis_market_cap_leaders(limit)
    if data is not None:
        return data
    cached = await svc.get_cached_rankings()
    if cached and cached.get("market_cap"):
        return cached["market_cap"][:limit]
    return []
