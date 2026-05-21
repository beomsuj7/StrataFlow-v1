"""
Tax and Fee Calculation Service
매매 차익에 대한 세금 및 수수료 정확한 계산

Handles:
- Securities transaction tax (증권거래세)
- Brokerage commission (위탁수수료)
- Exchange transaction fee (거래소 수수료)
- Financial investment income tax (금융투자소득세)
- Agricultural special tax (농어촌특별세)
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum
from datetime import datetime

from shared.core.logger import get_logger
from shared.core.constants import KRXFeeRates

logger = get_logger(__name__)


class MarketType(str, Enum):
    """Market type for fee calculation"""
    KOSPI = "KOSPI"
    KOSDAQ = "KOSDAQ"
    KONEX = "KONEX"


class InstrumentType(str, Enum):
    """Instrument type for different tax rules"""
    STOCK = "STOCK"  # 주식
    ETF = "ETF"  # ETF
    ETN = "ETN"  # ETN
    ELW = "ELW"  # ELW (Equity-Linked Warrant)
    REIT = "REIT"  # 리츠
    FUTURES = "FUTURES"  # 선물
    OPTIONS = "OPTIONS"  # 옵션


class OrderSideType(str, Enum):
    """Order side"""
    BUY = "BUY"
    SELL = "SELL"


# =============================================================================
# Fee and Tax Configuration (한국거래소 기준, 2024년)
# =============================================================================

class FeeStructure:
    """
    한국 증권 거래 수수료 및 세금 구조
    
    Core rates sourced from shared.core.constants.KRXFeeRates (SINGLE SOURCE OF TRUTH).
    Instrument-specific overrides below.
    
    References:
    - KRX (한국거래소) 수수료 규정
    - 증권거래세법
    - 금융투자소득세법 (2025년 시행 예정)
    """
    
    # ==================== 위탁수수료 (Brokerage Commission) ====================
    # 증권사마다 다르지만, 일반적인 온라인 거래 기준
    COMMISSION_RATE = {
        InstrumentType.STOCK: KRXFeeRates.ONLINE_STOCK_COMMISSION,  # 0.015%
        InstrumentType.ETF: Decimal("0.00005"),    # 0.005%
        InstrumentType.ETN: Decimal("0.00005"),    # 0.005%
        InstrumentType.ELW: Decimal("0.0003"),     # 0.03%
        InstrumentType.REIT: KRXFeeRates.ONLINE_STOCK_COMMISSION,  # 0.015%
        InstrumentType.FUTURES: Decimal("0.0001"), # 0.01%
        InstrumentType.OPTIONS: Decimal("0.0001"), # 0.01%
    }
    
    # Minimum commission (최소 수수료)
    MIN_COMMISSION = Decimal("0")  # 일부 증권사는 최소 수수료 없음
    
    # ==================== 증권거래세 (Securities Transaction Tax) ====================
    # 매도 시에만 부과
    TRANSACTION_TAX_RATE = {
        InstrumentType.STOCK: {
            MarketType.KOSPI: KRXFeeRates.KOSPI_TRANSACTION_TAX,  # 0.18%
            MarketType.KOSDAQ: KRXFeeRates.KOSDAQ_TRANSACTION_TAX,  # 0.23%
            MarketType.KONEX: KRXFeeRates.KONEX_TRANSACTION_TAX,  # 0.1%
        },
        InstrumentType.ETF: {
            MarketType.KOSPI: KRXFeeRates.ETF_TRANSACTION_TAX,
            MarketType.KOSDAQ: KRXFeeRates.ETF_TRANSACTION_TAX,
            MarketType.KONEX: KRXFeeRates.ETF_TRANSACTION_TAX,
        },
        InstrumentType.ETN: {
            MarketType.KOSPI: KRXFeeRates.KOSPI_TRANSACTION_TAX,
            MarketType.KOSDAQ: KRXFeeRates.KOSDAQ_TRANSACTION_TAX,
            MarketType.KONEX: KRXFeeRates.KONEX_TRANSACTION_TAX,
        },
        InstrumentType.REIT: {
            MarketType.KOSPI: KRXFeeRates.KOSPI_TRANSACTION_TAX,
            MarketType.KOSDAQ: KRXFeeRates.KOSDAQ_TRANSACTION_TAX,
            MarketType.KONEX: KRXFeeRates.KONEX_TRANSACTION_TAX,
        },
        InstrumentType.FUTURES: {
            MarketType.KOSPI: KRXFeeRates.FUTURES_TRANSACTION_TAX,
            MarketType.KOSDAQ: KRXFeeRates.FUTURES_TRANSACTION_TAX,
            MarketType.KONEX: KRXFeeRates.FUTURES_TRANSACTION_TAX,
        },
        InstrumentType.OPTIONS: {
            MarketType.KOSPI: KRXFeeRates.FUTURES_TRANSACTION_TAX,
            MarketType.KOSDAQ: KRXFeeRates.FUTURES_TRANSACTION_TAX,
            MarketType.KONEX: KRXFeeRates.FUTURES_TRANSACTION_TAX,
        },
    }
    
    # ==================== 농어촌특별세 (Agricultural Special Tax) ====================
    # 증권거래세의 일정 비율
    AGRICULTURAL_TAX_RATE = KRXFeeRates.AGRICULTURAL_TAX_RATE_OF_TAX  # 15%
    
    # ==================== 거래소 수수료 (Exchange Fee) ====================
    EXCHANGE_FEE_RATE = {
        InstrumentType.STOCK: Decimal("0.0000036"),  # 0.00036%
        InstrumentType.ETF: Decimal("0.0000036"),
        InstrumentType.FUTURES: Decimal("0.000015"),
    }
    
    # ==================== 금융투자소득세 (Financial Investment Income Tax) ====================
    # 2025년 시행 예정 (현재는 미시행)
    # 연간 금융투자소득이 5000만원 초과 시 과세
    FINANCIAL_INCOME_TAX_THRESHOLD = Decimal("50000000")  # 5000만원
    FINANCIAL_INCOME_TAX_RATE = Decimal("0.22")  # 22% (지방소득세 포함)
    
    # 국내주식 기본공제
    DOMESTIC_STOCK_DEDUCTION = Decimal("5000000")  # 500만원


class FeeCalculationRequest(BaseModel):
    """Fee calculation request"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "instrument_type": "STOCK",
                "market_type": "KOSPI",
                "order_side": "BUY",
                "price": 50000,
                "quantity": 10
            }
        },
    )

    # Transaction details
    instrument_type: InstrumentType = Field(..., description="Instrument type")
    market_type: MarketType = Field(..., description="Market type")
    order_side: OrderSideType = Field(..., description="Buy or Sell")
    
    # Pricing
    price: Decimal = Field(..., description="Execution price per share", ge=0)
    quantity: int = Field(..., description="Number of shares", ge=0)
    
    # Optional overrides
    commission_rate_override: Optional[Decimal] = Field(
        None,
        description="Override default commission rate (증권사별 차등 적용)"
    )


