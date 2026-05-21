"""
Paper Trading Tests
===================

Tests virtual trading system without real money

Test Coverage:
- Account initialization and balance tracking
- Order placement (BUY/SELL, MARKET/LIMIT)
- Order validation (insufficient funds, invalid params)
- Position management (open/add/reduce/close)
- Trade execution and logging
- P&L calculation (realized/unrealized)
- Balance snapshots over time
- Commission and tax calculation

Usage:
    pytest tradingbot/tests/test_paper_trading.py -v
"""
import pytest
from datetime import datetime
from decimal import Decimal

from tradingbot.app.paper_trading import (
    PaperTradingEngine,
    PaperOrderStatus,
    PaperOrderSide,
    PaperOrderType
)


@pytest.fixture
def paper_engine():
    """Create paper trading engine"""
    return PaperTradingEngine(
        account_id="test_account_001",
        initial_balance=10000000,  # 10M KRW
        commission_rate=0.0015,
        tax_rate=0.0023
    )


class TestPaperAccount:
    """Tests for paper trading account"""
    
    def test_account_initialization(self, paper_engine):
        """Test: Account initializes with correct balance"""
        balance = paper_engine.get_balance()
        
        assert balance['account_id'] == "test_account_001"
        assert balance['initial_balance'] == 10000000
        assert balance['current_balance'] == 10000000
        assert balance['buying_power'] == 10000000
        assert balance['total_equity'] == 10000000
        assert balance['realized_pnl'] == 0
        
        print(f"[OK] Account initialized: {balance}")
    
    def test_balance_update(self, paper_engine):
        """Test: Balance updates correctly"""
        paper_engine.account.update_balance(-1000000)
        
        assert paper_engine.account.current_balance == 9000000
        assert paper_engine.account.buying_power == 9000000
        
        print("[OK] Balance updated correctly")


class TestOrderPlacement:
    """Tests for order placement"""
    
    def test_place_market_buy_order(self, paper_engine):
        """Test: Place market BUY order"""
        order = paper_engine.place_order(
            symbol="005930",
            side="BUY",
            order_type="MARKET",
            quantity=10,
            price=70000
        )
        
        assert order.symbol == "005930"
        assert order.side == PaperOrderSide.BUY
        assert order.order_type == PaperOrderType.MARKET
        assert order.quantity == 10
        assert order.status == PaperOrderStatus.FILLED  # Market order fills immediately
        assert order.filled_quantity == 10
        
        print(f"[OK] Market BUY order placed and filled: {order.order_id}")
    
    def test_place_limit_buy_order(self, paper_engine):
        """Test: Place limit BUY order (stays PENDING)"""
        order = paper_engine.place_order(
            symbol="005930",
            side="BUY",
            order_type="LIMIT",
            quantity=10,
            price=70000
        )
        
        assert order.order_type == PaperOrderType.LIMIT
        assert order.status == PaperOrderStatus.PENDING  # Limit order stays pending
        assert order.filled_quantity == 0
        
        print(f"[OK] Limit BUY order placed: {order.order_id}")
    
    def test_place_sell_order_with_position(self, paper_engine):
        """Test: Place SELL order after buying"""
        # First buy
        buy_order = paper_engine.place_order(
            symbol="005930",
            side="BUY",
            order_type="MARKET",
            quantity=10,
            price=70000
        )
        
        # Then sell
        sell_order = paper_engine.place_order(
            symbol="005930",
            side="SELL",
            order_type="MARKET",
            quantity=5,
            price=72000  # Sell at higher price (profit)
        )
        
        assert sell_order.status == PaperOrderStatus.FILLED
        assert sell_order.filled_quantity == 5
        
        # Check position reduced
        position = paper_engine.get_position("005930")
        assert position.quantity == 5  # 10 - 5 = 5 remaining
        
        print(f"[OK] SELL order reduced position: {position.to_dict()}")
    
    def test_insufficient_buying_power(self, paper_engine):
        """Test: Order rejected with insufficient funds"""
        # Try to buy more than account balance allows
        order = paper_engine.place_order(
            symbol="005930",
            side="BUY",
            order_type="MARKET",
            quantity=1000,  # 1000 shares * 70000 = 70M (> 10M balance)
            price=70000
        )
        
        assert order.status == PaperOrderStatus.REJECTED
        
        print("[OK] Order rejected due to insufficient buying power")
    
    def test_sell_without_position(self, paper_engine):
        """Test: SELL order rejected without position"""
        order = paper_engine.place_order(
            symbol="005930",
            side="SELL",
            order_type="MARKET",
            quantity=10,
            price=70000
        )
        
        assert order.status == PaperOrderStatus.REJECTED
        
        print("[OK] SELL order rejected (no position)")


