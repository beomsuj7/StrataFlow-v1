"""
Market Analysis Endpoints (Refactored -- Cycle 13)

Thin presentation layer.  All business logic lives in:
  - Domain:  backend.app.domain.entities.market_analysis
  - Service: backend.app.application.services.market_analysis_service
  - Repo:    backend.app.infrastructure.database.repositories.market_analysis_repository

Endpoints:
  GET  /heatmap
  GET  /institutional-flow
  GET  /correlation-matrix
  POST /cointegration
  POST /scanner
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from shared.core.logger import get_logger

from app.api.dependencies import get_market_analysis_service, get_institutional_flow_service
from app.application.services.institutional_flow_service import InstitutionalFlowService
from app.application.services.market_analysis_service import MarketAnalysisService
from app.infrastructure.security import RequireRead, get_current_user, User

logger = get_logger(__name__)

router = APIRouter()


# -- Pydantic Request Schemas ----------------------------------

class CointegrationRequest(BaseModel):
    """Validated cointegration analysis request."""
    symbols: List[str] = Field(..., min_length=2, description="Stock symbols to analyze")
    period_days: int = Field(90, ge=10, le=365)
    significance_level: float = Field(0.05, ge=0.001, le=0.5)


class ScannerRequest(BaseModel):
    """Validated stock scanner request."""
    min_change_pct: Optional[float] = None
    max_change_pct: Optional[float] = None
    min_volume_surge: Optional[float] = None
    trend: Optional[str] = Field(None, pattern="^(up|down)$")


# -- Heatmap ----------------------------------------------------

@router.get(
    "/heatmap",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Market Heatmap Data",
    description="Get market heatmap data showing stock performance by sector.",
)
async def get_market_heatmap(
    current_user: User = Depends(get_current_user),
    service: MarketAnalysisService = Depends(get_market_analysis_service),
) -> Dict:
    """Get market heatmap data based on recent price changes."""
    logger.info(f"Market heatmap requested by user {current_user.username}")
    result = await service.get_heatmap()
    return asdict(result)


# -- Institutional Flow ----------------------------------------

@router.get(
    "/institutional-flow",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Institutional Flow Data",
    description="Get institutional buying/selling flow data (외국인/기관/개인).",
)
async def get_institutional_flow(
    symbol: Optional[str] = Query(None, description="Stock symbol (optional)"),
    days: int = Query(30, ge=1, le=365, description="Period in days"),
    current_user: User = Depends(get_current_user),
    service: InstitutionalFlowService = Depends(get_institutional_flow_service),
) -> Dict:
    """Get institutional flow data for market or specific stock."""
    logger.info(
        f"Institutional flow requested by user {current_user.username}: "
        f"symbol={symbol}, days={days}"
    )
    flow_data = await service.get_institutional_flow(symbol=symbol, days=days)
    logger.info(
        f"Institutional flow retrieved: {len(flow_data.get('flows', []))} records, "
        f"source={flow_data.get('data_source', 'unknown')}"
    )
    return flow_data


# -- Correlation Matrix ---------------------------------------

@router.get(
    "/correlation-matrix",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Get Correlation Matrix",
    description="Calculate correlation matrix for a set of stock symbols.",
)
async def get_correlation_matrix(
    symbols: str = Query(..., description="Comma-separated stock symbols"),
    period_days: int = Query(90, ge=10, le=365, description="Lookback period in days"),
    current_user: User = Depends(get_current_user),
    service: MarketAnalysisService = Depends(get_market_analysis_service),
) -> Dict:
    """Calculate real correlation matrix for given symbols."""
    logger.info(
        f"Correlation matrix requested by user {current_user.username}: "
        f"symbols={symbols}, period={period_days}"
    )
    result = await service.get_correlation_matrix(symbols, period_days)
    return asdict(result)


# -- Cointegration Analysis ------------------------------------

@router.post(
    "/cointegration",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Analyze Cointegration",
    description="Analyze cointegration between two stock symbols for pair trading.",
)
async def analyze_cointegration(
    request: CointegrationRequest,
    current_user: User = Depends(get_current_user),
    service: MarketAnalysisService = Depends(get_market_analysis_service),
) -> Dict:
    """Analyze cointegration between two symbols."""
    logger.info(
        f"Cointegration analysis requested by user {current_user.username}: "
        f"symbols={request.symbols}, period={request.period_days}"
    )
    result = await service.analyze_cointegration(request.model_dump())
    return asdict(result)


# -- Stock Scanner ---------------------------------------------

@router.post(
    "/scanner",
    response_model=Dict,
    dependencies=[Depends(RequireRead())],
    summary="Stock Scanner",
    description="Scan stocks based on technical and fundamental criteria.",
)
async def scan_stocks(
    filters: ScannerRequest = ScannerRequest(),
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    service: MarketAnalysisService = Depends(get_market_analysis_service),
) -> Dict:
    """Scan stocks based on provided criteria using real market data."""
    logger.info(
        f"Stock scanner requested by user {current_user.username}: "
        f"filters={filters.model_dump()}, limit={limit}"
    )
    result = await service.scan_stocks(filters.model_dump(), limit)
    return asdict(result)
