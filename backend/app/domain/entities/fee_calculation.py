"""
Fee Calculation - Domain Entity (Pure)

Frozen value objects, constants, and side-effect-free functions for
fee-schedule building and trade-input validation.

No I/O, no framework imports, no database coupling.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

FEE_SCHEDULE_LAST_UPDATED: str = "2024-01-01"
FEE_SCHEDULE_DISCLAIMER: str = (
    "Fee rates are indicative and may vary by brokerage. "
    "Always verify with your broker."
)
INCOME_TAX_STATUS: str = "scheduled_2025"
INCOME_TAX_NOTE: str = (
    "Financial investment income tax scheduled for 2025 implementation"
)

AGRICULTURAL_TAX_DESCRIPTION: str = "15% of securities transaction tax"

DECIMAL_ZERO: Decimal = Decimal("0")
DECIMAL_HUNDRED: Decimal = Decimal("100")
QUANTIZE_2DP: Decimal = Decimal("0.01")
QUANTIZE_5DP: Decimal = Decimal("0.00001")


# ---------------------------------------------------------------------------
# Frozen Value Objects
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class FeeBreakdown:
    """Immutable snapshot of a fee-calculation result."""

    gross_amount: Decimal
    commission: Decimal
    transaction_tax: Decimal
    agricultural_tax: Decimal
    exchange_fee: Decimal
    total_fees: Decimal
    net_amount: Decimal
    effective_fee_rate: Decimal


@dataclass(frozen=True, slots=True)
class PnlBreakdown:
    """Immutable snapshot of a profit-loss-calculation result."""

    gross_profit: Decimal
    gross_profit_percent: Decimal
    total_buy_cost: Decimal
    total_sell_proceeds: Decimal
    total_fees_and_taxes: Decimal
    net_profit: Decimal
    net_profit_percent: Decimal
    potential_income_tax: Decimal
    income_tax_applicable: bool


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_fee_inputs(price: Decimal, quantity: int) -> Optional[str]:
    """Return first validation error string, or *None* if valid."""
    if price <= 0:
        return "Price must be greater than 0"
    if quantity <= 0:
        return "Quantity must be greater than 0"
    return None


def validate_pnl_inputs(
    buy_price: Decimal,
    sell_price: Decimal,
    buy_quantity: int,
    sell_quantity: int,
) -> Optional[str]:
    """Return first validation error string, or *None* if valid."""
    if buy_price <= 0 or sell_price <= 0:
        return "Prices must be greater than 0"
    if buy_quantity <= 0 or sell_quantity <= 0:
        return "Quantities must be greater than 0"
    if sell_quantity > buy_quantity:
        return "Sell quantity cannot exceed buy quantity"
    return None


# ---------------------------------------------------------------------------
# Fee-computation helpers (Decimal, deterministic)
# ---------------------------------------------------------------------------

def quantize_2dp(value: Decimal) -> Decimal:
    """Round *value* to 2 decimal places using ROUND_HALF_UP."""
    return value.quantize(QUANTIZE_2DP, rounding=ROUND_HALF_UP)


def compute_commission(
    gross_amount: Decimal,
    rate: Decimal,
    min_commission: Decimal = DECIMAL_ZERO,
) -> Decimal:
    """Apply *rate* to *gross_amount*, floored at *min_commission*."""
    return max(quantize_2dp(gross_amount * rate), min_commission)


def compute_transaction_tax(gross_amount: Decimal, rate: Decimal) -> Decimal:
    """Apply *rate* to *gross_amount* (sell-side only)."""
    return quantize_2dp(gross_amount * rate)


def compute_agricultural_tax(
    transaction_tax: Decimal,
    rate: Decimal,
) -> Decimal:
    """Fraction of *transaction_tax* owed as agricultural special tax."""
    return quantize_2dp(transaction_tax * rate)


def compute_exchange_fee(gross_amount: Decimal, rate: Decimal) -> Decimal:
    """Apply exchange-fee *rate* to *gross_amount*."""
    return quantize_2dp(gross_amount * rate)


def compute_total_fees(
    commission: Decimal,
    transaction_tax: Decimal,
    agricultural_tax: Decimal,
    exchange_fee: Decimal,
) -> Decimal:
    """Sum all fee components."""
    return commission + transaction_tax + agricultural_tax + exchange_fee


def compute_net_amount(
    gross_amount: Decimal,
    total_fees: Decimal,
    *,
    is_sell: bool,
) -> Decimal:
    """Net = gross + fees (buy) or gross − fees (sell)."""
    if is_sell:
        return gross_amount - total_fees
    return gross_amount + total_fees


def compute_effective_fee_rate(
    total_fees: Decimal,
    gross_amount: Decimal,
) -> Decimal:
    """Return fee rate as a percentage, quantized to 5 d.p."""
    if gross_amount <= 0:
        return DECIMAL_ZERO
    return (total_fees / gross_amount * DECIMAL_HUNDRED).quantize(
        QUANTIZE_5DP, rounding=ROUND_HALF_UP,
    )


def build_fee_breakdown(
    gross_amount: Decimal,
    commission: Decimal,
    transaction_tax: Decimal,
    agricultural_tax: Decimal,
    exchange_fee: Decimal,
    *,
    is_sell: bool,
) -> FeeBreakdown:
    """Assemble a complete ``FeeBreakdown`` from individual components."""
    total = compute_total_fees(commission, transaction_tax, agricultural_tax, exchange_fee)
    net = compute_net_amount(gross_amount, total, is_sell=is_sell)
    eff = compute_effective_fee_rate(total, gross_amount)
    return FeeBreakdown(
        gross_amount=gross_amount,
        commission=commission,
        transaction_tax=transaction_tax,
        agricultural_tax=agricultural_tax,
        exchange_fee=exchange_fee,
        total_fees=total,
        net_amount=net,
        effective_fee_rate=eff,
    )


# ---------------------------------------------------------------------------
# Fee-schedule builders
# ---------------------------------------------------------------------------

def build_commission_schedule(
    rates: Dict[str, float],
) -> Dict[str, Dict[str, float]]:
    """``{instrument_name: rate}`` -> ``{name: {rate, rate_percent}}``."""
    return {
        name: {"rate": rate, "rate_percent": rate * 100}
        for name, rate in rates.items()
    }


def build_transaction_tax_schedule(
    rates: Dict[str, Dict[str, float]],
) -> Dict[str, Dict[str, Dict[str, float]]]:
    """Nested ``{instrument: {market: rate}}`` -> API-ready nested dict."""
    return {
        instrument: {
            market: {"rate": rate, "rate_percent": rate * 100}
            for market, rate in markets.items()
        }
        for instrument, markets in rates.items()
    }


def build_exchange_fee_schedule(
    rates: Dict[str, float],
) -> Dict[str, Dict[str, float]]:
    """Same shape as commission schedule."""
    return {
        name: {"rate": rate, "rate_percent": rate * 100}
        for name, rate in rates.items()
    }


def build_income_tax_info(
    threshold: Decimal,
    deduction: Decimal,
    rate: float,
) -> Dict[str, Any]:
    """Build the income-tax section of the fee schedule."""
    return {
        "threshold_krw": threshold,
        "basic_deduction_krw": deduction,
        "tax_rate": rate,
        "tax_rate_percent": rate * 100,
        "status": INCOME_TAX_STATUS,
        "note": INCOME_TAX_NOTE,
    }


def build_fee_schedule(
    *,
    commission_rates: Dict[str, float],
    transaction_tax_rates: Dict[str, Dict[str, float]],
    agricultural_tax_rate: float,
    exchange_fee_rates: Dict[str, float],
    income_tax_threshold: Decimal,
    income_tax_deduction: Decimal,
    income_tax_rate: float,
    min_commission: Decimal,
) -> Dict[str, Any]:
    """Assemble the complete fee schedule dict for the API response.

    Money amounts (threshold, deduction, min_commission) must be ``Decimal``.
    Rates must be plain ``float``.
    """
    return {
        "commission_rates": build_commission_schedule(commission_rates),
        "transaction_tax_rates": build_transaction_tax_schedule(
            transaction_tax_rates,
        ),
        "agricultural_tax_rate": {
            "rate": agricultural_tax_rate,
            "description": AGRICULTURAL_TAX_DESCRIPTION,
        },
        "exchange_fee_rates": build_exchange_fee_schedule(exchange_fee_rates),
        "income_tax": build_income_tax_info(
            income_tax_threshold, income_tax_deduction, income_tax_rate,
        ),
        "min_commission_krw": min_commission,
        "last_updated": FEE_SCHEDULE_LAST_UPDATED,
        "disclaimer": FEE_SCHEDULE_DISCLAIMER,
    }
