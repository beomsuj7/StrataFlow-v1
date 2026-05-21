"""
Market API Router Package

Split from monolithic market.py (1828 lines) per step 2-13.
Each sub-module targets ≤300 lines.
"""
from fastapi import APIRouter

from app.api.routers.market.overview import router as overview_router
from app.api.routers.market.status import router as status_router
from app.api.routers.market.yield_curve import router as yield_curve_router
from app.api.routers.market.sectors import router as sectors_router
from app.api.routers.market.volatility import router as volatility_router
from app.api.routers.market.analysis import router as analysis_router
from app.api.routers.market.macro import router as macro_router
from app.api.routers.market.sentiment import router as sentiment_router

router = APIRouter(prefix="/market", tags=["Market"])

router.include_router(overview_router)
router.include_router(status_router)
router.include_router(yield_curve_router)
router.include_router(sectors_router)
router.include_router(volatility_router)
router.include_router(analysis_router)
router.include_router(macro_router)
router.include_router(sentiment_router)
