"""
Trading API Router
Endpoints for trading operations (orders, positions, etc.)
**Protected by JWT Authentication - TRADE scope required**
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status as http_status, Header

from shared.core.logger import get_logger
from app.api.dependencies import (
    get_idempotency_manager,
    get_order_management_service,
    get_create_order_service,
    get_validate_order_use_case,
    get_rebalancing_service,
    get_stock_service,
)
from app.api.schemas import (
    OrderCreateRequest,
    OrderModifyRequest,
    OrderResponse,
    SuccessResponse,
)
from app.application.services.order_validation import (
    OrderValidationRequest,
    OrderValidationResponse,
)
from app.application.services.rebalancing import (
    RebalancingService,
    RebalancingRequest,
    RebalancingResponse,
)
from app.application.services.order_management_service import OrderManagementService
from app.application.services.create_order_service import CreateOrderService
from app.application.services.validate_order_use_case import ValidateOrderUseCase
from app.infrastructure.cache.idempotency import IdempotencyManager, IdempotencyKeyError
from app.infrastructure.security import RequireTrade, User, get_current_user
from app.domain.entities.trading_order import (
    OrderResponseData,
    build_order_response_data,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/trading", tags=["Trading"])


# -- Helpers ----------------------------------------------------

def _to_response(data: OrderResponseData) -> OrderResponse:
    """Convert domain OrderResponseData VO -> Pydantic OrderResponse."""
    return OrderResponse(
        id=data.id,
        account_id=data.account_id,
        symbol=data.symbol,
        side=data.side,
        order_type=data.order_type,
        quantity=data.quantity,
        filled_quantity=data.filled_quantity,
        price=data.price,
        average_fill_price=data.average_fill_price,
        status=data.status,
        broker_order_id=data.broker_order_id,
        rejection_reason=data.rejection_reason,
        strategy_id=data.strategy_id,
        stop_loss=data.stop_loss,
        take_profit=data.take_profit,
        created_at=data.created_at,
        updated_at=data.updated_at,
    )


# =====================================
# Order Management Endpoints
# =====================================

@router.post(
    "/orders/validate",
    response_model=OrderValidationResponse,
    status_code=http_status.HTTP_200_OK,
    summary="Validate order before submission",
    description="Pre-validate an order to check if it can be executed. **Requires TRADE scope.**",
    dependencies=[Depends(RequireTrade())]
)
async def validate_order(
    request: OrderValidationRequest,
    current_user: User = Depends(get_current_user),
    use_case: ValidateOrderUseCase = Depends(get_validate_order_use_case),
):
    """Validate order before submission.

    Delegates all orchestration (broker connection, balance/position fetch,
    market price lookup, domain validation) to :class:`ValidateOrderUseCase`.

    **Authentication Required**: JWT token with TRADE scope
    """
    logger.info(
        "Order validation requested",
        user_id=current_user.id,
        username=current_user.username,
        symbol=request.symbol,
        side=request.side.value,
    )

    response = await use_case.execute(request)

    logger.info(
        "Order validation completed",
        user_id=current_user.id,
        symbol=request.symbol,
        valid=response.validation.valid,
        errors=len(response.validation.errors),
        warnings=len(response.validation.warnings),
    )

    return response
    # BrokerUnavailableError -> global handler (ServiceUnavailableError -> 503)


@router.post(
    "/orders",
    response_model=OrderResponse,
    status_code=http_status.HTTP_201_CREATED,
    summary="Place a new order",
    description="""
    Submit a new trading order (buy or sell).
    
    **Idempotency:**
    - Include `Idempotency-Key` header to prevent duplicate orders
    - If request with same key is already processing: returns 409 Conflict
    - If request with same key completed: returns cached response (200 OK)
    - Key is valid for 24 hours
    
    **Requires TRADE scope.**
    """,
    dependencies=[Depends(RequireTrade())]
)
async def create_order(
    request: OrderCreateRequest,
    current_user: User = Depends(get_current_user),
    create_svc: "CreateOrderService" = Depends(get_create_order_service),
    idempotency_manager: IdempotencyManager = Depends(get_idempotency_manager),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
):
    """Place a new trading order with idempotency protection.

    **Requires TRADE scope.**
    """
    # -- Idempotency guard (HTTP-level concern) ----------------
    if idempotency_key:
        try:
            cached = await idempotency_manager.check_key(idempotency_key, namespace="order")
            if cached:
                logger.info("Returning cached order response", key=idempotency_key)
                return cached
            await idempotency_manager.mark_processing(idempotency_key, namespace="order")
        except IdempotencyKeyError as e:
            raise HTTPException(
                status_code=http_status.HTTP_409_CONFLICT,
                detail={"message": str(e), "idempotency_key": idempotency_key, "error_code": "DUPLICATE_REQUEST"},
            )

    try:
        response_data = await create_svc.execute(
            user_id=str(current_user.id),
            symbol=request.symbol,
            side=request.side.value if hasattr(request.side, 'value') else str(request.side),
            quantity=request.quantity,
            price=request.price,
            order_type=request.order_type.value if hasattr(request.order_type, 'value') else str(request.order_type),
            strategy_id=request.strategy_id,
            stop_loss=request.stop_loss,
            take_profit=request.take_profit,
        )
        response = _to_response(response_data)

        # Cache successful response
        if idempotency_key:
            await idempotency_manager.store_response(
                idempotency_key, response.model_dump(), namespace="order",
            )

        return response

    except Exception:
        # Cleanup idempotency key on ANY failure so the client can retry
        if idempotency_key:
            await idempotency_manager.clear_processing(idempotency_key, namespace="order")
        raise  # Re-raise to global handler (maps domain exceptions -> proper HTTP codes)


@router.patch(
    "/orders/{order_id}",
    response_model=OrderResponse,
    summary="Modify a pending order (정정주문)",
    description="Modify quantity, price, or order type of a pending order. Only pending orders can be modified.",
    dependencies=[Depends(RequireTrade())]
)
async def modify_order(
    order_id: str,
    request: OrderModifyRequest,
    svc: OrderManagementService = Depends(get_order_management_service),
    current_user: User = Depends(get_current_user),
):
    """
    Modify a pending order (정정주문)

    **Authentication Required**: JWT token with TRADE scope

    Only orders in PENDING status can be modified.
    At least one field (quantity, price, order_type) must be provided.
    """
    modifications = request.model_dump(exclude_none=True)
    data = await svc.modify_order(order_id, str(current_user.id), modifications)
    return _to_response(data)


@router.delete(
    "/orders/{order_id}",
    response_model=SuccessResponse,
    summary="Cancel an order",
    description="Cancel a pending order",
    dependencies=[Depends(RequireTrade())]
)
async def cancel_order(
    order_id: str,
    quantity: Optional[int] = None,
    svc: OrderManagementService = Depends(get_order_management_service),
    current_user: User = Depends(get_current_user),
):
    """Cancel a pending order. **Requires TRADE scope.**"""
    message = await svc.cancel_order(order_id, str(current_user.id), quantity)
    return SuccessResponse(success=True, message=message)


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    summary="Get order details",
    description="Retrieve details of a specific order",
    dependencies=[Depends(RequireTrade())]
)
async def get_order(
    order_id: str,
    svc: OrderManagementService = Depends(get_order_management_service),
    current_user: User = Depends(get_current_user),
):
    """Get order details by ID. **Requires TRADE scope.**"""
    data = await svc.get_order(order_id, str(current_user.id))
    return _to_response(data)


@router.get(
    "/orders",
    response_model=List[OrderResponse],
    summary="List orders",
    description="List all orders with optional filters",
    dependencies=[Depends(RequireTrade())]
)
async def list_orders(
    symbol: str = None,
    status: str = None,
    limit: int = Query(100, ge=1, le=500, description="Max orders to return"),
    svc: OrderManagementService = Depends(get_order_management_service),
    stock_svc = Depends(get_stock_service),
    current_user: User = Depends(get_current_user),
):
    """List orders with optional filters. **Requires TRADE scope.**"""
    items = await svc.list_orders(
        str(current_user.id), symbol=symbol, status_filter=status, limit=limit,
    )
    responses = [_to_response(d) for d in items]

    # Batch lookup stock names for all symbols
    symbols = list({r.symbol for r in responses})
    if symbols:
        summaries = await stock_svc.get_summaries(symbols)
        name_map = {s.symbol: s.name for s in summaries if s.name}
        for r in responses:
            r.stock_name = name_map.get(r.symbol)

    return responses


@router.post(
    "/rebalance",
    response_model=RebalancingResponse,
    status_code=http_status.HTTP_200_OK,
    summary="Calculate portfolio rebalancing",
    description="""
    Calculate required buy/sell trades to rebalance portfolio to target allocations.
    
    **How it works:**
    1. Analyzes current portfolio composition
    2. Compares with target allocations (%)
    3. Calculates exact buy/sell quantities needed
    4. Considers cash reserve requirements
    5. Filters trades below minimum value threshold
    
    **Features:**
    - Automatic position sizing based on portfolio value
    - Cash reserve management
    - Minimum trade value filtering
    - Current position awareness
    - Price-based quantity calculation
    
    **Use Cases:**
    - Periodic portfolio rebalancing
    - Drift correction
    - New allocation strategy implementation
    - Risk management (reduce overweight positions)
    
    **Note:** This endpoint only calculates required trades. 
    It does NOT execute them. Use the calculated trades to place orders manually.
    
    **Requires TRADE scope.**
    """,
    dependencies=[Depends(RequireTrade())]
)
async def calculate_rebalancing(
    request: RebalancingRequest,
    current_user: User = Depends(get_current_user),
    service_factory=Depends(get_rebalancing_service),
):
    """Calculate portfolio rebalancing trades.

    Delegates to :class:`RebalancingService` built via DI factory.

    **Authentication Required**: JWT token with TRADE scope
    """
    logger.info(
        "Rebalancing calculation requested",
        user=current_user.username,
        account=request.account_number,
    )

    service = service_factory(current_user.id)
    result = await service.calculate_rebalancing(request)

    logger.info(
        "Rebalancing calculated",
        account=request.account_number,
        trades=len(result.trades),
        buys=result.summary.number_of_buys,
        sells=result.summary.number_of_sells,
        net_cash_impact=f"{result.summary.net_cash_impact:,.0f}",
    )

    return result


# ============================================================================
# TRADING JOURNAL
# ============================================================================

from datetime import datetime
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import get_db_session


class JournalEntryCreate(BaseModel):
    """Create a new journal entry"""
    symbol: str = Field(..., min_length=1, max_length=20)
    side: str = Field(..., pattern="^(BUY|SELL)$")
    quantity: int = Field(..., gt=0)
    price: float = Field(..., gt=0)
    strategy: str = Field(..., min_length=1, max_length=128)
    notes: Optional[str] = None
    trigger_condition: Optional[str] = None
    trigger_indicator_values: Optional[dict] = None
    market_conditions: Optional[dict] = None


class JournalEntryUpdate(BaseModel):
    """Partial update for a journal entry"""
    notes: Optional[str] = None
    realized_pnl: Optional[float] = None
    pnl_percentage: Optional[float] = None
    status: Optional[str] = None
    executed_price: Optional[float] = None
    commission: Optional[float] = None
    tax: Optional[float] = None


class JournalEntryResponse(BaseModel):
    """Journal entry response"""
    id: int
    entry_id: str
    timestamp: str
    symbol: str
    side: str
    quantity: int
    price: float
    strategy: str
    status: str
    notes: Optional[str] = None
    realized_pnl: Optional[float] = None
    pnl_percentage: Optional[float] = None
    executed_price: Optional[float] = None
    commission: Optional[float] = None
    tax: Optional[float] = None
    trigger_condition: Optional[str] = None
    trigger_indicator_values: Optional[dict] = None
    market_conditions: Optional[dict] = None


class JournalListResponse(BaseModel):
    """Journal entry list"""
    total: int
    entries: List[JournalEntryResponse]


def _journal_to_response(entry) -> JournalEntryResponse:
    return JournalEntryResponse(
        id=entry.id,
        entry_id=entry.entry_id,
        timestamp=entry.timestamp.isoformat() if entry.timestamp else "",
        symbol=entry.symbol,
        side=entry.side,
        quantity=entry.quantity,
        price=float(entry.price) if entry.price else 0,
        strategy=entry.strategy,
        status=entry.status or "PENDING",
        notes=entry.notes,
        realized_pnl=float(entry.realized_pnl) if entry.realized_pnl else None,
        pnl_percentage=float(entry.pnl_percentage) if entry.pnl_percentage else None,
        executed_price=float(entry.executed_price) if entry.executed_price else None,
        commission=float(entry.commission) if entry.commission else None,
        tax=float(entry.tax) if entry.tax else None,
        trigger_condition=entry.trigger_condition,
        trigger_indicator_values=entry.trigger_indicator_values,
        market_conditions=entry.market_conditions,
    )


@router.get(
    "/journal",
    response_model=JournalListResponse,
    summary="List journal entries",
    dependencies=[Depends(RequireTrade())],
)
async def list_journal_entries(
    symbol: Optional[str] = None,
    strategy: Optional[str] = None,
    limit: int = Query(50, ge=1, le=500, description="Max entries to return"),
    db: AsyncSession = Depends(get_db_session),
):
    """List trade journal entries, newest first."""
    from shared.database.repositories.journal_repo import TradingJournalRepository

    repo = TradingJournalRepository(db)
    entries = await repo.get_entries(symbol=symbol, strategy=strategy, limit=limit)
    return JournalListResponse(
        total=len(entries),
        entries=[_journal_to_response(e) for e in entries],
    )


@router.post(
    "/journal",
    response_model=JournalEntryResponse,
    status_code=201,
    summary="Create journal entry",
    dependencies=[Depends(RequireTrade())],
)
async def create_journal_entry(
    body: JournalEntryCreate,
    db: AsyncSession = Depends(get_db_session),
):
    """Create a new trade journal entry."""
    from shared.database.repositories.journal_repo import TradingJournalRepository

    repo = TradingJournalRepository(db)
    entry = await repo.create_entry(
        symbol=body.symbol,
        side=body.side,
        quantity=body.quantity,
        price=body.price,
        strategy=body.strategy,
        notes=body.notes,
        trigger_condition=body.trigger_condition,
        trigger_indicator_values=body.trigger_indicator_values,
        market_conditions=body.market_conditions,
    )
    return _journal_to_response(entry)


@router.patch(
    "/journal/{entry_id}",
    response_model=JournalEntryResponse,
    summary="Update journal entry",
    dependencies=[Depends(RequireTrade())],
)
async def update_journal_entry(
    entry_id: str,
    body: JournalEntryUpdate,
    db: AsyncSession = Depends(get_db_session),
):
    """Partially update a trade journal entry."""
    from shared.database.repositories.journal_repo import TradingJournalRepository

    repo = TradingJournalRepository(db)
    entry = await repo.update_entry(
        entry_id,
        notes=body.notes,
        realized_pnl=body.realized_pnl,
        pnl_percentage=body.pnl_percentage,
        status=body.status,
        executed_price=body.executed_price,
        commission=body.commission,
        tax=body.tax,
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Journal entry not found")
    return _journal_to_response(entry)


@router.delete(
    "/journal/{entry_id}",
    summary="Delete journal entry",
    dependencies=[Depends(RequireTrade())],
)
async def delete_journal_entry(
    entry_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Delete a trade journal entry."""
    from shared.database.repositories.journal_repo import TradingJournalRepository

    repo = TradingJournalRepository(db)
    deleted = await repo.delete_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Journal entry not found")
    return {"status": "deleted", "entry_id": entry_id}


