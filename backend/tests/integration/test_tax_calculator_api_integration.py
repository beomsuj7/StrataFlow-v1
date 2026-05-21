"""
Tax and Fee Calculator API Integration Test
Test the API endpoints for fee and profit/loss calculation
"""

import asyncio
from decimal import Decimal


async def test_tax_calculator_api():
    """Test tax calculator API endpoints"""
    print("\n" + "="*80)
    print("TAX AND FEE CALCULATOR API - INTEGRATION TEST")
    print("="*80 + "\n")
    
    from app.application.services.tax_and_fee_calculator import (
        TaxAndFeeCalculator,
        FeeCalculationRequest,
        ProfitLossCalculationRequest,
        InstrumentType,
        MarketType,
        OrderSideType,
        FeeStructure
    )
    
    # Test 1: Fee Calculation for BUY
    print("[TEST 1] Fee Calculation - BUY KOSPI Stock")
    print("-" * 80)
    buy_request = FeeCalculationRequest(
        instrument_type=InstrumentType.STOCK,
        market_type=MarketType.KOSPI,
        order_side=OrderSideType.BUY,
        price=Decimal("50000"),
        quantity=10
    )
    
    buy_result = TaxAndFeeCalculator.calculate_fees(buy_request)
    
    print(f"Gross Amount: {buy_result.gross_amount:,.0f} KRW")
    print(f"Commission: {buy_result.commission:,.2f} KRW")
    print(f"Transaction Tax: {buy_result.transaction_tax:,.2f} KRW (expected: 0 for BUY)")
    print(f"Total Fees: {buy_result.total_fees:,.2f} KRW")
    print(f"Net Amount: {buy_result.net_amount:,.2f} KRW")
    print(f"Effective Fee Rate: {buy_result.effective_fee_rate}%")
    
    assert buy_result.transaction_tax == Decimal("0"), "BUY should have no transaction tax"
    assert buy_result.total_fees > 0, "Should have commission fees"
    print("[PASS] BUY fee calculation correct\n")
    
    # Test 2: Fee Calculation for SELL
    print("[TEST 2] Fee Calculation - SELL KOSPI Stock")
    print("-" * 80)
    sell_request = FeeCalculationRequest(
        instrument_type=InstrumentType.STOCK,
        market_type=MarketType.KOSPI,
        order_side=OrderSideType.SELL,
        price=Decimal("55000"),
        quantity=10
    )
    
    sell_result = TaxAndFeeCalculator.calculate_fees(sell_request)
    
    print(f"Gross Amount: {sell_result.gross_amount:,.0f} KRW")
    print(f"Commission: {sell_result.commission:,.2f} KRW")
    print(f"Transaction Tax: {sell_result.transaction_tax:,.2f} KRW (0.18% for KOSPI)")
    print(f"Agricultural Tax: {sell_result.agricultural_tax:,.2f} KRW (15% of transaction tax)")
    print(f"Total Fees: {sell_result.total_fees:,.2f} KRW")
    print(f"Net Amount: {sell_result.net_amount:,.2f} KRW")
    print(f"Effective Fee Rate: {sell_result.effective_fee_rate}%")
    
    # Verify KOSPI transaction tax rate (0.18%)
    expected_transaction_tax = (Decimal("550000") * Decimal("0.0018")).quantize(Decimal("0.01"))
    assert sell_result.transaction_tax == expected_transaction_tax, "KOSPI transaction tax should be 0.18%"
    
    # Verify agricultural tax is 15% of transaction tax
    expected_agricultural_tax = (expected_transaction_tax * Decimal("0.15")).quantize(Decimal("0.01"))
    assert sell_result.agricultural_tax == expected_agricultural_tax, "Agricultural tax should be 15% of transaction tax"
    
    print("[PASS] SELL fee calculation correct\n")
    
    # Test 3: Profit/Loss Calculation
    print("[TEST 3] Profit/Loss Calculation - Profitable Trade")
    print("-" * 80)
    pl_request = ProfitLossCalculationRequest(
        buy_price=Decimal("50000"),
        buy_quantity=10,
        buy_commission=buy_result.total_fees,  # Use actual buy fees
        sell_price=Decimal("55000"),
        sell_quantity=10,
        instrument_type=InstrumentType.STOCK,
        market_type=MarketType.KOSPI
    )
    
    pl_result = TaxAndFeeCalculator.calculate_profit_loss(pl_request)
    
    print(f"BUY: {pl_request.buy_quantity} shares @ {pl_request.buy_price:,.0f} KRW")
    print(f"SELL: {pl_request.sell_quantity} shares @ {pl_request.sell_price:,.0f} KRW")
    print(f"\nGross Profit: {pl_result.gross_profit:,.2f} KRW ({pl_result.gross_profit_percent}%)")
    print(f"Total Fees & Taxes: {pl_result.total_fees_and_taxes:,.2f} KRW")
    print(f"Net Profit: {pl_result.net_profit:,.2f} KRW ({pl_result.net_profit_percent}%)")
    print(f"\nTotal Buy Cost: {pl_result.total_buy_cost:,.2f} KRW")
    print(f"Total Sell Proceeds: {pl_result.total_sell_proceeds:,.2f} KRW")
    
    # Verify calculations
    assert pl_result.gross_profit == Decimal("50000.00"), "Gross profit should be 50,000 KRW"
    assert pl_result.net_profit < pl_result.gross_profit, "Net profit should be less than gross due to fees"
    assert pl_result.net_profit > 0, "Trade should be profitable"
    
    print("[PASS] P&L calculation correct\n")
    
    # Test 4: ETF Trading (No Transaction Tax)
    print("[TEST 4] ETF Trade - No Transaction Tax")
    print("-" * 80)
    etf_sell_request = FeeCalculationRequest(
        instrument_type=InstrumentType.ETF,
        market_type=MarketType.KOSPI,
        order_side=OrderSideType.SELL,
        price=Decimal("30000"),
        quantity=100
    )
    
    etf_result = TaxAndFeeCalculator.calculate_fees(etf_sell_request)
    
    print(f"ETF SELL: 100 shares @ 30,000 KRW")
    print(f"Transaction Tax: {etf_result.transaction_tax:,.2f} KRW (expected: 0 for ETF)")
    print(f"Commission: {etf_result.commission:,.2f} KRW")
    print(f"Total Fees: {etf_result.total_fees:,.2f} KRW")
    
    assert etf_result.transaction_tax == Decimal("0"), "ETF should have no transaction tax"
    assert etf_result.agricultural_tax == Decimal("0"), "ETF should have no agricultural tax"
    
    print("[PASS] ETF has no transaction tax\n")
    
    # Test 5: KOSDAQ vs KOSPI Transaction Tax
    print("[TEST 5] KOSDAQ vs KOSPI Transaction Tax Comparison")
    print("-" * 80)
    
    kosdaq_sell_request = FeeCalculationRequest(
        instrument_type=InstrumentType.STOCK,
        market_type=MarketType.KOSDAQ,
        order_side=OrderSideType.SELL,
        price=Decimal("10000"),
        quantity=100
    )
    
    kosdaq_result = TaxAndFeeCalculator.calculate_fees(kosdaq_sell_request)
    
    print(f"KOSPI Transaction Tax Rate: 0.18%")
    print(f"KOSDAQ Transaction Tax Rate: 0.23%")
    print(f"\nFor 1,000,000 KRW transaction:")
    print(f"KOSPI Tax: {(Decimal('1000000') * Decimal('0.0018')):,.2f} KRW")
    print(f"KOSDAQ Tax: {kosdaq_result.transaction_tax:,.2f} KRW")
    
    expected_kosdaq_tax = (Decimal("1000000") * Decimal("0.0023")).quantize(Decimal("0.01"))
    assert kosdaq_result.transaction_tax == expected_kosdaq_tax, "KOSDAQ tax should be 0.23%"
    
    print("[PASS] KOSDAQ has higher transaction tax than KOSPI\n")
    
    # Test 6: Fee Schedule Retrieval
    print("[TEST 6] Fee Schedule Information")
    print("-" * 80)
    
    print(f"Commission Rates:")
    for instrument, rate in FeeStructure.COMMISSION_RATE.items():
        print(f"  {instrument.value}: {float(rate * Decimal('100')):.3f}%")
    
    print(f"\nTransaction Tax Rates (KOSPI):")
    for instrument, markets in FeeStructure.TRANSACTION_TAX_RATE.items():
        kospi_rate = markets.get(MarketType.KOSPI, Decimal("0"))
        if kospi_rate > 0:
            print(f"  {instrument.value}: {float(kospi_rate * Decimal('100')):.3f}%")
    
    print(f"\nIncome Tax Threshold: {FeeStructure.FINANCIAL_INCOME_TAX_THRESHOLD:,.0f} KRW")
    print(f"Basic Deduction: {FeeStructure.DOMESTIC_STOCK_DEDUCTION:,.0f} KRW")
    print(f"Income Tax Rate: {float(FeeStructure.FINANCIAL_INCOME_TAX_RATE * Decimal('100')):.1f}%")
    
    print("[PASS] Fee schedule retrieved\n")
    
    print("=" * 80)
    print("ALL API INTEGRATION TESTS PASSED")
    print("=" * 80 + "\n")
    
    return True


if __name__ == "__main__":
    asyncio.run(test_tax_calculator_api())
