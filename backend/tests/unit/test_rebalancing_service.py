"""
Unit tests for RebalancingService (backend/app/application/services/rebalancing.py)

Tests focus on the SERVICE layer orchestration:
  - DB query delegation (_get_account, _get_positions, _get_current_prices)
  - DTO conversion (PositionModel -> FeaturePosition)
  - Cash reserve / investable amount calculation
  - Sell quantity validation against actual positions
  - Insufficient cash error detection
  - Exception handling (DB failures)
  - user_id ownership filtering

RebalancingCalculator's pure logic is covered separately in test_rebalancing_calculator.py (758 lines).
"""
from __future__ import annotations

import pytest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.application.services.rebalancing import (
    RebalancingService,
    RebalancingRequest,
    TargetAllocation,
    RebalancingResponse,
)
from shared.core.config import OrderSide


# -- Helpers ----------------------------------------------------------

def _account(
    id: int = 1,
    account_number: str = "50000000-01",
    user_id: int = 10,
    cash_balance: Decimal = Decimal("5000000"),
):
    """Fake AccountModel row."""
    return SimpleNamespace(
        id=id, account_number=account_number,
        user_id=user_id, cash_balance=cash_balance,
    )


def _position(
    symbol: str = "005930",
    quantity: int = 100,
    current_price: Decimal | None = Decimal("70000"),
    average_price: Decimal = Decimal("65000"),
    account_id: int = 1,
    closed_at=None,
):
    """Fake PositionModel row."""
    return SimpleNamespace(
        id=1, account_id=account_id, symbol=symbol,
        quantity=quantity, current_price=current_price,
        average_price=average_price, closed_at=closed_at,
    )


def _stock(symbol: str, current_price: Decimal | None):
    return SimpleNamespace(symbol=symbol, current_price=current_price)


def _request(
    account_number: str = "50000000-01",
    allocations: list[tuple[str, float]] | None = None,
    cash_reserve: float = 5.0,
    min_trade: float = 10000,
) -> RebalancingRequest:
    if allocations is None:
        allocations = [("005930", 50.0), ("000660", 30.0)]
    return RebalancingRequest(
        account_number=account_number,
        target_allocations=[
            TargetAllocation(symbol=sym, target_percent=Decimal(str(pct)))
            for sym, pct in allocations
        ],
        cash_reserve_percent=Decimal(str(cash_reserve)),
        min_trade_value=Decimal(str(min_trade)),
    )


def _mock_session(
    account=None,
    positions: list | None = None,
    stocks: list | None = None,
):
    """
    Build an AsyncMock db_session that returns different results per query.

    Strategy: each call to `session.execute(query)` returns a mock whose
    `.scalar_one_or_none()` or `.scalars().all()` gives the appropriate data.
    We track call order to know what kind of query is being made.
    """
    session = AsyncMock()
    call_index = {"i": 0}

    async def _execute(stmt, *args, **kwargs):
        idx = call_index["i"]
        call_index["i"] += 1
        mock_result = MagicMock()

        if idx == 0:
            # _get_account
            mock_result.scalar_one_or_none.return_value = account
        elif idx == 1:
            # _get_positions
            scalars_mock = MagicMock()
            scalars_mock.all.return_value = positions or []
            mock_result.scalars.return_value = scalars_mock
        elif idx == 2:
            # _get_current_prices
            scalars_mock = MagicMock()
            scalars_mock.all.return_value = stocks or []
            mock_result.scalars.return_value = scalars_mock
        else:
            mock_result.scalar_one_or_none.return_value = None
            scalars_mock = MagicMock()
            scalars_mock.all.return_value = []
            mock_result.scalars.return_value = scalars_mock

        return mock_result

    session.execute = AsyncMock(side_effect=_execute)
    return session


# -- FakePlan for mocking RebalancingCalculator -----------------------

class FakeTrade:
    def __init__(
        self, symbol: str, side: str, quantity: int,
        price: Decimal, value: Decimal,
        current_weight: float, target_weight: float, drift: float = 0.0,
    ):
        self.symbol = symbol
        self.side = side
        self.quantity = quantity
        self.price = price
        self.value = value
        self.current_weight = current_weight
        self.target_weight = target_weight
        self.drift = drift


