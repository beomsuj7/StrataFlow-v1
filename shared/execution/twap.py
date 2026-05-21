"""
TWAP (Time-Weighted Average Price) Executor
=============================================

Splits order evenly across time intervals to minimize market impact.
"""
from typing import List
from datetime import datetime, timedelta
from decimal import Decimal
import math

from shared.core.logger import get_logger
from .base import SliceOrder, ExecutionAlgorithm

logger = get_logger(__name__)


class TWAPExecutor(ExecutionAlgorithm):
    """
    Time-Weighted Average Price Executor
    
    Splits order evenly across time intervals.
    
    Example:
        10,000 shares over 60 minutes with 5-minute intervals
        -> 12 orders of ~833 shares each
    """
    
    def __init__(
        self,
        total_quantity: int,
        duration_minutes: int,
        interval_minutes: int = 5,
        randomize: bool = False,
        randomize_pct: float = 0.1
    ):
        """
        Initialize TWAP executor
        
        Args:
            total_quantity: Total shares to execute
            duration_minutes: Total execution duration
            interval_minutes: Time between slices
            randomize: Add randomness to slice sizes
            randomize_pct: Randomization percentage (e.g., 0.1 = ±10%)
        """
        super().__init__(total_quantity)
        self.duration_minutes = duration_minutes
        self.interval_minutes = interval_minutes
        self.randomize = randomize
        self.randomize_pct = randomize_pct
        
        # Calculate number of slices
        self.num_slices = math.ceil(duration_minutes / interval_minutes)
        
    def generate_orders(
        self,
        symbol: str,
        side: str,
        current_price: Decimal,
        start_time: datetime
    ) -> List[SliceOrder]:
        """
        Generate TWAP order slices
        
        Args:
            symbol: Stock symbol
            side: BUY or SELL
            current_price: Current price (for limit orders)
            start_time: Start time
            
        Returns:
            List of SliceOrder
        """
        orders = []
        base_quantity = self.total_quantity // self.num_slices
        remaining = self.total_quantity
        
        for i in range(self.num_slices):
            # Calculate slice quantity
            if i == self.num_slices - 1:
                # Last slice gets remainder (guard against overallocation from randomization)
                quantity = max(0, remaining)
                if quantity <= 0:
                    break
            else:
                quantity = base_quantity
                
                # Add randomization
                if self.randomize:
                    import random
                    variation = int(quantity * self.randomize_pct * (random.random() * 2 - 1))
                    quantity = max(1, min(quantity + variation, remaining))
            
            # Calculate execution time
            exec_time = start_time + timedelta(minutes=i * self.interval_minutes)
            
            # Calculate limit price (add small premium/discount for aggressive fill)
            if side == "BUY":
                limit_price = current_price * Decimal('1.001')  # 0.1% above market
            else:  # SELL
                limit_price = current_price * Decimal('0.999')  # 0.1% below market
            
            order = SliceOrder(
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=limit_price,
                execution_time=exec_time,
                slice_number=i + 1,
                total_slices=self.num_slices,
                order_type="LIMIT"
            )
            
            orders.append(order)
            remaining -= quantity
        
        self.slices = orders
        logger.info(f"Generated {len(orders)} TWAP slices for {self.total_quantity} shares "
                   f"over {self.duration_minutes} minutes")
        
        return orders
