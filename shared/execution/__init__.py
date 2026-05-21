"""
Advanced Execution Algorithms
==============================

TWAP (Time-Weighted Average Price):
- Split large order into equal chunks over time
- Minimize market impact by spreading execution

VWAP (Volume-Weighted Average Price):
- Split order based on historical volume profile
- Execute more during high-volume periods

Iceberg Orders:
- Show only small portion of total order
- Replenish visible portion as it fills
- Hide true order size from market

Usage:
    from shared.execution import TWAPExecutor, VWAPExecutor, IcebergExecutor
    
    executor = TWAPExecutor(
        total_quantity=10000,
        duration_minutes=60,
        interval_minutes=5
    )
    
    orders = executor.generate_orders(symbol="005930", side="BUY", price=73000)
"""
from .base import SliceOrder, ExecutionAlgorithm
from .twap import TWAPExecutor
from .vwap import VWAPExecutor
from .iceberg import IcebergExecutor
from .router import SmartOrderRouter

__all__ = [
    "SliceOrder",
    "ExecutionAlgorithm",
    "TWAPExecutor",
    "VWAPExecutor",
    "IcebergExecutor",
    "SmartOrderRouter",
]