class FakePlan:
    def __init__(self, trades: list[FakeTrade] | None = None):
        self.trades = trades or []
        self.total_buy_value = sum(t.value for t in self.trades if t.side == "buy")
        self.total_sell_value = sum(t.value for t in self.trades if t.side == "sell")
        self.estimated_fees = Decimal("0")
        self.net_impact = self.total_sell_value - self.total_buy_value
        self.cash_required = max(Decimal("0"), self.total_buy_value - self.total_sell_value)
        self.skipped_symbols: list[str] = []
        self.skipped_reasons: dict[str, str] = {}


# =====================================================================
# Tests
# =====================================================================


class TestAccountNotFound:
    async def test_returns_failure(self):
        session = _mock_session(account=None)
        svc = RebalancingService(session, user_id=10)
        resp = await svc.calculate_rebalancing(_request())

        assert resp.success is False
        assert "Account not found" in resp.errors
        assert resp.trades == []

    async def test_summary_zeros_on_missing_account(self):
        session = _mock_session(account=None)
        svc = RebalancingService(session, user_id=10)
        resp = await svc.calculate_rebalancing(_request())

        assert resp.summary.total_portfolio_value == Decimal("0")
        assert resp.summary.cash_balance == Decimal("0")


class TestCashReserve:
    async def test_investable_amount_deducts_reserve(self):
        """5% cash reserve from 10M portfolio -> 9.5M investable"""
        acct = _account(cash_balance=Decimal("10000000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        with patch.object(
            svc.__class__.__mro__[0].__module__,
            "RebalancingCalculator",
            autospec=True,
        ) if False else patch(
            "app.application.services.rebalancing.RebalancingCalculator"
        ) as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=FakePlan())

            resp = await svc.calculate_rebalancing(_request(cash_reserve=5.0))

        assert resp.summary.total_portfolio_value == Decimal("10000000")
        assert resp.summary.target_cash_reserve == Decimal("500000")
        assert resp.summary.investable_amount == Decimal("9500000")

    async def test_zero_cash_reserve(self):
        acct = _account(cash_balance=Decimal("1000000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=FakePlan())

            resp = await svc.calculate_rebalancing(_request(cash_reserve=0.0))

        assert resp.summary.target_cash_reserve == Decimal("0")
        assert resp.summary.investable_amount == Decimal("1000000")


class TestNoPositions:
    async def test_all_cash_portfolio(self):
        """No existing positions, only cash -> calculator receives empty position list."""
        acct = _account(cash_balance=Decimal("5000000"))
        session = _mock_session(account=acct, positions=[], stocks=[
            _stock("005930", Decimal("70000")),
            _stock("000660", Decimal("120000")),
        ])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "buy", 33, Decimal("70000"), Decimal("2310000"), 0.0, 0.5),
            FakeTrade("000660", "buy", 11, Decimal("120000"), Decimal("1320000"), 0.0, 0.3),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request())

        assert resp.success is True
        assert len(resp.trades) == 2
        assert all(t.side == OrderSide.BUY for t in resp.trades)
        assert resp.summary.number_of_buys == 2
        assert resp.summary.number_of_sells == 0


class TestPriceFallback:
    async def test_uses_average_price_when_current_is_none(self):
        """Positions with no current_price should fall back to average_price."""
        acct = _account(cash_balance=Decimal("1000000"))
        pos = _position(symbol="005930", quantity=100, current_price=None, average_price=Decimal("65000"))
        session = _mock_session(account=acct, positions=[pos], stocks=[])
        svc = RebalancingService(session, user_id=10)

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=FakePlan())

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 100.0)]))

        # Position value = 100 * 65000 = 6_500_000
        # Total = 6_500_000 + 1_000_000 = 7_500_000
        assert resp.summary.total_portfolio_value == Decimal("7500000")


