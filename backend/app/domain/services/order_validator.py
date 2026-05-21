"""
OrderValidator -- Pure Domain Validation Rules
==============================================

Stateless validation for order-related business rules.
No infrastructure dependencies (no DB, no API calls).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import List, Optional, Tuple

from shared.core.constants import KRXFeeRates


class RiskScore(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass(frozen=True)
class OrderCosts:
    """Breakdown of fees and taxes for a single order."""
    gross_value: Decimal
    commission: Decimal
    tax: Decimal
    total_cost: Decimal  # gross + commission + tax (for buys) or gross - commission - tax (for sells)


@dataclass
class ValidationResult:
    """Aggregated validation outcome."""
    is_valid: bool = True
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    risk_score: Optional[RiskScore] = None
    order_costs: Optional[OrderCosts] = None


# -- Thresholds (domain constants) --------------------------------------------
HIGH_RISK_POSITION_SIZE_PCT = Decimal("30")
MEDIUM_RISK_POSITION_SIZE_PCT = Decimal("15")
MIN_ORDER_VALUE_KRW = Decimal("10000")
PRICE_WARNING_PCT = Decimal("10")
PRICE_REJECT_PCT = Decimal("30")
UNFAVORABLE_BUY_PCT = Decimal("1.05")
UNFAVORABLE_SELL_PCT = Decimal("0.95")
CASH_USAGE_WARNING_PCT = Decimal("90")

# -- Margin constants (KRX credit-trading) ------------------------------------
INITIAL_MARGIN_RATIO = Decimal("0.50")
MAINTENANCE_MARGIN_RATIO = Decimal("0.40")


def validate_symbol(symbol: str) -> List[str]:
    """Validate KRX stock symbol format (6-digit numeric)."""
    if not symbol or not symbol.isdigit() or len(symbol) != 6:
        return ["Symbol must be exactly 6 digits"]
    return []


def validate_quantity(quantity: int) -> List[str]:
    """Validate order quantity is positive."""
    if quantity <= 0:
        return ["Quantity must be positive"]
    return []


def validate_minimum_order_value(
    gross_value: Decimal,
    min_value: Decimal = MIN_ORDER_VALUE_KRW,
) -> List[str]:
    """Reject order if gross value is below KRX minimum."""
    if gross_value < min_value:
        return [f"Order value ({gross_value:,.0f} KRW) below minimum ({min_value:,.0f} KRW)"]
    return []


def validate_price_deviation(
    order_price: Decimal,
    market_price: Decimal,
    side: str,
) -> Tuple[List[str], List[str]]:
    """Check limit-price deviation from market -- returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if market_price <= 0:
        return errors, warnings

    diff_pct = abs((order_price - market_price) / market_price * 100)

    if diff_pct > PRICE_REJECT_PCT:
        errors.append(f"Limit price is {diff_pct:.1f}% away from current market price")
    elif diff_pct > PRICE_WARNING_PCT:
        warnings.append(f"Limit price is {diff_pct:.1f}% away from market price")

    if side.upper() == "BUY" and order_price > market_price * UNFAVORABLE_BUY_PCT:
        warnings.append("Buy price is significantly above market price")
    elif side.upper() == "SELL" and order_price < market_price * UNFAVORABLE_SELL_PCT:
        warnings.append("Sell price is significantly below market price")

    return errors, warnings


def validate_sufficient_funds(
    account_balance: Decimal,
    required_cash: Decimal,
) -> Tuple[List[str], List[str]]:
    """Check if buyer has sufficient funds; warn if >90 % usage."""
    errors: List[str] = []
    warnings: List[str] = []

    if account_balance < required_cash:
        errors.append(
            f"Insufficient funds: have {account_balance:,.0f} KRW, "
            f"need {required_cash:,.0f} KRW"
        )
    elif account_balance > 0:
        usage_pct = required_cash / account_balance * 100
        if usage_pct > CASH_USAGE_WARNING_PCT:
            warnings.append(f"This order will use {usage_pct:.1f}% of available cash")

    return errors, warnings


def validate_sufficient_shares(owned_qty: int, sell_qty: int) -> List[str]:
    """Check if seller owns enough shares."""
    if owned_qty < sell_qty:
        return [f"Insufficient shares: have {owned_qty}, trying to sell {sell_qty}"]
    return []


def calculate_order_costs(
    price: Decimal,
    quantity: int,
    is_sell: bool,
    commission_rate: Decimal = KRXFeeRates.ONLINE_STOCK_COMMISSION,
    tax_rate: Decimal = KRXFeeRates.KOSPI_TRANSACTION_TAX,
) -> OrderCosts:
    """Compute gross value, commission, and tax for an order."""
    gross = price * quantity
    commission = gross * commission_rate
    tax = gross * tax_rate if is_sell else Decimal("0")
    total = (gross - commission - tax) if is_sell else (gross + commission)
    return OrderCosts(gross_value=gross, commission=commission, tax=tax, total_cost=total)


def assess_position_risk(
    gross_value: Decimal,
    portfolio_value: Decimal,
) -> Tuple[RiskScore, Decimal]:
    """Classify position size as LOW / MEDIUM / HIGH and return size %."""
    if portfolio_value <= 0:
        return RiskScore.LOW, Decimal("0")
    pct = gross_value / portfolio_value * 100
    if pct > HIGH_RISK_POSITION_SIZE_PCT:
        return RiskScore.HIGH, pct
    if pct > MEDIUM_RISK_POSITION_SIZE_PCT:
        return RiskScore.MEDIUM, pct
    return RiskScore.LOW, pct


def calculate_margin_available(
    equity: Decimal,
    position_value: Decimal,
    initial_margin: Decimal = INITIAL_MARGIN_RATIO,
) -> Decimal:
    """Max buying power under KRX credit-trading margin rules."""
    return max(Decimal("0"), equity / initial_margin - position_value)
