"""
Event-Driven Backtesting Framework
===================================

A professional-grade, event-driven backtesting engine for algorithmic trading strategies.

Key Features:
- Event-driven architecture with data, signal, order, and fill events
- Realistic execution simulation with market microstructure
- Pluggable strategy interface
- Support for multiple data sources and timeframes
- Transaction cost models (commission, slippage, market impact)
- Risk management integration
- Performance analytics and visualization

Architecture:
    DataHandler -> Event Queue -> Strategy -> OrderManager -> ExecutionHandler
                        ↓                ↓              ↓
                    Portfolio ← ← ← ← ← ←
                        ↓
                    RiskManager

Usage:
    from shared.backtesting import EventBacktestEngine, MarketDataHandler
    from shared.backtesting.strategy import StrategyBase
    
    class MyStrategy(StrategyBase):
        def on_market_data(self, event):
            # Your strategy logic
            pass
    
    engine = EventBacktestEngine(
        strategy=MyStrategy(),
        initial_capital=10_000_000,
        data_handler=MarketDataHandler()
    )
    
    results = engine.run(start_date, end_date)
"""

from .events import Event, MarketDataEvent, SignalEvent, OrderEvent, FillEvent, PortfolioUpdateEvent, RiskBreachEvent
from .engine import EventBacktestEngine
from .data_handler import DataHandler, MarketDataHandler
from .strategy import StrategyBase
from .portfolio import Portfolio
from .execution import ExecutionHandler, SimulatedExecutionHandler
from .performance import PerformanceAnalyzer

__all__ = [
    # Events
    "Event",
    "MarketDataEvent",
    "SignalEvent",
    "OrderEvent",
    "FillEvent",
    "PortfolioUpdateEvent",
    "RiskBreachEvent",
    # Core components
    "EventBacktestEngine",
    "DataHandler",
    "MarketDataHandler",
    "StrategyBase",
    "Portfolio",
    "ExecutionHandler",
    "SimulatedExecutionHandler",
    "PerformanceAnalyzer",
]

__version__ = "1.0.0"
