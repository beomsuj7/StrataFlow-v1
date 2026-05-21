"""
Paper Trading Environment
=========================

Virtual trading system with simulated order execution

Features:
- Separate paper trading database schema
- Virtual balance and position tracking
- Simulated order matching (no real money)
- Real-time market data integration
- Strategy testing without financial risk

Architecture:
- PaperTradingAccount: Virtual account with balance
- PaperOrder: Simulated orders with execution
- PaperPosition: Virtual positions
- PaperTrade: Executed trades log
- PaperBalanceHistory: Balance tracking over time

Usage:
    from tradingbot.app.paper_trading import PaperTradingEngine
    
    engine = PaperTradingEngine(
        initial_balance=10000000,  # 10M KRW
        account_id="paper_test_001"
    )
    
    # Place order
    order = engine.place_order(
        symbol="005930",
        side="BUY",
        order_type="LIMIT",
        quantity=10,
        price=70000
    )
    
    # Check balance
    balance = engine.get_balance()
    
    # Get positions
    positions = engine.get_positions()
"""
from typing import Dict, List, Optional, Literal
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from dataclasses import dataclass, field
from shared.core.timezone import KST
import asyncio
import logging
import uuid


def _now_kst() -> datetime:
    """(docstring)"""
    return datetime.now(KST)
from collections import defaultdict

logger = logging.getLogger(__name__)

from shared.core.constants import KRXFeeRates, OrderStatus as PaperOrderStatus, OrderSide as PaperOrderSide, OrderType as PaperOrderType


@dataclass
class PaperTradingAccount:
    """
    Virtual trading account
    
    Tracks balance, buying power, and constraints
    """
    account_id: str
    initial_balance: Decimal
    current_balance: Decimal
    buying_power: Decimal
    total_equity: Decimal
    realized_pnl: Decimal = Decimal("0")
    unrealized_pnl: Decimal = Decimal("0")
    created_at: datetime = field(default_factory=lambda: _now_kst())
    updated_at: datetime = field(default_factory=lambda: _now_kst())
    
    def update_balance(self, amount: Decimal):
        """Update account balance"""
        self.current_balance += amount
        self.buying_power += amount
        self.updated_at = _now_kst()
    
    def calculate_equity(self, positions_value: Decimal) -> Decimal:
        """Calculate total equity"""
        self.total_equity = self.current_balance + positions_value
        return self.total_equity
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'account_id': self.account_id,
            'initial_balance': self.initial_balance,
            'current_balance': self.current_balance,
            'buying_power': self.buying_power,
            'total_equity': self.total_equity,
            'realized_pnl': self.realized_pnl,
            'unrealized_pnl': self.unrealized_pnl,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }


