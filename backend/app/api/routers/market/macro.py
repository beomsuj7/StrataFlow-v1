"""
Macro & Order Book Endpoints

Endpoints: GET /calendar, GET /orderbook/{symbol}
"""
from __future__ import annotations

import dataclasses
from typing import Dict, Optional

from fastapi import APIRouter, Depends, Query

from shared.core.logger import get_logger
from app.api.dependencies import get_macro_data_service
from app.infrastructure.security import RequireRead, get_current_user, User
from app.application.services.macro_data_service import MacroDataService

logger = get_logger(__name__)

router = APIRouter()


# -- Economic Calendar -----------------------------------------

@router.get(
    "/calendar",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Economic Calendar",
    description="Get economic calendar events affecting the market.",
)
async def get_economic_calendar(
    start_date: Optional[str] = Query(None, description="Start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (YYYY-MM-DD)"),
    category: Optional[str] = Query(None, description="Event category filter"),
    current_user: Dict = Depends(get_current_user),
    service: MacroDataService = Depends(get_macro_data_service),
) -> Dict:
    """Get economic calendar events for specified period."""
    logger.info(
        f"Economic calendar requested by user {current_user.username}: "
        f"start_date={start_date}, end_date={end_date}, category={category}"
    )
    result = await service.get_calendar(start_date, end_date, category)
    logger.info(f"Economic calendar retrieved: {result.count} events")
    return dataclasses.asdict(result)


# -- Order Book ------------------------------------------------

@router.get(
    "/orderbook/{symbol}",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Get Order Book",
    description=(
        "Get the order book (bid/ask depth) for a specific symbol. "
        "REST snapshot - real-time data delivered via WebSocket."
    ),
)
async def get_orderbook(
    symbol: str,
    current_user: User = Depends(get_current_user),
    service: MacroDataService = Depends(get_macro_data_service),
):
    """Get order book snapshot for a symbol."""
    logger.info(f"Orderbook requested by {current_user.username}: symbol={symbol}")
    snapshot = await service.get_orderbook(symbol)
    return dataclasses.asdict(snapshot)
