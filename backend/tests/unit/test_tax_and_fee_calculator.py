"""
Unit Tests for Tax and Fee Calculator
======================================

Tests for backend/app/application/services/tax_and_fee_calculator.py

Test Coverage:
- Commission calculation
- Securities transaction tax
- Financial investment income tax
- Total cost calculation
- Edge cases (zero amounts, rounding)
"""
import pytest
from decimal import Decimal

from app.application.services.tax_and_fee_calculator import (
    MarketType,
    InstrumentType,
    OrderSideType,
    FeeStructure,
    TaxAndFeeCalculator,
    FeeCalculationRequest as TransactionRequest,
    FeeCalculationResponse as TransactionResult,
)


class TestFeeStructure:
    """Unit tests for FeeStructure class"""
    
    def test_commission_rates_exist(self):
        """Test: Commission rates defined for all instrument types"""
        for instrument in InstrumentType:
            assert instrument in FeeStructure.COMMISSION_RATE, \
                f"Missing commission rate for {instrument}"
            
            rate = FeeStructure.COMMISSION_RATE[instrument]
            assert rate >= 0, f"Commission rate cannot be negative for {instrument}"
            assert rate < Decimal("0.01"), \
                f"Commission rate suspiciously high for {instrument}: {rate}"
    
    def test_transaction_tax_rates_valid(self):
        """Test: Transaction tax rates are valid"""
        # STOCK should have tax in all markets
        for market in MarketType:
            assert market in FeeStructure.TRANSACTION_TAX_RATE[InstrumentType.STOCK], \
                f"Missing transaction tax for STOCK in {market}"
            
            tax_rate = FeeStructure.TRANSACTION_TAX_RATE[InstrumentType.STOCK][market]
            assert tax_rate >= 0, "Tax rate cannot be negative"
            assert tax_rate <= Decimal("0.01"), \
                f"Tax rate suspiciously high: {tax_rate}"
        
        # ETF should be tax-exempt
        for market in MarketType:
            tax_rate = FeeStructure.TRANSACTION_TAX_RATE[InstrumentType.ETF][market]
            assert tax_rate == Decimal("0"), "ETF should be tax-exempt"


