"""
Yield Curve / Macroeconomic Endpoints

Endpoints: /yield-curve, /yield-curve/historical-spread
"""
from typing import Dict, List

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_yield_curve_analysis_service
from app.api.schemas import YieldCurveResponse
from app.infrastructure.security import RequireRead, User, get_current_user
from shared.core.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.get(
    "/yield-curve",
    response_model=YieldCurveResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get Yield Curve Data",
)
async def get_yield_curve(
    country: str = Query("KOR", description="Country code (ISO 3166-1 alpha-3)"),
    instrument_type: str = Query("TREASURY", description="Instrument type"),
    service=Depends(get_yield_curve_analysis_service),
    current_user: User = Depends(get_current_user),
):
    """Get current yield curve data."""
    logger.info("Yield curve requested by %s: country=%s", current_user.username, country)
    result = await service.get_yield_curve(country, instrument_type)
    curve_len = len(result.get("curve", []))
    inverted = result.get("isInverted", False)
    logger.info("Yield curve retrieved: %d points, inverted=%s", curve_len, inverted)
    return result


@router.get(
    "/yield-curve/historical-spread",
    response_model=List[Dict],
    dependencies=[Depends(RequireRead())],
    summary="Get Historical Yield Spread",
)
async def get_historical_spread(
    country: str = Query("KOR", description="Country code"),
    instrument_type: str = Query("TREASURY", description="Instrument type"),
    days: int = Query(30, ge=1, le=365, description="Number of days to look back"),
    service=Depends(get_yield_curve_analysis_service),
    current_user: User = Depends(get_current_user),
):
    """Get historical 10Y-2Y spread for inversion tracking."""
    logger.info("Historical spread requested by %s: days=%d", current_user.username, days)
    historical = await service.get_historical_spread(country, instrument_type, days)
    logger.info("Historical spread retrieved: %d data points", len(historical))
    return historical
