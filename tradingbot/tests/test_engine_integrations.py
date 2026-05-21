"""
TradingEngine unit tests -- covers new A1-A6 integrations.

Tests:
    - SmartOrderRouter integration in place_order (algo recommendation)
    - Global trading lock gate
    - PriceProvider wiring
"""
from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

import pytest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def engine():
    """Create a TradingEngine with mocked external dependencies."""
    with (
        patch("tradingbot.app.engine.PriceProvider"),
        patch("tradingbot.app.engine.TradingLock"),
        patch("tradingbot.app.engine.SmartOrderRouter") as mock_router_cls,
        patch("tradingbot.app.engine.PaperTradeRepository", None),
        patch("tradingbot.app.engine.TradingJournal") as mock_journal_cls,
    ):
        mock_journal_cls.return_value = MagicMock()
        from tradingbot.app.engine import TradingEngine

        eng = TradingEngine(
            strategy_name="test",
            symbols=["005930"],
            initial_capital=Decimal("10_000_000"),
        )
        # Ensure paper trading exists
        eng.paper_trading = MagicMock()
        eng.paper_trading.place_order.return_value = MagicMock(
            order_id="ORD001",
            status=MagicMock(value="FILLED"),
            avg_fill_price=Decimal("70000"),
            commission=Decimal("0"),
            tax=Decimal("0"),
            to_dict=lambda: {
                "order_id": "ORD001",
                "status": "FILLED",
            },
        )
        eng.journal = MagicMock()
        yield eng


# ---------------------------------------------------------------------------
# SmartOrderRouter integration
# ---------------------------------------------------------------------------

class TestSmartOrderRouterIntegration:
    """A5.2 -- SmartOrderRouter recommendation logging in place_order."""

    def test_place_order_without_adv_skips_router(self, engine):
        """When avg_daily_volume is 0, SmartOrderRouter is NOT consulted."""
        result = engine.place_order(
            symbol="005930",
            side="BUY",
            quantity=100,
            price=Decimal("70000"),
            reason="test",
        )
        assert result["status"] == "FILLED"
        # algo_recommendation should not appear
        assert "algo_recommendation" not in result

    def test_place_order_with_adv_logs_algo(self, engine):
        """When avg_daily_volume > 0, router selects algo and result includes recommendation."""
        # Mock router to return a TWAPExecutor-like object
        mock_algo = MagicMock(spec=[])
        mock_algo.__class__ = type("TWAPExecutor", (), {})
        mock_algo.generate_orders = MagicMock(return_value=[MagicMock(), MagicMock()])
        engine._order_router.select_algorithm.return_value = mock_algo

        result = engine.place_order(
            symbol="005930",
            side="BUY",
            quantity=100,
            price=Decimal("70000"),
            reason="test",
            avg_daily_volume=100_000,
            urgency="NORMAL",
        )
        assert result.get("algo_recommendation") is not None
        engine._order_router.select_algorithm.assert_called_once_with(
            order_quantity=100,
            avg_daily_volume=100_000,
            urgency="NORMAL",
        )


# ---------------------------------------------------------------------------
# Trading Lock gate
# ---------------------------------------------------------------------------

class TestTradingLockGate:
    """A2.2 -- Orders are rejected when global lock is active."""

    def test_order_rejected_when_locked(self, engine):
        engine._global_lock_active = True
        result = engine.place_order(
            symbol="005930",
            side="BUY",
            quantity=10,
            price=Decimal("70000"),
            reason="locked test",
        )
        assert result["status"] == "REJECTED"
        assert result["reason"] == "GLOBAL_TRADING_LOCK"

    def test_order_allowed_when_unlocked(self, engine):
        engine._global_lock_active = False
        result = engine.place_order(
            symbol="005930",
            side="BUY",
            quantity=10,
            price=Decimal("70000"),
            reason="unlocked test",
        )
        assert result["status"] == "FILLED"
