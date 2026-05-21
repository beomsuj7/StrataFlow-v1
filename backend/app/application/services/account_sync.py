"""

Account Synchronization Service

Synchronize local DB account balance with external/simulation account balance.



Refactored (Cycle 17): all infrastructure dependencies injected via callables

and repository interfaces.  Business logic delegated to domain pure functions

in ``account_sync_data``.

"""

from decimal import Decimal

from typing import Awaitable, Callable, List, Optional, Dict, Any

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field



from shared.core.logger import get_logger

from shared.core.exceptions import TradingPlatformError



from app.domain.entities.account_sync_data import (

    ExternalPosition,

    SyncResult,

    compute_balance_difference,

    should_update_balance,

    compute_position_diffs,

    build_sync_result,

)

from shared.core.timezone import KST

from app.domain.repositories.account_repository import IAccountRepository

from app.domain.repositories.position_repository import IPositionRepository



logger = get_logger(__name__)





def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)





# --- Pydantic Schemas (API layer, kept here for router import compat) ---
class AccountSyncRequest(BaseModel):

    """Request schema for account synchronization"""



    model_config = ConfigDict(

        json_schema_extra={

            "example": {

                "account_number": "50123456-01",

                "force_sync": False,

                "sync_positions": True,

            }

        },

    )



    account_number: str = Field(..., min_length=1, description="Account number to sync")

    force_sync: bool = Field(default=False, description="Force sync even if recently synced")

    sync_positions: bool = Field(default=True, description="Also sync positions")





class BalanceDifference(BaseModel):

    """Balance difference details"""



    model_config = ConfigDict(

        json_schema_extra={

            "example": {

                "previous_cash": 10000000,

                "current_cash": 9500000,

                "difference": -500000,

                "difference_pct": -5.0,

            }

        },

    )



    previous_cash: Decimal = Field(..., description="Previous cash balance")

    current_cash: Decimal = Field(..., description="Current cash balance from external source")

    difference: Decimal = Field(..., description="Difference (current - previous)")

    difference_pct: Decimal = Field(..., description="Difference percentage")





class PositionSyncDetail(BaseModel):

    """Position synchronization detail"""



    model_config = ConfigDict(

        json_schema_extra={

            "example": {

                "symbol": "005930",

                "local_quantity": 10,

                "external_quantity": 12,

                "synced": True,

                "updated": True,

            }

        },

    )



    symbol: str

    local_quantity: int

    external_quantity: int

    synced: bool

    updated: bool





class AccountSyncResponse(BaseModel):

    """Response schema for account synchronization"""



    model_config = ConfigDict(

        json_schema_extra={

            "example": {

                "success": True,

                "account_number": "50123456-01",

                "timestamp": "2024-01-01T10:00:00Z",

                "balance_updated": True,

                "balance_diff": {

                    "previous_cash": 10000000,

                    "current_cash": 9500000,

                    "difference": -500000,

                    "difference_pct": -5.0,

                },

                "positions_synced": 3,

                "positions_updated": 1,

                "position_details": [],

                "warnings": [],

                "errors": [],

            }

        },

    )



    success: bool = Field(..., description="Synchronization success status")

    account_number: str = Field(..., description="Account number synced")

    timestamp: datetime = Field(

        default_factory=lambda: _now_kst(),

        description="Sync timestamp",

    )



    balance_updated: bool = Field(..., description="Whether balance was updated")

    balance_diff: Optional[BalanceDifference] = None



    positions_synced: int = Field(default=0, description="Number of positions synced")

    positions_updated: int = Field(default=0, description="Number of positions updated")

    position_details: list[PositionSyncDetail] = Field(default_factory=list)



    warnings: list[str] = Field(default_factory=list, description="Sync warnings")

    errors: list[str] = Field(default_factory=list, description="Sync errors")





# --- Type aliases for DI callables ---
FetchBalanceFn = Callable[[], Awaitable[Decimal]]

"""Fetch external cash balance from broker (KIS account credentials baked in)."""