class TestOrderManagement:
    """Tests for order management"""
    
    def test_cancel_pending_order(self, paper_engine):
        """Test: Cancel pending limit order"""
        order = paper_engine.place_order(
            symbol="005930",
            side="BUY",
            order_type="LIMIT",
            quantity=10,
            price=70000
        )
        
        assert order.status == PaperOrderStatus.PENDING
        
        # Cancel order
        success = paper_engine.cancel_order(order.order_id)
        
        assert success
        assert order.status == PaperOrderStatus.CANCELLED
        
        print(f"[OK] Order cancelled: {order.order_id}")
    
    def test_get_all_orders(self, paper_engine):
        """Test: Retrieve all orders"""
        # Place multiple orders
        order1 = paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        order2 = paper_engine.place_order("000660", "BUY", "LIMIT", 20, 100000)
        order3 = paper_engine.place_order("035420", "BUY", "LIMIT", 5, 250000)
        
        # Get all orders
        all_orders = paper_engine.get_all_orders()
        assert len(all_orders) == 3
        
        # Get filled orders only
        filled_orders = paper_engine.get_all_orders(status="FILLED")
        assert len(filled_orders) == 1  # Only market order filled
        
        # Get pending orders only
        pending_orders = paper_engine.get_all_orders(status="PENDING")
        assert len(pending_orders) == 2  # Two limit orders
        
        print(f"[OK] Retrieved orders: {len(all_orders)} total, {len(filled_orders)} filled, {len(pending_orders)} pending")


class TestPositionManagement:
    """Tests for position management"""
    
    def test_open_position(self, paper_engine):
        """Test: Opening a new position"""
        order = paper_engine.place_order(
            symbol="005930",
            side="BUY",
            order_type="MARKET",
            quantity=10,
            price=70000
        )
        
        position = paper_engine.get_position("005930")
        
        assert position is not None
        assert position.symbol == "005930"
        assert position.quantity == 10
        assert position.avg_entry_price == 70000
        assert position.total_commission > 0
        
        print(f"[OK] Position opened: {position.to_dict()}")
    
    def test_add_to_position(self, paper_engine):
        """Test: Adding to existing position (average up)"""
        # First buy at 70000
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        
        # Second buy at 72000
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 72000)
        
        position = paper_engine.get_position("005930")
        
        assert position.quantity == 20  # 10 + 10
        
        # Average price should be (70000*10 + 72000*10) / 20 = 71000
        expected_avg = Decimal("70000") * 10 + Decimal("72000") * 10
        expected_avg = expected_avg / 20
        assert abs(position.avg_entry_price - expected_avg) < 100  # Allow for commission adjustment
        
        print(f"[OK] Position averaged up: qty={position.quantity}, avg_price={position.avg_entry_price:.0f}")
    
    def test_close_position(self, paper_engine):
        """Test: Closing entire position"""
        # Buy
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        
        # Sell all
        paper_engine.place_order("005930", "SELL", "MARKET", 10, 72000)
        
        position = paper_engine.get_position("005930")
        
        # Position should be removed after full close
        assert position is None
        
        # Check realized P&L
        balance = paper_engine.get_balance()
        assert balance['realized_pnl'] > 0  # Sold at higher price
        
        print(f"[OK] Position closed with realized P&L: {balance['realized_pnl']:.0f}")
    
    def test_get_all_positions(self, paper_engine):
        """Test: Retrieve all open positions"""
        # Open multiple positions
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        paper_engine.place_order("000660", "BUY", "MARKET", 20, 100000)
        paper_engine.place_order("035420", "BUY", "MARKET", 5, 250000)
        
        positions = paper_engine.get_all_positions()
        
        assert len(positions) == 3
        
        symbols = [p.symbol for p in positions]
        assert "005930" in symbols
        assert "000660" in symbols
        assert "035420" in symbols
        
        print(f"[OK] Retrieved {len(positions)} open positions")


