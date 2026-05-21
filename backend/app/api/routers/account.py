"""Account router -- thin presentation layer.

Delegates balance/positions queries to :class:`AccountManagementService`
and account sync to :class:`AccountSyncService`.  No direct DB access.
The global error handler converts domain exceptions
(``RecordNotFoundError`` -> 404, ``AuthenticationError`` -> 401/403).
"""

from dataclasses import asdict
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_account_management_service, get_account_sync_service
from app.application.services.account_management_service import AccountManagementService
from app.application.services.account_sync import (
    AccountSyncRequest,
    AccountSyncResponse,
    AccountSyncService,
    BalanceDifference,
    PositionSyncDetail,
)
from app.infrastructure.security import RequireRead, RequireTrade, get_current_user, User
from shared.core.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/account", tags=["Account"])


@router.post(
    "/sync",
    response_model=AccountSyncResponse,
    status_code=status.HTTP_200_OK,
    summary="Synchronize account with external source",
    dependencies=[Depends(RequireTrade())],
)
async def sync_account(
    request: AccountSyncRequest,
    current_user: User = Depends(get_current_user),
    mgmt_service: AccountManagementService = Depends(get_account_management_service),
    sync_service: AccountSyncService = Depends(get_account_sync_service),
):
    """Synchronize account balance and positions with external source.

    Ensures the account exists in local DB (auto-creates if needed),
    then delegates the actual sync to :class:`AccountSyncService`.
    """
    # Ensure account exists (auto-create if first sync)
    await mgmt_service.ensure_account(request.account_number, current_user.id)

    result = await sync_service.sync_account(
        account_number=request.account_number,
        sync_positions=request.sync_positions,
    )

    # Convert domain SyncResult -> API response
    balance_diff = None
    if result.balance_diff is not None:
        balance_diff = BalanceDifference(
            previous_cash=result.balance_diff.previous_cash,
            current_cash=result.balance_diff.current_cash,
            difference=result.balance_diff.difference,
            difference_pct=result.balance_diff.difference_pct,
        )

    position_details = [
        PositionSyncDetail(
            symbol=d.symbol,
            local_quantity=d.local_qty,
            external_quantity=d.external_qty,
            synced=d.synced,
            updated=d.updated,
        )
        for d in result.position_details
    ]

    logger.info(
        "Account sync completed: balance_updated=%s, positions_synced=%s",
        result.balance_updated,
        result.positions_synced,
    )

    return AccountSyncResponse(
        success=result.success,
        account_number=request.account_number,
        timestamp=result.timestamp,
        balance_updated=result.balance_updated,
        balance_diff=balance_diff,
        positions_synced=result.positions_synced,
        positions_updated=result.positions_updated,
        position_details=position_details,
        warnings=result.warnings,
        errors=result.errors,
    )


@router.get(
    "/{account_number}/balance",
    status_code=status.HTTP_200_OK,
    summary="Get account balance",
    description="Retrieve current account balance from local DB. **Requires READ scope.**",
    dependencies=[Depends(RequireRead())],
)
async def get_account_balance(
    account_number: str,
    current_user: User = Depends(get_current_user),
    service: AccountManagementService = Depends(get_account_management_service),
) -> Dict[str, Any]:
    """Get account balance (local DB only, auto-creates account if needed)."""
    await service.ensure_account(account_number, current_user.id)
    view = await service.get_balance(account_number, current_user.id)
    return asdict(view)


@router.get(
    "/{account_number}/positions",
    status_code=status.HTTP_200_OK,
    summary="Get account positions",
    description="Retrieve all open positions for an account. **Requires READ scope.**",
    dependencies=[Depends(RequireRead())],
)
async def get_account_positions(
    account_number: str,
    include_closed: bool = False,
    current_user: User = Depends(get_current_user),
    service: AccountManagementService = Depends(get_account_management_service),
) -> List[Dict[str, Any]]:
    """Get account positions (local DB only, auto-creates account if needed)."""
    await service.ensure_account(account_number, current_user.id)
    views = await service.get_positions(
        account_number, current_user.id, include_closed
    )
    return [asdict(v) for v in views]
