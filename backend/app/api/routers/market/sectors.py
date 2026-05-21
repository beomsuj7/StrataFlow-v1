"""
Sector Analysis Endpoints

Endpoints: /sectors/performance, /sectors/rotation
"""
import dataclasses
from typing import Dict, List

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from shared.core.logger import get_logger
from app.api.dependencies import get_sector_rotation_service
from app.infrastructure.security import RequireRead, User, get_current_user
from app.application.services.sector_rotation_service import (
    SectorRotationService,
)

logger = get_logger(__name__)

router = APIRouter()


class SectorItem(BaseModel):
    name: str
    performance_1d: float
    performance_1w: float
    performance_1m: float
    market_cap: float
    top_stocks: List[str]


class SectorPerformanceResponse(BaseModel):
    sectors: List[SectorItem]
    timestamp: str


@router.get(
    "/sectors/performance",
    response_model=SectorPerformanceResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get Sector Performance",
)
async def get_sector_performance(
    timeframe: str = Query("1D", description="Time period (1D, 1W, 1M)"),
    service: SectorRotationService = Depends(get_sector_rotation_service),
    current_user: User = Depends(get_current_user),
):
    """Get sector performance analysis."""
    logger.info(f"Sector performance requested by {current_user.username}: timeframe={timeframe}")
    items, timestamp = await service.get_mapped_performance()
    logger.info(f"Sector performance retrieved: {len(items)} sectors")

    return SectorPerformanceResponse(
        sectors=[
            SectorItem(
                name=it.name,
                performance_1d=it.performance_1d,
                performance_1w=it.performance_1w,
                performance_1m=it.performance_1m,
                market_cap=it.market_cap,
                top_stocks=list(it.top_stocks),
            )
            for it in items
        ],
        timestamp=timestamp,
    )


@router.get(
    "/sectors/rotation",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Detect Sector Rotation",
)
async def detect_sector_rotation(
    service: SectorRotationService = Depends(get_sector_rotation_service),
    current_user: User = Depends(get_current_user),
):
    """Detect sector rotation patterns."""
    logger.info(f"Sector rotation analysis requested by {current_user.username}")
    rotation_data = await service.get_rotation_signals()
    logger.info(f"Sector rotation complete: detected={rotation_data['rotation_detected']}")
    return rotation_data
