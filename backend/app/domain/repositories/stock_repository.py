"""
Stock Repository Interface

Defines the contract for stock persistence.
Domain layer - no infrastructure dependencies.
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from ..entities import Stock, MarketStatus


class IStockRepository(ABC):
    """Interface for stock persistence operations"""
    
    @abstractmethod
    async def create(self, stock: Stock) -> Stock:
        """
        Create a new stock.
        
        Args:
            stock: Stock entity to create
            
        Returns:
            Created stock with generated ID
        """
        pass
    
    @abstractmethod
    async def get_by_id(self, stock_id: UUID) -> Optional[Stock]:
        """
        Get stock by UUID.
        
        Args:
            stock_id: Stock UUID
            
        Returns:
            Stock if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def get_by_symbol(self, symbol: str) -> Optional[Stock]:
        """
        Get stock by symbol.
        
        Args:
            symbol: Stock symbol
            
        Returns:
            Stock if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def list_all(
        self,
        skip: int = 0,
        limit: int = 100
    ) -> List[Stock]:
        """
        List all stocks with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of stocks
        """
        pass
    
    @abstractmethod
    async def list_by_market(
        self,
        market: str,
        skip: int = 0,
        limit: int = 100
    ) -> List[Stock]:
        """
        List stocks by market.
        
        Args:
            market: Market name (KOSPI, KOSDAQ, etc.)
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of stocks
        """
        pass
    
    @abstractmethod
    async def list_tradable(
        self,
        skip: int = 0,
        limit: int = 100
    ) -> List[Stock]:
        """
        List tradable stocks.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of tradable stocks
        """
        pass
    
    @abstractmethod
    async def search_by_name(
        self,
        name_query: str,
        limit: int = 20
    ) -> List[Stock]:
        """
        Search stocks by name.
        
        Args:
            name_query: Name search query
            limit: Maximum number of results
            
        Returns:
            List of matching stocks
        """
        pass
    
    @abstractmethod
    async def update(self, stock: Stock) -> Stock:
        """
        Update existing stock.
        
        Args:
            stock: Stock entity with updates
            
        Returns:
            Updated stock
        """
        pass
    
    @abstractmethod
    async def delete(self, stock_id: UUID) -> bool:
        """
        Delete stock by UUID.
        
        Args:
            stock_id: Stock UUID
            
        Returns:
            True if deleted, False if not found
        """
        pass
