"""
Grid Trading Strategy
=====================

Market-neutral strategy that profits from volatility by placing buy/sell orders at regular intervals.

Concept:
- Define price range (min, max)
- Create grid of N levels
- Place buy orders below current price
- Place sell orders above current price
- Profit from price oscillations within range

Example:
    Price range: 70,000 - 80,000
    Grid levels: 10
    Grid spacing: 1,000 won
    
    Levels: 70k, 71k, 72k, 73k, 74k, 75k, 76k, 77k, 78k, 79k, 80k
    
    Current price: 75k
    -> Buy orders at: 74k, 73k, 72k, 71k, 70k
    -> Sell orders at: 76k, 77k, 78k, 79k, 80k
    
    When price hits 74k:
    -> Buy executes
    -> Place sell order at 75k
    
    When price returns to 75k:
    -> Sell executes (profit!)
    -> Replace buy order at 74k

Best for:
- Ranging/sideways markets
- High volatility assets
- Mean-reverting instruments
"""
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from decimal import Decimal
from dataclasses import dataclass, field
from enum import Enum

from shared.core.logger import get_logger

logger = get_logger(__name__)


class GridMode(Enum):
    """Grid trading modes"""
    NEUTRAL = "NEUTRAL"  # Equal buy and sell orders
    LONG_BIAS = "LONG_BIAS"  # More buy orders (bullish)
    SHORT_BIAS = "SHORT_BIAS"  # More sell orders (bearish)


@dataclass
class GridLevel:
    """Single grid level"""
    level_id: int
    price: Decimal
    side: str  # BUY, SELL
    quantity: int
    filled: bool = False
    order_id: Optional[str] = None
    fill_time: Optional[datetime] = None
    fill_price: Optional[Decimal] = None
    
    def __repr__(self) -> str:
        status = "FILLED" if self.filled else "PENDING"
        return f"GridLevel#{self.level_id}({self.side} {self.quantity} @ {self.price}, {status})"


@dataclass
class GridTrade:
    """Completed grid trade (buy-sell pair)"""
    buy_level_id: int
    sell_level_id: int
    buy_price: Decimal
    sell_price: Decimal
    quantity: int
    pnl: Decimal
    return_pct: float
    buy_time: datetime
    sell_time: datetime
    
    def __repr__(self) -> str:
        return (f"GridTrade(levels {self.buy_level_id}->{self.sell_level_id}, "
                f"{self.quantity} @ {self.buy_price}->{self.sell_price}, "
                f"P&L: {self.pnl:,.0f}, {self.return_pct:.2f}%)")


