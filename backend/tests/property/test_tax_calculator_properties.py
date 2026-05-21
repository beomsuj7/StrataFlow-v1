"""
Property-based Tests for Tax and Fee Calculator
================================================

Uses Hypothesis to generate random test cases and validate invariants

Tests mathematical properties that should hold for all inputs:
- Commission is always positive
- Total cost >= individual components
- Selling incurs tax, buying does not
- ETF has no transaction tax
- Scale: commission proportional to transaction value

Usage:
    pytest backend/tests/property/ -v
    pytest backend/tests/property/ --hypothesis-show-statistics
"""
import pytest
from hypothesis import given, assume, strategies as st, settings
from decimal import Decimal

from app.application.services.tax_and_fee_calculator import (
    TaxAndFeeCalculator,
    OrderSideType as OrderSide,
    InstrumentType,
    MarketType,
)


pytestmark = pytest.mark.property


# Strategy definitions for Hypothesis
quantities = st.integers(min_value=1, max_value=100000)
prices = st.integers(min_value=100, max_value=1000000)
order_sides = st.sampled_from([OrderSide.BUY, OrderSide.SELL])
instrument_types = st.sampled_from([InstrumentType.STOCK, InstrumentType.ETF, InstrumentType.FUTURES])
market_types = st.sampled_from([MarketType.KOSPI, MarketType.KOSDAQ, MarketType.KONEX])