# ============================================================================
# Order Fills (주문 체결 내역)
# ============================================================================


class OrderFillItem(BaseModel):
    id: int
    order_id: int
    fill_quantity: int
    fill_price: float
    commission: Optional[float] = None
    external_fill_id: Optional[str] = None
    filled_at: str


class OrderFillListResponse(BaseModel):
    fills: List[OrderFillItem]
    total: int


@router.get(
    "/orders/{order_id}/fills",
    response_model=OrderFillListResponse,
    summary="Get order fills",
    description="특정 주문의 체결 내역을 조회한다.",
)
async def get_order_fills(
    order_id: int,
    db: AsyncSession = Depends(get_db_session),
):
    """Fetch fill records for a specific order."""
    from shared.database.repositories.order_fill_repo import OrderFillRepository

    repo = OrderFillRepository(db)
    items = await repo.get_by_order_id(order_id)

    return OrderFillListResponse(
        fills=[
            OrderFillItem(
                id=f.id,
                order_id=f.order_id,
                fill_quantity=f.fill_quantity,
                fill_price=float(f.fill_price),
                commission=float(f.commission) if f.commission else None,
                external_fill_id=f.external_fill_id,
                filled_at=f.filled_at.isoformat() if f.filled_at else "",
            )
            for f in items
        ],
        total=len(items),
    )
