"""
Strategy Repository Interface

Defines the contract for strategy persistence.
Domain layer - no infrastructure dependencies.
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from ..entities import Strategy, StrategyStatus, StrategyType


class IStrategyRepository(ABC):
    """Interface for strategy persistence operations"""
    
    @abstractmethod
    async def create(self, strategy: Strategy) -> Strategy:
        """
        Create a new strategy.
        
        Args:
            strategy: Strategy entity to create
            
        Returns:
            Created strategy with generated ID
        """
        pass
    
    @abstractmethod
    async def get_by_id(self, strategy_id: UUID) -> Optional[Strategy]:
        """
        Get strategy by UUID.
        
        Args:
            strategy_id: Strategy UUID
            
        Returns:
            Strategy if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def get_by_name(self, name: str) -> Optional[Strategy]:
        """
        Get strategy by name.
        
        Args:
            name: Strategy name
            
        Returns:
            Strategy if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def list_by_account(
        self,
        account_id: UUID,
        skip: int = 0,
        limit: int = 100
    ) -> List[Strategy]:
        """
        List strategies for an account.
        
        Args:
            account_id: Account UUID
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of strategies
        """
        pass
    
    @abstractmethod
    async def list_by_type(
        self,
        strategy_type: StrategyType,
        skip: int = 0,
        limit: int = 100
    ) -> List[Strategy]:
        """
        List strategies by type.
        
        Args:
            strategy_type: Strategy type
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of strategies
        """
        pass
    
    @abstractmethod
    async def list_by_status(
        self,
        status: StrategyStatus,
        skip: int = 0,
        limit: int = 100
    ) -> List[Strategy]:
        """
        List strategies by status.
        
        Args:
            status: Strategy status
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of strategies
        """
        pass
    
    @abstractmethod
    async def list_active_strategies(
        self,
        account_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Strategy]:
        """
        List active strategies.
        
        Args:
            account_id: Optional account UUID to filter by
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of active strategies
        """
        pass
    
    @abstractmethod
    async def update(self, strategy: Strategy) -> Strategy:
        """
        Update existing strategy.
        
        Args:
            strategy: Strategy entity with updates
            
        Returns:
            Updated strategy
        """
        pass
    
    @abstractmethod
    async def delete(self, strategy_id: UUID) -> bool:
        """
        Delete strategy by UUID.
        
        Args:
            strategy_id: Strategy UUID
            
        Returns:
            True if deleted, False if not found
        """
        pass
