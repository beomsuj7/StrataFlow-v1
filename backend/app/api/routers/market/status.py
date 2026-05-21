"""
Market Status & Multi-Timeframe Endpoints

Endpoints: /status, /multi-timeframe
"""
from fastapi import APIRouter, Depends, Query, status

from shared.core.logger import get_logger
from app.api.dependencies import get_multi_timeframe_service
from app.application.services.market_status import (
    MarketStatusService, MarketStatusResponse, MarketType,
)
from app.application.services.multi_timeframe import (
    MultiTimeframeService, MultiTimeframeRequest, MultiTimeframeResponse,
)
from app.infrastructure.security import RequireRead, get_current_user, User

logger = get_logger(__name__)

router = APIRouter()


@router.get("/status", response_model=MarketStatusResponse, summary="Get detailed market status")
async def get_market_status(
    market_type: MarketType = Query(MarketType.KOSPI, description="Market type"),
):
    """Get current market phase, trading hours, and order capabilities."""
    status_data = MarketStatusService.get_market_status(market_type=market_type)
    logger.debug("Market status fetched", market_type=market_type.value, phase=status_data.current_phase.value)
    return status_data


@router.post(
    "/multi-timeframe",
    response_model=MultiTimeframeResponse,
    status_code=status.HTTP_200_OK,
    summary="Get multi-timeframe OHLCV data",
    dependencies=[Depends(RequireRead())],
)
async def get_multi_timeframe_data(
    request: MultiTimeframeRequest,
    current_user: User = Depends(get_current_user),
    service: MultiTimeframeService = Depends(get_multi_timeframe_service),
):
    """Fetch OHLCV data for multiple timeframes in a single request."""
    logger.info(f"Multi-timeframe data requested by {current_user.username}: symbol={request.symbol}")
    result = await service.fetch_multi_timeframe(request)
    logger.info(f"Multi-timeframe data fetched: symbol={request.symbol}, total_candles={result.total_candles}")
    return result
