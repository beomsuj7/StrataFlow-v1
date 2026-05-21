"""
Order Validation Schemas and Service
주문 전송 전 검증 로직
"""
from decimal import Decimal
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field, field_validator

from shared.core.config import OrderSide, OrderType
from shared.core.constants import KRXFeeRates, MarketCode
from app.application.services.market_status import (
    MarketSchedule,
    MarketPhase,
    MarketStatusService,
)
from shared.core.timezone import KST


class OrderValidationRequest(BaseModel):
    """Request schema for order validation"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "side": "BUY",
                "quantity": 10,
                "price": 70000,
                "order_type": "LIMIT"
            }
        },
    )

    symbol: str = Field(..., min_length=6, max_length=6, description="6-digit stock code")
    side: OrderSide = Field(..., description="BUY or SELL")
    quantity: int = Field(..., gt=0, description="Number of shares")
    price: Optional[Decimal] = Field(None, gt=0, description="Price per share (None for market orders)")
    order_type: OrderType = Field(OrderType.MARKET, description="Order type")
    market: Optional[str] = Field(None, description="Market code (KOSPI, KOSDAQ, etc.) for tax rate lookup")
    account_id: Optional[str] = Field(None, description="Account ID (for validation)")
    
    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v):
        if not v.isdigit():
            raise ValueError("Symbol must be 6 digits")
        return v


class ValidationResult(BaseModel):
    """Validation result details"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "valid": True,
                "errors": [],
                "warnings": ["Price is 5% below current market price"],
                "details": {
                    "estimated_cost": 700000,
                    "available_cash": 10000000,
                    "estimated_fee": 105,
                    "estimated_tax": 0,
                    "total_cost": 700105,
                    "remaining_cash": 9299895
                }
            }
        },
    )

    valid: bool = Field(..., description="Overall validation status")
    errors: List[str] = Field(default_factory=list, description="List of validation errors")
    warnings: List[str] = Field(default_factory=list, description="List of warnings")
    details: Dict[str, Any] = Field(default_factory=dict, description="Additional details")