@dataclass
class PaperOrder:
    """
    Virtual order in paper trading system
    
    Simulates order submission and execution
    """
    order_id: str
    account_id: str
    symbol: str
    side: PaperOrderSide
    order_type: PaperOrderType
    quantity: int
    price: Optional[Decimal]
    stop_price: Optional[Decimal] = None
    filled_quantity: int = 0
    remaining_quantity: int = 0
    status: PaperOrderStatus = PaperOrderStatus.PENDING
    avg_fill_price: Decimal = Decimal("0")
    commission: Decimal = Decimal("0")
    tax: Decimal = Decimal("0")
    created_at: datetime = field(default_factory=lambda: _now_kst())
    updated_at: datetime = field(default_factory=lambda: _now_kst())
    filled_at: Optional[datetime] = None
    
    def __post_init__(self):
        """Initialize remaining quantity"""
        self.remaining_quantity = self.quantity
    
    def fill(self, fill_quantity: int, fill_price: Decimal):
        """Execute partial or full fill"""
        if fill_quantity > self.remaining_quantity:
            raise ValueError(f"Fill quantity {fill_quantity} exceeds remaining {self.remaining_quantity}")
        
        # Update fill tracking
        total_filled_value = (self.filled_quantity * self.avg_fill_price) + (fill_quantity * fill_price)
        self.filled_quantity += fill_quantity
        self.avg_fill_price = total_filled_value / self.filled_quantity
        self.remaining_quantity -= fill_quantity
        self.updated_at = _now_kst()
        
        # Update status
        if self.remaining_quantity == 0:
            self.status = PaperOrderStatus.FILLED
            self.filled_at = _now_kst()
        elif self.filled_quantity > 0:
            self.status = PaperOrderStatus.PARTIALLY_FILLED
    
    def cancel(self):
        """Cancel order"""
        if self.status in [PaperOrderStatus.FILLED, PaperOrderStatus.CANCELLED]:
            raise ValueError(f"Cannot cancel order in status {self.status}")
        
        self.status = PaperOrderStatus.CANCELLED
        self.updated_at = _now_kst()
    
    def reject(self, reason: str):
        """Reject order"""
        self.status = PaperOrderStatus.REJECTED
        self.updated_at = _now_kst()
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'order_id': self.order_id,
            'account_id': self.account_id,
            'symbol': self.symbol,
            'side': self.side.value,
            'order_type': self.order_type.value,
            'quantity': self.quantity,
            'price': self.price,
            'stop_price': self.stop_price,
            'filled_quantity': self.filled_quantity,
            'remaining_quantity': self.remaining_quantity,
            'status': self.status.value,
            'avg_fill_price': self.avg_fill_price,
            'commission': self.commission,
            'tax': self.tax,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'filled_at': self.filled_at.isoformat() if self.filled_at else None
        }


@dataclass
class PaperPosition:
    """
    Virtual position in paper trading system
    """
    position_id: str
    account_id: str
    symbol: str
    quantity: int
    avg_entry_price: Decimal
    current_price: Decimal
    unrealized_pnl: Decimal = Decimal("0")
    realized_pnl: Decimal = Decimal("0")
    total_commission: Decimal = Decimal("0")
    total_tax: Decimal = Decimal("0")
    opened_at: datetime = field(default_factory=lambda: _now_kst())
    updated_at: datetime = field(default_factory=lambda: _now_kst())
    closed_at: Optional[datetime] = None
    
    def update_price(self, current_price: Decimal):
        """Update current price and calculate unrealized P&L"""
        self.current_price = current_price
        self.unrealized_pnl = (current_price - self.avg_entry_price) * self.quantity
        self.updated_at = _now_kst()
    
    def add_quantity(self, quantity: int, price: Decimal, commission: Decimal):
        """Add to position (average up/down)"""
        total_cost = (self.quantity * self.avg_entry_price) + (quantity * price)
        self.quantity += quantity
        self.avg_entry_price = total_cost / self.quantity
        self.total_commission += commission
        self.updated_at = _now_kst()
    
    def reduce_quantity(self, quantity: int, price: Decimal, commission: Decimal, tax: Decimal):
        """Reduce position and realize P&L (net of sell-side costs)"""
        if quantity > self.quantity:
            raise ValueError(f"Cannot reduce {quantity} shares from position of {self.quantity}")
        
        # Calculate realized P&L for sold shares ??NET of sell-side costs
        gross_pnl = (price - self.avg_entry_price) * quantity
        pnl = gross_pnl - commission - tax
        self.realized_pnl += pnl
        self.quantity -= quantity
        self.total_commission += commission
        self.total_tax += tax
        self.updated_at = _now_kst()
        
        # Close position if fully sold
        if self.quantity == 0:
            self.closed_at = _now_kst()
        
        return pnl
    
    def get_market_value(self) -> Decimal:
        """Get current market value"""
        return self.current_price * self.quantity
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'position_id': self.position_id,
            'account_id': self.account_id,
            'symbol': self.symbol,
            'quantity': self.quantity,
            'avg_entry_price': self.avg_entry_price,
            'current_price': self.current_price,
            'market_value': self.get_market_value(),
            'unrealized_pnl': self.unrealized_pnl,
            'realized_pnl': self.realized_pnl,
            'total_commission': self.total_commission,
            'total_tax': self.total_tax,
            'opened_at': self.opened_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'closed_at': self.closed_at.isoformat() if self.closed_at else None
        }


