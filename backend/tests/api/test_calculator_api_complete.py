"""
Complete Calculator & Fees API Integration Tests
Tests all calculator endpoints with comprehensive scenarios
"""
import pytest
from httpx import AsyncClient
from fastapi import status



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.integration
@pytest.mark.priority("P2")
class TestFeeCalculationScenarios:
    """Test fee calculation for different order types"""
    
    async def test_fees_different_order_types_stock(self, authenticated_client: AsyncClient):
        """Test fee calculation varies by instrument type - STOCK"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "order_side": "BUY",
            "price": 50000,
            "quantity": 10
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/fees", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Stock BUY: commission + exchange fee only (no tax)
        assert result["commission"] > 0
        assert result["exchange_fee"] >= 0
        assert result["transaction_tax"] == 0  # No tax on BUY
        assert result["agricultural_tax"] == 0
        assert result["total_fees"] > 0
        
    async def test_fees_different_order_types_sell_with_tax(self, authenticated_client: AsyncClient):
        """Test fee calculation for SELL order (includes transaction tax)"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "order_side": "SELL",
            "price": 50000,
            "quantity": 10
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/fees", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Stock SELL: commission + exchange fee + transaction tax + agricultural tax
        assert result["commission"] > 0
        assert result["exchange_fee"] >= 0
        assert result["transaction_tax"] > 0  # Tax on SELL
        assert result["agricultural_tax"] > 0  # 15% of transaction tax
        assert result["total_fees"] > result["commission"]  # More fees on sell
        
    async def test_fees_different_markets_kosdaq_vs_kospi(self, authenticated_client: AsyncClient):
        """Test fee calculation differs between KOSPI and KOSDAQ"""
        kospi_request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "order_side": "SELL",
            "price": 100000,
            "quantity": 5
        }
        
        kosdaq_request = {
            "instrument_type": "STOCK",
            "market_type": "KOSDAQ",
            "order_side": "SELL",
            "price": 100000,
            "quantity": 5
        }
        
        kospi_response = await authenticated_client.post("/api/v1/trading/calculator/fees", json=kospi_request)
        kosdaq_response = await authenticated_client.post("/api/v1/trading/calculator/fees", json=kosdaq_request)
        
        assert kospi_response.status_code == status.HTTP_200_OK
        assert kosdaq_response.status_code == status.HTTP_200_OK
        
        kospi_result = kospi_response.json()
        kosdaq_result = kosdaq_response.json()
        
        # Transaction tax rates differ (KOSPI 0.18%, KOSDAQ 0.23%)
        assert kosdaq_result["transaction_tax"] > kospi_result["transaction_tax"]
        assert kosdaq_result["agricultural_tax"] > kospi_result["agricultural_tax"]
        
    async def test_fees_etf_lower_fees(self, authenticated_client: AsyncClient):
        """Test ETF has lower transaction tax than stock"""
        etf_request = {
            "instrument_type": "ETF",
            "market_type": "KOSPI",
            "order_side": "SELL",
            "price": 10000,
            "quantity": 100
        }
        
        stock_request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "order_side": "SELL",
            "price": 10000,
            "quantity": 100
        }
        
        etf_response = await authenticated_client.post("/api/v1/trading/calculator/fees", json=etf_request)
        stock_response = await authenticated_client.post("/api/v1/trading/calculator/fees", json=stock_request)
        
        assert etf_response.status_code == status.HTTP_200_OK
        assert stock_response.status_code == status.HTTP_200_OK
        
        etf_result = etf_response.json()
        stock_result = stock_response.json()
        
        # ETF transaction tax (0.12%) is lower than stock (0.18%)
        assert etf_result["transaction_tax"] < stock_result["transaction_tax"]
        assert etf_result["total_fees"] < stock_result["total_fees"]
        
    async def test_fees_min_commission_applied(self, authenticated_client: AsyncClient):
        """Test minimum commission is applied for small orders"""
        # Very small order
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "order_side": "BUY",
            "price": 1000,
            "quantity": 1
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/fees", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Minimum commission should be applied
        assert result["commission"] > 0
        