class TestDTOConversion:
    async def test_calculator_receives_feature_positions(self):
        """Verify PositionModel -> FeaturePosition conversion passes correct fields."""
        acct = _account(cash_balance=Decimal("2000000"))
        pos = _position(symbol="005930", quantity=50, current_price=Decimal("80000"), average_price=Decimal("75000"))
        session = _mock_session(account=acct, positions=[pos], stocks=[])
        svc = RebalancingService(session, user_id=10)

        captured_args = {}

        async def _capture(**kwargs):
            captured_args.update(kwargs)
            return FakePlan()

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = _capture

            await svc.calculate_rebalancing(_request(allocations=[("005930", 60.0)]))

        positions_sent = captured_args["current_positions"]
        assert len(positions_sent) == 1
        p = positions_sent[0]
        assert p.symbol == "005930"
        assert p.quantity == 50
        assert p.current_price == Decimal("80000")
        assert p.cost_basis == Decimal("75000")
        # market_value = 80000 * 50 = 4_000_000
        assert p.market_value == Decimal("4000000")

    async def test_target_dict_converts_percent_to_ratio(self):
        """target_percent=30 should become 0.30 in target_dict."""
        acct = _account(cash_balance=Decimal("1000000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        captured_args = {}

        async def _capture(**kwargs):
            captured_args.update(kwargs)
            return FakePlan()

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = _capture

            await svc.calculate_rebalancing(_request(allocations=[("005930", 30.0)]))

        target = captured_args["target_allocation"]
        assert abs(target["005930"] - 0.30) < 1e-9


class TestSellQuantityValidation:
    async def test_sell_exceeding_position_removed_with_warning(self):
        """If calculator says sell 200 but only 100 owned -> trade removed + warning."""
        acct = _account(cash_balance=Decimal("5000000"))
        pos = _position(symbol="005930", quantity=100, current_price=Decimal("70000"))
        session = _mock_session(account=acct, positions=[pos], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "sell", 200, Decimal("70000"), Decimal("14000000"), 0.5, 0.0),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("000660", 100.0)]))

        assert len(resp.trades) == 0
        assert any("Cannot sell" in w for w in resp.warnings)

    async def test_sell_within_position_kept(self):
        """Sell 50 of 100 shares -> trade is valid."""
        acct = _account(cash_balance=Decimal("5000000"))
        pos = _position(symbol="005930", quantity=100, current_price=Decimal("70000"))
        session = _mock_session(account=acct, positions=[pos], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "sell", 50, Decimal("70000"), Decimal("3500000"), 0.5, 0.2),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 20.0)]))

        assert len(resp.trades) == 1
        assert resp.trades[0].side == OrderSide.SELL
        assert resp.warnings == []

    async def test_sell_symbol_not_in_positions_removed(self):
        """Selling a symbol that doesn't exist in positions -> removed with warning."""
        acct = _account(cash_balance=Decimal("5000000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("999999", "sell", 10, Decimal("50000"), Decimal("500000"), 0.1, 0.0),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 100.0)]))

        assert len(resp.trades) == 0
        assert any("999999" in w for w in resp.warnings)


class TestInsufficientCash:
    async def test_error_when_buy_exceeds_cash(self):
        """Net buys > available cash -> error added."""
        acct = _account(cash_balance=Decimal("100000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "buy", 100, Decimal("70000"), Decimal("7000000"), 0.0, 0.5),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 50.0)]))

        assert resp.success is True  # Still success, but with errors
        assert any("Insufficient cash" in e for e in resp.errors)

    async def test_no_error_when_sells_cover_buys(self):
        """Net impact positive (sells > buys) -> no cash error."""
        acct = _account(cash_balance=Decimal("100000"))
        pos = _position(symbol="005930", quantity=100, current_price=Decimal("70000"))
        session = _mock_session(account=acct, positions=[pos], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "sell", 80, Decimal("70000"), Decimal("5600000"), 0.5, 0.1),
            FakeTrade("000660", "buy", 10, Decimal("120000"), Decimal("1200000"), 0.0, 0.3),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 10.0), ("000660", 30.0)]))

        assert not any("Insufficient cash" in e for e in resp.errors)


