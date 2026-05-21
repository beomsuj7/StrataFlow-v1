"""
Execution Algorithm Base Classes
================================

Defines the SliceOrder data class and ExecutionAlgorithm ABC
used by all execution strategies (TWAP, VWAP, Iceberg).
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from datetime import datetime
from decimal import Decimal
from dataclasses import dataclass


@dataclass
class SliceOrder:
    """
    Order slice for execution
    """
    symbol: str
    side: str  # BUY, SELL
    quantity: int
    price: Optional[Decimal]  # None for market orders
    execution_time: datetime
    slice_number: int
    total_slices: int
    order_type: str = "LIMIT"  # LIMIT, MARKET
    
    def __repr__(self) -> str:
        return (f"SliceOrder({self.symbol} {self.side} {self.quantity} "
                f"@ {self.price or 'MKT'}, slice {self.slice_number}/{self.total_slices})")


class ExecutionAlgorithm(ABC):
    """
    Abstract base class for execution algorithms
    """
    
    def __init__(self, total_quantity: int):
        """
        Initialize execution algorithm
        
        Args:
            total_quantity: Total shares to execute
        """
        self.total_quantity = total_quantity
        self.executed_quantity = 0
        self.slices: List[SliceOrder] = []
        
    @abstractmethod
    def generate_orders(
        self,
        symbol: str,
        side: str,
        current_price: Decimal,
        start_time: datetime
    ) -> List[SliceOrder]:
        """
        Generate order slices
        
        Args:
            symbol: Stock symbol
            side: BUY or SELL
            current_price: Current market price
            start_time: Execution start time
            
        Returns:
            List of SliceOrder
        """
        pass
    
    @property
    def remaining_quantity(self) -> int:
        """Remaining quantity to execute"""
        return self.total_quantity - self.executed_quantity
    
    @property
    def is_complete(self) -> bool:
        """Check if execution complete"""
        return self.executed_quantity >= self.total_quantity
