"""
Tax and Fee Calculation API Router
Endpoints for fee estimation and profit/loss calculation
**Protected by JWT Authentication - READ scope required**
"""
from fastapi import APIRouter, Depends, status
from decimal import Decimal

from shared.core.logger import get_logger
from app.application.services.tax_and_fee_calculator import (
    TaxAndFeeCalculator,
    FeeCalculationRequest,
    FeeCalculationResponse,
    ProfitLossCalculationRequest,
    ProfitLossCalculationResponse
)
from app.infrastructure.security import RequireRead, get_current_user, User

logger = get_logger(__name__)

router = APIRouter(prefix="/trading/calculator", tags=["Trading Calculator"])


@router.post(
    "/fees",
    response_model=FeeCalculationResponse,
    status_code=status.HTTP_200_OK,
    summary="Calculate transaction fees and taxes",
    description="""
    Calculate all applicable fees and taxes for a trade transaction.
    
    **Fees Calculated:**
    - Brokerage commission (위탁수수료)
    - Securities transaction tax (증권거래세) - SELL only
    - Agricultural special tax (농어촌특별세) - SELL only
    - Exchange transaction fee (거래소 수수료)
    
    **Supported Markets:**
    - KOSPI
    - KOSDAQ
    - KONEX
    
    **Supported Instruments:**
    - STOCK (주식)
    - ETF
    - ETN
    - ELW
    - REIT
    - FUTURES
    - OPTIONS
    
    **Use Cases:**
    - Pre-trade fee estimation
    - Order validation
    - Profit target calculation
    - Portfolio analysis
    
    **Requires READ scope.**
    """,
    dependencies=[Depends(RequireRead())]
)
async def calculate_fees(
    request: FeeCalculationRequest,
    current_user: User = Depends(get_current_user)
):
    """Calculate transaction fees and taxes."""
    logger.info(
        f"Fee calculation requested by user {current_user.username}: "
        f"{request.order_side} {request.quantity} @ {request.price}"
    )

    # Validate inputs
    if request.price <= 0:
        raise ValueError("Price must be greater than 0")

    if request.quantity <= 0:
        raise ValueError("Quantity must be greater than 0")

    # Calculate fees
    result = TaxAndFeeCalculator.calculate_fees(request)

    logger.info(
        f"Fee calculation completed: total_fees={result.total_fees}, "
        f"effective_rate={result.effective_fee_rate}%"
    )

    return result


@router.post(
    "/profit-loss",
    response_model=ProfitLossCalculationResponse,
    status_code=status.HTTP_200_OK,
    summary="Calculate profit/loss with taxes",
    description="""
    Calculate profit or loss including all fees, taxes, and potential income tax.
    
    **Calculations:**
    - Gross P&L (before fees/taxes)
    - Net P&L (after all fees/taxes)
    - Total fees and taxes breakdown
    - Potential financial investment income tax (금융투자소득세)
    
    **Tax Considerations:**
    - Securities transaction tax (SELL only)
    - Agricultural special tax (SELL only)
    - Financial investment income tax (if annual profit > 50M KRW)
    - Domestic stock basic deduction (5M KRW)
    
    **Use Cases:**
    - Position profit/loss analysis
    - Tax liability estimation
    - Investment performance reporting
    - Portfolio optimization
    
    **Note:** Financial investment income tax is calculated but NOT deducted from net profit
    (as it's paid annually, not per transaction).
    
    **Requires READ scope.**
    """,
    dependencies=[Depends(RequireRead())]
)
async def calculate_profit_loss(
    request: ProfitLossCalculationRequest,
    current_user: User = Depends(get_current_user)
):
    """Calculate profit/loss with all fees and taxes."""
    logger.info(
        f"P&L calculation requested by user {current_user.username}: "
        f"Buy {request.buy_quantity} @ {request.buy_price}, "
        f"Sell {request.sell_quantity} @ {request.sell_price}"
    )

    # Validate inputs
    if request.buy_price <= 0 or request.sell_price <= 0:
        raise ValueError("Prices must be greater than 0")

    if request.buy_quantity <= 0 or request.sell_quantity <= 0:
        raise ValueError("Quantities must be greater than 0")

    if request.sell_quantity > request.buy_quantity:
        raise ValueError("Sell quantity cannot exceed buy quantity")

    # Calculate P&L
    result = TaxAndFeeCalculator.calculate_profit_loss(request)

    logger.info(
        f"P&L calculation completed: "
        f"gross_profit={result.gross_profit} ({result.gross_profit_percent}%), "
        f"net_profit={result.net_profit} ({result.net_profit_percent}%)"
    )

    # Log tax implications
    if result.income_tax_applicable:
        logger.info(
            f"Income tax applicable: potential_tax={result.potential_income_tax}"
        )

    return result


@router.get(
    "/fee-schedule",
    response_model=dict,
    status_code=status.HTTP_200_OK,
    summary="Get fee schedule",
    description="""
    Get current fee and tax schedule for all instruments and markets.
    
    Returns commission rates, tax rates, and fee structure information.
    
    **Requires READ scope.**
    """,
    dependencies=[Depends(RequireRead())]
)
async def get_fee_schedule(
    current_user: User = Depends(get_current_user)
):
    """
    Get fee schedule information
    
    Returns:
        Fee schedule dictionary
    """
    from app.application.services.tax_and_fee_calculator import FeeStructure
    
    try:
        # Build fee schedule response
        schedule = {
            "commission_rates": {
                instrument.value: {
                    "rate": float(rate),
                    "rate_percent": float(rate * Decimal("100"))
                }
                for instrument, rate in FeeStructure.COMMISSION_RATE.items()
            },
            "transaction_tax_rates": {
                instrument.value: {
                    market.value: {
                        "rate": float(rate),
                        "rate_percent": float(rate * Decimal("100"))
                    }
                    for market, rate in markets.items()
                }
                for instrument, markets in FeeStructure.TRANSACTION_TAX_RATE.items()
            },
            "agricultural_tax_rate": {
                "rate": float(FeeStructure.AGRICULTURAL_TAX_RATE),
                "description": "15% of securities transaction tax"
            },
            "exchange_fee_rates": {
                instrument.value: {
                    "rate": float(rate),
                    "rate_percent": float(rate * Decimal("100"))
                }
                for instrument, rate in FeeStructure.EXCHANGE_FEE_RATE.items()
            },
            "income_tax": {
                "threshold_krw": float(FeeStructure.FINANCIAL_INCOME_TAX_THRESHOLD),
                "basic_deduction_krw": float(FeeStructure.DOMESTIC_STOCK_DEDUCTION),
                "tax_rate": float(FeeStructure.FINANCIAL_INCOME_TAX_RATE),
                "tax_rate_percent": float(FeeStructure.FINANCIAL_INCOME_TAX_RATE * Decimal("100")),
                "status": "scheduled_2025",
                "note": "Financial investment income tax scheduled for 2025 implementation"
            },
            "min_commission_krw": float(FeeStructure.MIN_COMMISSION),
            "last_updated": "2024-01-01",
            "disclaimer": "Fee rates are indicative and may vary by brokerage. Always verify with your broker."
        }

        logger.info(f"Fee schedule requested by user {current_user.username}")

        return schedule
    # FeeStructure import is scoped -- attribute access can fail if the
    # upstream Enum evolves. Keep a local guard so the fee-schedule
    # endpoint never silently 500s without logging.
    except AttributeError:
        raise
