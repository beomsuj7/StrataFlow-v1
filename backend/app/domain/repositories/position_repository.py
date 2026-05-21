"""
Position Repository Interface

Defines the contract for position persistence.
Domain layer - no infrastructure dependencies.
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from ..entities import Position


class IPositionRepository(ABC):
    """Interface for position persistence operations"""
    
    @abstractmethod
    async def create(self, position: Position) -> Position:
        """
        Create a new position.
        
        Args:
            position: Position entity to create
            
        Returns:
            Created position with generated ID
        """
        pass
    
    @abstractmethod
    async def get_by_id(self, position_id: UUID) -> Optional[Position]:
        """
        Get position by UUID.
        
        Args:
            position_id: Position UUID
            
        Returns:
            Position if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def get_by_account_and_symbol(
        self,
        account_id: UUID,
        symbol: str
    ) -> Optional[Position]:
        """
        Get open position for account and symbol.
        
        Args:
            account_id: Account UUID
            symbol: Stock symbol
            
        Returns:
            Open position if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def list_by_account(
        self,
        account_id: UUID,
        include_closed: bool = False,
        skip: int = 0,
        limit: int = 100
    ) -> List[Position]:
        """
        List positions for an account.
        
        Args:
            account_id: Account UUID
            include_closed: Include closed positions
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of positions
        """
        pass
    
    @abstractmethod
    async def list_open_positions(
        self,
        account_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Position]:
        """
        List all open positions.
        
        Args:
            account_id: Optional account UUID to filter by
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of open positions
        """
        pass
    
    @abstractmethod
    async def update(self, position: Position) -> Position:
        """
        Update existing position.
        
        Args:
            position: Position entity with updates
            
        Returns:
            Updated position
        """
        pass
    
    @abstractmethod
    async def delete(self, position_id: UUID) -> bool:
        """
        Delete position by UUID.
        
        Args:
            position_id: Position UUID
            
        Returns:
            True if deleted, False if not found
        """
        pass
