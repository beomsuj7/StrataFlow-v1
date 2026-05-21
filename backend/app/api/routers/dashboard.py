"""Dashboard BFF (Backend For Frontend) router.

Provides a single ``/dashboard/summary`` endpoint that aggregates data from
multiple backend services in parallel, reducing frontend request waterfall.
"""

import asyncio
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.dependencies import (
    get_account_management_service,
    get_order_management_service,
    get_strategy_service,
    get_bot_control_service,
    get_db_session,
)
from app.application.services.account_management_service import AccountManagementService
from app.application.services.order_management_service import OrderManagementService
from app.infrastructure.security import RequireRead, get_current_user, User
from sqlalchemy.ext.asyncio import AsyncSession
from shared.core.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


class DashboardSummaryResponse(BaseModel):
    """Combined dashboard data."""
    balance: Optional[Dict[str, Any]] = None
    positions: List[Dict[str, Any]] = []
    recent_orders: List[Dict[str, Any]] = []
    filled_orders: List[Dict[str, Any]] = []
    strategies: List[Dict[str, Any]] = []
    bot_status: Optional[Dict[str, Any]] = None
    win_rate: Optional[Dict[str, Any]] = None
    errors: Dict[str, str] = {}


@router.get(
    "/summary",
    response_model=DashboardSummaryResponse,
    summary="Get aggregated dashboard data",
    description="Returns combined balance, positions, orders, strategies, " 
                "bot status, and win rate in a single response.",
    dependencies=[Depends(RequireRead())],
)
async def get_dashboard_summary(
    account_number: str = Query(..., description="Account number"),
    orders_limit: int = Query(10, ge=1, le=50, description="Recent orders limit"),
    filled_limit: int = Query(200, ge=1, le=500, description="Filled orders limit for win-rate"),
    current_user: User = Depends(get_current_user),
    account_service: AccountManagementService = Depends(get_account_management_service),
    order_service: OrderManagementService = Depends(get_order_management_service),
    strategy_service=Depends(get_strategy_service),
    bot_service=Depends(get_bot_control_service),
) -> DashboardSummaryResponse:
    """Fetch all dashboard data in parallel."""
    errors: Dict[str, str] = {}

    async def fetch_balance():
        try:
            view = await account_service.get_balance(account_number, current_user.id)
            return asdict(view)
        except Exception as e:
            errors["balance"] = str(e)
            return None

    async def fetch_positions():
        try:
            views = await account_service.get_positions(
                account_number, current_user.id, include_closed=False
            )
            return [asdict(v) for v in views]
        except Exception as e:
            errors["positions"] = str(e)
            return []

    async def fetch_recent_orders():
        try:
            orders = await order_service.list_orders(
                user_id=current_user.id, limit=orders_limit
            )
            return [o.model_dump(mode="json") if hasattr(o, "model_dump") else asdict(o) for o in orders]
        except Exception as e:
            errors["recent_orders"] = str(e)
            return []

    async def fetch_filled_orders():
        try:
            orders = await order_service.list_orders(
                user_id=current_user.id, status_filter="FILLED", limit=filled_limit
            )
            return [o.model_dump(mode="json") if hasattr(o, "model_dump") else asdict(o) for o in orders]
        except Exception as e:
            errors["filled_orders"] = str(e)
            return []

    async def fetch_strategies():
        try:
            strats = await strategy_service.list_strategies(user_id=current_user.id)
            return [s.model_dump(mode="json") if hasattr(s, "model_dump") else asdict(s) for s in strats]
        except Exception as e:
            errors["strategies"] = str(e)
            return []

    async def fetch_bot_status():
        try:
            status = await bot_service.get_status()
            if hasattr(status, "model_dump"):
                return status.model_dump(mode="json")
            elif hasattr(status, "__dict__"):
                import json
                return json.loads(json.dumps(status.__dict__, default=str))
            return status
        except Exception as e:
            errors["bot_status"] = str(e)
            return None

    # Execute all fetches concurrently
    (
        balance,
        positions,
        recent_orders,
        filled_orders,
        strategies,
        bot_status,
    ) = await asyncio.gather(
        fetch_balance(),
        fetch_positions(),
        fetch_recent_orders(),
        fetch_filled_orders(),
        fetch_strategies(),
        fetch_bot_status(),
    )

    # Calculate win rate from filled SELL orders server-side
    win_rate = _calculate_win_rate(filled_orders)

    return DashboardSummaryResponse(
        balance=balance,
        positions=positions,
        recent_orders=recent_orders,
        filled_orders=filled_orders,
        strategies=strategies,
        bot_status=bot_status,
        win_rate=win_rate,
        errors=errors,
    )


def _calculate_win_rate(filled_orders: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Calculate win rate from filled SELL orders.

    Uses fill_price vs order_price heuristic for each SELL order.
    """
    if not filled_orders:
        return None

    wins = 0
    losses = 0
    total_profit = 0.0

    for order in filled_orders:
        side = (order.get("side") or "").upper()
        if side != "SELL":
            continue

        fill_price = float(order.get("average_fill_price") or 0)
        order_price = float(order.get("price") or 0)
        quantity = float(order.get("filled_quantity") or order.get("quantity") or 0)

        if fill_price <= 0 or order_price <= 0:
            continue

        pnl = (fill_price - order_price) * quantity
        total_profit += pnl

        if pnl > 0:
            wins += 1
        elif pnl < 0:
            losses += 1

    total = wins + losses
    if total == 0:
        return None

    return {
        "rate": round((wins / total) * 100, 1),
        "wins": wins,
        "losses": losses,
        "total": total,
        "total_profit": round(total_profit, 2),
    }