class GridStrategy:
    """
    Grid Trading Strategy
    
    Creates and manages a grid of buy/sell orders.
    """
    
    def __init__(
        self,
        symbol: str,
        min_price: Decimal,
        max_price: Decimal,
        num_grids: int,
        quantity_per_grid: int,
        mode: GridMode = GridMode.NEUTRAL,
        reinvest_profits: bool = False,
        stop_loss_pct: Optional[float] = None
    ):
        """
        Initialize grid strategy
        
        Args:
            symbol: Trading symbol
            min_price: Bottom of grid range
            max_price: Top of grid range
            num_grids: Number of grid levels
            quantity_per_grid: Shares per grid level
            mode: Grid mode (NEUTRAL, LONG_BIAS, SHORT_BIAS)
            reinvest_profits: Automatically reinvest profits into grid
            stop_loss_pct: Stop loss as % below min_price
        """
        self.symbol = symbol
        self.min_price = min_price
        self.max_price = max_price
        self.num_grids = num_grids
        self.quantity_per_grid = quantity_per_grid
        self.mode = mode
        self.reinvest_profits = reinvest_profits
        self.stop_loss_pct = stop_loss_pct
        
        # Calculate grid spacing
        self.grid_spacing = (max_price - min_price) / Decimal(num_grids)
        
        # Grid levels
        self.levels: List[GridLevel] = []
        self.active_buy_orders: Dict[Decimal, GridLevel] = {}
        self.active_sell_orders: Dict[Decimal, GridLevel] = {}
        
        # Tracking
        self.completed_trades: List[GridTrade] = []
        self.filled_buys: List[GridLevel] = []  # Filled buys waiting to be sold
        self.total_pnl = Decimal('0')
        
        # Performance
        self.win_count = 0
        self.loss_count = 0
        
        # Initialize grid
        self._initialize_grid()
        
    def _initialize_grid(self) -> None:
        """Create initial grid levels"""
        logger.info(f"Initializing grid for {self.symbol}: "
                   f"{self.min_price:,.0f} - {self.max_price:,.0f}, "
                   f"{self.num_grids} levels, spacing={self.grid_spacing:,.0f}")
        
        for i in range(self.num_grids + 1):
            price = self.min_price + self.grid_spacing * Decimal(i)
            
            # Determine side based on mode (to be set when we know current price)
            level = GridLevel(
                level_id=i,
                price=price,
                side="PENDING",  # Will be set in activate()
                quantity=self.quantity_per_grid
            )
            self.levels.append(level)
        
        logger.info(f"Created {len(self.levels)} grid levels")
    
    def activate(self, current_price: Decimal) -> List[GridLevel]:
        """
        Activate grid based on current price
        
        Places buy orders below current price, sell orders above.
        
        Args:
            current_price: Current market price
            
        Returns:
            List of GridLevel to place orders for
        """
        if not self.min_price <= current_price <= self.max_price:
            logger.warning(f"Current price {current_price:,.0f} outside grid range "
                          f"[{self.min_price:,.0f}, {self.max_price:,.0f}]")
        
        orders_to_place = []
        
        for level in self.levels:
            if level.price < current_price:
                # Below current price -> BUY order
                level.side = "BUY"
                self.active_buy_orders[level.price] = level
                orders_to_place.append(level)
            elif level.price > current_price:
                # Above current price -> SELL order
                level.side = "SELL"
                self.active_sell_orders[level.price] = level
                orders_to_place.append(level)
            # If price == current_price, skip (or could place limit order at that price)
        
        logger.info(f"Grid activated: {len(self.active_buy_orders)} buy orders, "
                   f"{len(self.active_sell_orders)} sell orders")
        
        return orders_to_place
    
    def on_fill(
        self,
        fill_price: Decimal,
        fill_time: datetime,
        side: str
    ) -> Optional[GridLevel]:
        """
        Handle order fill
        
        Returns new order to place if needed.
        
        Args:
            fill_price: Filled price
            fill_time: Fill timestamp
            side: BUY or SELL
            
        Returns:
            New GridLevel to place, or None
        """
        # Find filled level
        filled_level = None
        
        if side == "BUY":
            filled_level = self.active_buy_orders.pop(fill_price, None)
        else:  # SELL
            filled_level = self.active_sell_orders.pop(fill_price, None)
        
        if not filled_level:
            # Could be a manually filled order or price not exactly matching
            # Find closest level
            filled_level = self._find_closest_level(fill_price, side)
        
        if not filled_level:
            logger.warning(f"No matching grid level for fill: {side} @ {fill_price}")
            return None
        
        # Mark as filled
        filled_level.filled = True
        filled_level.fill_time = fill_time
        filled_level.fill_price = fill_price
        
        logger.info(f"Grid filled: {filled_level}")
        
        # Handle based on side
        if side == "BUY":
            # Buy filled -> place sell order above
            self.filled_buys.append(filled_level)
            
            # Create sell order at next grid level
            next_sell_price = fill_price + self.grid_spacing
            
            if next_sell_price <= self.max_price:
                sell_level = GridLevel(
                    level_id=filled_level.level_id + 1,
                    price=next_sell_price,
                    side="SELL",
                    quantity=filled_level.quantity
                )
                self.active_sell_orders[sell_level.price] = sell_level
                logger.info(f"Placing sell order: {sell_level}")
                return sell_level
        
        else:  # SELL
            # Sell filled -> match with previous buy, record trade
            matched_buy = self._match_buy_for_sell(filled_level)
            
            if matched_buy:
                # Complete trade
                pnl = (filled_level.fill_price - matched_buy.fill_price) * Decimal(matched_buy.quantity)
                return_pct = float((filled_level.fill_price - matched_buy.fill_price) / matched_buy.fill_price * 100)
                
                trade = GridTrade(
                    buy_level_id=matched_buy.level_id,
                    sell_level_id=filled_level.level_id,
                    buy_price=matched_buy.fill_price,
                    sell_price=filled_level.fill_price,
                    quantity=matched_buy.quantity,
                    pnl=pnl,
                    return_pct=return_pct,
                    buy_time=matched_buy.fill_time,
                    sell_time=filled_level.fill_time
                )
                
                self.completed_trades.append(trade)
                self.total_pnl += pnl
                
                if pnl > 0:
                    self.win_count += 1
                else:
                    self.loss_count += 1
                
                logger.info(f"Grid trade completed: {trade}")
                
                # Replace buy order
                buy_level = GridLevel(
                    level_id=matched_buy.level_id,
                    price=matched_buy.price,
                    side="BUY",
                    quantity=self.quantity_per_grid
                )
                self.active_buy_orders[buy_level.price] = buy_level
                return buy_level
        
        return None
    
    def _find_closest_level(self, price: Decimal, side: str) -> Optional[GridLevel]:
        """Find closest grid level to price"""
        active_orders = self.active_buy_orders if side == "BUY" else self.active_sell_orders
        
        if not active_orders:
            return None
        
        # Find closest by price
        closest_level = None
        min_diff = None
        
        for level in active_orders.values():
            diff = abs(level.price - price)
            if min_diff is None or diff < min_diff:
                min_diff = diff
                closest_level = level
        
        return closest_level
    
    def _match_buy_for_sell(self, sell_level: GridLevel) -> Optional[GridLevel]:
        """Match sell with corresponding buy using grid-level proximity.

        In grid trading every buy at price B creates a sell at
        B + grid_spacing.  When that sell fills, the correct match is
        therefore the buy whose fill_price is closest to
        (sell_fill_price − grid_spacing).

        Using simple FIFO would pair sells with the *oldest* buy
        regardless of price, which produces wrong per-trade P&L and
        places the replacement buy order at the wrong grid level.
        """
        if not self.filled_buys:
            return None

        target = sell_level.fill_price - self.grid_spacing

        best_idx: Optional[int] = None
        best_diff: Optional[Decimal] = None

        for i, buy in enumerate(self.filled_buys):
            if buy.fill_price is None:
                continue
            diff = abs(buy.fill_price - target)
            if best_diff is None or diff < best_diff:
                best_diff = diff
                best_idx = i

        if best_idx is not None:
            return self.filled_buys.pop(best_idx)

        return None
    
    def check_stop_loss(self, current_price: Decimal) -> bool:
        """
        Check if stop loss triggered
        
        Args:
            current_price: Current market price
            
        Returns:
            True if stop loss triggered
        """
        if self.stop_loss_pct is None:
            return False
        
        stop_price = self.min_price * Decimal(str(1 - self.stop_loss_pct / 100))
        
        if current_price < stop_price:
            logger.critical(f"Grid stop loss triggered: price {current_price:,.0f} "
                          f"< stop {stop_price:,.0f}")
            return True
        
        return False
    
    def get_required_capital(self) -> Decimal:
        """Calculate required capital for grid"""
        # Maximum capital needed if all buy orders fill
        num_buy_orders = sum(1 for level in self.levels if level.side == "BUY")
        
        # Average buy price
        buy_prices = [level.price for level in self.levels if level.side == "BUY"]
        if not buy_prices:
            return Decimal('0')
        
        avg_buy_price = sum(buy_prices) / len(buy_prices)
        
        total_capital = avg_buy_price * Decimal(self.quantity_per_grid) * Decimal(num_buy_orders)
        return total_capital
    
    def get_performance_summary(self) -> Dict:
        """Get performance summary"""
        total_trades = len(self.completed_trades)
        
        if total_trades == 0:
            return {
                'total_trades': 0,
                'win_rate': 0.0,
                'total_pnl': 0.0,
                'avg_pnl': 0.0
            }
        
        win_rate = self.win_count / total_trades * 100
        avg_pnl = self.total_pnl / Decimal(total_trades)
        
        return {
            'total_trades': total_trades,
            'winning_trades': self.win_count,
            'losing_trades': self.loss_count,
            'win_rate': win_rate,
            'total_pnl': float(self.total_pnl),
            'avg_pnl': float(avg_pnl),
            'trades': self.completed_trades
        }


