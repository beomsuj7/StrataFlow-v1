"""
Smart Order Router
===================

Automatically selects the best execution algorithm based on
order size relative to average daily volume, market conditions, and urgency.
"""
from .base import ExecutionAlgorithm
from .twap import TWAPExecutor
from .vwap import VWAPExecutor
from .iceberg import IcebergExecutor


class SmartOrderRouter:
    """
    Smart Order Router
    
    Automatically selects best execution algorithm based on:
    - Order size relative to average daily volume (ADV)
    - Market conditions (volatility, liquidity)
    - Urgency
    """
    
    def __init__(self):
        """Initialize smart order router"""
        pass
    
    def select_algorithm(
        self,
        order_quantity: int,
        avg_daily_volume: int,
        urgency: str = "NORMAL",  # LOW, NORMAL, HIGH
    ) -> ExecutionAlgorithm:
        """
        Select optimal execution algorithm
        
        Args:
            order_quantity: Order size
            avg_daily_volume: Average daily volume
            urgency: Execution urgency
            
        Returns:
            Appropriate ExecutionAlgorithm instance
        """
        # Calculate participation rate
        participation_rate = order_quantity / avg_daily_volume if avg_daily_volume > 0 else 1.0
        
        # Decision logic
        if urgency == "HIGH":
            # Use TWAP with short duration for urgent orders
            duration = 15  # 15 minutes
            return TWAPExecutor(
                total_quantity=order_quantity,
                duration_minutes=duration,
                interval_minutes=2,
                randomize=True
            )
        
        elif participation_rate < 0.01:  # < 1% ADV
            # Small order: execute quickly with TWAP
            return TWAPExecutor(
                total_quantity=order_quantity,
                duration_minutes=30,
                interval_minutes=5,
                randomize=False
            )
        
        elif participation_rate < 0.05:  # 1-5% ADV
            # Medium order: use VWAP to blend with volume
            return VWAPExecutor(
                total_quantity=order_quantity,
                duration_minutes=120,  # 2 hours
                interval_minutes=10
            )
        
        else:  # > 5% ADV
            # Large order: use iceberg to hide size
            visible_quantity = max(100, int(order_quantity * 0.05))  # Show 5%
            return IcebergExecutor(
                total_quantity=order_quantity,
                visible_quantity=visible_quantity,
                randomize_visible=True
            )