class FeeCalculationResponse(BaseModel):
    """Fee calculation response with detailed breakdown"""
    
    # Transaction summary
    gross_amount: Decimal = Field(..., description="Total transaction amount (price × quantity)")
    net_amount: Decimal = Field(..., description="Final amount after all fees and taxes")
    
    # Fee breakdown
    commission: Decimal = Field(..., description="Brokerage commission (위탁수수료)")
    transaction_tax: Decimal = Field(..., description="Securities transaction tax (증권거래세)")
    agricultural_tax: Decimal = Field(..., description="Agricultural special tax (농어촌특별세)")
    exchange_fee: Decimal = Field(..., description="Exchange transaction fee (거래소 수수료)")
    
    # Total costs
    total_fees: Decimal = Field(..., description="Total fees and taxes")
    
    # Additional info
    effective_fee_rate: Decimal = Field(..., description="Effective fee rate as percentage")
    
    # Breakdown details
    details: Dict[str, Any] = Field(default_factory=dict, description="Detailed calculation breakdown")

    @property
    def total_cost(self) -> Decimal:
        """Alias for total_fees (backward compatibility)"""
        return self.total_fees

    @property
    def other_fees(self) -> Decimal:
        """Agricultural tax exposed as other_fees (backward compatibility)"""
        return self.agricultural_tax

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "gross_amount": 500000,
                "net_amount": 500750,
                "commission": 75,
                "transaction_tax": 0,
                "agricultural_tax": 0,
                "exchange_fee": 1.8,
                "total_fees": 76.8,
                "effective_fee_rate": 0.01536,
                "details": {
                    "order_side": "BUY",
                    "price": 50000,
                    "quantity": 10
                }
            }
        }
    )