class OrderValidationResponse(BaseModel):
    """Response schema for order validation"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "validation": {
                    "valid": True,
                    "errors": [],
                    "warnings": [],
                    "details": {}
                },
                "timestamp": "2024-01-01T10:00:00Z",
                "current_market_price": 70000,
                "estimated_cost": 700000,
                "estimated_fee": 105,
                "estimated_tax": 0,
                "total_cost": 700105,
                "available_cash": 10000000,
                "required_cash": 700105,
                "remaining_cash": 9299895,
                "margin_available": 5000000,
                "position_size_pct": 7.0,
                "portfolio_impact_pct": 7.0,
                "risk_score": "LOW"
            }
        },
    )

    validation: ValidationResult
    timestamp: datetime = Field(default_factory=lambda: datetime.now(KST))
    
    # Financial details
    current_market_price: Optional[Decimal] = None
    estimated_cost: Decimal = Field(..., description="Estimated order cost")
    estimated_fee: Decimal = Field(..., description="Estimated trading fee")
    estimated_tax: Decimal = Field(..., description="Estimated tax (for sells)")
    total_cost: Decimal = Field(..., description="Total cost including fees and tax")
    
    # Account balance check
    available_cash: Optional[Decimal] = None
    required_cash: Decimal = Field(..., description="Required cash for this order")
    remaining_cash: Optional[Decimal] = None
    margin_available: Optional[Decimal] = None
    
    # Risk assessment
    position_size_pct: Optional[Decimal] = None
    portfolio_impact_pct: Optional[Decimal] = None
    risk_score: Optional[str] = None  # LOW, MEDIUM, HIGH


class OrderValidationService:
    """
    Order validation service
    주문 가능 여부를 사전 검증
    """
    
    # Fee rates sourced from KRXFeeRates (SINGLE SOURCE OF TRUTH)
    TRADING_FEE_RATE = KRXFeeRates.ONLINE_STOCK_COMMISSION  # 0.015%
    TAX_RATE = KRXFeeRates.KOSDAQ_TRANSACTION_TAX  # 0.23% -- default fallback

    # Market-specific tax rates (2024~ KRX rates)
    MARKET_TAX_RATES: Dict[str, Decimal] = {
        "KOSPI": KRXFeeRates.KOSPI_TRANSACTION_TAX,      # 0.18%
        "KOSDAQ": KRXFeeRates.KOSDAQ_TRANSACTION_TAX,     # 0.23%
        "KONEX": KRXFeeRates.KONEX_TRANSACTION_TAX,       # 0.10%
        "ETF": KRXFeeRates.ETF_TRANSACTION_TAX,           # 0%
        "FUTURES": KRXFeeRates.FUTURES_TRANSACTION_TAX,   # 0%
    }
    
    # Risk thresholds
    HIGH_RISK_POSITION_SIZE_PCT = Decimal("30")
    MEDIUM_RISK_POSITION_SIZE_PCT = Decimal("15")
    
    # Margin settings -- KRX credit trading standard
    MARGIN_RATIO = Decimal("0.40")  # 40% maintenance margin requirement
    INITIAL_MARGIN_RATIO = Decimal("0.50")  # 50% initial margin (leverage ~2x)
    
    def __init__(
        self,
        trading_fee_rate: Optional[Decimal] = None,
        tax_rate: Optional[Decimal] = None
    ):
        self.trading_fee_rate = trading_fee_rate or self.TRADING_FEE_RATE
        self.tax_rate = tax_rate or self.TAX_RATE
    
    async def validate_order(
        self,
        request: OrderValidationRequest,
        account_balance: Optional[Decimal] = None,
        current_positions: Optional[Dict[str, Any]] = None,
        current_market_price: Optional[Decimal] = None,
        portfolio_value: Optional[Decimal] = None,
        current_time: Optional[datetime] = None,
    ) -> OrderValidationResponse:
        """
        Validate an order before submission
        
        Args:
            request: Order validation request
            account_balance: Current account cash balance
            current_positions: Dictionary of current positions
            current_market_price: Current market price for the symbol
            portfolio_value: Total portfolio value
            current_time: Override for current time (used for deterministic tests)
        
        Returns:
            Validation response with detailed checks
        """
        errors: List[str] = []
        warnings: List[str] = []
        details: Dict[str, Any] = {}
        
        # Determine execution price
        execution_price = request.price if request.price else current_market_price
        
        if not execution_price:
            errors.append("Cannot validate: no price specified and no market price available")
            return self._create_error_response(request, errors)
        
        # Calculate costs
        gross_value = execution_price * request.quantity
        estimated_fee = gross_value * self.trading_fee_rate
        estimated_tax = Decimal("0")
        
        if request.side == OrderSide.SELL:
            # Use market-specific tax rate when market is provided
            effective_tax_rate = (
                self.MARKET_TAX_RATES.get(request.market.upper(), self.tax_rate)
                if request.market
                else self.tax_rate
            )
            estimated_tax = gross_value * effective_tax_rate
        
        total_cost = gross_value + estimated_fee + estimated_tax
        
        # For sell orders, we're receiving money
        if request.side == OrderSide.SELL:
            net_proceeds = gross_value - estimated_fee - estimated_tax
            required_cash = Decimal("0")
        else:
            required_cash = total_cost
        
        # Validate symbol format
        if not request.symbol.isdigit() or len(request.symbol) != 6:
            errors.append("Symbol must be exactly 6 digits")
        
        # Validate quantity
        if request.quantity <= 0:
            errors.append("Quantity must be positive")
        
        # Check minimum order value (typically 10,000 KRW)
        min_order_value = Decimal("10000")
        if gross_value < min_order_value:
            errors.append(f"Order value ({gross_value:,.0f} KRW) below minimum ({min_order_value:,.0f} KRW)")
        
        # Price validation for limit orders
        if request.order_type == OrderType.LIMIT and request.price:
            if current_market_price:
                price_diff_pct = abs((request.price - current_market_price) / current_market_price * 100)
                
                # Check if price is too far from market
                if price_diff_pct > 30:
                    warnings.append(
                        f"Limit price is {price_diff_pct:.1f}% away from current market price"
                    )
                elif price_diff_pct > 10:
                    warnings.append(
                        f"Limit price is {price_diff_pct:.1f}% away from market price"
                    )
                
                # Check for potentially unfavorable prices
                if request.side == OrderSide.BUY and request.price > current_market_price * Decimal("1.05"):
                    warnings.append("Buy price is significantly above market price")
                elif request.side == OrderSide.SELL and request.price < current_market_price * Decimal("0.95"):
                    warnings.append("Sell price is significantly below market price")
        
        # Account balance check (if provided)
        remaining_cash = None
        if account_balance is not None:
            if request.side == OrderSide.BUY:
                if account_balance < required_cash:
                    errors.append(
                        f"Insufficient funds: have {account_balance:,.0f} KRW, "
                        f"need {required_cash:,.0f} KRW"
                    )
                else:
                    remaining_cash = account_balance - required_cash
                    
                    # Warn if this will use most of available cash
                    cash_usage_pct = (required_cash / account_balance * 100) if account_balance > 0 else 0
                    if cash_usage_pct > 90:
                        warnings.append(f"This order will use {cash_usage_pct:.1f}% of available cash")
            else:  # SELL
                # Check if we have enough shares to sell
                position = current_positions.get(request.symbol, {}) if current_positions else {}
                owned_quantity = position.get("quantity", 0)
                
                if owned_quantity < request.quantity:
                    errors.append(
                        f"Insufficient shares: have {owned_quantity}, "
                        f"trying to sell {request.quantity}"
                    )
        
        # Position size check (if portfolio value provided)
        position_size_pct = None
        portfolio_impact_pct = None
        risk_score = None
        
        if portfolio_value and portfolio_value > 0:
            position_size_pct = (gross_value / portfolio_value * 100)
            portfolio_impact_pct = position_size_pct  # Simplified
            
            # Risk scoring
            if position_size_pct > self.HIGH_RISK_POSITION_SIZE_PCT:
                risk_score = "HIGH"
                warnings.append(
                    f"High risk: position will be {position_size_pct:.1f}% of portfolio "
                    f"(recommended max: {self.HIGH_RISK_POSITION_SIZE_PCT}%)"
                )
            elif position_size_pct > self.MEDIUM_RISK_POSITION_SIZE_PCT:
                risk_score = "MEDIUM"
                warnings.append(f"Medium risk: position will be {position_size_pct:.1f}% of portfolio")
            else:
                risk_score = "LOW"
        
        # Market hours check -- real KRX schedule + holiday fallback
        market_status = MarketStatusService.get_market_status(
            current_time=current_time,
        )
        phase = market_status.current_phase
        details["market_phase"] = phase.value
        details["market_message"] = market_status.message
        details["can_place_orders"] = market_status.can_place_orders

        if not market_status.is_open:
            errors.append(
                f"시장 휴장: {market_status.message} -- 주문을 접수할 수 없습니다"
            )
        elif not market_status.can_place_orders:
            errors.append(
                f"현재 주문 불가 시간대입니다 ({phase.value}, {market_status.message})"
            )
        elif phase in (MarketPhase.PRE_OPEN, MarketPhase.AFTER_HOURS):
            warnings.append(
                f"시간외 거래 구간입니다 ({phase.value}) -- 체결 조건이 제한될 수 있습니다"
            )
        
        # Additional details
        details["execution_price"] = float(execution_price)
        details["gross_value"] = float(gross_value)
        
        # Build validation result
        validation = ValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            details=details
        )
        
        # Build response
        response = OrderValidationResponse(
            validation=validation,
            timestamp=datetime.now(KST),
            current_market_price=current_market_price,
            estimated_cost=gross_value,
            estimated_fee=estimated_fee,
            estimated_tax=estimated_tax,
            total_cost=total_cost,
            available_cash=account_balance,
            required_cash=required_cash,
            remaining_cash=remaining_cash,
            margin_available=self._calculate_margin_available(
                account_balance, portfolio_value, current_positions
            ),
            position_size_pct=position_size_pct,
            portfolio_impact_pct=portfolio_impact_pct,
            risk_score=risk_score,
        )
        
        return response
    
    def _create_error_response(
        self,
        request: OrderValidationRequest,
        errors: List[str]
    ) -> OrderValidationResponse:
        """Create an error validation response"""
        validation = ValidationResult(
            valid=False,
            errors=errors,
            warnings=[],
            details={}
        )
        
        return OrderValidationResponse(
            validation=validation,
            timestamp=datetime.now(KST),
            estimated_cost=Decimal("0"),
            estimated_fee=Decimal("0"),
            estimated_tax=Decimal("0"),
            total_cost=Decimal("0"),
            required_cash=Decimal("0"),
        )

    def _calculate_margin_available(
        self,
        account_balance: Optional[Decimal],
        portfolio_value: Optional[Decimal],
        current_positions: Optional[Dict[str, Any]],
    ) -> Optional[Decimal]:
        """
        Calculate available margin for credit/leverage trading.

        Uses simplified KRX credit-trading margin rules:
        - Initial margin ratio: 50% (can buy up to 2× cash in securities)
        - Maintenance margin ratio: 40% (margin call if equity drops below this)

        Margin available = (equity / initial_margin_ratio) − current_position_value

        Args:
            account_balance: Current cash balance
            portfolio_value: Current total portfolio value (cash + positions)
            current_positions: Current position map

        Returns:
            Available margin in KRW, or None if balance unknown
        """
        if account_balance is None:
            return None

        # Total equity = cash + market value of positions
        position_market_value = Decimal("0")
        if current_positions:
            for _symbol, pos in current_positions.items():
                qty = pos.get("quantity", 0)
                price = pos.get("current_price") or pos.get("avg_price", 0)
                position_market_value += Decimal(str(qty)) * Decimal(str(price))

        total_equity = account_balance + position_market_value

        # Maximum buying power with leverage
        max_buying_power = total_equity / self.INITIAL_MARGIN_RATIO

        # Already used buying power
        margin_available = max_buying_power - position_market_value
        return max(margin_available, Decimal("0"))

    # ------------------------------------------------------------------
    # KIS Pre-Trade Validation
    # ------------------------------------------------------------------

    @staticmethod
    async def validate_with_kis(symbol: str, side: str, qty: int, price: int = 0) -> dict:
        """Query KIS to validate whether an order is possible.

        For BUY: uses ``inquire_psbl_order`` to check orderable quantity.
        For SELL: uses ``inquire_psbl_sell`` to check sellable quantity.
        """
        import asyncio
        result = {"valid": False, "reason": "", "kis_data": None}
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            if side.upper() == "BUY":
                df = await asyncio.to_thread(
                    dsf.inquire_psbl_order, pdno=symbol, ord_unpr=str(price),
                )
                ka.smart_sleep()
                if df is not None and not df.empty:
                    rec = df.to_dict(orient="records")[0] if hasattr(df, "to_dict") else {}
                    psbl_qty = int(float(str(rec.get("nrcvb_buy_qty", rec.get("ord_psbl_qty", 0))).replace(",", "")))
                    result["kis_data"] = rec
                    if psbl_qty >= qty:
                        result["valid"] = True
                    else:
                        result["reason"] = f"KIS max orderable qty={psbl_qty}, requested={qty}"
            elif side.upper() == "SELL":
                df = await asyncio.to_thread(dsf.inquire_psbl_sell, pdno=symbol)
                ka.smart_sleep()
                if df is not None and not df.empty:
                    rec = df.to_dict(orient="records")[0] if hasattr(df, "to_dict") else {}
                    psbl_qty = int(float(str(rec.get("ord_psbl_qty", 0)).replace(",", "")))
                    result["kis_data"] = rec
                    if psbl_qty >= qty:
                        result["valid"] = True
                    else:
                        result["reason"] = f"KIS max sellable qty={psbl_qty}, requested={qty}"
        except Exception as exc:
            result["reason"] = f"KIS validation failed: {exc}"
            logger.warning("KIS order validation failed for %s: %s", symbol, exc)
        return result
