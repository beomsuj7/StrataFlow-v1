"""
Volatility Analysis Endpoints

Endpoints: GET /volatility/{symbol}, POST /volatility/compare,
           GET /volatility/{symbol}/percentile, POST /volatility
"""
import dataclasses
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from shared.core.exceptions import MarketDataError
from shared.core.logger import get_logger
from app.api.dependencies import get_volatility_analysis_service
from app.infrastructure.security import RequireRead, User, get_current_user
from app.application.services.volatility_analysis_service import (
    VolatilityAnalysisService,
)

logger = get_logger(__name__)

router = APIRouter()


# -- Request / Response Models ----------------------------------

class VolatilityRequest(BaseModel):
    """Request for batch volatility calculation."""
    symbols: List[str] = Field(..., description="List of stock symbols")
    period_days: Optional[int] = Field(30, ge=5, le=252, description="Lookback period in days")


class VolatilityResponseItem(BaseModel):
    """Single symbol volatility result."""
    symbol: str
    volatility: float = 0.0
    annualized_volatility: float = 0.0
    period_days: int = 30
    timestamp: str = ""


# -- Endpoints --------------------------------------------------

@router.get(
    "/volatility/{symbol}",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Get Stock Volatility",
)
async def get_stock_volatility(
    symbol: str,
    period_days: int = Query(30, ge=5, le=252, description="Lookback period in days"),
    service: VolatilityAnalysisService = Depends(get_volatility_analysis_service),
    current_user: User = Depends(get_current_user),
):
    """Calculate historical volatility for a stock."""
    try:
        result = await service.get_volatility(symbol, period_days)
        logger.info(f"Volatility for {symbol}: annualized={result['annualized_volatility']:.2f}%")
        return result
    except MarketDataError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"message": str(e)})


@router.post(
    "/volatility/compare",
    response_model=List[Dict],
    dependencies=[Depends(RequireRead())],
    summary="Compare Volatility Across Stocks",
)
async def compare_stock_volatility(
    symbols: List[str] = Query(..., description="List of stock symbols"),
    period_days: int = Query(30, ge=5, le=252),
    service: VolatilityAnalysisService = Depends(get_volatility_analysis_service),
    current_user: User = Depends(get_current_user),
):
    """Compare historical volatility across multiple stocks."""
    comparison = await service.compare_volatility(symbols, period_days)
    logger.info(f"Volatility comparison complete: {len(comparison)} stocks")
    return comparison


@router.get(
    "/volatility/{symbol}/percentile",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Get Volatility Percentile",
)
async def get_volatility_percentile(
    symbol: str,
    period_days: int = Query(30, ge=5, le=252),
    service: VolatilityAnalysisService = Depends(get_volatility_analysis_service),
    current_user: User = Depends(get_current_user),
):
    """Get volatility percentile ranking vs. market."""
    try:
        result = await service.get_percentile(symbol, period_days)
        logger.info(f"Volatility percentile for {symbol}: {result.get('percentile', 'N/A')}%")
        return result
    except MarketDataError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail={"message": str(e)})


@router.post(
    "/volatility",
    response_model=List[VolatilityResponseItem],
    dependencies=[Depends(RequireRead())],
    summary="Batch Volatility Calculation",
)
async def calculate_volatility_batch(
    request: VolatilityRequest,
    service: VolatilityAnalysisService = Depends(get_volatility_analysis_service),
    current_user: User = Depends(get_current_user),
):
    """Calculate volatility for multiple symbols at once."""
    items = await service.batch_volatility(
        request.symbols, request.period_days or 30
    )
    return [
        VolatilityResponseItem(**dataclasses.asdict(item))
        for item in items
    ]
