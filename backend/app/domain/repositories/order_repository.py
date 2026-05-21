"""
Order Repository Interface

Defines the contract for order persistence.
Domain layer - no infrastructure dependencies.
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID
from datetime import datetime

from ..entities import Order, OrderStatus


class IOrderRepository(ABC):
    """Interface for order persistence operations"""
    
    @abstractmethod
    async def create(self, order: Order) -> Order:
        """
        Create a new order.
        
        Args:
            order: Order entity to create
            
        Returns:
            Created order with generated ID
        """
        pass
    
    @abstractmethod
    async def get_by_id(self, order_id: UUID) -> Optional[Order]:
        """
        Get order by UUID.
        
        Args:
            order_id: Order UUID
            
        Returns:
            Order if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def get_by_external_id(self, external_order_id: str) -> Optional[Order]:
        """
        Get order by external order ID (from broker).
        
        Args:
            external_order_id: External order ID
            
        Returns:
            Order if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def list_by_account(
        self,
        account_id: UUID,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """
        List orders for an account.
        
        Args:
            account_id: Account UUID
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of orders
        """
        pass
    
    @abstractmethod
    async def list_by_symbol(
        self,
        symbol: str,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """
        List orders for a symbol.
        
        Args:
            symbol: Stock symbol
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of orders
        """
        pass
    
    @abstractmethod
    async def list_by_status(
        self,
        status: OrderStatus,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """
        List orders by status.
        
        Args:
            status: Order status
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of orders
        """
        pass
    
    @abstractmethod
    async def list_open_orders(
        self,
        account_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """
        List all open orders (submitted, accepted, partially filled).
        
        Args:
            account_id: Optional account UUID to filter by
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of open orders
        """
        pass
    
    @abstractmethod
    async def update(self, order: Order) -> Order:
        """
        Update existing order.
        
        Args:
            order: Order entity with updates
            
        Returns:
            Updated order
        """
        pass
    
    @abstractmethod
    async def delete(self, order_id: UUID) -> bool:
        """
        Delete order by UUID.
        
        Args:
            order_id: Order UUID
            
        Returns:
            True if deleted, False if not found
        """
        pass