class TestTaxCalculatorInvariants:
    """Property-based tests for tax calculator mathematical invariants"""
    
    @given(
        order_side=order_sides,
        instrument_type=instrument_types,
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=200)
    def test_commission_is_always_positive(
        self, order_side, instrument_type, market_type, quantity, price
    ):
        """Property: Commission should always be positive for valid orders"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=order_side,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        assert result['commission'] > 0, \
            f"Commission must be positive for qty={quantity}, price={price}"
    
    @given(
        order_side=order_sides,
        instrument_type=instrument_types,
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=200)
    def test_total_cost_equals_sum_of_components(
        self, order_side, instrument_type, market_type, quantity, price
    ):
        """Property: total_cost = commission + tax + exchange_fee + other_fees"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=order_side,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        expected_total = (
            result['commission'] +
            result['tax'] +
            result['exchange_fee'] +
            result['other_fees']
        )
        
        assert result['total_cost'] == expected_total, \
            f"Total cost mismatch: {result['total_cost']} != {expected_total}"
    
    @given(
        instrument_type=instrument_types,
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=200)
    def test_buy_order_has_no_tax(
        self, instrument_type, market_type, quantity, price
    ):
        """Property: BUY orders should never have transaction tax"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=OrderSide.BUY,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        assert result['tax'] == 0, \
            f"BUY order should not have tax, got {result['tax']}"
    
    @given(
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=150)
    def test_etf_has_no_tax(self, market_type, quantity, price):
        """Property: ETF should have no transaction tax (exempted)"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=OrderSide.SELL,
            instrument_type=InstrumentType.ETF,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        assert result['tax'] == 0, \
            f"ETF should be tax-exempt, got tax={result['tax']}"
    
    @given(
        order_side=order_sides,
        instrument_type=instrument_types,
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=200)
    def test_commission_scales_with_transaction_value(
        self, order_side, instrument_type, market_type, quantity, price
    ):
        """Property: Larger transaction value should have higher commission"""
        # Skip tiny transactions where rounding dominates
        assume(quantity * price >= 100000)
        calculator = TaxAndFeeCalculator()
        
        result1 = calculator.calculate(
            order_side=order_side,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        # Double the quantity
        result2 = calculator.calculate(
            order_side=order_side,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity * 2,
            price=price
        )
        
        # Commission should scale (approximately double)
        # Allow some tolerance for rounding
        ratio = result2['commission'] / result1['commission']
        assert 1.9 <= ratio <= 2.1, \
            f"Commission should scale ~2x, got ratio={ratio:.2f}"
    
    @given(
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=100)
    def test_kosdaq_tax_higher_than_kospi(self, market_type, quantity, price):
        """Property: KOSDAQ tax rate (0.23%) > KOSPI tax rate (0.18%)"""
        # Only test for STOCK to ensure tax applies
        calculator = TaxAndFeeCalculator()
        
        kospi_result = calculator.calculate(
            order_side=OrderSide.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=quantity,
            price=price
        )
        
        kosdaq_result = calculator.calculate(
            order_side=OrderSide.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSDAQ,
            quantity=quantity,
            price=price
        )
        
        assert kosdaq_result['tax'] > kospi_result['tax'], \
            f"KOSDAQ tax ({kosdaq_result['tax']}) should exceed KOSPI tax ({kospi_result['tax']})"
    
    @given(
        order_side=order_sides,
        instrument_type=instrument_types,
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=200)
    def test_all_fees_are_rounded_numbers(
        self, order_side, instrument_type, market_type, quantity, price
    ):
        """Property: All fee amounts should be rounded to at most 2 decimal places"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=order_side,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        from decimal import Decimal as D
        for field in ['commission', 'tax', 'exchange_fee', 'other_fees', 'total_cost']:
            val = result[field]
            assert val == D(str(val)).quantize(D("0.01")), \
                f"{field} should be rounded to 2 dp, got {val}"
    
    @given(
        order_side=order_sides,
        instrument_type=instrument_types,
        market_type=market_types,
        quantity=quantities,
        price=prices
    )
    @settings(max_examples=200)
    def test_net_amount_relationship(
        self, order_side, instrument_type, market_type, quantity, price
    ):
        """Property: net_amount = gross ± total_cost (+ for BUY, - for SELL)"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=order_side,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        gross_amount = quantity * price
        
        if order_side == OrderSide.BUY:
            # Buying: you pay more (gross + costs)
            expected_net = gross_amount + result['total_cost']
        else:
            # Selling: you receive less (gross - costs)
            expected_net = gross_amount - result['total_cost']
        
        assert result['net_amount'] == expected_net, \
            f"Net amount mismatch: {result['net_amount']} != {expected_net}"


class TestEdgeCases:
    """Property-based tests for edge cases and boundary conditions"""
    
    @given(price=prices)
    @settings(max_examples=50)
    def test_zero_quantity_results_in_zero_fees(self, price):
        """Property: Zero quantity should result in zero fees"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=OrderSide.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=0,
            price=price
        )
        
        assert result['commission'] == 0
        assert result['tax'] == 0
        assert result['total_cost'] == 0
    
    @given(quantity=quantities)
    @settings(max_examples=50)
    def test_zero_price_results_in_zero_fees(self, quantity):
        """Property: Zero price should result in zero fees"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=OrderSide.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=quantity,
            price=0
        )
        
        assert result['commission'] == 0
        assert result['tax'] == 0
        assert result['total_cost'] == 0
    
    @given(
        quantity=st.integers(min_value=1, max_value=1000000),
        price=st.integers(min_value=1, max_value=1000000)
    )
    @settings(max_examples=100)
    def test_large_transaction_no_overflow(self, quantity, price):
        """Property: Very large transactions should not cause overflow"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=OrderSide.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=quantity,
            price=price
        )
        
        # Should not raise exception and values should be positive
        assert result['commission'] >= 0
        assert result['tax'] >= 0
        assert result['total_cost'] >= 0
        
        # Gross amount should be representable
        gross = quantity * price
        assert gross > 0


class TestCommissionBounds:
    """Property-based tests for commission rate boundaries"""
    
    @given(
        order_side=order_sides,
        instrument_type=instrument_types,
        market_type=market_types,
        quantity=st.integers(min_value=10, max_value=10000),
        price=st.integers(min_value=1000, max_value=100000)
    )
    @settings(max_examples=150)
    def test_commission_within_expected_range(
        self, order_side, instrument_type, market_type, quantity, price
    ):
        """Property: Commission should be within reasonable percentage of gross"""
        calculator = TaxAndFeeCalculator()
        
        result = calculator.calculate(
            order_side=order_side,
            instrument_type=instrument_type,
            market_type=market_type,
            quantity=quantity,
            price=price
        )
        
        gross_amount = quantity * price
        commission_pct = result['commission'] / gross_amount
        
        # Commission should be less than 1% for most cases
        assert commission_pct < 0.01, \
            f"Commission {commission_pct:.4%} exceeds 1% (commission={result['commission']}, gross={gross_amount})"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--hypothesis-show-statistics"])
