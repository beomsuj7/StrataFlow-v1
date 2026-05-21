"""
Trading Strategies Package
===========================

Advanced algorithmic trading strategies.

Strategies:
- Pairs Trading: Statistical arbitrage on correlated pairs
- Grid Trading: Market-neutral volatility harvesting

Usage:
    from shared.strategies import PairsTradingStrategy, GridStrategy
    
    # Pairs trading
    pairs = PairsTradingStrategy(
        symbol_a="005930",
        symbol_b="000660",
        entry_z_score=2.0
    )
    
    # Grid trading
    grid = GridStrategy(
        symbol="005930",
        min_price=70000,
        max_price=80000,
        num_grids=10,
        quantity_per_grid=10
    )
"""

from .pairs_trading import (
    PairsTradingStrategy,
    PairsPortfolio,
    PairSignal
)

from .grid_trading import (
    GridStrategy,
    DynamicGridStrategy,
    GridLevel,
    GridTrade,
    GridMode
)

__all__ = [
    # Pairs trading
    "PairsTradingStrategy",
    "PairsPortfolio",
    "PairSignal",
    # Grid trading
    "GridStrategy",
    "DynamicGridStrategy",
    "GridLevel",
    "GridTrade",
    "GridMode",
]

__version__ = "1.0.0"