class TestPnLCalculation:
    """Tests for P&L calculation"""
    
    def test_realized_pnl_profit(self, paper_engine):
        """Test: Realized profit from selling at higher price"""
        # Buy at 70000
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        
        # Sell at 75000 (profit)
        paper_engine.place_order("005930", "SELL", "MARKET", 10, 75000)
        
        balance = paper_engine.get_balance()
        
        # Expected profit (before fees): (75000 - 70000) * 10 = 50000
        # realized_pnl tracks raw P&L; commission/tax tracked separately
        assert balance['realized_pnl'] > 0
        assert balance['realized_pnl'] <= 50000
        
        print(f"[OK] Realized profit: {balance['realized_pnl']:.0f} KRW")
    
    def test_realized_pnl_loss(self, paper_engine):
        """Test: Realized loss from selling at lower price"""
        # Buy at 70000
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        
        # Sell at 65000 (loss)
        paper_engine.place_order("005930", "SELL", "MARKET", 10, 65000)
        
        balance = paper_engine.get_balance()
        
        # Expected loss (before fees): (65000 - 70000) * 10 = -50000
        # realized_pnl is NET of sell-side costs -> more negative than gross
        assert balance['realized_pnl'] < 0
        assert balance['realized_pnl'] < -50000  # Net loss exceeds gross loss
        
        print(f"[OK] Realized loss: {balance['realized_pnl']:.0f} KRW")
    
    def test_unrealized_pnl(self, paper_engine):
        """Test: Unrealized P&L on open position"""
        # Buy at 70000
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        
        # Update price to 75000
        position = paper_engine.get_position("005930")
        position.update_price(Decimal("75000"))
        
        # Unrealized P&L = (75000 - 70000) * 10 = 50000
        assert position.unrealized_pnl == 50000
        
        print(f"[OK] Unrealized P&L: {position.unrealized_pnl:.0f} KRW")


class TestTradeHistory:
    """Tests for trade execution logging"""
    
    def test_trade_logging(self, paper_engine):
        """Test: Trades are logged correctly"""
        # Place orders
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        paper_engine.place_order("005930", "SELL", "MARKET", 5, 72000)
        
        # Get trades
        trades = paper_engine.get_trades()
        
        assert len(trades) == 2
        assert trades[0].side == PaperOrderSide.BUY
        assert trades[1].side == PaperOrderSide.SELL
        
        print(f"[OK] {len(trades)} trades logged")
    
    def test_trade_details(self, paper_engine):
        """Test: Trade contains all necessary details"""
        order = paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        
        trades = paper_engine.get_trades(symbol="005930")
        trade = trades[0]
        
        assert trade.symbol == "005930"
        assert trade.side == PaperOrderSide.BUY
        assert trade.quantity == 10
        assert trade.price == 70000
        assert trade.commission > 0
        assert trade.tax == 0  # No tax on BUY
        
        print(f"[OK] Trade details: {trade.to_dict()}")


