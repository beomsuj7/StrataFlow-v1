"""
Bot Proxy Router
Proxy endpoints for TradingBot service control.

The TradingBot runs as a separate service (port 28003).
This router provides proxy endpoints so the frontend can control
the bot through the main backend API gateway.
"""
import dataclasses
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead, RequireTrade, get_current_user, User
from app.api.dependencies import get_bot_control_service
from app.application.services.bot_control_service import BotControlService

logger = get_logger(__name__)

router = APIRouter(prefix="/bot", tags=["Bot Control"])


# ============================================================================
# SCHEMAS
# ============================================================================

class BotStatusResponse(BaseModel):
    """Bot status information"""
    status: str = "stopped"
    uptime: int = 0
    active_strategies: int = 0
    mode: str = "paper"


class SuccessResponse(BaseModel):
    """Generic success response"""
    success: bool = True
    message: str = ""
    data: Optional[Dict] = None


class TradingModeRequest(BaseModel):
    """Trading mode switch request"""
    mode: str  # "paper" | "live"


class TradingModeResponse(BaseModel):
    """Trading mode response"""
    mode: str  # "paper" | "live"
    message: str = ""


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.get(
    "/mode",
    response_model=TradingModeResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get Trading Mode",
    description="Get the current trading mode (paper or live)."
)
async def get_trading_mode(
    service: BotControlService = Depends(get_bot_control_service),
    current_user: User = Depends(get_current_user),
):
    result = await service.get_trading_mode()
    return TradingModeResponse(mode=result.mode)


@router.put(
    "/mode",
    response_model=TradingModeResponse,
    dependencies=[Depends(RequireTrade())],
    summary="Set Trading Mode",
    description="Switch between paper (virtual) and live trading mode.",
)
async def set_trading_mode(
    request: TradingModeRequest,
    service: BotControlService = Depends(get_bot_control_service),
    current_user: User = Depends(get_current_user),
):
    result = await service.set_trading_mode(request.mode)
    logger.info(f"Trading mode changed to '{result.mode}' by {current_user.username}")
    return TradingModeResponse(mode=result.mode, message=result.message)


@router.post(
    "/start",
    response_model=SuccessResponse,
    dependencies=[Depends(RequireTrade())],
    summary="Start Trading Bot",
    description="Start the trading bot service.",
)
async def start_bot(
    service: BotControlService = Depends(get_bot_control_service),
    current_user: User = Depends(get_current_user),
):
    logger.info(f"Bot start requested by {current_user.username}")
    result = await service.start_bot()
    return SuccessResponse(**dataclasses.asdict(result))


@router.post(
    "/stop",
    response_model=SuccessResponse,
    dependencies=[Depends(RequireTrade())],
    summary="Stop Trading Bot",
    description="Stop the trading bot service.",
)
async def stop_bot(
    service: BotControlService = Depends(get_bot_control_service),
    current_user: User = Depends(get_current_user),
):
    logger.info(f"Bot stop requested by {current_user.username}")
    result = await service.stop_bot()
    return SuccessResponse(**dataclasses.asdict(result))


@router.get(
    "/status",
    response_model=BotStatusResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get Bot Status",
    description="Get the current status of the trading bot service.",
)
async def get_bot_status(
    service: BotControlService = Depends(get_bot_control_service),
    current_user: User = Depends(get_current_user),
):
    logger.info(f"Bot status requested by {current_user.username}")
    result = await service.get_status()
    return BotStatusResponse(**dataclasses.asdict(result))


@router.get(
    "/control/status",
    dependencies=[Depends(RequireRead())],
    summary="Get detailed bot status (proxy)",
    description="Proxy to TradingBot /control/status for detailed status including balance/equity.",
)
async def get_bot_detail_status(
    service: BotControlService = Depends(get_bot_control_service),
):
    data = await service.proxy_get("/control/status")
    if data is not None:
        return data
    # Return default when bot is unreachable
    return {
        "status": "stopped",
        "strategy": None,
        "symbols": [],
        "mode": "paper",
        "pending_orders": 0,
        "active_positions": 0,
        "start_time": None,
        "uptime_seconds": 0,
        "cycles": 0,
        "balance": 0,
        "equity": 0,
        "timestamp": None,
    }
    return BotStatusResponse(**dataclasses.asdict(result))


# ============================================================================
# PROXY ENDPOINTS -- pass-through to TradingBot service
# ============================================================================

class PositionSizingRequest(BaseModel):
    """Position sizing calculation request"""
    symbol: str
    side: str = "BUY"
    strategy: Optional[str] = None
    risk_percent: Optional[float] = None


async def _bot_proxy_get(service: BotControlService, path: str) -> Any:
    """Helper: proxy GET to bot, raise 502 if unreachable."""
    data = await service.proxy_get(path)
    if data is None:
        raise HTTPException(status_code=502, detail="TradingBot 서비스에 연결할 수 없습니다")
    return data


async def _bot_proxy_post(service: BotControlService, path: str, body: Optional[Dict] = None) -> Any:
    """Helper: proxy POST to bot, raise 502 if unreachable."""
    data = await service.proxy_post(path, body)
    if data is None:
        raise HTTPException(status_code=502, detail="TradingBot 서비스에 연결할 수 없습니다")
    return data


@router.get(
    "/positions",
    dependencies=[Depends(RequireRead())],
    summary="Get bot positions (proxy)",
)
async def get_bot_positions(
    service: BotControlService = Depends(get_bot_control_service),
):
    return await _bot_proxy_get(service, "/positions")


@router.get(
    "/journal",
    dependencies=[Depends(RequireRead())],
    summary="Get bot trading journal (proxy)",
)
async def get_bot_journal(
    service: BotControlService = Depends(get_bot_control_service),
):
    return await _bot_proxy_get(service, "/journal")


@router.get(
    "/risk/status",
    dependencies=[Depends(RequireRead())],
    summary="Get bot risk status (proxy)",
)
async def get_bot_risk_status(
    service: BotControlService = Depends(get_bot_control_service),
):
    return await _bot_proxy_get(service, "/risk/status")


@router.get(
    "/sentiment",
    dependencies=[Depends(RequireRead())],
    summary="Get bot sentiment cache (proxy)",
)
async def get_bot_sentiment(
    service: BotControlService = Depends(get_bot_control_service),
):
    return await _bot_proxy_get(service, "/sentiment")


@router.post(
    "/position-sizing/calculate",
    dependencies=[Depends(RequireRead())],
    summary="Calculate position size (proxy)",
)
async def calculate_position_size(
    request: PositionSizingRequest,
    service: BotControlService = Depends(get_bot_control_service),
):
    return await _bot_proxy_post(service, "/position-sizing/calculate", request.model_dump())


@router.get(
    "/execution/algorithms",
    dependencies=[Depends(RequireRead())],
    summary="Get execution algorithms (proxy)",
)
async def get_execution_algorithms(
    service: BotControlService = Depends(get_bot_control_service),
):
    return await _bot_proxy_get(service, "/execution/algorithms")


@router.post(
    "/execution/simulate",
    dependencies=[Depends(RequireRead())],
    summary="Simulate execution (proxy)",
)
async def simulate_execution(
    request: Dict[str, Any],
    service: BotControlService = Depends(get_bot_control_service),
):
    return await _bot_proxy_post(service, "/execution/simulate", request)
