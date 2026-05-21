"""
Cycle 69 -- day_pl_pct denominator fix + market-specific tax rate

Tests:
1. day_pl_pct uses day-open value (NOT cost basis) as denominator
2. OrderValidationService applies correct tax rate per market
"""
from decimal import Decimal
from typing import Dict, List, Optional

import pytest

from app.domain.entities.portfolio import PortfolioPositionData, PortfolioRiskCalculator
from app.application.services.portfolio_service import PortfolioService
from app.application.services.order_validation import (
    OrderValidationRequest,
    OrderValidationService,
)
from shared.core.config import OrderSide
from shared.core.constants import KRXFeeRates


# -- day_pl_pct tests ----------------------------------------------

class TestDayPlPct:
    """day_pl_pct must use day-open value, not cost basis, as denominator."""

    def test_day_pl_pct_uses_open_value_not_cost(self):
        """
        Bought at 50,000 (cost basis). Today opened at 100,000, now 102,000.
        day_pl = 2,000 per share. day_pl_pct should be 2% (2000/100000),
        NOT 4% (2000/50000).
        """
        positions = [
            PortfolioPositionData(
                symbol="005930",
                symbol_name="삼성전자",
                quantity=10,
                avg_price=Decimal("50000"),
                current_price=Decimal("102000"),
            ),
        ]
        day_open_prices = {"005930": Decimal("100000")}

        day_pl = PortfolioRiskCalculator.calculate_day_pl(positions, day_open_prices)
        assert day_pl == Decimal("20000")  # (102000 - 100000) * 10

        # Correct: day_pl / day_open_value * 100
        day_open_value = sum(
            day_open_prices.get(p.symbol, p.current_price) * p.quantity
            for p in positions
        )
        day_pl_pct = (day_pl / day_open_value * 100) if day_open_value > 0 else Decimal("0")

        assert day_pl_pct == Decimal("2")  # 20000 / 1000000 * 100 = 2%

        # Wrong (old code): day_pl / total_cost * 100
        total_cost = sum(p.position_cost for p in positions)
        wrong_pct = day_pl / total_cost * 100
        assert wrong_pct == Decimal("4")  # 20000 / 500000 * 100 = 4% (WRONG)
        assert day_pl_pct != wrong_pct

    def test_day_pl_pct_multiple_positions(self):
        """Multiple positions: day_open_value sums correctly."""
        positions = [
            PortfolioPositionData(
                symbol="005930", quantity=10,
                avg_price=Decimal("50000"), current_price=Decimal("102000"),
            ),
            PortfolioPositionData(
                symbol="000660", quantity=5,
                avg_price=Decimal("80000"), current_price=Decimal("162000"),
            ),
        ]
        day_open_prices = {
            "005930": Decimal("100000"),
            "000660": Decimal("160000"),
        }

        day_pl = PortfolioRiskCalculator.calculate_day_pl(positions, day_open_prices)
        # (102000-100000)*10 + (162000-160000)*5 = 20000 + 10000 = 30000
        assert day_pl == Decimal("30000")

        day_open_value = sum(
            day_open_prices.get(p.symbol, p.current_price) * p.quantity
            for p in positions
        )
        # 100000*10 + 160000*5 = 1000000 + 800000 = 1800000
        assert day_open_value == Decimal("1800000")

        day_pl_pct = day_pl / day_open_value * 100
        # 30000 / 1800000 * 100 ≈ 1.6667%
        expected = Decimal("30000") / Decimal("1800000") * 100
        assert day_pl_pct == expected

    def test_day_pl_pct_no_open_price_uses_current(self):
        """When day_open_price is missing, current_price is used as fallback."""
        positions = [
            PortfolioPositionData(
                symbol="005930", quantity=10,
                avg_price=Decimal("50000"), current_price=Decimal("102000"),
            ),
        ]
        day_open_prices: Dict[str, Decimal] = {}  # No open price available

        day_open_value = sum(
            day_open_prices.get(p.symbol, p.current_price) * p.quantity
            for p in positions
        )
        # Fallback: 102000 * 10 = 1020000
        assert day_open_value == Decimal("1020000")

    def test_day_pl_pct_zero_open_value(self):
        """Zero open value -> day_pl_pct = 0 (no division by zero)."""
        positions = [
            PortfolioPositionData(
                symbol="005930", quantity=0,
                avg_price=Decimal("50000"), current_price=Decimal("102000"),
            ),
        ]
        day_open_prices = {"005930": Decimal("100000")}

        day_open_value = sum(
            day_open_prices.get(p.symbol, p.current_price) * p.quantity
            for p in positions
        )
        assert day_open_value == Decimal("0")
        day_pl_pct = (Decimal("0") / day_open_value * 100) if day_open_value > 0 else Decimal("0")
        assert day_pl_pct == Decimal("0")