class TestBalanceSnapshots:
    """Tests for balance snapshot tracking"""
    
    def test_take_snapshot(self, paper_engine):
        """Test: Balance snapshot captures account state"""
        # Create some activity
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        
        # Take snapshot
        snapshot = paper_engine.take_balance_snapshot()
        
        assert snapshot.account_id == "test_account_001"
        assert snapshot.balance < 10000000  # Reduced after buy
        assert snapshot.positions_value > 0  # Has open position
        assert snapshot.equity == snapshot.balance + snapshot.positions_value
        
        print(f"[OK] Snapshot: balance={snapshot.balance:.0f}, equity={snapshot.equity:.0f}")
    
    def test_multiple_snapshots(self, paper_engine):
        """Test: Multiple snapshots track account over time"""
        # Initial snapshot
        snap1 = paper_engine.take_balance_snapshot()
        
        # Activity
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        snap2 = paper_engine.take_balance_snapshot()
        
        paper_engine.place_order("005930", "SELL", "MARKET", 10, 75000)
        snap3 = paper_engine.take_balance_snapshot()
        
        assert len(paper_engine.balance_snapshots) == 3
        assert snap1.balance == 10000000  # Initial
        assert snap2.balance < snap1.balance  # After buy
        assert snap3.balance > snap2.balance  # After sell (profit)
        
        print(f"[OK] {len(paper_engine.balance_snapshots)} snapshots tracked")


class TestEngineReset:
    """Tests for engine reset functionality"""
    
    def test_reset_clears_state(self, paper_engine):
        """Test: Reset returns account to initial state"""
        # Create activity
        paper_engine.place_order("005930", "BUY", "MARKET", 10, 70000)
        paper_engine.take_balance_snapshot()
        
        assert len(paper_engine.orders) > 0
        assert len(paper_engine.positions) > 0
        assert len(paper_engine.trades) > 0
        assert len(paper_engine.balance_snapshots) > 0
        
        # Reset
        paper_engine.reset()
        
        # Verify cleared
        assert len(paper_engine.orders) == 0
        assert len(paper_engine.positions) == 0
        assert len(paper_engine.trades) == 0
        assert len(paper_engine.balance_snapshots) == 0
        
        # Verify account reset
        balance = paper_engine.get_balance()
        assert balance['current_balance'] == 10000000
        assert balance['realized_pnl'] == 0
        
        print("[OK] Engine reset to initial state")


# ============================================================================
# Persistence Queue Tests (Cycle 76)
# ============================================================================


class _FakeCallTracker:
    """Async call tracker -- records call args without real DB."""

    def __init__(self):
        self.calls: list = []

    async def save_order(self, order):
        self.calls.append(("save_order", order.order_id))

    async def save_trade(self, trade):
        self.calls.append(("save_trade", trade.trade_id))

    async def save_position(self, position):
        self.calls.append(("save_position", position.symbol))

    async def save_account(self, account):
        self.calls.append(("save_account", account.account_id))

    async def save_snapshot(self, snapshot):
        self.calls.append(("save_snapshot", snapshot.snapshot_id))


class _FailingRepo:
    """Repository that raises on every call."""

    async def save_order(self, order):
        raise RuntimeError("DB connection lost")

    async def save_trade(self, trade):
        raise RuntimeError("DB connection lost")

    async def save_position(self, position):
        raise RuntimeError("DB connection lost")

    async def save_account(self, account):
        raise RuntimeError("DB connection lost")


@pytest.fixture
def engine_with_tracker():
    """PaperTradingEngine wired to a fake persistence tracker."""
    tracker = _FakeCallTracker()
    engine = PaperTradingEngine(
        account_id="persist_test_001",
        initial_balance=Decimal("10000000"),
        repository=tracker,
    )
    return engine, tracker


