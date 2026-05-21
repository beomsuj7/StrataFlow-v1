"""
Server-Side Trailing Stop Loss
===============================

Automatically adjusts stop loss as price moves favorably.

Features:
- Percentage-based trailing
- ATR-based trailing
- Tiered trailing (different % by profit level)
- Activation threshold (only activate after X% profit)
- Server-side execution (no client connection needed)

Example:
    Buy at 70,000
    Trailing stop: 5%
    
    Price rises to 75,000 -> stop at 71,250 (95% of 75k)
    Price rises to 80,000 -> stop at 76,000 (95% of 80k)
    Price drops to 76,000 -> Stop triggered, sell at 76,000
    Profit: 8.57%

Usage:
    from shared.orders import TrailingStopManager, TrailingStopOrder
    
    manager = TrailingStopManager()
    
    # Create trailing stop
    stop = manager.create_trailing_stop(
        symbol="005930",
        quantity=100,
        entry_price=70000,
        trail_percent=5.0
    )
    
    # Update with market data
    manager.update_prices({"005930": 75000})
    
    # Check if stops triggered
    triggered = manager.check_stops()
"""
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from decimal import Decimal
from dataclasses import dataclass, field, replace
from enum import Enum
import uuid

from shared.core.logger import get_logger

logger = get_logger(__name__)


class TrailingStopType(Enum):
    """Types of trailing stops"""
    PERCENTAGE = "PERCENTAGE"  # Trail by fixed %
    ATR = "ATR"  # Trail by Average True Range
    TIERED = "TIERED"  # Different % by profit level


class StopStatus(Enum):
    """Stop order status"""
    ACTIVE = "ACTIVE"
    TRIGGERED = "TRIGGERED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


@dataclass
class TrailingStopOrder:
    """
    Trailing stop loss order
    """
    order_id: str
    symbol: str
    quantity: int
    side: str  # LONG (stop sells), SHORT (stop buys)
    entry_price: Decimal
    current_stop_price: Decimal
    peak_price: Decimal  # Highest price reached (for LONG)
    
    # Configuration
    stop_type: TrailingStopType
    trail_percent: float  # e.g., 5.0 = 5%
    activation_profit_pct: float = 0.0  # Activate after X% profit
    
    # Optional: ATR parameters
    atr_value: Optional[Decimal] = None
    atr_multiplier: float = 2.0
    
    # Optional: Tiered trailing
    tiered_levels: Optional[List[Dict]] = None  # [{profit_pct: 2.0, trail_pct: 1.0}, ...]
    
    # State
    status: StopStatus = StopStatus.ACTIVE
    activated: bool = False
    created_at: datetime = field(default_factory=datetime.now)
    triggered_at: Optional[datetime] = None
    triggered_price: Optional[Decimal] = None
    
    # Tracking
    updates_count: int = 0
    
    def __repr__(self) -> str:
        return (f"TrailingStop({self.symbol}, {self.side}, qty={self.quantity}, "
                f"stop={self.current_stop_price:,.0f}, peak={self.peak_price:,.0f}, "
                f"trail={self.trail_percent:.1f}%, {self.status.value})")