class ProfitLossCalculationRequest(BaseModel):
    """Profit/Loss calculation request with tax implications"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "buy_price": 50000,
                "buy_quantity": 10,
                "buy_commission": 75,
                "sell_price": 55000,
                "sell_quantity": 10,
                "instrument_type": "STOCK",
                "market_type": "KOSPI"
            }
        },
    )

    # Entry trade
    buy_price: Decimal = Field(..., description="Average buy price", gt=0)
    buy_quantity: int = Field(..., description="Total quantity bought", gt=0)
    buy_commission: Decimal = Field(Decimal("0"), description="Buy commission paid")
    
    # Exit trade
    sell_price: Decimal = Field(..., description="Average sell price", gt=0)
    sell_quantity: int = Field(..., description="Total quantity sold", gt=0)
    sell_commission: Optional[Decimal] = Field(None, description="Sell commission (if known)")
    sell_transaction_tax: Optional[Decimal] = Field(None, description="Sell tax (if known)")
    
    # Instrument details
    instrument_type: InstrumentType = Field(InstrumentType.STOCK, description="Instrument type")
    market_type: MarketType = Field(MarketType.KOSPI, description="Market type")
    
    # Optional: Annual P&L context for tax calculation
    annual_profit_to_date: Optional[Decimal] = Field(
        None,
        description="Annual profit so far (for tax threshold check)"
    )


class ProfitLossCalculationResponse(BaseModel):
    """Profit/Loss calculation response"""
    
    # Gross P&L
    gross_profit: Decimal = Field(..., description="Profit before fees and taxes")
    gross_profit_percent: Decimal = Field(..., description="Profit percentage")
    
    # Fees and taxes
    total_buy_cost: Decimal = Field(..., description="Total cost including buy fees")
    total_sell_proceeds: Decimal = Field(..., description="Total proceeds after sell fees and taxes")
    total_fees_and_taxes: Decimal = Field(..., description="Sum of all fees and taxes")
    
    # Net P&L
    net_profit: Decimal = Field(..., description="Net profit after all fees and taxes")
    net_profit_percent: Decimal = Field(..., description="Net profit percentage")
    
    # Tax details
    potential_income_tax: Decimal = Field(
        Decimal("0"),
        description="Potential financial investment income tax (if applicable)"
    )
    income_tax_applicable: bool = Field(
        False,
        description="Whether income tax applies"
    )
    
    # Breakdown
    breakdown: Dict[str, Any] = Field(default_factory=dict, description="Detailed breakdown")
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "gross_profit": 50000,
                "gross_profit_percent": 10.0,
                "total_buy_cost": 500075,
                "total_sell_proceeds": 548925,
                "total_fees_and_taxes": 1150,
                "net_profit": 48850,
                "net_profit_percent": 9.77,
                "potential_income_tax": 0,
                "income_tax_applicable": False
            }
        }
    )


class TaxAndFeeCalculator:
    """
    Tax and Fee Calculator
    한국 증권시장 수수료 및 세금 계산기
    """

    def calculate(self, request: FeeCalculationRequest = None, **kwargs) -> Union[FeeCalculationResponse, Dict[str, Any]]:
        """
        Unified calculate method (backward-compatible convenience wrapper).

        - Called with a FeeCalculationRequest -> delegates to calculate_fees,
          returns FeeCalculationResponse (attribute access).
        - Called with keyword arguments -> builds request internally,
          returns a plain dict with simplified keys.
        """
        if request is not None:
            return self.calculate_fees(request)

        # Keyword-argument path (used by property-based tests)
        price = kwargs.get("price", 0)
        quantity = kwargs.get("quantity", 0)

        # Handle zero values that would fail Pydantic gt=0 validation
        if price == 0 or quantity == 0:
            return {
                "commission": 0,
                "tax": 0,
                "exchange_fee": 0,
                "other_fees": 0,
                "total_cost": 0,
                "net_amount": 0,
                "gross_amount": 0,
            }

        req = FeeCalculationRequest(
            order_side=kwargs["order_side"],
            instrument_type=kwargs["instrument_type"],
            market_type=kwargs["market_type"],
            quantity=quantity,
            price=Decimal(str(price)),
        )
        resp = self.calculate_fees(req)

        return {
            "commission": resp.commission,
            "tax": resp.transaction_tax,
            "exchange_fee": resp.exchange_fee,
            "other_fees": resp.agricultural_tax,
            "total_cost": resp.total_fees,
            "net_amount": resp.net_amount,
            "gross_amount": resp.gross_amount,
        }

    @staticmethod
    def calculate_fees(request: FeeCalculationRequest) -> FeeCalculationResponse:
        """
        Calculate all fees and taxes for a transaction
        
        Args:
            request: Fee calculation request
            
        Returns:
            Detailed fee breakdown
        """
        # Calculate gross amount
        gross_amount = Decimal(str(request.price)) * Decimal(str(request.quantity))
        
        # ==================== Commission ====================
        commission_rate = (
            request.commission_rate_override
            if request.commission_rate_override is not None
            else FeeStructure.COMMISSION_RATE.get(request.instrument_type, Decimal("0.00015"))
        )
        
        commission = (gross_amount * commission_rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        commission = max(commission, FeeStructure.MIN_COMMISSION)
        
        # ==================== Transaction Tax (매도 시에만) ====================
        transaction_tax = Decimal("0")
        agricultural_tax = Decimal("0")
        
        if request.order_side == OrderSideType.SELL:
            # Get transaction tax rate
            tax_rates = FeeStructure.TRANSACTION_TAX_RATE.get(request.instrument_type, {})
            tax_rate = tax_rates.get(request.market_type, Decimal("0"))
            
            transaction_tax = (gross_amount * tax_rate).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            
            # Agricultural tax (증권거래세의 15%)
            agricultural_tax = (transaction_tax * FeeStructure.AGRICULTURAL_TAX_RATE).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        
        # ==================== Exchange Fee ====================
        exchange_rate = FeeStructure.EXCHANGE_FEE_RATE.get(
            request.instrument_type,
            Decimal("0.0000036")
        )
        exchange_fee = (gross_amount * exchange_rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        
        # ==================== Total ====================
        total_fees = commission + transaction_tax + agricultural_tax + exchange_fee
        
        # Net amount (매수 시 +, 매도 시 -)
        if request.order_side == OrderSideType.BUY:
            net_amount = gross_amount + total_fees
        else:
            net_amount = gross_amount - total_fees
        
        # Effective fee rate
        effective_fee_rate = (
            (total_fees / gross_amount * Decimal("100"))
            if gross_amount > 0
            else Decimal("0")
        ).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
        
        logger.info(
            f"Fee calculation: {request.order_side.value} "
            f"{request.quantity} @ {request.price} = "
            f"Gross: {gross_amount}, Fees: {total_fees}, Net: {net_amount}"
        )
        
        return FeeCalculationResponse(
            gross_amount=gross_amount,
            net_amount=net_amount,
            commission=commission,
            transaction_tax=transaction_tax,
            agricultural_tax=agricultural_tax,
            exchange_fee=exchange_fee,
            total_fees=total_fees,
            effective_fee_rate=effective_fee_rate,
            details={
                "order_side": request.order_side.value,
                "instrument_type": request.instrument_type.value,
                "market_type": request.market_type.value,
                "price": float(request.price),
                "quantity": request.quantity,
                "commission_rate": float(commission_rate),
                "transaction_tax_rate": float(tax_rates.get(request.market_type, Decimal("0"))) if request.order_side == OrderSideType.SELL else 0
            }
        )
    
    @staticmethod
    def calculate_profit_loss(request: ProfitLossCalculationRequest) -> ProfitLossCalculationResponse:
        """
        Calculate profit/loss with all fees and potential taxes
        
        Args:
            request: P&L calculation request
            
        Returns:
            Detailed P&L breakdown
        """
        # Calculate buy cost
        buy_amount = Decimal(str(request.buy_price)) * Decimal(str(request.buy_quantity))
        total_buy_cost = buy_amount + request.buy_commission
        
        # Calculate sell proceeds (if fees not provided, calculate them)
        sell_amount = Decimal(str(request.sell_price)) * Decimal(str(request.sell_quantity))
        
        if request.sell_commission is None or request.sell_transaction_tax is None:
            # Calculate sell fees
            sell_fee_request = FeeCalculationRequest(
                instrument_type=request.instrument_type,
                market_type=request.market_type,
                order_side=OrderSideType.SELL,
                price=request.sell_price,
                quantity=request.sell_quantity
            )
            sell_fees = TaxAndFeeCalculator.calculate_fees(sell_fee_request)
            
            sell_commission = sell_fees.commission
            sell_transaction_tax = sell_fees.transaction_tax + sell_fees.agricultural_tax
            sell_exchange_fee = sell_fees.exchange_fee
        else:
            sell_commission = request.sell_commission
            sell_transaction_tax = request.sell_transaction_tax
            sell_exchange_fee = Decimal("0")
        
        total_sell_proceeds = sell_amount - (sell_commission + sell_transaction_tax + sell_exchange_fee)
        
        # Gross profit
        gross_profit = sell_amount - buy_amount
        gross_profit_percent = (
            (gross_profit / buy_amount * Decimal("100"))
            if buy_amount > 0
            else Decimal("0")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        
        # Net profit
        total_fees_and_taxes = (
            request.buy_commission +
            sell_commission +
            sell_transaction_tax +
            sell_exchange_fee
        )
        
        net_profit = total_sell_proceeds - total_buy_cost
        net_profit_percent = (
            (net_profit / total_buy_cost * Decimal("100"))
            if total_buy_cost > 0
            else Decimal("0")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        
        # ==================== Potential Income Tax ====================
        # 금융투자소득세 (2025년 시행 예정, 현재 계산만)
        potential_income_tax = Decimal("0")
        income_tax_applicable = False
        
        if request.annual_profit_to_date is not None:
            total_annual_profit = request.annual_profit_to_date + net_profit
            
            if total_annual_profit > FeeStructure.DOMESTIC_STOCK_DEDUCTION:
                taxable_income = total_annual_profit - FeeStructure.DOMESTIC_STOCK_DEDUCTION
                
                if taxable_income > FeeStructure.FINANCIAL_INCOME_TAX_THRESHOLD:
                    # Only the portion above threshold is taxed
                    potential_income_tax = (
                        (taxable_income - FeeStructure.FINANCIAL_INCOME_TAX_THRESHOLD) *
                        FeeStructure.FINANCIAL_INCOME_TAX_RATE
                    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    
                    income_tax_applicable = True
        
        logger.info(
            f"P&L calculation: Buy {request.buy_quantity} @ {request.buy_price}, "
            f"Sell {request.sell_quantity} @ {request.sell_price}, "
            f"Gross: {gross_profit} ({gross_profit_percent}%), "
            f"Net: {net_profit} ({net_profit_percent}%)"
        )
        
        return ProfitLossCalculationResponse(
            gross_profit=gross_profit.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            gross_profit_percent=gross_profit_percent,
            total_buy_cost=total_buy_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            total_sell_proceeds=total_sell_proceeds.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            total_fees_and_taxes=total_fees_and_taxes.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            net_profit=net_profit.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            net_profit_percent=net_profit_percent,
            potential_income_tax=potential_income_tax,
            income_tax_applicable=income_tax_applicable,
            breakdown={
                "buy_amount": float(buy_amount),
                "buy_commission": float(request.buy_commission),
                "total_buy_cost": float(total_buy_cost),
                "sell_amount": float(sell_amount),
                "sell_commission": float(sell_commission),
                "sell_transaction_tax": float(sell_transaction_tax),
                "sell_exchange_fee": float(sell_exchange_fee),
                "total_sell_proceeds": float(total_sell_proceeds),
                "gross_profit": float(gross_profit),
                "net_profit": float(net_profit),
                "total_fees_and_taxes": float(total_fees_and_taxes)
            }
        )
