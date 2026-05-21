"""
Portfolio Management for Event-Driven Backtesting
==================================================

Tracks positions, cash, and portfolio value.
Converts signals to orders with position sizing.
"""
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from decimal import Decimal
from dataclasses import dataclass, field

from shared.core.logger import get_logger
from shared.core.math.risk import position_size_by_kelly
from .events import (
    MarketDataEvent, SignalEvent, OrderEvent, FillEvent,
    SignalType, OrderType, OrderDirection, PortfolioUpdateEvent
)

logger = get_logger(__name__)


@dataclass
class Position:
    """Represents an open position"""
    symbol: str
    quantity: int
    avg_entry_price: Decimal
    entry_time: datetime
    unrealized_pnl: Decimal = Decimal('0')
    market_value: Decimal = Decimal('0')
    entry_costs: Decimal = Decimal('0')  # Cumulative entry-side transaction costs
    
    def update_market_value(self, current_price: Decimal) -> None:
        """Update market value and unrealized P&L (includes entry costs)"""
        self.market_value = current_price * Decimal(self.quantity)
        cost_basis = self.avg_entry_price * Decimal(self.quantity)
        self.unrealized_pnl = self.market_value - cost_basis - self.entry_costs


class Portfolio:
    """
    Portfolio manager for backtesting
    
    Responsibilities:
    - Track cash and positions
    - Convert signals to orders with position sizing
    - Calculate portfolio value and P&L
    - Enforce risk limits
    """
    
    def __init__(
        self,
        initial_capital: Decimal,
        position_size_pct: float = 0.20,  # 20% per position
        max_positions: int = 5,
        use_kelly: bool = False,
        kelly_multiplier: float = 0.5
    ):
        """
        Initialize portfolio
        
        Args:
            initial_capital: Starting capital
            position_size_pct: Position size as % of portfolio (0.0 to 1.0)
            max_positions: Maximum concurrent positions
            use_kelly: Use Kelly criterion for position sizing
            kelly_multiplier: Kelly multiplier (0.5 = half Kelly)
        """
        self.initial_capital = initial_capital
        self.cash = initial_capital
        self.positions: Dict[str, Position] = {}
        
        # Configuration
        self.position_size_pct = position_size_pct
        self.max_positions = max_positions
        self.use_kelly = use_kelly
        self.kelly_multiplier = kelly_multiplier
        
        # Performance tracking
        self.equity = initial_capital
        self.cumulative_max_equity = initial_capital
        self.max_drawdown = Decimal('0')
        
        # Transaction history
        self.realized_pnl = Decimal('0')
        self.unrealized_pnl = Decimal('0')
        self.total_commission = Decimal('0')
        self.total_slippage = Decimal('0')
        
        # Latest prices for portfolio valuation
        self.latest_prices: Dict[str, Decimal] = {}
        
    def update_from_signal(
        self,
        signal: SignalEvent,
        current_price: Decimal
    ) -> List[OrderEvent]:
        """
        Convert signal to order(s)
        
        Args:
            signal: Trading signal
            current_price: Current market price
            
        Returns:
            List of OrderEvent to execute
        """
        orders = []
        symbol = signal.symbol
        
        # Update latest price
        self.latest_prices[symbol] = current_price
        
        if signal.signal_type == SignalType.LONG:
            # Check if we can open new position
            if len(self.positions) >= self.max_positions:
                logger.debug(f"Max positions reached ({self.max_positions}), "
                           f"skipping LONG signal for {symbol}")
                return []
            
            if symbol in self.positions:
                logger.debug(f"Already have position in {symbol}, skipping LONG")
                return []
            
            # Calculate position size
            quantity = self._calculate_position_size(
                signal, current_price
            )
            
            if quantity > 0:
                order = OrderEvent(
                    timestamp=signal.timestamp,
                    symbol=symbol,
                    order_type=OrderType.MARKET,
                    direction=OrderDirection.BUY,
                    quantity=quantity,
                    strategy_id=signal.strategy_id,
                    signal_id=str(id(signal))
                )
                orders.append(order)
                logger.info(f"Generated BUY order: {symbol} {quantity} shares "
                          f"@ ~{current_price}")
        
        elif signal.signal_type in (SignalType.EXIT, SignalType.EXIT_LONG):
            # Close existing position
            if symbol not in self.positions:
                logger.debug(f"No position to exit in {symbol}")
                return []
            
            position = self.positions[symbol]
            order = OrderEvent(
                timestamp=signal.timestamp,
                symbol=symbol,
                order_type=OrderType.MARKET,
                direction=OrderDirection.SELL,
                quantity=position.quantity,
                strategy_id=signal.strategy_id,
                signal_id=str(id(signal))
            )
            orders.append(order)
            logger.info(f"Generated SELL order: {symbol} {position.quantity} shares "
                      f"@ ~{current_price}")
        
        elif signal.signal_type == SignalType.SHORT:
            # Short selling: sell shares we don't own to open a short position
            if len(self.positions) >= self.max_positions:
                logger.debug(f"Max positions reached ({self.max_positions}), "
                           f"skipping SHORT signal for {symbol}")
                return []

            if symbol in self.positions:
                logger.debug(f"Already have position in {symbol}, skipping SHORT")
                return []

            quantity = self._calculate_position_size(signal, current_price)
            if quantity > 0:
                order = OrderEvent(
                    timestamp=signal.timestamp,
                    symbol=symbol,
                    order_type=OrderType.MARKET,
                    direction=OrderDirection.SELL,
                    quantity=quantity,
                    strategy_id=signal.strategy_id,
                    signal_id=str(id(signal)),
                )
                orders.append(order)
                logger.info(f"Generated SHORT order: {symbol} {quantity} shares "
                          f"@ ~{current_price}")

        elif signal.signal_type == SignalType.EXIT_SHORT:
            # Close an existing short position by buying back
            if symbol not in self.positions:
                logger.debug(f"No short position to exit in {symbol}")
                return []

            position = self.positions[symbol]
            if position.quantity >= 0:
                logger.debug(f"Position in {symbol} is not short, skipping EXIT_SHORT")
                return []

            cover_quantity = abs(position.quantity)
            order = OrderEvent(
                timestamp=signal.timestamp,
                symbol=symbol,
                order_type=OrderType.MARKET,
                direction=OrderDirection.BUY,
                quantity=cover_quantity,
                strategy_id=signal.strategy_id,
                signal_id=str(id(signal)),
            )
            orders.append(order)
            logger.info(f"Generated COVER order: {symbol} {cover_quantity} shares "
                      f"@ ~{current_price}")
        
        return orders
    
    def _calculate_position_size(
        self,
        signal: SignalEvent,
        current_price: Decimal
    ) -> int:
        """
        Calculate position size
        
        Args:
            signal: Trading signal
            current_price: Current price
            
        Returns:
            Number of shares to buy
        """
        # Calculate available capital
        available = self.cash
        
        # Use Kelly criterion if enabled
        if self.use_kelly and hasattr(signal, 'metadata'):
            win_prob = signal.metadata.get('win_probability')
            win_loss_ratio = signal.metadata.get('win_loss_ratio')
            
            if win_prob and win_loss_ratio:
                from shared.core.math.risk import kelly_criterion
                kelly_frac = kelly_criterion(win_prob, win_loss_ratio)
                position_value = position_size_by_kelly(
                    capital=float(self.equity),
                    kelly_fraction=kelly_frac,
                    kelly_multiplier=self.kelly_multiplier
                )
                target_size = Decimal(str(position_value))
            else:
                # Fallback to percentage
                target_size = self.equity * Decimal(str(self.position_size_pct))
        else:
            # Fixed percentage of portfolio
            target_size = self.equity * Decimal(str(self.position_size_pct))
        
        # Apply signal strength
        target_size *= Decimal(str(signal.strength))
        
        # Ensure we have enough cash
        target_size = min(target_size, available)
        
        # Calculate quantity
        if current_price > 0:
            quantity = int(target_size / current_price)
        else:
            quantity = 0
        
        return max(quantity, 0)
    
    def update_from_fill(self, fill: FillEvent) -> None:
        """
        Update portfolio from fill event
        
        Args:
            fill: Fill event
        """
        if fill.direction == OrderDirection.BUY:
            self._handle_buy_fill(fill)
        else:  # SELL
            self._handle_sell_fill(fill)
        
        # Update costs
        self.total_commission += fill.commission
        self.total_slippage += fill.slippage
        
        # Update equity
        self._update_portfolio_value()
        
        logger.info(f"Portfolio updated: Cash={self.cash:,.0f}, "
                   f"Equity={self.equity:,.0f}, Positions={len(self.positions)}")
    
    def _handle_buy_fill(self, fill: FillEvent) -> None:
        """Handle BUY fill -- opening/adding to a long position or covering a short"""
        symbol = fill.symbol
        
        if symbol in self.positions and self.positions[symbol].quantity < 0:
            # Covering a short position
            pos = self.positions[symbol]
            self.cash -= fill.net_value
            
            # Realized P&L for short cover: sold high (entry), bought low (fill)
            # Include proportional entry-side costs from when short was opened
            cost_basis = pos.avg_entry_price * Decimal(fill.quantity)
            cover_cost = fill.fill_price * Decimal(fill.quantity)
            proportion = Decimal(fill.quantity) / Decimal(abs(pos.quantity))
            entry_cost_share = pos.entry_costs * proportion
            net_pnl = cost_basis - cover_cost - fill.total_cost - entry_cost_share
            self.realized_pnl += net_pnl
            
            # Reduce tracked entry costs proportionally
            pos.entry_costs -= entry_cost_share
            pos.quantity += fill.quantity  # Moves toward 0
            
            if pos.quantity >= 0:
                del self.positions[symbol]
                logger.info(f"Short position closed: {symbol}, P&L: {net_pnl:,.0f}")
            
            logger.debug(f"BUY (cover) fill processed: {symbol} +{fill.quantity} "
                        f"@ {fill.fill_price}, P&L: {net_pnl:,.0f}")
        else:
            # Opening or adding to a long position
            total_cost = fill.net_value
            self.cash -= total_cost
            
            if symbol in self.positions:
                pos = self.positions[symbol]
                total_qty = pos.quantity + fill.quantity
                total_cost_basis = (pos.avg_entry_price * Decimal(pos.quantity) +
                                   fill.fill_price * Decimal(fill.quantity))
                pos.avg_entry_price = total_cost_basis / Decimal(total_qty)
                pos.quantity = total_qty
                pos.entry_costs += fill.total_cost  # Accumulate buy-side costs
            else:
                self.positions[symbol] = Position(
                    symbol=symbol,
                    quantity=fill.quantity,
                    avg_entry_price=fill.fill_price,
                    entry_time=fill.timestamp,
                    entry_costs=fill.total_cost,  # Track buy-side costs
                )
            
            logger.debug(f"BUY fill processed: {symbol} +{fill.quantity} "
                        f"@ {fill.fill_price}, cash: {self.cash:,.0f}")
    
    def _handle_sell_fill(self, fill: FillEvent) -> None:
        """Handle SELL fill -- closing a long position or opening/adding to a short"""
        symbol = fill.symbol
        
        if symbol in self.positions:
            pos = self.positions[symbol]
            
            if pos.quantity > 0:
                # Closing (or partially closing) a long position
                proceeds = fill.net_value
                self.cash += proceeds
                
                # Include proportional entry-side costs in PnL
                cost_basis = pos.avg_entry_price * Decimal(fill.quantity)
                proportion = Decimal(fill.quantity) / Decimal(pos.quantity)
                entry_cost_share = pos.entry_costs * proportion
                net_pnl = proceeds - cost_basis - entry_cost_share
                self.realized_pnl += net_pnl
                
                # Reduce tracked entry costs proportionally
                pos.entry_costs -= entry_cost_share
                pos.quantity -= fill.quantity
                
                if pos.quantity <= 0:
                    del self.positions[symbol]
                    logger.info(f"Long position closed: {symbol}, P&L: {net_pnl:,.0f}")
                
                logger.debug(f"SELL fill processed: {symbol} -{fill.quantity} "
                            f"@ {fill.fill_price}, P&L: {net_pnl:,.0f}")
            else:
                # Adding to an existing short position
                self.cash += fill.net_value
                total_qty = pos.quantity - fill.quantity  # More negative
                total_cost_basis = (
                    pos.avg_entry_price * Decimal(abs(pos.quantity))
                    + fill.fill_price * Decimal(fill.quantity)
                )
                pos.avg_entry_price = total_cost_basis / Decimal(abs(total_qty))
                pos.quantity = total_qty
                pos.entry_costs += fill.total_cost  # Accumulate sell-side entry costs
                logger.debug(f"Short position increased: {symbol} now {pos.quantity} "
                            f"@ avg {pos.avg_entry_price}")
        else:
            # Opening a new short position
            self.cash += fill.net_value
            self.positions[symbol] = Position(
                symbol=symbol,
                quantity=-fill.quantity,  # Negative quantity = short
                avg_entry_price=fill.fill_price,
                entry_time=fill.timestamp,
                entry_costs=fill.total_cost,  # Track sell-side entry costs
            )
            logger.debug(f"Short position opened: {symbol} -{fill.quantity} "
                        f"@ {fill.fill_price}")
    
    def update_market_data(self, event: MarketDataEvent) -> None:
        """
        Update latest prices from market data
        
        Args:
            event: Market data event
        """
        symbol = event.symbol
        self.latest_prices[symbol] = event.close
        
        # Update position market values
        if symbol in self.positions:
            self.positions[symbol].update_market_value(event.close)
        
        # Recalculate portfolio equity
        self._update_portfolio_value()
    
    def _update_portfolio_value(self) -> None:
        """Recalculate total portfolio value"""
        positions_value = Decimal('0')
        unrealized_pnl = Decimal('0')
        
        for symbol, pos in self.positions.items():
            if symbol in self.latest_prices:
                pos.update_market_value(self.latest_prices[symbol])
                positions_value += pos.market_value
                unrealized_pnl += pos.unrealized_pnl
        
        self.equity = self.cash + positions_value
        self.unrealized_pnl = unrealized_pnl
        
        # Update max drawdown
        if self.equity > self.cumulative_max_equity:
            self.cumulative_max_equity = self.equity
        
        drawdown = self.equity - self.cumulative_max_equity
        if drawdown < self.max_drawdown:
            self.max_drawdown = drawdown
    
    def get_portfolio_snapshot(self, timestamp: datetime) -> PortfolioUpdateEvent:
        """Get current portfolio state"""
        return PortfolioUpdateEvent(
            timestamp=timestamp,
            equity=self.equity,
            cash=self.cash,
            positions_value=self.equity - self.cash,
            num_positions=len(self.positions),
            total_pnl=self.realized_pnl + self.unrealized_pnl,
            unrealized_pnl=self.unrealized_pnl,
            realized_pnl=self.realized_pnl
        )
    
    def get_position(self, symbol: str) -> Optional[Position]:
        """Get position for symbol"""
        return self.positions.get(symbol)
    
    def has_position(self, symbol: str) -> bool:
        """Check if has position"""
        return symbol in self.positions
    
    @property
    def total_value(self) -> Decimal:
        """Total portfolio value"""
        return self.equity
    
    @property
    def total_return(self) -> float:
        """Total return as percentage"""
        if self.initial_capital == 0:
            return 0.0
        return float((self.equity - self.initial_capital) / self.initial_capital * 100)