@dataclass
class PaperTrade:
    """
    Executed trade in paper trading system
    """
    trade_id: str
    order_id: str
    account_id: str
    symbol: str
    side: PaperOrderSide
    quantity: int
    price: Decimal
    commission: Decimal
    tax: Decimal
    timestamp: datetime = field(default_factory=lambda: _now_kst())
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'trade_id': self.trade_id,
            'order_id': self.order_id,
            'account_id': self.account_id,
            'symbol': self.symbol,
            'side': self.side.value,
            'quantity': self.quantity,
            'price': self.price,
            'commission': self.commission,
            'tax': self.tax,
            'timestamp': self.timestamp.isoformat()
        }


@dataclass
class PaperBalanceSnapshot:
    """
    Balance snapshot for tracking over time
    """
    snapshot_id: str
    account_id: str
    balance: Decimal
    equity: Decimal
    positions_value: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal
    timestamp: datetime = field(default_factory=lambda: _now_kst())
    
    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            'snapshot_id': self.snapshot_id,
            'account_id': self.account_id,
            'balance': self.balance,
            'equity': self.equity,
            'positions_value': self.positions_value,
            'realized_pnl': self.realized_pnl,
            'unrealized_pnl': self.unrealized_pnl,
            'timestamp': self.timestamp.isoformat()
        }