class TrailingStopManager:
    """
    Trailing Stop Manager
    
    Manages multiple trailing stop orders, updates them based on market data,
    and triggers execution when conditions met.
    """
    
    def __init__(self):
        """Initialize trailing stop manager"""
        self.stops: Dict[str, TrailingStopOrder] = {}
        self.triggered_stops: List[TrailingStopOrder] = []
        self.latest_prices: Dict[str, Decimal] = {}
        
        # Statistics
        self.total_created = 0
        self.total_triggered = 0
        self.total_cancelled = 0
        
    def create_trailing_stop(
        self,
        symbol: str,
        quantity: int,
        entry_price: Decimal,
        side: str = "LONG",
        trail_percent: float = 5.0,
        activation_profit_pct: float = 0.0,
        stop_type: TrailingStopType = TrailingStopType.PERCENTAGE,
        **kwargs
    ) -> TrailingStopOrder:
        """
        Create new trailing stop order
        
        Args:
            symbol: Stock symbol
            quantity: Position size
            entry_price: Entry price
            side: LONG or SHORT
            trail_percent: Trailing percentage
            activation_profit_pct: Activate after this % profit
            stop_type: Type of trailing stop
            **kwargs: Additional parameters (atr_value, tiered_levels, etc.)
            
        Returns:
            TrailingStopOrder
        """
        order_id = str(uuid.uuid4())
        
        # Calculate initial stop price
        if side == "LONG":
            initial_stop = entry_price * Decimal(str(1 - trail_percent / 100))
            peak_price = entry_price
        else:  # SHORT
            initial_stop = entry_price * Decimal(str(1 + trail_percent / 100))
            peak_price = entry_price
        
        stop = TrailingStopOrder(
            order_id=order_id,
            symbol=symbol,
            quantity=quantity,
            side=side,
            entry_price=entry_price,
            current_stop_price=initial_stop,
            peak_price=peak_price,
            stop_type=stop_type,
            trail_percent=trail_percent,
            activation_profit_pct=activation_profit_pct,
            **kwargs
        )
        
        # Check if should activate immediately
        if activation_profit_pct == 0.0:
            stop.activated = True
        
        self.stops[order_id] = stop
        self.total_created += 1
        
        logger.info(f"Created trailing stop: {stop}")
        return stop
    
    def update_prices(self, prices: Dict[str, Decimal]) -> List[TrailingStopOrder]:
        """
        Update latest prices and adjust trailing stops
        
        Args:
            prices: Dict of symbol -> current_price
            
        Returns:
            List of stops that were adjusted
        """
        self.latest_prices.update(prices)
        adjusted_stops = []
        
        for stop in list(self.stops.values()):
            if stop.status != StopStatus.ACTIVE:
                continue
            
            if stop.symbol not in prices:
                continue
            
            current_price = prices[stop.symbol]
            
            # Update trailing stop
            if self._update_stop(stop, current_price):
                adjusted_stops.append(stop)
        
        return adjusted_stops
    
    def _update_stop(self, stop: TrailingStopOrder, current_price: Decimal) -> bool:
        """
        Update single trailing stop
        
        Returns True if stop was adjusted.
        """
        stop.updates_count += 1
        adjusted = False
        
        if stop.side == "LONG":
            # Check for new peak
            if current_price > stop.peak_price:
                stop.peak_price = current_price
                
                # Check activation
                if not stop.activated:
                    profit_pct = float((current_price - stop.entry_price) / stop.entry_price * 100)
                    if profit_pct >= stop.activation_profit_pct:
                        stop.activated = True
                        logger.info(f"Trailing stop activated: {stop.symbol} "
                                  f"profit={profit_pct:.1f}% >= {stop.activation_profit_pct:.1f}%")
                
                # Calculate new stop price
                new_stop = self._calculate_stop_price(stop, current_price)
                
                # Only move stop up (never down)
                if new_stop > stop.current_stop_price:
                    old_stop = stop.current_stop_price
                    stop.current_stop_price = new_stop
                    adjusted = True
                    logger.debug(f"Trailing stop adjusted: {stop.symbol} "
                               f"{old_stop:,.0f} -> {new_stop:,.0f} "
                               f"(peak={stop.peak_price:,.0f})")
        
        else:  # SHORT
            # Check for new low
            if current_price < stop.peak_price:
                stop.peak_price = current_price
                
                # Check activation
                if not stop.activated:
                    profit_pct = float((stop.entry_price - current_price) / stop.entry_price * 100)
                    if profit_pct >= stop.activation_profit_pct:
                        stop.activated = True
                        logger.info(f"Trailing stop activated: {stop.symbol} "
                                  f"profit={profit_pct:.1f}%")
                
                # Calculate new stop price
                new_stop = self._calculate_stop_price(stop, current_price)
                
                # Only move stop down (never up)
                if new_stop < stop.current_stop_price:
                    old_stop = stop.current_stop_price
                    stop.current_stop_price = new_stop
                    adjusted = True
                    logger.debug(f"Trailing stop adjusted: {stop.symbol} "
                               f"{old_stop:,.0f} -> {new_stop:,.0f}")
        
        return adjusted
    
    def _calculate_stop_price(self, stop: TrailingStopOrder, current_price: Decimal) -> Decimal:
        """Calculate stop price based on stop type"""
        
        if stop.stop_type == TrailingStopType.PERCENTAGE:
            # Simple percentage trailing
            if stop.side == "LONG":
                return stop.peak_price * Decimal(str(1 - stop.trail_percent / 100))
            else:  # SHORT
                return stop.peak_price * Decimal(str(1 + stop.trail_percent / 100))
        
        elif stop.stop_type == TrailingStopType.ATR:
            # ATR-based trailing
            if stop.atr_value is None:
                logger.warning(f"ATR value not set for {stop.order_id}, using percentage")
                return self._calculate_stop_price(
                    replace(stop, stop_type=TrailingStopType.PERCENTAGE),
                    current_price
                )
            
            trail_distance = stop.atr_value * Decimal(str(stop.atr_multiplier))
            
            if stop.side == "LONG":
                return stop.peak_price - trail_distance
            else:
                return stop.peak_price + trail_distance
        
        elif stop.stop_type == TrailingStopType.TIERED:
            # Tiered trailing based on profit level
            if not stop.tiered_levels:
                logger.warning(f"Tiered levels not set for {stop.order_id}, using percentage")
                return self._calculate_stop_price(
                    replace(stop, stop_type=TrailingStopType.PERCENTAGE),
                    current_price
                )
            
            # Calculate current profit
            if stop.side == "LONG":
                profit_pct = float((stop.peak_price - stop.entry_price) / stop.entry_price * 100)
            else:
                profit_pct = float((stop.entry_price - stop.peak_price) / stop.entry_price * 100)
            
            # Find appropriate tier
            trail_pct = stop.trail_percent  # Default
            for tier in sorted(stop.tiered_levels, key=lambda x: x['profit_pct'], reverse=True):
                if profit_pct >= tier['profit_pct']:
                    trail_pct = tier['trail_pct']
                    break
            
            if stop.side == "LONG":
                return stop.peak_price * Decimal(str(1 - trail_pct / 100))
            else:
                return stop.peak_price * Decimal(str(1 + trail_pct / 100))
        
        return stop.current_stop_price
    
    def check_stops(self) -> List[TrailingStopOrder]:
        """
        Check if any stops triggered
        
        Returns:
            List of triggered stops
        """
        triggered = []
        
        for stop in list(self.stops.values()):
            if stop.status != StopStatus.ACTIVE or not stop.activated:
                continue
            
            if stop.symbol not in self.latest_prices:
                continue
            
            current_price = self.latest_prices[stop.symbol]
            
            # Check if stop triggered
            is_triggered = False
            
            if stop.side == "LONG":
                # Sell stop: trigger when price <= stop_price
                if current_price <= stop.current_stop_price:
                    is_triggered = True
            else:  # SHORT
                # Buy stop: trigger when price >= stop_price
                if current_price >= stop.current_stop_price:
                    is_triggered = True
            
            if is_triggered:
                stop.status = StopStatus.TRIGGERED
                stop.triggered_at = datetime.now()
                stop.triggered_price = current_price
                
                # Calculate P&L
                if stop.side == "LONG":
                    pnl = (current_price - stop.entry_price) * Decimal(stop.quantity)
                    pnl_pct = float((current_price - stop.entry_price) / stop.entry_price * 100)
                else:
                    pnl = (stop.entry_price - current_price) * Decimal(stop.quantity)
                    pnl_pct = float((stop.entry_price - current_price) / stop.entry_price * 100)
                
                logger.info(f"Trailing stop TRIGGERED: {stop.symbol} @ {current_price:,.0f}, "
                          f"P&L: {pnl:,.0f} ({pnl_pct:.2f}%)")
                
                triggered.append(stop)
                self.triggered_stops.append(stop)
                del self.stops[stop.order_id]
                self.total_triggered += 1
        
        return triggered
    
    def cancel_stop(self, order_id: str) -> bool:
        """
        Cancel trailing stop
        
        Args:
            order_id: Stop order ID
            
        Returns:
            True if cancelled, False if not found
        """
        if order_id not in self.stops:
            return False
        
        stop = self.stops[order_id]
        stop.status = StopStatus.CANCELLED
        del self.stops[order_id]
        self.total_cancelled += 1
        
        logger.info(f"Trailing stop cancelled: {stop.symbol}")
        return True
    
    def cancel_all_for_symbol(self, symbol: str) -> int:
        """Cancel all stops for symbol"""
        cancelled_count = 0
        
        for order_id in list(self.stops.keys()):
            stop = self.stops[order_id]
            if stop.symbol == symbol:
                self.cancel_stop(order_id)
                cancelled_count += 1
        
        return cancelled_count
    
    def get_stops_for_symbol(self, symbol: str) -> List[TrailingStopOrder]:
        """Get all active stops for symbol"""
        return [stop for stop in self.stops.values() if stop.symbol == symbol]
    
    def get_statistics(self) -> Dict:
        """Get manager statistics"""
        active_count = len(self.stops)
        
        return {
            'active_stops': active_count,
            'total_created': self.total_created,
            'total_triggered': self.total_triggered,
            'total_cancelled': self.total_cancelled,
            'trigger_rate': self.total_triggered / self.total_created * 100 if self.total_created > 0 else 0
        }