class DynamicGridStrategy(GridStrategy):
    """
    Dynamic Grid Strategy
    
    Automatically adjusts grid range based on market conditions.
    """
    
    def __init__(
        self,
        symbol: str,
        current_price: Decimal,
        volatility: float,  # e.g., 0.02 = 2%
        num_grids: int,
        quantity_per_grid: int,
        range_multiplier: float = 2.0
    ):
        """
        Initialize dynamic grid
        
        Args:
            symbol: Trading symbol
            current_price: Current market price
            volatility: Estimated daily volatility
            num_grids: Number of levels
            quantity_per_grid: Shares per level
            range_multiplier: Range = volatility * multiplier * price
        """
        # Calculate dynamic range
        range_size = current_price * Decimal(str(volatility * range_multiplier))
        min_price = current_price - range_size
        max_price = current_price + range_size
        
        super().__init__(
            symbol=symbol,
            min_price=min_price,
            max_price=max_price,
            num_grids=num_grids,
            quantity_per_grid=quantity_per_grid
        )
        
        self.volatility = volatility
        self.range_multiplier = range_multiplier
        
        logger.info(f"Dynamic grid created: range {min_price:,.0f} - {max_price:,.0f} "
                   f"based on volatility {volatility:.1%}")
    
    def recalibrate(self, new_price: Decimal, new_volatility: float) -> None:
        """
        Recalibrate grid based on new market conditions
        
        Args:
            new_price: New market price
            new_volatility: Updated volatility estimate
        """
        logger.info(f"Recalibrating grid: price={new_price:,.0f}, vol={new_volatility:.1%}")
        
        # Calculate new range
        range_size = new_price * Decimal(str(new_volatility * self.range_multiplier))
        self.min_price = new_price - range_size
        self.max_price = new_price + range_size
        self.volatility = new_volatility
        
        # Recreate grid
        self.levels.clear()
        self.active_buy_orders.clear()
        self.active_sell_orders.clear()
        
        self._initialize_grid()
        self.activate(new_price)