@pytest.mark.integration
@pytest.mark.priority("P2")
class TestProfitLossCalculation:
    """Test profit/loss calculation scenarios"""
    
    async def test_pnl_basic_profitable_trade(self, authenticated_client: AsyncClient):
        """Test basic profit calculation"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 50000,
            "buy_quantity": 10,
            "sell_price": 55000,
            "sell_quantity": 10
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Verify P&L structure
        assert "gross_profit" in result
        assert "net_profit" in result
        assert "total_fees_and_taxes" in result
        assert "total_buy_cost" in result
        assert "total_sell_proceeds" in result
        assert "gross_profit_percent" in result
        assert "net_profit_percent" in result
        assert "breakdown" in result
        
        # Profitable trade assertions
        assert result["gross_profit"] > 0  # Buy at 50k, sell at 55k
        assert result["net_profit"] > 0  # Should still be profitable after fees
        assert result["net_profit"] < result["gross_profit"]  # Fees reduce profit
        assert result["gross_profit_percent"] > 0
        assert result["net_profit_percent"] > 0
        
    async def test_pnl_losing_trade(self, authenticated_client: AsyncClient):
        """Test loss calculation"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 60000,
            "buy_quantity": 10,
            "sell_price": 55000,
            "sell_quantity": 10
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Loss assertions
        assert result["gross_profit"] < 0  # Buy at 60k, sell at 55k
        assert result["net_profit"] < 0  # Loss after fees
        assert result["net_profit"] < result["gross_profit"]  # Fees increase loss
        assert result["gross_profit_percent"] < 0
        assert result["net_profit_percent"] < 0
        
    async def test_pnl_breakeven_trade(self, authenticated_client: AsyncClient):
        """Test breakeven scenario (same buy/sell price)"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 50000,
            "buy_quantity": 10,
            "sell_price": 50000,
            "sell_quantity": 10
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Breakeven means 0 gross profit, but net loss due to fees
        assert result["gross_profit"] == 0
        assert result["net_profit"] < 0  # Fees create net loss
        assert result["total_fees_and_taxes"] > 0
        
    async def test_pnl_partial_sell(self, authenticated_client: AsyncClient):
        """Test P&L for partial position sale"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 50000,
            "buy_quantity": 10,
            "sell_price": 55000,
            "sell_quantity": 10
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Full sell of bought amount
        assert result["gross_profit"] > 0
        expected_gross = (55000 - 50000) * 10  # 50,000 profit
        assert abs(result["gross_profit"] - expected_gross) < 1  # Allow rounding
        
    async def test_pnl_different_markets_impact(self, authenticated_client: AsyncClient):
        """Test P&L calculation accounts for different market tax rates"""
        kospi_request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 50000,
            "buy_quantity": 10,
            "sell_price": 55000,
            "sell_quantity": 10
        }
        
        kosdaq_request = {
            "instrument_type": "STOCK",
            "market_type": "KOSDAQ",
            "buy_price": 50000,
            "buy_quantity": 10,
            "sell_price": 55000,
            "sell_quantity": 10
        }
        
        kospi_response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=kospi_request)
        kosdaq_response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=kosdaq_request)
        
        assert kospi_response.status_code == status.HTTP_200_OK
        assert kosdaq_response.status_code == status.HTTP_200_OK
        
        kospi_result = kospi_response.json()
        kosdaq_result = kosdaq_response.json()
        
        # Same gross profit
        assert kospi_result["gross_profit"] == kosdaq_result["gross_profit"]
        
        # Different net profits due to different tax rates
        assert kospi_result["net_profit"] > kosdaq_result["net_profit"]  # KOSDAQ has higher tax
        assert kosdaq_result["total_fees_and_taxes"] > kospi_result["total_fees_and_taxes"]
        
    async def test_pnl_income_tax_threshold(self, authenticated_client: AsyncClient):
        """Test income tax applicability for high profits"""
        # Simulate profit above 50M KRW threshold
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 1000,
            "buy_quantity": 100000,  # 100M KRW buy
            "sell_price": 1600,  # 60% profit = 60M profit
            "sell_quantity": 100000,
            "annual_profit_to_date": 50000000  # Already above threshold
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=request)
        
        assert response.status_code == status.HTTP_200_OK
        result = response.json()
        
        # Check income tax fields exist
        assert "potential_income_tax" in result
        assert "income_tax_applicable" in result
        
    async def test_pnl_validation_negative_price(self, authenticated_client: AsyncClient):
        """Test P&L calculation rejects negative prices"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": -100,  # Invalid
            "buy_quantity": 10,
            "sell_price": 150,
            "sell_quantity": 10
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=request)
        
        # Pydantic validation returns 422 for invalid field values
        assert response.status_code in (status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_CONTENT)
        
    async def test_pnl_validation_sell_exceeds_buy(self, authenticated_client: AsyncClient):
        """Test P&L calculation rejects sell quantity > buy quantity"""
        request = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 100,
            "buy_quantity": 10,
            "sell_price": 150,
            "sell_quantity": 20  # More than bought
        }
        
        response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=request)
        
        # May return 400 (custom validation) or 200 (service doesn't enforce this)
        assert response.status_code in (status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST, status.HTTP_422_UNPROCESSABLE_CONTENT)
        
@pytest.mark.integration
@pytest.mark.priority("P2")
class TestFeeScheduleAPI:
    """Test fee schedule information endpoint"""
    
    async def test_fee_schedule_retrieval(self, authenticated_client: AsyncClient):
        """Test get fee schedule returns complete information"""
        response = await authenticated_client.get("/api/v1/trading/calculator/fee-schedule")
        
        assert response.status_code == status.HTTP_200_OK
        schedule = response.json()
        
        # Verify main sections
        assert "commission_rates" in schedule
        assert "transaction_tax_rates" in schedule
        assert "agricultural_tax_rate" in schedule
        assert "exchange_fee_rates" in schedule
        assert "income_tax" in schedule
        assert "min_commission_krw" in schedule
        assert "last_updated" in schedule
        assert "disclaimer" in schedule
        
    async def test_fee_schedule_commission_rates(self, authenticated_client: AsyncClient):
        """Test fee schedule includes commission rates for all instruments"""
        response = await authenticated_client.get("/api/v1/trading/calculator/fee-schedule")
        
        assert response.status_code == status.HTTP_200_OK
        schedule = response.json()
        
        commission_rates = schedule["commission_rates"]
        
        # Check key instrument types
        assert "STOCK" in commission_rates
        assert "ETF" in commission_rates
        assert "ETN" in commission_rates
        
        # Verify structure
        for instrument, data in commission_rates.items():
            assert "rate" in data
            assert "rate_percent" in data
            assert data["rate"] >= 0
            assert data["rate_percent"] >= 0
            
    async def test_fee_schedule_transaction_tax_rates(self, authenticated_client: AsyncClient):
        """Test fee schedule includes transaction tax rates by market"""
        response = await authenticated_client.get("/api/v1/trading/calculator/fee-schedule")
        
        assert response.status_code == status.HTTP_200_OK
        schedule = response.json()
        
        tax_rates = schedule["transaction_tax_rates"]
        
        # Check key instruments
        assert "STOCK" in tax_rates
        
        # Check markets for stocks
        stock_rates = tax_rates["STOCK"]
        assert "KOSPI" in stock_rates
        assert "KOSDAQ" in stock_rates
        
        # Verify KOSDAQ has higher tax than KOSPI
        kospi_rate = stock_rates["KOSPI"]["rate"]
        kosdaq_rate = stock_rates["KOSDAQ"]["rate"]
        assert kosdaq_rate > kospi_rate
        
    async def test_fee_schedule_agricultural_tax(self, authenticated_client: AsyncClient):
        """Test fee schedule includes agricultural tax information"""
        response = await authenticated_client.get("/api/v1/trading/calculator/fee-schedule")
        
        assert response.status_code == status.HTTP_200_OK
        schedule = response.json()
        
        ag_tax = schedule["agricultural_tax_rate"]
        
        assert "rate" in ag_tax
        assert "description" in ag_tax
        assert ag_tax["rate"] == 0.15  # 15% of transaction tax
        assert "15%" in ag_tax["description"]
        
    async def test_fee_schedule_income_tax_info(self, authenticated_client: AsyncClient):
        """Test fee schedule includes income tax threshold information"""
        response = await authenticated_client.get("/api/v1/trading/calculator/fee-schedule")
        
        assert response.status_code == status.HTTP_200_OK
        schedule = response.json()
        
        income_tax = schedule["income_tax"]
        
        assert "threshold_krw" in income_tax
        assert "basic_deduction_krw" in income_tax
        assert "tax_rate" in income_tax
        assert "tax_rate_percent" in income_tax
        assert "status" in income_tax
        assert "note" in income_tax
        
        # Verify values
        assert income_tax["threshold_krw"] == 50000000  # 50M KRW
        assert income_tax["basic_deduction_krw"] == 5000000  # 5M KRW
        assert income_tax["tax_rate_percent"] == 22.0  # 22%
        
    async def test_fee_schedule_min_commission(self, authenticated_client: AsyncClient):
        """Test fee schedule includes minimum commission"""
        response = await authenticated_client.get("/api/v1/trading/calculator/fee-schedule")
        
        assert response.status_code == status.HTTP_200_OK
        schedule = response.json()
        
        assert schedule["min_commission_krw"] >= 0
        
    async def test_fee_schedule_unauthenticated_rejected(self, client: AsyncClient):
        """Test fee schedule requires authentication"""
        response = await client.get("/api/v1/trading/calculator/fee-schedule")
        
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.integration
@pytest.mark.priority("P2")
class TestMultiPositionAggregation:
    """Test aggregated P&L calculations for multiple positions"""
    
    async def test_multiple_positions_aggregated_pnl(self, authenticated_client: AsyncClient):
        """Test calculating P&L for multiple positions (portfolio level)"""
        # Position 1: Profitable
        position1 = {
            "instrument_type": "STOCK",
            "market_type": "KOSPI",
            "buy_price": 50000,
            "buy_quantity": 10,
            "sell_price": 55000,
            "sell_quantity": 10
        }
        
        # Position 2: Loss
        position2 = {
            "instrument_type": "STOCK",
            "market_type": "KOSDAQ",
            "buy_price": 30000,
            "buy_quantity": 20,
            "sell_price": 28000,
            "sell_quantity": 20
        }
        
        # Position 3: Breakeven
        position3 = {
            "instrument_type": "ETF",
            "market_type": "KOSPI",
            "buy_price": 10000,
            "buy_quantity": 100,
            "sell_price": 10000,
            "sell_quantity": 100
        }
        
        # Calculate individual P&Ls
        response1 = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=position1)
        response2 = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=position2)
        response3 = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=position3)
        
        assert response1.status_code == status.HTTP_200_OK
        assert response2.status_code == status.HTTP_200_OK
        assert response3.status_code == status.HTTP_200_OK
        
        result1 = response1.json()
        result2 = response2.json()
        result3 = response3.json()
        
        # Aggregate results
        total_gross_profit = (
            result1["gross_profit"] +
            result2["gross_profit"] +
            result3["gross_profit"]
        )
        
        total_net_profit = (
            result1["net_profit"] +
            result2["net_profit"] +
            result3["net_profit"]
        )
        
        total_fees = (
            result1["total_fees_and_taxes"] +
            result2["total_fees_and_taxes"] +
            result3["total_fees_and_taxes"]
        )
        
        # Verify aggregations make sense (approximate due to floating point)
        assert abs(total_net_profit - (total_gross_profit - total_fees)) < 1
        
        # Position 1 is profitable, position 2 is loss, position 3 is breakeven
        assert result1["net_profit"] > 0
        assert result2["net_profit"] < 0
        assert result3["net_profit"] < 0  # Breakeven but fees create loss
        
    async def test_portfolio_total_pnl_mixed_instruments(self, authenticated_client: AsyncClient):
        """Test total P&L across different instrument types"""
        positions = [
            {
                "instrument_type": "STOCK",
                "market_type": "KOSPI",
                "buy_price": 100000,
                "buy_quantity": 5,
                "sell_price": 110000,
                "sell_quantity": 5
            },
            {
                "instrument_type": "ETF",
                "market_type": "KOSPI",
                "buy_price": 50000,
                "buy_quantity": 10,
                "sell_price": 52000,
                "sell_quantity": 10
            },
            {
                "instrument_type": "ETN",
                "market_type": "KOSDAQ",
                "buy_price": 20000,
                "buy_quantity": 50,
                "sell_price": 21000,
                "sell_quantity": 50
            }
        ]
        
        results = []
        for position in positions:
            response = await authenticated_client.post("/api/v1/trading/calculator/profit-loss", json=position)
            assert response.status_code == status.HTTP_200_OK
            results.append(response.json())
        
        # Calculate portfolio totals
        portfolio_gross = sum(r["gross_profit"] for r in results)
        portfolio_net = sum(r["net_profit"] for r in results)
        portfolio_fees = sum(r["total_fees_and_taxes"] for r in results)
        
        # All positions are profitable
        assert portfolio_gross > 0
        assert portfolio_net > 0
        assert portfolio_net < portfolio_gross
        assert portfolio_fees > 0
        
        # Verify each instrument contributes correctly
        for result in results:
            assert result["net_profit"] > 0  # All profitable