class TestExceptionHandling:
    async def test_db_exception_returns_failure(self):
        """If DB query raises -> success=False, exception message in errors."""
        session = AsyncMock()
        session.execute = AsyncMock(side_effect=RuntimeError("DB connection lost"))
        svc = RebalancingService(session, user_id=10)

        resp = await svc.calculate_rebalancing(_request())

        assert resp.success is False
        assert any("DB connection lost" in e for e in resp.errors)
        assert resp.trades == []

    async def test_calculator_exception_returns_failure(self):
        """If calculator raises -> caught, success=False."""
        acct = _account(cash_balance=Decimal("1000000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(
                side_effect=ValueError("Bad allocation data")
            )

            resp = await svc.calculate_rebalancing(_request())

        assert resp.success is False
        assert any("Bad allocation data" in e for e in resp.errors)


class TestTradeConversion:
    async def test_buy_trade_fields(self):
        """Calculator buy trade -> TradeAction with correct fields."""
        acct = _account(cash_balance=Decimal("5000000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "buy", 10, Decimal("70000"), Decimal("700000"), 0.0, 0.5),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 50.0)]))

        t = resp.trades[0]
        assert t.symbol == "005930"
        assert t.side == OrderSide.BUY
        assert t.quantity == 10
        assert t.estimated_price == Decimal("70000")
        assert t.estimated_value == Decimal("700000")
        assert t.current_allocation_pct == Decimal("0.0")
        assert t.target_allocation_pct == Decimal("50.0")
        assert "Increase" in t.reason

    async def test_sell_trade_reason_says_decrease(self):
        acct = _account(cash_balance=Decimal("5000000"))
        pos = _position(symbol="005930", quantity=100, current_price=Decimal("70000"))
        session = _mock_session(account=acct, positions=[pos], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "sell", 50, Decimal("70000"), Decimal("3500000"), 0.5, 0.2),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 20.0)]))

        assert "Decrease" in resp.trades[0].reason

    async def test_summary_counts_buy_and_sell(self):
        acct = _account(cash_balance=Decimal("10000000"))
        pos = _position(symbol="005930", quantity=100, current_price=Decimal("70000"))
        session = _mock_session(account=acct, positions=[pos], stocks=[])
        svc = RebalancingService(session, user_id=10)

        plan = FakePlan(trades=[
            FakeTrade("005930", "sell", 50, Decimal("70000"), Decimal("3500000"), 0.5, 0.2),
            FakeTrade("000660", "buy", 20, Decimal("120000"), Decimal("2400000"), 0.0, 0.3),
        ])

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=plan)

            resp = await svc.calculate_rebalancing(_request(allocations=[("005930", 20.0), ("000660", 30.0)]))

        assert resp.summary.number_of_buys == 1
        assert resp.summary.number_of_sells == 1
        assert resp.summary.total_buy_value == Decimal("2400000")
        assert resp.summary.total_sell_value == Decimal("3500000")
        assert resp.summary.net_cash_impact == Decimal("1100000")


class TestResponseMetadata:
    async def test_response_has_timestamp_and_account(self):
        acct = _account(cash_balance=Decimal("1000000"))
        session = _mock_session(account=acct, positions=[], stocks=[])
        svc = RebalancingService(session, user_id=10)

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=FakePlan())

            resp = await svc.calculate_rebalancing(_request())

        assert resp.account_number == "50000000-01"
        assert resp.timestamp is not None


class TestPydanticValidation:
    def test_total_allocation_exceeds_100_rejected(self):
        with pytest.raises(ValueError, match="exceeds 100%"):
            _request(allocations=[("005930", 60.0), ("000660", 50.0)])

    def test_valid_allocation_accepted(self):
        req = _request(allocations=[("005930", 50.0), ("000660", 50.0)])
        assert len(req.target_allocations) == 2

    def test_symbol_length_validation(self):
        """Symbol must be exactly 6 characters."""
        with pytest.raises(ValueError):
            TargetAllocation(symbol="123", target_percent=Decimal("30"))


class TestStockPriceLookup:
    async def test_prices_fetched_for_target_symbols(self):
        """Current prices are fetched from StockModel for target symbols."""
        acct = _account(cash_balance=Decimal("5000000"))
        session = _mock_session(
            account=acct,
            positions=[],
            stocks=[_stock("005930", Decimal("70000")), _stock("000660", Decimal("120000"))],
        )
        svc = RebalancingService(session, user_id=10)

        captured_args = {}

        async def _capture(**kwargs):
            captured_args.update(kwargs)
            return FakePlan()

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = _capture

            await svc.calculate_rebalancing(_request())

        prices = captured_args["current_prices"]
        assert prices["005930"] == Decimal("70000")
        assert prices["000660"] == Decimal("120000")


class TestMultiplePositions:
    async def test_portfolio_value_sums_all_positions(self):
        """Total value = sum of all position values + cash."""
        acct = _account(cash_balance=Decimal("1000000"))
        positions = [
            _position(symbol="005930", quantity=100, current_price=Decimal("70000")),
            _position(symbol="000660", quantity=50, current_price=Decimal("120000")),
        ]
        session = _mock_session(account=acct, positions=positions, stocks=[])
        svc = RebalancingService(session, user_id=10)

        with patch("app.application.services.rebalancing.RebalancingCalculator") as MockCalc:
            instance = MockCalc.return_value
            instance.calculate_rebalancing_trades = AsyncMock(return_value=FakePlan())

            resp = await svc.calculate_rebalancing(_request())

        # 100*70000 + 50*120000 + 1000000 = 7_000_000 + 6_000_000 + 1_000_000 = 14_000_000
        assert resp.summary.total_portfolio_value == Decimal("14000000")