FetchPositionsFn = Callable[[], Awaitable[List[ExternalPosition]]]

"""Fetch external open positions from broker (KIS account credentials baked in)."""





class AccountSyncService:

    """

    Service for synchronizing local database account information

    with an external broker.



    All infrastructure dependencies are injected:

    - ``account_repo`` / ``position_repo``: persistence via domain interfaces

    - ``fetch_balance_fn`` / ``fetch_positions_fn``: broker API via callables

    """



    def __init__(

        self,

        account_repo: IAccountRepository,

        position_repo: IPositionRepository,

        fetch_balance_fn: FetchBalanceFn,

        fetch_positions_fn: FetchPositionsFn,

    ):

        self._account_repo = account_repo

        self._position_repo = position_repo

        self._fetch_balance = fetch_balance_fn

        self._fetch_positions = fetch_positions_fn



    async def sync_account(

        self,

        account_number: str,

        sync_positions: bool = True,

    ) -> SyncResult:

        """Synchronize account balance (and optionally positions).



        Returns a domain ``SyncResult`` value object.

        """

        logger.info("Starting account sync for %s", account_number)



        warnings: list[str] = []

        errors: list[str] = []



        try:

            # 1. Fetch local account (should already exist via ensure_account)

            account = await self._account_repo.get_by_account_number(account_number)

            if account is None:

                raise TradingPlatformError(

                    f"Account {account_number} not found in local DB. "

                    "Please save your account number in settings first.",

                    "ACCOUNT_NOT_FOUND",

                )



            previous_cash = account.cash_balance



            # 2. Fetch external balance

            external_balance = await self._fetch_balance()



            # 3. Compute difference (domain pure function)

            balance_diff = compute_balance_difference(previous_cash, external_balance)



            # 4. Update local balance if needed (domain pure function for decision)

            balance_updated = should_update_balance(balance_diff)

            if balance_updated:

                # Preserve reserved cash (funds locked by pending BUY orders).

                # reserved_cash = cash_balance - available_cash; setting

                # available_cash = external_balance would silently wipe all

                # pending-order reservations, allowing double-spending.

                reserved = account.reserved_cash  # cash_balance - available_cash

                account.cash_balance = external_balance

                account.available_cash = max(Decimal("0"), external_balance - reserved)

                account.updated_at = _now_kst()

                await self._account_repo.update(account)

                logger.info(

                    "Balance updated: %s -> %s (diff: %s, %s%%)",

                    previous_cash,

                    external_balance,

                    balance_diff.difference,

                    balance_diff.difference_pct,

                )

            else:

                logger.info("Balance unchanged: %s", previous_cash)



            # 5. Sync positions if requested

            position_diffs = []

            if sync_positions:

                position_diffs, pos_warnings = await self._sync_positions(account)

                warnings.extend(pos_warnings)



            return build_sync_result(

                success=True,

                balance_updated=balance_updated,

                balance_diff=balance_diff,

                position_diffs=position_diffs,

                warnings=warnings,

                errors=errors,

            )



        except Exception as e:

            logger.error("Account sync failed: %s", e, exc_info=True)

            errors.append(str(e))

            return build_sync_result(

                success=False,

                balance_updated=False,

                balance_diff=None,

                position_diffs=[],

                warnings=warnings,

                errors=errors,

            )



# --- Private helpers ---


    async def _sync_positions(self, account):

        """Reconcile local positions with external broker positions."""

        from app.domain.entities.account_sync_data import PositionDiff



        try:

            # Local positions via repository

            local_positions = await self._position_repo.list_by_account(

                account.id, include_closed=False

            )

            local_map = {p.symbol: p for p in local_positions}



            # External positions via callable

            external_raw = await self._fetch_positions()

            external_qty_map = {ep.symbol: ep.quantity for ep in external_raw}

            # Full lookup to preserve current_price / average_price from broker

            external_pos_map = {ep.symbol: ep for ep in external_raw}



            # Compute diffs (domain pure function)

            local_qty_map = {p.symbol: p.quantity for p in local_positions}

            position_diffs, warnings = compute_position_diffs(local_qty_map, external_qty_map)



            # Apply updates to local positions

            for diff in position_diffs:

                local_pos = local_map.get(diff.symbol)

                ext = external_pos_map.get(diff.symbol)



