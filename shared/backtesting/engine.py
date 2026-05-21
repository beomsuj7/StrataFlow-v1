"""
Event-Driven Backtesting Engine
================================

Main orchestrator for event-driven backtesting.

Event Loop:
    1. Data handler provides market data events
    2. Strategy processes data and generates signals
    3. Portfolio converts signals to orders
    4. Execution handler fills orders
    5. Portfolio updates from fills
    6. Repeat until no more data
"""
from typing import List, Optional
from datetime import datetime
from decimal import Decimal
from collections import deque
import time

from shared.core.logger import get_logger
from .events import Event, EventType, MarketDataEvent, SignalEvent, OrderEvent, FillEvent
from .data_handler import DataHandler
from .strategy import StrategyBase
from .portfolio import Portfolio
from .execution import ExecutionHandler, SimulatedExecutionHandler
from .performance import PerformanceAnalyzer

logger = get_logger(__name__)


class EventBacktestEngine:
    """
    Event-driven backtesting engine
    
    Orchestrates the backtesting loop with proper event flow.
    """
    
    def __init__(
        self,
        strategy: StrategyBase,
        data_handler: DataHandler,
        initial_capital: Decimal,
        execution_handler: Optional[ExecutionHandler] = None,
        position_size_pct: float = 0.20,
        max_positions: int = 5
    ):
        """
        Initialize backtesting engine
        
        Args:
            strategy: Trading strategy
            data_handler: Market data provider
            initial_capital: Starting capital
            execution_handler: Execution handler (default: SimulatedExecutionHandler)
            position_size_pct: Position size as % of portfolio
            max_positions: Max concurrent positions
        """
        self.strategy = strategy
        self.data_handler = data_handler
        self.portfolio = Portfolio(
            initial_capital=initial_capital,
            position_size_pct=position_size_pct,
            max_positions=max_positions
        )
        self.execution_handler = execution_handler or SimulatedExecutionHandler()
        
        # Event queue
        self.event_queue: deque = deque()
        
        # Performance tracking
        self.performance_analyzer = PerformanceAnalyzer(initial_capital)
        
        # Statistics
        self.bars_processed = 0
        self.signals_generated = 0
        self.orders_created = 0
        self.fills_executed = 0
        
        # Running state
        self.is_running = False
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        
    async def run(self) -> dict:
        """
        Run backtest
        
        Returns:
            Dictionary with results and performance metrics
        """
        logger.info(f"Starting backtest: {self.strategy.name}")
        logger.info(f"Period: {self.data_handler.start_date} to {self.data_handler.end_date}")
        logger.info(f"Symbols: {self.data_handler.symbols}")
        logger.info(f"Initial capital: {self.portfolio.initial_capital:,.0f}")
        
        self.start_time = datetime.now()
        self.is_running = True
        
        # Load data
        if not self.data_handler.data_loaded:
            await self.data_handler.load_data()
        
        # Main event loop
        while self.data_handler.has_more_data() and self.is_running:
            # Get new market data
            new_events = self.data_handler.update_bars()
            
            # Add market data events to queue
            for event in new_events:
                self.event_queue.append(event)
            
            # Process all events in queue
            while self.event_queue and self.is_running:
                event = self.event_queue.popleft()
                self._process_event(event)
        
        self.end_time = datetime.now()
        
        # Generate results
        results = self._generate_results()
        
        logger.info("Backtest completed!")
        logger.info(f"Bars processed: {self.bars_processed}")
        logger.info(f"Signals generated: {self.signals_generated}")
        logger.info(f"Orders created: {self.orders_created}")
        logger.info(f"Fills executed: {self.fills_executed}")
        logger.info(f"Final equity: {self.portfolio.equity:,.0f}")
        logger.info(f"Total return: {self.portfolio.total_return:.2f}%")
        
        return results
    
    def _process_event(self, event: Event) -> None:
        """
        Process single event
        
        Args:
            event: Event to process
        """
        if event.event_type == EventType.MARKET_DATA:
            self._handle_market_data(event)
        elif event.event_type == EventType.SIGNAL:
            self._handle_signal(event)
        elif event.event_type == EventType.ORDER:
            self._handle_order(event)
        elif event.event_type == EventType.FILL:
            self._handle_fill(event)
        else:
            logger.warning(f"Unhandled event type: {event.event_type}")
    
    def _handle_market_data(self, event: MarketDataEvent) -> None:
        """Handle market data event"""
        self.bars_processed += 1
        
        # Update portfolio with latest prices
        self.portfolio.update_market_data(event)
        
        # Record portfolio snapshot
        snapshot = self.portfolio.get_portfolio_snapshot(event.timestamp)
        self.performance_analyzer.record_snapshot(snapshot, event.timestamp)
        
        # Strategy generates signals
        signals = self.strategy.on_market_data(event)
        
        # Add signals to queue
        for signal in signals:
            self.event_queue.append(signal)
            self.signals_generated += 1
    
    def _handle_signal(self, event: SignalEvent) -> None:
        """Handle signal event"""
        # Get current price
        latest_bars = self.data_handler.get_latest_bars(event.symbol, 1)
        if not latest_bars:
            logger.warning(f"No price data for {event.symbol}")
            return
        
        current_price = latest_bars[0].close
        
        # Portfolio generates orders
        orders = self.portfolio.update_from_signal(event, current_price)
        
        # Add orders to queue
        for order in orders:
            self.event_queue.append(order)
            self.orders_created += 1
    
    def _handle_order(self, event: OrderEvent) -> None:
        """Handle order event"""
        # Get current price
        latest_bars = self.data_handler.get_latest_bars(event.symbol, 1)
        if not latest_bars:
            logger.warning(f"No price data for {event.symbol}")
            return
        
        market_price = latest_bars[0].close
        
        # Execute order
        fill = self.execution_handler.execute_order(event, market_price)
        
        if fill:
            self.event_queue.append(fill)
            self.fills_executed += 1
    
    def _handle_fill(self, event: FillEvent) -> None:
        """Handle fill event"""
        # Update portfolio
        self.portfolio.update_from_fill(event)
        
        # Notify strategy
        self.strategy.on_fill(event)
        
        # Record trade
        self.performance_analyzer.record_fill(event)
    
    def _generate_results(self) -> dict:
        """Generate final results"""
        execution_time = (self.end_time - self.start_time).total_seconds() if self.end_time else 0
        
        # Calculate performance metrics
        metrics = self.performance_analyzer.calculate_metrics()
        
        results = {
            'strategy_name': self.strategy.name,
            'start_date': self.data_handler.start_date,
            'end_date': self.data_handler.end_date,
            'symbols': self.data_handler.symbols,
            
            # Capital
            'initial_capital': float(self.portfolio.initial_capital),
            'final_equity': float(self.portfolio.equity),
            'cash': float(self.portfolio.cash),
            
            # Returns
            'total_return': self.portfolio.total_return,
            'total_return_pct': self.portfolio.total_return,
            'realized_pnl': float(self.portfolio.realized_pnl),
            'unrealized_pnl': float(self.portfolio.unrealized_pnl),
            
            # Costs
            'total_commission': float(self.portfolio.total_commission),
            'total_slippage': float(self.portfolio.total_slippage),
            
            # Risk metrics
            'max_drawdown': float(self.portfolio.max_drawdown),
            'max_drawdown_pct': metrics.get('max_drawdown_pct', 0.0),
            'sharpe_ratio': metrics.get('sharpe_ratio', 0.0),
            'sortino_ratio': metrics.get('sortino_ratio', 0.0),
            'calmar_ratio': metrics.get('calmar_ratio', 0.0),
            
            # Trade statistics
            'total_trades': metrics.get('total_trades', 0),
            'winning_trades': metrics.get('winning_trades', 0),
            'losing_trades': metrics.get('losing_trades', 0),
            'win_rate': metrics.get('win_rate', 0.0),
            'avg_win': metrics.get('avg_win', 0.0),
            'avg_loss': metrics.get('avg_loss', 0.0),
            'win_loss_ratio': metrics.get('win_loss_ratio', 0.0),
            'profit_factor': metrics.get('profit_factor', 0.0),
            
            # Execution stats
            'bars_processed': self.bars_processed,
            'signals_generated': self.signals_generated,
            'orders_created': self.orders_created,
            'fills_executed': self.fills_executed,
            'execution_time_seconds': execution_time,
            
            # Detailed data
            'equity_curve': metrics.get('equity_curve', []),
            'trades': metrics.get('trades', []),
            'monthly_returns': metrics.get('monthly_returns', {}),
        }
        
        return results
    
    def stop(self) -> None:
        """Stop backtest"""
        logger.info("Stopping backtest...")
        self.is_running = False
