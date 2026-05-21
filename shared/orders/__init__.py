"""
Order Management System
=======================

Advanced order types and execution management.

Features:
- Trailing stop loss orders
- Server-side execution

Usage:
    from shared.orders import TrailingStopManager, TrailingStopOrder
    
    manager = TrailingStopManager()
    
    stop = manager.create_trailing_stop(
        symbol="005930",
        quantity=100,
        entry_price=70000,
        trail_percent=5.0
    )
    
    manager.update_prices({"005930": 75000})
    triggered = manager.check_stops()
"""

from .trailing_stop import (
    TrailingStopManager,
    TrailingStopOrder,
    TrailingStopType,
    StopStatus
)

__all__ = [
    "TrailingStopManager",
    "TrailingStopOrder",
    "TrailingStopType",
    "StopStatus",
]

__version__ = "1.0.0"
