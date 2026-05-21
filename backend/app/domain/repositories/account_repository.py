"""
Account Repository Interface

Defines the contract for account persistence.
Domain layer - no infrastructure dependencies.
"""
from abc import ABC, abstractmethod
from typing import List, Optional
from uuid import UUID

from ..entities import Account


class IAccountRepository(ABC):
    """Interface for account persistence operations"""
    
    @abstractmethod
    async def create(self, account: Account) -> Account:
        """
        Create a new account.
        
        Args:
            account: Account entity to create
            
        Returns:
            Created account with generated ID
        """
        pass
    
    @abstractmethod
    async def get_by_id(self, account_id: UUID) -> Optional[Account]:
        """
        Get account by UUID.
        
        Args:
            account_id: Account UUID
            
        Returns:
            Account if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def get_by_account_number(self, account_number: str) -> Optional[Account]:
        """
        Get account by account number.
        
        Args:
            account_number: Account number string
            
        Returns:
            Account if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def list_all(self, skip: int = 0, limit: int = 100) -> List[Account]:
        """
        List all accounts with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of accounts
        """
        pass
    
    @abstractmethod
    async def list_active(self, skip: int = 0, limit: int = 100) -> List[Account]:
        """
        List active accounts with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of active accounts
        """
        pass
    
    @abstractmethod
    async def update(self, account: Account) -> Account:
        """
        Update existing account.
        
        Args:
            account: Account entity with updates
            
        Returns:
            Updated account
        """
        pass
    
    @abstractmethod
    async def delete(self, account_id: UUID) -> bool:
        """
        Delete account by UUID.
        
        Args:
            account_id: Account UUID
            
        Returns:
            True if deleted, False if not found
        """
        pass
