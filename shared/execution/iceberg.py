"""
Iceberg Order Executor
=======================

Shows only a small visible portion of a large order at a time.
Automatically replenishes as the visible portion fills.
"""
from typing import List
from datetime import datetime, timedelta
from decimal import Decimal
import math

from shared.core.logger import get_logger
from .base import SliceOrder, ExecutionAlgorithm

logger = get_logger(__name__)


class IcebergExecutor(ExecutionAlgorithm):
    """
    Iceberg Order Executor
    
    Shows only a small "visible" portion of the order at a time.
    Automatically replenishes as visible portion fills.
    
    Example:
        10,000 shares with visible_quantity=500
        -> Show 500 shares, refill when filled, repeat 20 times
    """
    
    def __init__(
        self,
        total_quantity: int,
        visible_quantity: int,
        replenish_threshold_pct: float = 0.2,
        randomize_visible: bool = True,
        randomize_pct: float = 0.15
    ):
        """
        Initialize iceberg executor
        
        Args:
            total_quantity: Total hidden quantity
            visible_quantity: Visible quantity per display
            replenish_threshold_pct: Refill when visible drops below this %
            randomize_visible: Randomize visible quantity
            randomize_pct: Randomization percentage
        """
        super().__init__(total_quantity)
        self.visible_quantity = visible_quantity
        self.replenish_threshold_pct = replenish_threshold_pct
        self.randomize_visible = randomize_visible
        self.randomize_pct = randomize_pct
        
        # Calculate number of icebergs
        self.num_icebergs = math.ceil(total_quantity / visible_quantity)
        
    def generate_orders(
        self,
        symbol: str,
        side: str,
        current_price: Decimal,
        start_time: datetime
    ) -> List[SliceOrder]:
        """
        Generate iceberg order slices
        
        Each slice represents one "iceberg" display.
        
        Args:
            symbol: Stock symbol
            side: BUY or SELL
            current_price: Current price
            start_time: Start time
            
        Returns:
            List of SliceOrder (each is one iceberg display)
        """
        orders = []
        remaining = self.total_quantity
        
        for i in range(self.num_icebergs):
            # Calculate visible quantity
            if i == self.num_icebergs - 1:
                # Last iceberg shows remainder (guard against overallocation)
                quantity = max(0, remaining)
                if quantity <= 0:
                    break
            else:
                quantity = self.visible_quantity
                
                # Randomize to hide pattern
                if self.randomize_visible:
                    import random
                    variation = int(quantity * self.randomize_pct * (random.random() * 2 - 1))
                    quantity = max(1, min(remaining, quantity + variation))
            
            # Execution time (immediate, then subsequent icebergs appear as previous fills)
            # In real execution, timing would be event-driven
            exec_time = start_time + timedelta(seconds=i * 5)  # 5 second intervals
            
            # Limit price (join best bid/ask to hide iceberg nature)
            limit_price = current_price  # At market price
            
            order = SliceOrder(
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=limit_price,
                execution_time=exec_time,
                slice_number=i + 1,
                total_slices=self.num_icebergs,
                order_type="LIMIT"
            )
            
            orders.append(order)
            remaining -= quantity
        
        self.slices = orders
        logger.info(f"Generated {len(orders)} iceberg slices for {self.total_quantity} shares "
                   f"(visible: {self.visible_quantity} per slice)")
        
        return orders
