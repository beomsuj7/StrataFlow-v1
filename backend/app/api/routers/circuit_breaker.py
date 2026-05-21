"""
Circuit Breaker Management API Router

Provides endpoints for monitoring and controlling circuit breakers.
All business logic delegated to domain functions + CircuitBreakerMgmtService.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from shared.core.logger import get_logger
from app.api.dependencies import get_circuit_breaker_mgmt_service
from app.infrastructure.security import RequireAdmin
from app.application.services.circuit_breaker_mgmt_service import (
    CircuitBreakerMgmtService,
)
from shared.core.resilience.trading_lock import TradingLock, TradingLockReason

logger = get_logger(__name__)

router = APIRouter(
    prefix="/circuit-breaker",
    tags=["Circuit Breaker Management"],
    dependencies=[Depends(RequireAdmin())],
)


# =====================================
# Schemas (Pydantic -- presentation layer)
# =====================================

class CircuitBreakerStatus(BaseModel):
    """Circuit breaker status response"""
    name: str = Field(..., description="Circuit breaker name")
    state: str = Field(..., description="Current state: CLOSED, OPEN, or HALF_OPEN")
    failure_count: int = Field(..., description="Number of consecutive failures")
    success_count: int = Field(..., description="Number of consecutive successes in half-open state")
    last_failure_time: Optional[float] = Field(None, description="Timestamp of last failure")
    is_open: bool = Field(..., description="True if circuit is open (blocking requests)")
    is_closed: bool = Field(..., description="True if circuit is closed (normal operation)")


class CircuitBreakerListResponse(BaseModel):
    """List of all circuit breakers"""
    count: int = Field(..., description="Total number of circuit breakers")
    circuit_breakers: List[CircuitBreakerStatus] = Field(..., description="Circuit breaker statuses")


class CircuitBreakerResetResponse(BaseModel):
    """Circuit breaker reset response"""
    name: str = Field(..., description="Circuit breaker name")
    previous_state: str = Field(..., description="State before reset")
    current_state: str = Field(..., description="State after reset")
    message: str = Field(..., description="Reset confirmation message")


class AllCircuitBreakersResetResponse(BaseModel):
    """All circuit breakers reset response"""
    reset_count: int = Field(..., description="Number of circuit breakers reset")
    message: str = Field(..., description="Reset confirmation message")


# =====================================
# Endpoints
# =====================================

@router.get(
    "/status",
    response_model=CircuitBreakerListResponse,
    summary="Get all circuit breaker statuses",
    description="""
    Retrieve the status of all circuit breakers in the system.
    
    This endpoint provides real-time information about circuit breaker states,
    which is critical for monitoring system health and identifying failing services.
    
    **Use cases:**
    - Monitor which services are experiencing issues
    - Check if circuit breakers are blocking requests
    - Analyze failure patterns across services
    """,
)
async def get_circuit_breaker_statuses(
    service: CircuitBreakerMgmtService = Depends(get_circuit_breaker_mgmt_service),
) -> CircuitBreakerListResponse:
    """Get status of all circuit breakers."""
    statuses = service.get_all_statuses()
    logger.info("Retrieved circuit breaker statuses", count=len(statuses))
    return CircuitBreakerListResponse(
        count=len(statuses),
        circuit_breakers=[
            CircuitBreakerStatus(**dataclasses.asdict(s)) for s in statuses
        ],
    )


@router.get(
    "/status/{breaker_name}",
    response_model=CircuitBreakerStatus,
    summary="Get specific circuit breaker status",
    description="""
    Retrieve the status of a specific circuit breaker by name.
    
    Common circuit breaker names:
    - `database` - Database connection pool
    - `kis_api` - KIS API client
    - `redis` - Redis cache
    - `elasticsearch` - Elasticsearch client
    - `crawler_api` - Crawler service API
    """,
)
async def get_circuit_breaker_status(
    breaker_name: str,
    service: CircuitBreakerMgmtService = Depends(get_circuit_breaker_mgmt_service),
) -> CircuitBreakerStatus:
    """Get status of a specific circuit breaker."""
    detail = service.get_status(breaker_name)
    logger.info(
        "Retrieved circuit breaker status",
        breaker_name=breaker_name,
        state=detail.state,
    )
    return CircuitBreakerStatus(**dataclasses.asdict(detail))


@router.post(
    "/reset/{breaker_name}",
    response_model=CircuitBreakerResetResponse,
    summary="Manually reset a circuit breaker",
    description="""
    Manually reset a circuit breaker to CLOSED state.
    
    **[WARN] Warning:** This should only be used when you're confident the underlying
    service has recovered. Resetting a circuit breaker prematurely can lead to
    cascade failures.
    
    **Use cases:**
    - After manually fixing a service issue
    - During scheduled maintenance completion
    - Testing circuit breaker behavior
    
    **Admin/Operations only** - This endpoint should be restricted to administrators.
    """,
)
async def reset_circuit_breaker(
    breaker_name: str,
    service: CircuitBreakerMgmtService = Depends(get_circuit_breaker_mgmt_service),
) -> CircuitBreakerResetResponse:
    """Manually reset a specific circuit breaker."""
    result = service.reset_breaker(breaker_name)
    logger.warning(
        "Circuit breaker manually reset",
        breaker_name=breaker_name,
        previous_state=result.previous_state,
        current_state=result.current_state,
    )
    return CircuitBreakerResetResponse(**dataclasses.asdict(result))


@router.post(
    "/reset-all",
    response_model=AllCircuitBreakersResetResponse,
    summary="Reset all circuit breakers",
    description="""
    Reset ALL circuit breakers in the system to CLOSED state.
    
    **[WARN] DANGER:** This is a destructive operation that affects all services.
    Use with extreme caution!
    
    **Use cases:**
    - System-wide recovery after major incident
    - Environment restart/initialization
    - Emergency override
    
    **Admin/Operations only** - This endpoint should be heavily restricted.
    """,
)
async def reset_all_breakers(
    service: CircuitBreakerMgmtService = Depends(get_circuit_breaker_mgmt_service),
) -> AllCircuitBreakersResetResponse:
    """Reset all circuit breakers (dangerous operation)."""
    result = service.reset_all()
    logger.warning("All circuit breakers manually reset", count=result.reset_count)
    return AllCircuitBreakersResetResponse(**dataclasses.asdict(result))


@router.get(
    "/health-check",
    response_model=Dict[str, Any],
    summary="Check if any circuit breakers are open",
    description="""
    Quick health check to see if any circuit breakers are currently open.
    
    Returns:
    - `healthy`: True if all circuits are closed, False otherwise
    - `open_circuits`: List of circuit breaker names that are open
    - `total_circuits`: Total number of circuit breakers
    """,
)
async def circuit_breaker_health_check(
    service: CircuitBreakerMgmtService = Depends(get_circuit_breaker_mgmt_service),
) -> Dict[str, Any]:
    """Check if any circuit breakers are open."""
    summary = service.health_check()
    logger.info(
        "Circuit breaker health check",
        healthy=summary.healthy,
        open_count=len(summary.open_circuits),
        total_count=summary.total_circuits,
    )
    return dataclasses.asdict(summary)


@router.post(
    "/{service_name}/force-open",
    response_model=CircuitBreakerResetResponse,
    summary="Force-open a circuit breaker",
    description="""
    Manually force a circuit breaker into the OPEN state, blocking all requests
    to the underlying service.

    **[WARN] Warning:** This will immediately stop all traffic to the named service.
    Use this for emergency isolation or planned maintenance.

    **Admin only.**
    """,
)
async def force_open_circuit_breaker(
    service_name: str,
    service: CircuitBreakerMgmtService = Depends(get_circuit_breaker_mgmt_service),
) -> CircuitBreakerResetResponse:
    """Force-open a specific circuit breaker."""
    result = service.force_open(service_name)
    logger.warning(
        "Circuit breaker force-opened",
        breaker_name=service_name,
        previous_state=result.previous_state,
    )
    return CircuitBreakerResetResponse(**dataclasses.asdict(result))


@router.get(
    "/events",
    response_model=Dict[str, Any],
    summary="Get circuit breaker event log",
    description="""
    Retrieve the recent event log for circuit breaker state changes.

    Events are stored in-memory (up to 200 most recent) and include:
    - State transitions (CLOSED -> OPEN, OPEN -> HALF_OPEN, etc.)
    - Manual resets and force-open actions

    Useful for post-incident analysis and operational monitoring.
    """,
)
async def get_circuit_breaker_events(
    limit: int = 50,
    breaker_name: Optional[str] = None,
    service: CircuitBreakerMgmtService = Depends(get_circuit_breaker_mgmt_service),
) -> Dict[str, Any]:
    """Get recent circuit breaker events"""
    events = service.get_events(limit=limit, breaker_name=breaker_name)
    return {
        "count": len(events),
        "events": [dataclasses.asdict(e) for e in events],
    }


# =====================================
# Trading Lock Schemas
# =====================================


class TradingLockStatusResponse(BaseModel):
    """Trading lock status response."""
    locked: bool = Field(..., description="Whether trading is currently locked")
    reason: Optional[str] = Field(None, description="Lock reason if locked")
    locked_at: Optional[str] = Field(None, description="ISO timestamp of lock acquisition")
    locked_by: Optional[str] = Field(None, description="Who/what acquired the lock")


class TradingLockRequest(BaseModel):
    """Request to lock/unlock trading."""
    action: str = Field(..., description="'lock' or 'unlock'")
    reason: Optional[str] = Field(
        "MANUAL_ADMIN",
        description="Lock reason (only for 'lock' action): "
                    "KIS_DOWN, LS_DOWN, ALL_PROVIDERS_DOWN, KILL_SWITCH, MANUAL_ADMIN, MAINTENANCE",
    )


class TradingLockActionResponse(BaseModel):
    """Response after lock/unlock action."""
    success: bool = Field(..., description="Whether the action succeeded")
    action: str = Field(..., description="Action performed: 'lock' or 'unlock'")
    message: str = Field(..., description="Result message")


# =====================================
# Trading Lock Endpoints
# =====================================


@router.get(
    "/trading-lock",
    response_model=TradingLockStatusResponse,
    summary="Get global trading lock status",
    description="""
    Check whether global trading is currently locked.

    When locked, **no orders** will be submitted to any broker API.
    Paper trades still execute for tracking purposes.
    """,
)
async def get_trading_lock_status() -> TradingLockStatusResponse:
    """Get current trading lock status."""
    lock = TradingLock()
    is_locked = await lock.is_locked()
    status = await lock.get_status() if is_locked else None

    return TradingLockStatusResponse(
        locked=is_locked,
        reason=status.get("reason") if status else None,
        locked_at=status.get("locked_at") if status else None,
        locked_by=status.get("locked_by") if status else None,
    )


@router.post(
    "/trading-lock",
    response_model=TradingLockActionResponse,
    summary="Lock/unlock global trading",
    description="""
    Manually lock or unlock global trading.

    **Lock**: Immediately prevents all order submission across all services.
    **Unlock**: Resumes normal trading operations.

    **Admin only.**
    """,
)
async def set_trading_lock(request: TradingLockRequest) -> TradingLockActionResponse:
    """Lock or unlock global trading."""
    lock = TradingLock()

    if request.action == "lock":
        reason_str = request.reason or "MANUAL_ADMIN"
        try:
            reason = TradingLockReason(reason_str)
        except ValueError:
            reason = TradingLockReason.MANUAL_ADMIN

        success = await lock.force_lock(reason, locked_by="admin_api")
        return TradingLockActionResponse(
            success=success,
            action="lock",
            message=f"Trading locked: {reason.value}" if success else "Failed to acquire lock",
        )

    elif request.action == "unlock":
        success = await lock.unlock(unlocked_by="admin_api")
        return TradingLockActionResponse(
            success=success,
            action="unlock",
            message="Trading unlocked" if success else "Lock was already released",
        )

    else:
        return TradingLockActionResponse(
            success=False,
            action=request.action,
            message=f"Invalid action: {request.action}. Use 'lock' or 'unlock'.",
        )
