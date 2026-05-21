"""
Portfolio Rebalancing Service
Calculate required trades to rebalance portfolio to target allocation
"""
from typing import Dict, List, Optional
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from shared.core.logger import get_logger
from shared.core.config import OrderSide
from shared.core.constants import KRXFeeRates
from shared.database.models import AccountModel, PositionModel, StockModel
from app.features.portfolio.rebalance import (
    RebalancingCalculator, CurrentPosition as FeaturePosition
)
from shared.core.timezone import KST

logger = get_logger(__name__)


class TargetAllocation(BaseModel):
    """Target allocation for a symbol"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "target_percent": 30.0
            }
        },
    )

    symbol: str = Field(..., min_length=6, max_length=6, description="Stock symbol")
    target_percent: Decimal = Field(..., ge=0, le=100, description="Target allocation percentage")


class RebalancingRequest(BaseModel):
    """Request schema for portfolio rebalancing"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "account_number": "50123456-01",
                "target_allocations": [
                    {"symbol": "005930", "target_percent": 30.0},
                    {"symbol": "000660", "target_percent": 20.0},
                    {"symbol": "035420", "target_percent": 15.0}
                ],
                "cash_reserve_percent": 5.0,
                "min_trade_value": 10000
            }
        },
    )

    account_number: str = Field(..., min_length=1, description="Account number to rebalance")
    target_allocations: List[TargetAllocation] = Field(..., min_length=1, description="Target allocations")
    cash_reserve_percent: Decimal = Field(default=Decimal("5"), ge=0, le=100, description="Cash reserve percentage")
    min_trade_value: Decimal = Field(default=Decimal("10000"), ge=0, description="Minimum trade value (KRW)")
    
    @field_validator("target_allocations")
    @classmethod
    def validate_total_allocation(cls, v):
        """Validate that total allocation doesn't exceed 100%"""
        total = sum(alloc.target_percent for alloc in v)
        if total > 100:
            raise ValueError(f"Total allocation ({total}%) exceeds 100%")
        return v


class TradeAction(BaseModel):
    """Single trade action required for rebalancing"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "side": "BUY",
                "quantity": 10,
                "estimated_price": 70000,
                "estimated_value": 700000,
                "current_allocation_pct": 25.0,
                "target_allocation_pct": 30.0,
                "reason": "Increase allocation from 25.0% to 30.0%"
            }
        },
    )

    symbol: str = Field(..., description="Stock symbol")
    side: OrderSide = Field(..., description="BUY or SELL")
    quantity: int = Field(..., gt=0, description="Number of shares")
    estimated_price: Decimal = Field(..., gt=0, description="Estimated price per share")
    estimated_value: Decimal = Field(..., gt=0, description="Estimated total value")
    current_allocation_pct: Decimal = Field(..., description="Current allocation percentage")
    target_allocation_pct: Decimal = Field(..., description="Target allocation percentage")
    reason: str = Field(..., description="Reason for this trade")


class RebalancingSummary(BaseModel):
    """Summary of rebalancing actions"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "total_portfolio_value": 10000000,
                "cash_balance": 3000000,
                "target_cash_reserve": 500000,
                "investable_amount": 9500000,
                "total_buy_value": 1500000,
                "total_sell_value": 500000,
                "net_cash_impact": -1000000,
                "number_of_buys": 2,
                "number_of_sells": 1
            }
        },
    )

    total_portfolio_value: Decimal = Field(..., description="Total portfolio value")
    cash_balance: Decimal = Field(..., description="Current cash balance")
    target_cash_reserve: Decimal = Field(..., description="Target cash reserve amount")
    investable_amount: Decimal = Field(..., description="Amount available for investment")
    
    total_buy_value: Decimal = Field(default=Decimal("0"), description="Total value to buy")
    total_sell_value: Decimal = Field(default=Decimal("0"), description="Total value to sell")
    net_cash_impact: Decimal = Field(..., description="Net cash impact (positive = cash in)")
    
    number_of_buys: int = Field(default=0, description="Number of buy orders")
    number_of_sells: int = Field(default=0, description="Number of sell orders")