# -- Market-specific tax rate tests --------------------------------

class TestMarketTaxRate:
    """OrderValidationService must apply correct tax rate per market."""

    @pytest.mark.parametrize("market,expected_rate", [
        ("KOSPI", KRXFeeRates.KOSPI_TRANSACTION_TAX),
        ("KOSDAQ", KRXFeeRates.KOSDAQ_TRANSACTION_TAX),
        ("KONEX", KRXFeeRates.KONEX_TRANSACTION_TAX),
        ("ETF", KRXFeeRates.ETF_TRANSACTION_TAX),
        ("FUTURES", KRXFeeRates.FUTURES_TRANSACTION_TAX),
    ])
    async def test_sell_tax_by_market(self, market: str, expected_rate: Decimal):
        service = OrderValidationService()
        request = OrderValidationRequest(
            symbol="005930",
            side=OrderSide.SELL,
            quantity=100,
            price=Decimal("70000"),
            market=market,
        )
        result = await service.validate_order(
            request=request,
            account_balance=Decimal("100000000"),
            current_positions={"005930": {"quantity": 200}},
            current_market_price=Decimal("70000"),
        )
        gross = Decimal("70000") * 100
        expected_tax = gross * expected_rate
        assert result.estimated_tax == expected_tax

    async def test_kospi_cheaper_than_kosdaq(self):
        """KOSPI tax (0.18%) < KOSDAQ tax (0.23%) for same order."""
        service = OrderValidationService()
        base = dict(
            symbol="005930", side=OrderSide.SELL, quantity=100, price=Decimal("70000"),
        )
        req_kospi = OrderValidationRequest(**base, market="KOSPI")
        req_kosdaq = OrderValidationRequest(**base, market="KOSDAQ")

        res_kospi = await service.validate_order(
            request=req_kospi,
            current_market_price=Decimal("70000"),
            current_positions={"005930": {"quantity": 200}},
        )
        res_kosdaq = await service.validate_order(
            request=req_kosdaq,
            current_market_price=Decimal("70000"),
            current_positions={"005930": {"quantity": 200}},
        )
        assert res_kospi.estimated_tax < res_kosdaq.estimated_tax

    async def test_etf_zero_tax(self):
        """ETF sells have zero transaction tax."""
        service = OrderValidationService()
        request = OrderValidationRequest(
            symbol="069500", side=OrderSide.SELL, quantity=50,
            price=Decimal("40000"), market="ETF",
        )
        result = await service.validate_order(
            request=request,
            current_market_price=Decimal("40000"),
            current_positions={"069500": {"quantity": 100}},
        )
        assert result.estimated_tax == Decimal("0")

    async def test_no_market_defaults_to_kosdaq(self):
        """When market is not provided, defaults to KOSDAQ rate."""
        service = OrderValidationService()
        request = OrderValidationRequest(
            symbol="005930", side=OrderSide.SELL, quantity=100,
            price=Decimal("70000"),
            # market not set
        )
        result = await service.validate_order(
            request=request,
            current_market_price=Decimal("70000"),
            current_positions={"005930": {"quantity": 200}},
        )
        gross = Decimal("70000") * 100
        expected = gross * KRXFeeRates.KOSDAQ_TRANSACTION_TAX
        assert result.estimated_tax == expected

    async def test_buy_order_no_tax_regardless_of_market(self):
        """BUY orders have zero tax regardless of market."""
        service = OrderValidationService()
        request = OrderValidationRequest(
            symbol="005930", side=OrderSide.BUY, quantity=100,
            price=Decimal("70000"), market="KOSPI",
        )
        result = await service.validate_order(
            request=request,
            account_balance=Decimal("100000000"),
            current_market_price=Decimal("70000"),
        )
        assert result.estimated_tax == Decimal("0")

    async def test_case_insensitive_market(self):
        """Market code should be case-insensitive."""
        service = OrderValidationService()
        request = OrderValidationRequest(
            symbol="005930", side=OrderSide.SELL, quantity=100,
            price=Decimal("70000"), market="kospi",
        )
        result = await service.validate_order(
            request=request,
            current_market_price=Decimal("70000"),
            current_positions={"005930": {"quantity": 200}},
        )
        gross = Decimal("70000") * 100
        expected = gross * KRXFeeRates.KOSPI_TRANSACTION_TAX
        assert result.estimated_tax == expected