class PaperTradingEngine:
    """
    Main paper trading engine
    
    Coordinates account, orders, positions, and trades.
    Now uses Repository pattern for data persistence.
    """
    
    def __init__(
        self,
        account_id: str,
        initial_balance: Decimal = Decimal("10000000"),  # 10M KRW default
        commission_rate: float = float(KRXFeeRates.ETF_COMMISSION),  # 0.15%
        tax_rate: float = float(KRXFeeRates.KOSDAQ_TRANSACTION_TAX),  # 0.23% (KOSDAQ)
        use_market_data: bool = True,
        repository = None  # Optional: PaperTradeRepository for persistence
    ):
        """
        Initialize paper trading engine
        
        Args:
            account_id: Unique account identifier
            initial_balance: Starting capital (Decimal or numeric)
            commission_rate: Commission rate for trades
            tax_rate: Transaction tax rate
            use_market_data: Use real market data for fills
            repository: Optional repository for DB persistence
        """
        self.account_id = account_id
        self.commission_rate = commission_rate
        self.tax_rate = tax_rate
        self.use_market_data = use_market_data
        self.repository = repository  # Repository pattern - decoupled from DB
        
        # Ensure initial_balance is Decimal
        _balance = Decimal(str(initial_balance)) if not isinstance(initial_balance, Decimal) else initial_balance
        
        # Initialize account
        self.account = PaperTradingAccount(
            account_id=account_id,
            initial_balance=_balance,
            current_balance=_balance,
            buying_power=_balance,
            total_equity=_balance
        )
        
        # Storage (in-memory for fast access, optionally synced to DB)
        self.orders: Dict[str, PaperOrder] = {}
        self.positions: Dict[str, PaperPosition] = {}  # Key: symbol
        self.trades: List[PaperTrade] = []
        self.balance_snapshots: List[PaperBalanceSnapshot] = []
        self._max_history_size = 10000  # Cap to prevent memory leak
        
        # Last snapshot time
        self.last_snapshot_time = _now_kst()

        # Pending persistence queue (flushed by async caller)
        self._pending_persists: List = []

    async def restore_from_db(self) -> int:
        """Restore positions and account state from DB on startup.
        
        Returns:
            Number of positions restored.
        """
        if not self.repository:
            return 0
        try:
            # Restore account state
            account_data = await self.repository.get_account(self.account_id)
            if account_data:
                self.account = account_data
                logger.info("Restored account state: balance=%s, equity=%s",
                            self.account.current_balance, self.account.total_equity)

            # Restore open positions
            positions = await self.repository.get_positions(self.account_id, include_closed=False)
            for pos in positions:
                self.positions[pos.symbol] = pos
            if positions:
                logger.info("Restored %d open positions from DB", len(positions))
            return len(positions)
        except Exception as exc:
            logger.warning("Failed to restore state from DB: %s -- starting fresh", exc)
            return 0

    def __del__(self) -> None:
        """Close any unawaited persistence coroutines on garbage collection."""
        for coro in getattr(self, "_pending_persists", []):
            coro.close()
    
    def _queue_persistence(self, coro) -> None:
        """Queue an async persistence coroutine for deferred execution.

        Coroutines are collected and run sequentially when the caller
        invokes ``flush_persistence()``.  This avoids fire-and-forget
        ``create_task`` problems (silently swallowed errors, session
        race-conditions) by making persistence explicit and ordered.
        """
        self._pending_persists.append(coro)

    async def flush_persistence(self) -> int:
        """Flush all queued persistence coroutines sequentially.

        Returns:
            Number of coroutines that succeeded.
        """
        if not self._pending_persists or not self.repository:
            # Clean up any orphaned coroutines when no repository
            for coro in self._pending_persists:
                coro.close()
            self._pending_persists.clear()
            return 0

        succeeded = 0
        pending = self._pending_persists[:]
        self._pending_persists.clear()

        for coro in pending:
            try:
                await coro
                succeeded += 1
            except Exception as exc:
                logger.warning("Persistence task failed: %s", exc)

        return succeeded
    
    def place_order(
        self,
        symbol: str,
        side: Literal["BUY", "SELL"],
        order_type: Literal["MARKET", "LIMIT", "STOP", "STOP_LIMIT"],
        quantity: int,
        price: Optional[Decimal] = None,
        stop_price: Optional[Decimal] = None
    ) -> PaperOrder:
        """
        Place virtual order
        
        Args:
            symbol: Stock symbol
            side: BUY or SELL
            order_type: Order type
            quantity: Number of shares
            price: Limit price (Decimal or numeric)
            stop_price: Stop price (Decimal or numeric)
        
        Returns:
            Created PaperOrder
        """
        # Ensure prices are Decimal
        if price is not None:
            price = Decimal(str(price)) if not isinstance(price, Decimal) else price
        if stop_price is not None:
            stop_price = Decimal(str(stop_price)) if not isinstance(stop_price, Decimal) else stop_price
        # Generate order ID
        order_id = str(uuid.uuid4())
        
        # Create order
        order = PaperOrder(
            order_id=order_id,
            account_id=self.account_id,
            symbol=symbol,
            side=PaperOrderSide(side),
            order_type=PaperOrderType(order_type),
            quantity=quantity,
            price=price,
            stop_price=stop_price
        )
        
        # Validate order
        if not self._validate_order(order):
            order.reject("Insufficient buying power or invalid parameters")
            return order
        
        # Store order
        self.orders[order_id] = order

        # Evict oldest completed orders when cap is exceeded
        if len(self.orders) > self._max_history_size:
            completed_ids = [
                oid for oid, o in self.orders.items()
                if o.status in (PaperOrderStatus.FILLED, PaperOrderStatus.CANCELLED, PaperOrderStatus.REJECTED)
            ]
            # Remove oldest completed first (insertion-order dict)
            for oid in completed_ids[: len(self.orders) - self._max_history_size]:
                del self.orders[oid]
        
        # Queue DB persistence (flushed by async caller)
        if self.repository:
            self._queue_persistence(self.repository.save_order(order))
        
        # For market orders, execute immediately
        if order_type == "MARKET":
            self._execute_market_order(order)
        
        return order
    
    def cancel_order(self, order_id: str) -> bool:
        """Cancel pending order"""
        if order_id not in self.orders:
            return False
        
        order = self.orders[order_id]
        
        try:
            order.cancel()
            return True
        except ValueError:
            return False
    
    def get_order(self, order_id: str) -> Optional[PaperOrder]:
        """Get order by ID"""
        return self.orders.get(order_id)
    
    def get_all_orders(self, status: Optional[str] = None) -> List[PaperOrder]:
        """Get all orders, optionally filtered by status"""
        orders = list(self.orders.values())
        
        if status:
            orders = [o for o in orders if o.status.value == status]
        
        return orders
    
    def get_position(self, symbol: str) -> Optional[PaperPosition]:
        """Get position for symbol"""
        return self.positions.get(symbol)
    
    def get_all_positions(self) -> List[PaperPosition]:
        """Get all open positions"""
        return [p for p in self.positions.values() if p.quantity > 0]
    
    def get_balance(self) -> Dict:
        """Get current account balance"""
        # Update equity with current positions value
        all_positions = self.get_all_positions()
        positions_value = sum(p.get_market_value() for p in all_positions)
        self.account.calculate_equity(positions_value)

        # Sync unrealized P&L from live positions so to_dict() is accurate
        self.account.unrealized_pnl = sum(p.unrealized_pnl for p in all_positions)

        return self.account.to_dict()
    
    def get_trades(self, symbol: Optional[str] = None, limit: int = 100) -> List[PaperTrade]:
        """Get trade history"""
        trades = self.trades
        
        if symbol:
            trades = [t for t in trades if t.symbol == symbol]
        
        return trades[:limit]
    
    def take_balance_snapshot(self) -> PaperBalanceSnapshot:
        """Take snapshot of current balance state"""
        positions_value = sum(p.get_market_value() for p in self.get_all_positions())
        unrealized_pnl = sum(p.unrealized_pnl for p in self.get_all_positions())
        
        # Recalculate equity before snapshotting (same as get_balance)
        self.account.calculate_equity(positions_value)
        
        snapshot = PaperBalanceSnapshot(
            snapshot_id=str(uuid.uuid4()),
            account_id=self.account_id,
            balance=self.account.current_balance,
            equity=self.account.total_equity,
            positions_value=positions_value,
            realized_pnl=self.account.realized_pnl,
            unrealized_pnl=unrealized_pnl
        )
        
        self.balance_snapshots.append(snapshot)
        self.last_snapshot_time = _now_kst()

        # Cap snapshots to prevent unbounded memory growth
        if len(self.balance_snapshots) > self._max_history_size:
            self.balance_snapshots = self.balance_snapshots[-self._max_history_size:]
        
        # Queue snapshot persistence
        if self.repository:
            self._queue_persistence(self.repository.save_snapshot(snapshot))
        
        return snapshot
    
    def reset(self):
        """Reset account to initial state"""
        self.account = PaperTradingAccount(
            account_id=self.account_id,
            initial_balance=self.account.initial_balance,
            current_balance=self.account.initial_balance,
            buying_power=self.account.initial_balance,
            total_equity=self.account.initial_balance
        )
        
        self.orders.clear()
        self.positions.clear()
        self.trades.clear()
        self.balance_snapshots.clear()

        # Close any unawaited persistence coroutines to avoid RuntimeWarning
        for coro in self._pending_persists:
            coro.close()
        self._pending_persists.clear()
    
    def _validate_order(self, order: PaperOrder) -> bool:
        """Validate order has sufficient funds"""
        if order.side == PaperOrderSide.BUY:
            # For market orders without price, try to use last known price from position
            price = order.price
            if price is None or price <= 0:
                existing_pos = self.positions.get(order.symbol)
                if existing_pos and existing_pos.current_price and existing_pos.current_price > 0:
                    price = existing_pos.current_price
                else:
                    logger.warning("Cannot validate BUY order for %s: no price available", order.symbol)
                    return False
            
            # Check buying power
            estimated_cost = price * order.quantity
            estimated_commission = estimated_cost * Decimal(str(self.commission_rate))
            total_required = estimated_cost + estimated_commission
            
            return self.account.buying_power >= total_required
        
        else:  # SELL
            # Check position exists and has sufficient quantity
            position = self.positions.get(order.symbol)
            
            if not position:
                return False
            
            return position.quantity >= order.quantity
    
    def _execute_market_order(self, order: PaperOrder):
        """Execute market order immediately"""
        # Use order price, or fall back to last known position price
        fill_price = order.price
        if fill_price is None or fill_price <= 0:
            existing_pos = self.positions.get(order.symbol)
            if existing_pos and existing_pos.current_price and existing_pos.current_price > 0:
                fill_price = existing_pos.current_price
            else:
                logger.error("Market order %s has no valid price ? cannot execute", order.order_id)
                order.status = PaperOrderStatus.REJECTED
                return
        
        # Calculate fees
        gross_amount = fill_price * order.quantity
        commission = gross_amount * Decimal(str(self.commission_rate))
        tax = gross_amount * Decimal(str(self.tax_rate)) if order.side == PaperOrderSide.SELL else Decimal("0")
        
        # Fill order
        order.fill(order.quantity, fill_price)
        order.commission = commission
        order.tax = tax
        
        # Create trade
        trade = PaperTrade(
            trade_id=str(uuid.uuid4()),
            order_id=order.order_id,
            account_id=self.account_id,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=fill_price,
            commission=commission,
            tax=tax
        )
        self.trades.append(trade)
        
        # Queue trade + updated order for persistence
        if self.repository:
            self._queue_persistence(self.repository.save_order(order))
            self._queue_persistence(self.repository.save_trade(trade))
        
        # Update position and balance
        self._update_position_after_fill(order, fill_price, commission, tax)
        self._update_balance_after_fill(order, fill_price, commission, tax)
    
    def _update_position_after_fill(
        self,
        order: PaperOrder,
        fill_price: Decimal,
        commission: Decimal,
        tax: Decimal
    ):
        """Update or create position after order fill"""
        symbol = order.symbol
        
        if order.side == PaperOrderSide.BUY:
            # Create or add to position
            if symbol not in self.positions:
                position_id = str(uuid.uuid4())
                self.positions[symbol] = PaperPosition(
                    position_id=position_id,
                    account_id=self.account_id,
                    symbol=symbol,
                    quantity=order.quantity,
                    avg_entry_price=fill_price,
                    current_price=fill_price,
                    total_commission=commission
                )
            else:
                self.positions[symbol].add_quantity(
                    quantity=order.quantity,
                    price=fill_price,
                    commission=commission
                )
        
        else:  # SELL
            # Reduce or close position
            if symbol in self.positions:
                realized_pnl = self.positions[symbol].reduce_quantity(
                    quantity=order.quantity,
                    price=fill_price,
                    commission=commission,
                    tax=tax
                )
                
                # Update account realized P&L
                self.account.realized_pnl += realized_pnl
                
                # Queue position persistence BEFORE deleting from memory
                if self.repository:
                    self._queue_persistence(self.repository.save_position(self.positions[symbol]))
                
                # Remove position if closed
                if self.positions[symbol].quantity == 0:
                    del self.positions[symbol]
                    return  # Already queued above
        
        # Queue position persistence (for BUY or partial SELL)
        if self.repository and symbol in self.positions:
            self._queue_persistence(self.repository.save_position(self.positions[symbol]))
    
    def _update_balance_after_fill(
        self,
        order: PaperOrder,
        fill_price: Decimal,
        commission: Decimal,
        tax: Decimal
    ):
        """Update account balance after order fill"""
        gross_amount = fill_price * order.quantity
        
        if order.side == PaperOrderSide.BUY:
            # Deduct cost + fees
            total_cost = gross_amount + commission
            self.account.update_balance(-total_cost)
        
        else:  # SELL
            # Add proceeds - fees
            net_proceeds = gross_amount - commission - tax
            self.account.update_balance(net_proceeds)
        
        # Queue account persistence
        if self.repository:
            self._queue_persistence(self.repository.save_account(self.account))