# --- New external position: create local counterpart ---
                if local_pos is None:

                    if ext and ext.quantity > 0:

                        try:

                            from app.domain.entities.position import Position



                            new_pos = Position(

                                account_id=account.id,

                                symbol=diff.symbol,

                                quantity=ext.quantity,

                                average_price=ext.average_price or Decimal("0"),

                                current_price=ext.current_price,

                            )

                            await self._position_repo.create(new_pos)

                            warnings.append(

                                f"Created local position for external symbol {diff.symbol} "

                                f"(qty={ext.quantity})"

                            )

                        except Exception as create_err:

                            warnings.append(

                                f"Failed to create local position for {diff.symbol}: {create_err}"

                            )

                    continue



                if diff.updated and diff.external_qty == 0:

                    # Position closed externally

                    local_pos.closed_at = _now_kst()

                    await self._position_repo.update(local_pos)

                    continue



                needs_save = False



                if diff.updated and diff.external_qty > 0:

                    # Quantity changed ? update quantity and average_price

                    local_pos.quantity = diff.external_qty

                    if ext and ext.average_price:

                        local_pos.average_price = ext.average_price

                    needs_save = True



                # Always refresh current_price from broker (changes every tick)

                if ext and ext.current_price is not None:

                    if local_pos.current_price != ext.current_price:

                        local_pos.current_price = ext.current_price

                        needs_save = True



                if needs_save:

                    local_pos.last_updated = _now_kst()

                    await self._position_repo.update(local_pos)



            return position_diffs, warnings



        except Exception as e:

            logger.error("Position sync failed: %s", e, exc_info=True)

            return [], [f"Position sync error: {e}"]


# ======================================================================
# KIS Factory Helpers for DI Callables
# ======================================================================

def create_kis_fetch_balance_fn() -> FetchBalanceFn:
    """Return an async callable that fetches cash balance from KIS
    ``inquire_balance`` and returns a Decimal.
    """
    import asyncio as _aio

    async def _fetch() -> Decimal:
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await _aio.to_thread(dsf.inquire_balance)
        ka.smart_sleep()
        if df is not None and not df.empty:
            # The balance response has a deposit field
            dep_col = next(
                (c for c in df.columns if "dnca_tot_amt" in c.lower() or "deposit" in c.lower()),
                None,
            )
            if dep_col is not None:
                return Decimal(str(df.iloc[0][dep_col]).replace(",", ""))
        return Decimal("0")

    return _fetch


def create_kis_fetch_positions_fn() -> FetchPositionsFn:
    """Return an async callable that fetches open positions from KIS
    ``inquire_balance`` and returns a list of ``ExternalPosition``.
    """
    import asyncio as _aio

    async def _fetch() -> List["ExternalPosition"]:
        from app.domain.entities.account_sync_data import ExternalPosition
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await _aio.to_thread(dsf.inquire_balance)
        ka.smart_sleep()
        positions = []
        if df is not None and not df.empty:
            for _, row in df.iterrows():
                sym = str(row.get("pdno", ""))
                qty_val = row.get("hldg_qty", row.get("ord_psbl_qty", 0))
                avg_val = row.get("pchs_avg_pric", 0)
                cur_val = row.get("prpr", 0)
                try:
                    qty = int(float(str(qty_val).replace(",", "")))
                    avg_price = Decimal(str(avg_val).replace(",", ""))
                    cur_price = Decimal(str(cur_val).replace(",", ""))
                    if sym and qty > 0:
                        positions.append(ExternalPosition(
                            symbol=sym,
                            quantity=qty,
                            average_price=avg_price,
                            current_price=cur_price,
                        ))
                except (ValueError, TypeError):
                    pass
        return positions

    return _fetch