class TestPersistenceQueue:
    """_queue_persistence / flush_persistence 파이프라인 테스트."""

    @pytest.mark.asyncio
    async def test_flush_empty_queue_returns_zero(self, paper_engine) -> None:
        """저장소 없는 엔진의 flush는 0을 반환."""
        assert await paper_engine.flush_persistence() == 0

    @pytest.mark.asyncio
    async def test_queue_and_flush(self, engine_with_tracker) -> None:
        """큐에 넣은 코루틴이 flush 시 순서대로 실행된다."""
        engine, tracker = engine_with_tracker
        # Manually queue two saves
        engine._queue_persistence(tracker.save_order(
            type("O", (), {"order_id": "ord_1"})()
        ))
        engine._queue_persistence(tracker.save_order(
            type("O", (), {"order_id": "ord_2"})()
        ))
        result = await engine.flush_persistence()
        assert result == 2
        assert tracker.calls == [("save_order", "ord_1"), ("save_order", "ord_2")]

    @pytest.mark.asyncio
    async def test_flush_clears_queue(self, engine_with_tracker) -> None:
        """flush 후 큐가 비워진다."""
        engine, tracker = engine_with_tracker
        engine._queue_persistence(tracker.save_order(
            type("O", (), {"order_id": "x"})()
        ))
        await engine.flush_persistence()
        # Second flush should have nothing
        assert await engine.flush_persistence() == 0

    @pytest.mark.asyncio
    async def test_flush_handles_errors_gracefully(self) -> None:
        """일부 실패해도 나머지는 실행되고 예외가 전파되지 않는다."""
        failing_repo = _FailingRepo()
        engine = PaperTradingEngine(
            account_id="fail_test",
            initial_balance=Decimal("10000000"),
            repository=failing_repo,
        )
        engine._queue_persistence(failing_repo.save_order(
            type("O", (), {"order_id": "bad"})()
        ))
        # Should not raise
        result = await engine.flush_persistence()
        assert result == 0  # all failed
        assert len(engine._pending_persists) == 0  # queue cleared


class TestMarketOrderPersistenceIntegration:
    """MARKET 주문 실행 시 올바른 persistence 작업이 큐에 적재되는지 검증."""

    @pytest.mark.asyncio
    async def test_buy_market_order_queues_persistence(self, engine_with_tracker) -> None:
        """BUY MARKET -> save_order(pending) + save_order(filled) + save_trade + save_position + save_account."""
        engine, tracker = engine_with_tracker

        engine.place_order(
            symbol="005930", side="BUY", order_type="MARKET",
            quantity=10, price=Decimal("70000"),
        )

        # Coroutines are queued but not yet executed
        assert len(engine._pending_persists) > 0

        flushed = await engine.flush_persistence()
        assert flushed >= 4  # order(pending) + order(filled) + trade + position + account

        ops = [c[0] for c in tracker.calls]
        assert "save_order" in ops
        assert "save_trade" in ops
        assert "save_position" in ops
        assert "save_account" in ops

    @pytest.mark.asyncio
    async def test_sell_after_buy_queues_persistence(self, engine_with_tracker) -> None:
        """BUY->flush->SELL->flush: 양쪽 모두 persistence 작업 실행."""
        engine, tracker = engine_with_tracker

        # Buy first
        engine.place_order(
            symbol="005930", side="BUY", order_type="MARKET",
            quantity=10, price=Decimal("70000"),
        )
        buy_flushed = await engine.flush_persistence()
        assert buy_flushed >= 4

        buy_calls = len(tracker.calls)

        # Sell
        engine.place_order(
            symbol="005930", side="SELL", order_type="MARKET",
            quantity=10, price=Decimal("72000"),
        )
        sell_flushed = await engine.flush_persistence()
        assert sell_flushed >= 3  # order(filled) + trade + account (position closed -> removed)

        assert len(tracker.calls) > buy_calls

    @pytest.mark.asyncio
    async def test_snapshot_queues_persistence(self, engine_with_tracker) -> None:
        """take_balance_snapshot -> save_snapshot 큐 적재."""
        engine, tracker = engine_with_tracker
        engine.take_balance_snapshot()
        flushed = await engine.flush_persistence()
        assert flushed == 1
        assert tracker.calls[-1][0] == "save_snapshot"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
