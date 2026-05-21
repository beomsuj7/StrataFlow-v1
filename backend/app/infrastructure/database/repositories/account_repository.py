"""
Account Repository - Database operations for account data
Clean Architecture: Infrastructure layer implementing domain interfaces
"""
from typing import List, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, update, delete
from sqlalchemy.exc import IntegrityError

from shared.database.models import AccountModel
from shared.core.logger import get_logger
from shared.core.exceptions import DatabaseError, NotFoundError, ValidationError
from app.domain.repositories import IAccountRepository
from app.domain.entities import Account
# cache_result removed from account lookups -- JSON round-trip with
# default=str destroys domain entities (returns str instead of Account).
# See Cycle 94 RCA.

logger = get_logger(__name__)


class AccountRepository(IAccountRepository):
    """Concrete implementation of IAccountRepository"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, account: Account) -> Account:
        """
        Create a new account.
        
        Args:
            account: Account entity to create
            
        Returns:
            Created account with generated ID
            
        Raises:
            DatabaseError: If creation fails
            ValidationError: If account data is invalid
        """
        try:
            # Convert domain entity to ORM model
            account_model = AccountModel(
                uuid=str(account.id),
                account_number=account.account_number,
                account_name=account.account_name,
                account_type=account.account_type,
                broker=account.broker,
                initial_balance=account.initial_balance,
                cash_balance=account.cash_balance,
                available_cash=account.available_cash,
                is_active=account.is_active,
                is_real_account=account.is_real_account,
                created_at=account.created_at,
                updated_at=account.updated_at,
                user_id=getattr(account, 'user_id', None)  # Add user_id if present
            )
            
            self.session.add(account_model)
            await self.session.flush()
            await self.session.refresh(account_model)
            
            logger.info(f"Created account: {account.account_number}")
            return self._model_to_entity(account_model)
            
        except IntegrityError as e:
            logger.error(f"Account already exists: {account.account_number}")
            raise ValidationError(f"Account number {account.account_number} already exists")
        except Exception as e:
            logger.error(f"Failed to create account", error=str(e))
            raise DatabaseError(f"Failed to create account: {str(e)}")
    
    async def get_by_id(self, account_id: UUID) -> Optional[Account]:
        """
        Get account by UUID (cached for 5 minutes).
        
        Args:
            account_id: Account UUID
            
        Returns:
            Account if found, None otherwise
        """
        try:
            stmt = select(AccountModel).where(AccountModel.uuid == str(account_id))
            result = await self.session.execute(stmt)
            account_model = result.scalar_one_or_none()
            
            if account_model:
                return self._model_to_entity(account_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get account by ID: {account_id}", error=str(e))
            raise DatabaseError(f"Failed to get account: {str(e)}")
    
    async def get_by_account_number(self, account_number: str) -> Optional[Account]:
        """
        Get account by account number (cached for 5 minutes).
        
        Args:
            account_number: Account number string
            
        Returns:
            Account if found, None otherwise
        """
        try:
            stmt = select(AccountModel).where(AccountModel.account_number == account_number)
            result = await self.session.execute(stmt)
            account_model = result.scalar_one_or_none()
            
            if account_model:
                return self._model_to_entity(account_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get account by number: {account_number}", error=str(e))
            raise DatabaseError(f"Failed to get account: {str(e)}")
    
    async def list_all(self, skip: int = 0, limit: int = 100) -> List[Account]:
        """
        List all accounts with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of accounts
        """
        try:
            stmt = (
                select(AccountModel)
                .order_by(desc(AccountModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            account_models = result.scalars().all()
            
            return [self._model_to_entity(model) for model in account_models]
        except Exception as e:
            logger.error("Failed to list accounts", error=str(e))
            raise DatabaseError(f"Failed to list accounts: {str(e)}")
    
    async def list_active(self, skip: int = 0, limit: int = 100) -> List[Account]:
        """
        List active accounts with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of active accounts
        """
        try:
            stmt = (
                select(AccountModel)
                .where(AccountModel.is_active == True)
                .order_by(desc(AccountModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            account_models = result.scalars().all()
            
            return [self._model_to_entity(model) for model in account_models]
        except Exception as e:
            logger.error("Failed to list active accounts", error=str(e))
            raise DatabaseError(f"Failed to list active accounts: {str(e)}")    
    async def list_by_user_id(self, user_id: str) -> List[Account]:
        """
        List accounts by user ID.
        
        Args:
            user_id: User ID string (UUID or int)
            
        Returns:
            List of accounts for user
        """
        try:
            # Try to convert user_id to integer for database query
            try:
                user_id_int = int(user_id)
            except (ValueError, TypeError):
                # If it's a UUID string, we need to look it up
                # For now, just log and return empty list
                logger.warning(f"Invalid user_id format: {user_id}")
                return []
            
            stmt = select(AccountModel).where(and_(
                AccountModel.user_id == user_id_int,
                AccountModel.is_active == True
            )).order_by(desc(AccountModel.created_at))
            
            result = await self.session.execute(stmt)
            account_models = result.scalars().all()
            
            logger.debug(f"Found {len(account_models)} accounts for user {user_id}")
            return [self._model_to_entity(model) for model in account_models]
            
        except Exception as e:
            logger.error(f"Failed to list accounts by user_id: {user_id}", error=str(e))
            raise DatabaseError(f"Failed to list accounts: {str(e)}")    
    async def update(self, account: Account) -> Account:
        """
        Update existing account.
        
        Args:
            account: Account entity with updates
            
        Returns:
            Updated account
            
        Raises:
            NotFoundError: If account not found
            DatabaseError: If update fails
        """
        try:
            stmt = (
                update(AccountModel)
                .where(AccountModel.uuid == str(account.id))
                .values(
                    account_name=account.account_name,
                    cash_balance=account.cash_balance,
                    available_cash=account.available_cash,
                    is_active=account.is_active,
                    updated_at=account.updated_at
                )
                .returning(AccountModel)
            )
            result = await self.session.execute(stmt)
            updated_model = result.scalar_one_or_none()
            
            if not updated_model:
                raise NotFoundError(f"Account not found: {account.id}")
            
            await self.session.flush()
            
            logger.info(f"Updated account: {account.account_number}")
            return self._model_to_entity(updated_model)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to update account: {account.id}", error=str(e))
            raise DatabaseError(f"Failed to update account: {str(e)}")
    
    async def delete(self, account_id: UUID) -> bool:
        """
        Delete account by UUID.
        
        Args:
            account_id: Account UUID
            
        Returns:
            True if deleted, False if not found
        """
        try:
            stmt = delete(AccountModel).where(AccountModel.uuid == str(account_id))
            result = await self.session.execute(stmt)
            await self.session.flush()
            
            deleted = result.rowcount > 0
            if deleted:
                logger.info(f"Deleted account: {account_id}")
            return deleted
            
        except Exception as e:
            logger.error(f"Failed to delete account: {account_id}", error=str(e))
            raise DatabaseError(f"Failed to delete account: {str(e)}")
    
    def _model_to_entity(self, model: AccountModel) -> Account:
        """Convert ORM model to domain entity"""
        from uuid import UUID
        
        return Account(
            id=UUID(model.uuid),
            account_number=model.account_number,
            user_id=getattr(model, "user_id", None),
            account_name=model.account_name,
            account_type=model.account_type,
            broker=model.broker,
            initial_balance=model.initial_balance,
            cash_balance=model.cash_balance,
            available_cash=model.available_cash,
            is_active=model.is_active,
            is_real_account=model.is_real_account,
            created_at=model.created_at,
            updated_at=model.updated_at
        )
