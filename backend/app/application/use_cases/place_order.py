"""
Place Order Use Case
Business logic for placing trading orders
"""
from decimal import Decimal
from typing import Optional
from datetime import datetime, timezone

from app.domain.entities.order import Order
from app.domain.entities.account import Account
from shared.core.config import OrderType, OrderSide, OrderStatus
from shared.core.exceptions import (
    OrderValidationError,
    InsufficientFundsError,
    MaxPositionsExceededError,
    KISAPIError
)
from shared.core.timezone import KST
from shared.core.logger import get_logger
from shared.clients.kis import KISAPIClient, StockEndpoints
from shared.database.session import AsyncSession

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class PlaceOrderUseCase:
    """
    Use case for placing trading orders
    
    Workflow:
    1. Validate order parameters
    2. Check account balance
    3. Check position limits
    4. Submit order to broker
    5. Save order to database
    """
    
    def __init__(
        self,
        session: AsyncSession,
        kis_client: KISAPIClient
    ):
        self.session = session
        self.kis_client = kis_client
        self.stock_endpoints = StockEndpoints(kis_client)
    
    async def execute(
        self,
        account: Account,
        symbol: str,
        side: OrderSide,
        quantity: int,
        price: Optional[Decimal] = None,
        order_type: OrderType = OrderType.MARKET,
        strategy_id: Optional[str] = None,
        stop_loss: Optional[Decimal] = None,
        take_profit: Optional[Decimal] = None,
    ) -> Order:
        """
        Execute order placement
        
        Args:
            account: Account entity
            symbol: Stock symbol (6-digit code)
            side: BUY or SELL
            quantity: Number of shares
            price: Price per share (None for market orders)
            order_type: Order type (MARKET, LIMIT, etc.)
            strategy_id: Optional strategy identifier
        
        Returns:
            Created order entity
        
        Raises:
            OrderValidationError: Invalid order parameters
            InsufficientFundsError: Not enough cash
            MaxPositionsExceededError: Too many positions
            KISAPIError: Broker API error
        """
        logger.info(
            "Executing place order use case",
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            order_type=order_type
        )
        
        # 1. Validate order
        self._validate_order(symbol, quantity, price, order_type)
        
        # 2. Calculate required funds
        estimated_unit_price = price  # LIMIT price or None
        if side == OrderSide.BUY:
            required_funds, estimated_unit_price = await self._calculate_required_funds(
                symbol, quantity, price, order_type
            )
            
            # Check sufficient funds
            if account.available_cash < required_funds:
                raise InsufficientFundsError(
                    required=required_funds,
                    available=account.available_cash,
                    context={
                        "symbol": symbol,
                        "quantity": quantity,
                        "price": price
                    }
                )
            
            # Reserve cash for order
            account.reserve_cash(required_funds)
        else:
            required_funds = None
        
        # 3. Create order entity
        # For MARKET orders, store the estimated unit price so that
        # cancel_order() can release the correct reserved cash amount.
        # (LIMIT orders already have `price` set by the caller.)
        # ALSO store the reserved cash amount so cancel_order() releases exactly
        # what was reserved, including commission and slippage (prevent cash leak).
        order = Order(
            account_id=account.id,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=estimated_unit_price,
            reserved_cash_amount=required_funds,  # Store for exact release on cancel
            status=OrderStatus.PENDING,
            strategy_id=strategy_id,
            stop_loss=stop_loss,
            take_profit=take_profit,
            created_at=_now_kst()
        )
        
        # 4. Submit to broker
        try:
            # Determine KIS order type code
            kis_order_type = "01" if order_type == OrderType.MARKET else "00"
            
            # Convert side to string
            kis_side = "BUY" if side == OrderSide.BUY else "SELL"
            
            # Place order through KIS API
            response = await self.stock_endpoints.place_order(
                stock_code=symbol,
                order_side=kis_side,
                quantity=quantity,
                price=price,
                order_type=kis_order_type
            )
            
            # Extract broker order ID and branch code from response
            output = response.get("output", {})
            broker_order_id = output.get("ODNO")
            order_branch = output.get("KRX_FWDG_ORD_ORGNO", "")
            
            if broker_order_id:
                order.mark_as_submitted(broker_order_id, order_branch)
            else:
                logger.warning(
                    "No order ID in response",
                    response=response
                )
            
            logger.info(
                "Order submitted to broker",
                order_id=order.id,
                broker_order_id=broker_order_id,
                symbol=symbol
            )
        
        except KISAPIError as e:
            # Release reserved cash on error
            if side == OrderSide.BUY:
                account.release_reserved_cash(required_funds)
            
            logger.error(
                "Failed to submit order to broker",
                error=str(e),
                symbol=symbol
            )
            
            order.mark_as_rejected(str(e))
            raise
        
        # 5. Save order to database (would be done by repository)
        # This is handled by the caller who has the repository
        
        return order
    
    def _validate_order(
        self,
        symbol: str,
        quantity: int,
        price: Optional[Decimal],
        order_type: OrderType
    ) -> None:
        """Validate order parameters"""
        
        # Validate symbol
        if not symbol or len(symbol) != 6 or not symbol.isdigit():
            raise OrderValidationError(
                "Invalid stock code: must be 6 digits",
                context={"symbol": symbol}
            )
        
        # Validate quantity
        if quantity <= 0:
            raise OrderValidationError(
                "Quantity must be positive",
                context={"quantity": quantity}
            )
        
        # Validate price for limit orders
        if order_type == OrderType.LIMIT:
            if price is None or price <= 0:
                raise OrderValidationError(
                    "Limit orders must have a positive price",
                    context={"price": price}
                )
    
    async def _calculate_required_funds(
        self,
        symbol: str,
        quantity: int,
        price: Optional[Decimal],
        order_type: OrderType
    ) -> tuple[Decimal, Decimal]:
        """
        Calculate required funds for order.

        For market orders, fetches current price.
        For limit orders, uses specified price.
        Includes estimated commission.

        Returns:
            ``(total_required, unit_price)`` -- *unit_price* is the per-share
            price used for the calculation (market price or limit price).
        """
        from shared.core.config import settings
        
        # Get price
        if order_type == OrderType.MARKET or price is None:
            # Fetch current price for market orders
            price_response = await self.stock_endpoints.get_current_price(symbol)
            current_price = Decimal(price_response.get("output", {}).get("stck_prpr", "0"))
            if current_price <= 0:
                raise OrderValidationError(
                    "Could not fetch current price",
                    context={"symbol": symbol}
                )
            order_price = current_price
        else:
            order_price = price
        
        # Calculate base cost
        base_cost = order_price * Decimal(quantity)
        
        # Add commission
        commission_rate = Decimal(str(settings.strategy_commission_rate))
        commission = base_cost * commission_rate
        
        # Add slippage buffer for market orders
        if order_type == OrderType.MARKET:
            slippage_rate = Decimal(str(settings.strategy_slippage))
            slippage = base_cost * slippage_rate
        else:
            slippage = Decimal("0")
        
        total_required = base_cost + commission + slippage
        
        logger.debug(
            "Calculated required funds",
            symbol=symbol,
            quantity=quantity,
            price=order_price,
            base_cost=base_cost,
            commission=commission,
            slippage=slippage,
            total=total_required
        )
        
        return total_required, order_price