class TestTaxAndFeeCalculator:
    """Unit tests for TaxAndFeeCalculator class"""
    
    @pytest.fixture
    def calculator(self):
        """Create calculator instance"""
        return TaxAndFeeCalculator()
    
    def test_buy_stock_kospi(self, calculator):
        """Test: Calculate fees for buying KOSPI stock"""
        request = TransactionRequest(
            order_side=OrderSideType.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("50000"),  # 50,000 KRW per share
        )
        
        result = calculator.calculate(request)
        
        assert isinstance(result, TransactionResult)
        assert result.commission > 0, "Commission should be charged"
        assert result.transaction_tax == 0, "No tax on buy orders"
        assert result.total_cost > 0
        assert result.net_amount == request.quantity * request.price + result.total_cost
    
    def test_sell_stock_kospi(self, calculator):
        """Test: Calculate fees for selling KOSPI stock"""
        request = TransactionRequest(
            order_side=OrderSideType.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("50000"),
        )
        
        result = calculator.calculate(request)
        
        assert result.commission > 0, "Commission should be charged"
        assert result.transaction_tax > 0, "Tax should be charged on sell orders"
        
        # KOSPI stock tax rate: 0.0018 (0.18%)
        gross_amount = request.quantity * request.price
        expected_tax = (gross_amount * Decimal("0.0018")).quantize(
            Decimal("1"), rounding="ROUND_HALF_UP"
        )
        
        assert result.transaction_tax == expected_tax, \
            f"Expected tax {expected_tax}, got {result.transaction_tax}"
        
        assert result.net_amount == gross_amount - result.total_cost
    
    def test_buy_etf_no_tax(self, calculator):
        """Test: ETF purchases have no transaction tax"""
        request = TransactionRequest(
            order_side=OrderSideType.SELL,
            instrument_type=InstrumentType.ETF,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("10000"),
        )
        
        result = calculator.calculate(request)
        
        assert result.transaction_tax == 0, "ETF should have no transaction tax"
        assert result.commission > 0, "ETF should still have commission"
    
    def test_kosdaq_higher_tax(self, calculator):
        """Test: KOSDAQ has higher tax rate than KOSPI"""
        # KOSPI stock
        kospi_request = TransactionRequest(
            order_side=OrderSideType.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("10000"),
        )
        kospi_result = calculator.calculate(kospi_request)
        
        # KOSDAQ stock (same price)
        kosdaq_request = TransactionRequest(
            order_side=OrderSideType.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSDAQ,
            quantity=100,
            price=Decimal("10000"),
        )
        kosdaq_result = calculator.calculate(kosdaq_request)
        
        assert kosdaq_result.transaction_tax > kospi_result.transaction_tax, \
            "KOSDAQ tax should be higher than KOSPI (0.23% vs 0.18%)"
    
    def test_zero_quantity(self, calculator):
        """Test: Zero quantity returns zero fees"""
        request = TransactionRequest(
            order_side=OrderSideType.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=0,
            price=Decimal("10000"),
        )
        
        result = calculator.calculate(request)
        
        assert result.commission == 0
        assert result.transaction_tax == 0
        assert result.total_cost == 0
        assert result.net_amount == 0
    
    def test_zero_price(self, calculator):
        """Test: Zero price returns zero fees"""
        request = TransactionRequest(
            order_side=OrderSideType.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("0"),
        )
        
        result = calculator.calculate(request)
        
        assert result.commission == 0
        assert result.transaction_tax == 0
        assert result.total_cost == 0
        assert result.net_amount == 0
    
    def test_large_transaction(self, calculator):
        """Test: Large transaction calculation"""
        request = TransactionRequest(
            order_side=OrderSideType.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=10000,
            price=Decimal("100000"),  # 1 billion KRW transaction
        )
        
        result = calculator.calculate(request)
        
        gross_amount = Decimal("1000000000")  # 1 billion
        
        # Commission: 0.015% of 1B = 150,000 KRW
        expected_commission = (gross_amount * Decimal("0.00015")).quantize(
            Decimal("1"), rounding="ROUND_HALF_UP"
        )
        
        # Tax: 0.18% of 1B = 1,800,000 KRW
        expected_tax = (gross_amount * Decimal("0.0018")).quantize(
            Decimal("1"), rounding="ROUND_HALF_UP"
        )
        
        assert result.commission == expected_commission
        assert result.transaction_tax == expected_tax
        # total_cost also includes agricultural_tax and exchange_fee
        assert result.total_cost == (
            result.commission + result.transaction_tax +
            result.agricultural_tax + result.exchange_fee
        )
    
    def test_rounding_precision(self, calculator):
        """Test: Fees are rounded correctly"""
        request = TransactionRequest(
            order_side=OrderSideType.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=333,
            price=Decimal("12345.67"),  # Odd price
        )
        
        result = calculator.calculate(request)
        
        # All fee amounts should be rounded to at most 2 decimal places
        assert result.commission == result.commission.quantize(Decimal("0.01")), \
            "Commission should be rounded to 2 dp"
        assert result.transaction_tax == result.transaction_tax.quantize(Decimal("0.01")), \
            "Tax should be rounded to 2 dp"
        assert result.total_cost == result.total_cost.quantize(Decimal("0.01")), \
            "Total cost should be rounded to 2 dp"
    
    def test_commission_calculation_accuracy(self, calculator):
        """Test: Commission calculated accurately"""
        request = TransactionRequest(
            order_side=OrderSideType.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("10000"),
        )
        
        result = calculator.calculate(request)
        
        gross_amount = Decimal("1000000")  # 100 shares * 10,000 KRW
        commission_rate = FeeStructure.COMMISSION_RATE[InstrumentType.STOCK]
        expected_commission = (gross_amount * commission_rate).quantize(
            Decimal("1"), rounding="ROUND_HALF_UP"
        )
        
        assert result.commission == expected_commission, \
            f"Expected {expected_commission}, got {result.commission}"
    
    def test_total_cost_consistency(self, calculator):
        """Test: Total cost is sum of all fees"""
        request = TransactionRequest(
            order_side=OrderSideType.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("50000"),
        )
        
        result = calculator.calculate(request)
        
        calculated_total = result.commission + result.transaction_tax + \
                          result.exchange_fee + result.other_fees
        
        assert result.total_cost == calculated_total, \
            "Total cost should equal sum of all individual fees"
    
    def test_net_amount_buy_vs_sell(self, calculator):
        """Test: Net amount calculation differs for buy vs sell"""
        # Buy order: net_amount = gross + costs
        buy_request = TransactionRequest(
            order_side=OrderSideType.BUY,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("10000"),
        )
        buy_result = calculator.calculate(buy_request)
        
        gross_amount = Decimal("1000000")
        assert buy_result.net_amount == gross_amount + buy_result.total_cost, \
            "Buy: net_amount should be gross + costs"
        
        # Sell order: net_amount = gross - costs
        sell_request = TransactionRequest(
            order_side=OrderSideType.SELL,
            instrument_type=InstrumentType.STOCK,
            market_type=MarketType.KOSPI,
            quantity=100,
            price=Decimal("10000"),
        )
        sell_result = calculator.calculate(sell_request)
        
        assert sell_result.net_amount == gross_amount - sell_result.total_cost, \
            "Sell: net_amount should be gross - costs"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