class RebalancingResponse(BaseModel):
    """Response schema for portfolio rebalancing"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "success": True,
                "account_number": "50123456-01",
                "timestamp": "2024-01-01T10:00:00Z",
                "summary": {
                    "total_portfolio_value": 10000000,
                    "cash_balance": 3000000,
                    "investable_amount": 9500000,
                    "total_buy_value": 1500000,
                    "total_sell_value": 500000,
                    "net_cash_impact": -1000000,
                    "number_of_buys": 2,
                    "number_of_sells": 1
                },
                "trades": [],
                "warnings": [],
                "errors": []
            }
        },
    )

    success: bool = Field(..., description="Whether rebalancing calculation succeeded")
    account_number: str = Field(..., description="Account number")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(KST))
    
    summary: RebalancingSummary = Field(..., description="Rebalancing summary")
    trades: List[TradeAction] = Field(..., description="Required trades to rebalance")
    
    warnings: List[str] = Field(default_factory=list, description="Warnings")
    errors: List[str] = Field(default_factory=list, description="Errors")


class RebalancingService:
    """
    Service for calculating portfolio rebalancing trades.
    
    Given target allocations (%), calculates exact buy/sell quantities needed.
    
    Features:
    - Automatic position sizing based on portfolio value
    - Cash reserve management
    - Minimum trade value filtering
    - Current position awareness
    - Price-based quantity calculation
    
    Use cases:
    - Periodic portfolio rebalancing
    - Drift correction
    - New allocation strategy implementation
    - Risk management (reduce overweight positions)
    """
    
    def __init__(self, db_session: AsyncSession, user_id: int = None):
        """
        Initialize rebalancing service
        
        Args:
            db_session: Database session for account/position queries
            user_id: Authenticated user's ID for ownership verification
        """
        self.db_session = db_session
        self.user_id = user_id
    
    async def calculate_rebalancing(
        self,
        request: RebalancingRequest
    ) -> RebalancingResponse:
        """
        Calculate required trades to rebalance portfolio
        
        Args:
            request: Rebalancing request with target allocations
            
        Returns:
            RebalancingResponse with required trades
        """
        logger.info(f"Calculating rebalancing for account {request.account_number}")
        
        warnings = []
        errors = []
        
        try:
            # 1. Get account and positions
            account = await self._get_account(request.account_number)
            if not account:
                return RebalancingResponse(
                    success=False,
                    account_number=request.account_number,
                    summary=RebalancingSummary(
                        total_portfolio_value=Decimal("0"),
                        cash_balance=Decimal("0"),
                        target_cash_reserve=Decimal("0"),
                        investable_amount=Decimal("0"),
                        net_cash_impact=Decimal("0")
                    ),
                    trades=[],
                    errors=["Account not found"]
                )
            
            positions = await self._get_positions(account.id)
            
            # 2. Calculate current portfolio value
            position_values = await self._calculate_position_values(positions)
            total_position_value = sum(position_values.values())
            cash_balance = account.cash_balance
            total_portfolio_value = total_position_value + cash_balance
            
            logger.info(
                f"Portfolio value: {total_portfolio_value:,.0f} KRW "
                f"(positions: {total_position_value:,.0f}, cash: {cash_balance:,.0f})"
            )
            
            # 3. Calculate target cash reserve
            target_cash_reserve = total_portfolio_value * (request.cash_reserve_percent / 100)
            investable_amount = total_portfolio_value - target_cash_reserve
            
            # 4. Delegate to pure RebalancingCalculator (features/portfolio/rebalance.py)
            # Convert DB models to feature DTOs
            current_positions_list = []
            for pos in positions:
                price = pos.current_price if pos.current_price else pos.average_price
                mv = price * pos.quantity
                weight = float(mv / total_portfolio_value) if total_portfolio_value > 0 else 0.0
                current_positions_list.append(FeaturePosition(
                    symbol=pos.symbol,
                    quantity=pos.quantity,
                    current_price=price,
                    cost_basis=pos.average_price,
                    market_value=mv,
                    weight=weight,
                ))

            target_dict = {
                alloc.symbol: float(alloc.target_percent / 100)
                for alloc in request.target_allocations
            }

            calculator = RebalancingCalculator(
                fee_rate=float(KRXFeeRates.ETF_COMMISSION),
                min_trade_value=request.min_trade_value,
            )

            # Fetch current prices from StockModel for symbols not in positions
            stock_prices = await self._get_current_prices(list(target_dict.keys()))

            plan = await calculator.calculate_rebalancing_trades(
                current_positions=current_positions_list,
                target_allocation=target_dict,
                total_value=investable_amount,
                available_cash=cash_balance - target_cash_reserve,
                current_prices=stock_prices,
            )

            # 5. Convert calculator results to service response schemas
            trades: List[TradeAction] = []
            total_buy_value = Decimal("0")
            total_sell_value = Decimal("0")

            for t in plan.trades:
                side = OrderSide.BUY if t.side == "buy" else OrderSide.SELL
                trades.append(TradeAction(
                    symbol=t.symbol,
                    side=side,
                    quantity=t.quantity,
                    estimated_price=t.price,
                    estimated_value=t.value,
                    current_allocation_pct=Decimal(str(round(t.current_weight * 100, 2))),
                    target_allocation_pct=Decimal(str(round(t.target_weight * 100, 2))),
                    reason=(
                        f"{'Increase' if side == OrderSide.BUY else 'Decrease'} allocation "
                        f"from {t.current_weight*100:.1f}% to {t.target_weight*100:.1f}%"
                    ),
                ))
                if side == OrderSide.BUY:
                    total_buy_value += t.value
                else:
                    total_sell_value += t.value

            # 6. Validate sell quantities against actual positions
            invalid_trades = []
            for trade in trades:
                if trade.side == OrderSide.SELL:
                    pos = next((p for p in positions if p.symbol == trade.symbol), None)
                    if not pos or pos.quantity < trade.quantity:
                        warnings.append(
                            f"Cannot sell {trade.quantity} shares of {trade.symbol}: "
                            f"current position {pos.quantity if pos else 0}"
                        )
                        invalid_trades.append(trade)
            for trade in invalid_trades:
                trades.remove(trade)

            # 7. Calculate net cash impact
            net_cash_impact = total_sell_value - total_buy_value
            
            # 8. Check if we have enough cash
            if net_cash_impact < 0 and cash_balance < abs(net_cash_impact):
                errors.append(
                    f"Insufficient cash: need {abs(net_cash_impact):,.0f} KRW, "
                    f"have {cash_balance:,.0f} KRW"
                )
            
            # 9. Build summary
            summary = RebalancingSummary(
                total_portfolio_value=total_portfolio_value,
                cash_balance=cash_balance,
                target_cash_reserve=target_cash_reserve,
                investable_amount=investable_amount,
                total_buy_value=total_buy_value,
                total_sell_value=total_sell_value,
                net_cash_impact=net_cash_impact,
                number_of_buys=sum(1 for t in trades if t.side == OrderSide.BUY),
                number_of_sells=sum(1 for t in trades if t.side == OrderSide.SELL)
            )
            
            return RebalancingResponse(
                success=True,
                account_number=request.account_number,
                timestamp=datetime.now(KST),
                summary=summary,
                trades=trades,
                warnings=warnings,
                errors=errors
            )
            
        except Exception as e:
            logger.error(f"Rebalancing calculation failed: {e}", exc_info=True)
            errors.append(str(e))
            
            return RebalancingResponse(
                success=False,
                account_number=request.account_number,
                summary=RebalancingSummary(
                    total_portfolio_value=Decimal("0"),
                    cash_balance=Decimal("0"),
                    target_cash_reserve=Decimal("0"),
                    investable_amount=Decimal("0"),
                    net_cash_impact=Decimal("0")
                ),
                trades=[],
                warnings=warnings,
                errors=errors
            )
    
    async def _get_account(self, account_number: str) -> Optional[AccountModel]:
        """Get account from database with user ownership check"""
        query = select(AccountModel).where(AccountModel.account_number == account_number)
        if self.user_id is not None:
            query = query.where(AccountModel.user_id == self.user_id)
        result = await self.db_session.execute(query)
        return result.scalar_one_or_none()
    
    async def _get_positions(self, account_id: int) -> List[PositionModel]:
        """Get open positions for account"""
        result = await self.db_session.execute(
            select(PositionModel).where(
                PositionModel.account_id == account_id,
                PositionModel.closed_at.is_(None)
            )
        )
        return result.scalars().all()
    
    async def _calculate_position_values(self, positions: List[PositionModel]) -> Dict[str, Decimal]:
        """Calculate current value of each position"""
        values = {}
        for pos in positions:
            # Use current_price if available, otherwise use average_price
            price = pos.current_price if pos.current_price else pos.average_price
            values[pos.symbol] = price * pos.quantity
        return values
    
    async def _get_current_prices(self, symbols: List[str]) -> Dict[str, Decimal]:
        """Get current prices for symbols"""
        prices = {}
        
        result = await self.db_session.execute(
            select(StockModel).where(StockModel.symbol.in_(symbols))
        )
        stocks = result.scalars().all()
        
        for stock in stocks:
            if stock.current_price:
                prices[stock.symbol] = stock.current_price
        
        return prices

    # ------------------------------------------------------------------
    # KIS Real-time Price Enrichment & Order Execution
    # ------------------------------------------------------------------

    async def _get_current_prices_from_kis(self, symbols: List[str]) -> Dict[str, Decimal]:
        """Fetch current prices from KIS API when DB prices are stale."""
        import asyncio
        prices: Dict[str, Decimal] = {}
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            for symbol in symbols:
                try:
                    df = await asyncio.to_thread(dsf.inquire_price, pdno=symbol)
                    ka.smart_sleep()
                    if df is not None and not df.empty:
                        price_col = next(
                            (c for c in df.columns if "stck_prpr" in c.lower()), None
                        )
                        if price_col is not None:
                            prices[symbol] = Decimal(
                                str(df.iloc[0][price_col]).replace(",", "")
                            )
                except Exception as exc:
                    logger.warning("KIS price fetch failed for %s: %s", symbol, exc)
        except Exception as exc:
            logger.warning("KIS price enrichment failed: %s", exc)
        return prices

    async def execute_rebalancing_orders(
        self, trade_actions: List[TradeAction]
    ) -> List[Dict]:
        """Submit rebalancing trade actions to KIS as market orders.

        Returns list of order results.
        """
        import asyncio
        results = []
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            for action in trade_actions:
                try:
                    if action.side == "BUY":
                        res = await asyncio.to_thread(
                            dsf.order_cash,
                            pdno=action.symbol,
                            ord_dvsn="01",  # market order
                            qty=str(action.quantity),
                            unpr="0",
                            sll_type="",
                        )
                    elif action.side == "SELL":
                        res = await asyncio.to_thread(
                            dsf.order_cash,
                            pdno=action.symbol,
                            ord_dvsn="01",
                            qty=str(action.quantity),
                            unpr="0",
                            sll_type="01",
                        )
                    else:
                        continue
                    ka.smart_sleep()
                    results.append({
                        "symbol": action.symbol,
                        "side": action.side,
                        "quantity": action.quantity,
                        "status": "submitted",
                        "result": res,
                    })
                except Exception as exc:
                    logger.warning("Rebalancing order failed for %s: %s", action.symbol, exc)
                    results.append({
                        "symbol": action.symbol,
                        "side": action.side,
                        "quantity": action.quantity,
                        "status": "failed",
                        "error": str(exc),
                    })
        except Exception as exc:
            logger.error("Rebalancing order execution failed: %s", exc)
        return results
