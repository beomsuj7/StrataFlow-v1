"""
User Repository - Database operations for user data
Clean Architecture: Infrastructure layer implementing domain interfaces
"""
import json
from typing import List, Optional
from uuid import UUID, uuid4
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, update, delete
from sqlalchemy.exc import IntegrityError

from shared.database.models import UserModel
from shared.core.logger import get_logger
from shared.core.exceptions import DatabaseError, NotFoundError, ValidationError
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class User:
    """User domain entity (simplified for auth)"""
    def __init__(
        self,
        id: UUID,
        username: str,
        email: str,
        hashed_password: str,
        full_name: Optional[str] = None,
        is_active: bool = True,
        is_superuser: bool = False,
        scopes: Optional[List[str]] = None,
        created_at: Optional[datetime] = None,
        updated_at: Optional[datetime] = None,
        last_login: Optional[datetime] = None
    ):
        self.id = id
        self.username = username
        self.email = email
        self.hashed_password = hashed_password
        self.full_name = full_name
        self.is_active = is_active
        self.is_superuser = is_superuser
        self.scopes = scopes or []
        self.created_at = created_at or _now_kst()
        self.updated_at = updated_at or _now_kst()
        self.last_login = last_login


class IUserRepository:
    """Interface for User repository"""
    async def create(self, user: User) -> User:
        raise NotImplementedError
    
    async def get_by_id(self, user_id: UUID) -> Optional[User]:
        raise NotImplementedError
    
    async def get_by_username(self, username: str) -> Optional[User]:
        raise NotImplementedError
    
    async def list_all(self, skip: int = 0, limit: int = 100) -> List[User]:
        raise NotImplementedError
    
    async def update(self, user: User) -> User:
        raise NotImplementedError
    
    async def update_last_login(self, user_id: UUID) -> None:
        raise NotImplementedError
    
    async def delete(self, user_id: UUID) -> bool:
        raise NotImplementedError


class UserRepository(IUserRepository):
    """Concrete implementation of IUserRepository"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, user: User) -> User:
        """
        Create a new user.
        
        Args:
            user: User entity to create
            
        Returns:
            Created user with generated ID
            
        Raises:
            DatabaseError: If creation fails
            ValidationError: If user data is invalid
        """
        try:
            # Convert domain entity to ORM model
            user_model = UserModel(
                uuid=str(user.id),
                username=user.username,
                email=user.email,
                hashed_password=user.hashed_password,
                full_name=user.full_name,
                is_active=user.is_active,
                is_superuser=user.is_superuser,
                scopes=json.dumps(user.scopes),
                created_at=user.created_at,
                updated_at=user.updated_at,
                last_login=user.last_login
            )
            
            self.session.add(user_model)
            await self.session.flush()
            await self.session.refresh(user_model)
            
            logger.info(f"Created user: {user.username}")
            return self._model_to_entity(user_model)
            
        except IntegrityError as e:
            logger.error(f"User already exists: {user.username}")
            raise ValidationError(f"User {user.username} already exists")
        except Exception as e:
            logger.error(f"Failed to create user", error=str(e))
            raise DatabaseError(f"Failed to create user: {str(e)}")
    
    async def get_by_id(self, user_id: UUID) -> Optional[User]:
        """
        Get user by UUID.
        
        Args:
            user_id: User UUID
            
        Returns:
            User if found, None otherwise
        """
        try:
            stmt = select(UserModel).where(UserModel.uuid == str(user_id))
            result = await self.session.execute(stmt)
            user_model = result.scalar_one_or_none()
            
            if user_model:
                return self._model_to_entity(user_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get user by ID: {user_id}", error=str(e))
            raise DatabaseError(f"Failed to get user: {str(e)}")
    
    async def get_by_username(self, username: str) -> Optional[User]:
        """
        Get user by username.
        
        Args:
            username: Username
            
        Returns:
            User if found, None otherwise
        """
        try:
            stmt = select(UserModel).where(UserModel.username == username)
            result = await self.session.execute(stmt)
            user_model = result.scalar_one_or_none()
            
            if user_model:
                return self._model_to_entity(user_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get user by username: {username}", error=str(e))
            raise DatabaseError(f"Failed to get user: {str(e)}")
    
    async def list_all(self, skip: int = 0, limit: int = 100) -> List[User]:
        """
        Get all users with pagination.
        
        Args:
            skip: Number of records to skip
            limit: Maximum number of records to return
            
        Returns:
            List of users
        """
        try:
            stmt = (
                select(UserModel)
                .order_by(desc(UserModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            user_models = result.scalars().all()
            
            return [self._model_to_entity(model) for model in user_models]
        except Exception as e:
            logger.error(f"Failed to list users", error=str(e))
            raise DatabaseError(f"Failed to list users: {str(e)}")
    
    async def update(self, user: User) -> User:
        """
        Update existing user.
        
        Args:
            user: User entity with updated data
            
        Returns:
            Updated user
            
        Raises:
            NotFoundError: If user not found
            DatabaseError: If update fails
        """
        try:
            stmt = (
                update(UserModel)
                .where(UserModel.uuid == str(user.id))
                .values(
                    username=user.username,
                    email=user.email,
                    hashed_password=user.hashed_password,
                    full_name=user.full_name,
                    is_active=user.is_active,
                    is_superuser=user.is_superuser,
                    scopes=json.dumps(user.scopes),
                    updated_at=_now_kst()
                )
                .execution_options(synchronize_session="fetch")
            )
            
            result = await self.session.execute(stmt)
            
            if result.rowcount == 0:
                raise NotFoundError(f"User not found: {user.id}")
            
            await self.session.flush()
            
            # Fetch updated user
            updated_user = await self.get_by_id(user.id)
            logger.info(f"Updated user: {user.username}")
            return updated_user
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to update user", error=str(e))
            raise DatabaseError(f"Failed to update user: {str(e)}")
    
    async def update_last_login(self, user_id: UUID) -> None:
        """
        Update user's last login timestamp.
        
        Args:
            user_id: User UUID
        """
        try:
            stmt = (
                update(UserModel)
                .where(UserModel.uuid == str(user_id))
                .values(last_login=_now_kst())
                .execution_options(synchronize_session="fetch")
            )
            
            await self.session.execute(stmt)
            await self.session.flush()
            
            logger.debug(f"Updated last login for user: {user_id}")
            
        except Exception as e:
            logger.error(f"Failed to update last login", error=str(e))
            # Don't raise - this is non-critical
    
    async def delete(self, user_id: UUID) -> bool:
        """
        Delete user by ID.
        
        Args:
            user_id: User UUID
            
        Returns:
            True if deleted, False if not found
        """
        try:
            stmt = delete(UserModel).where(UserModel.uuid == str(user_id))
            result = await self.session.execute(stmt)
            await self.session.flush()
            
            if result.rowcount > 0:
                logger.info(f"Deleted user: {user_id}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete user", error=str(e))
            raise DatabaseError(f"Failed to delete user: {str(e)}")
    
    def _model_to_entity(self, model: UserModel) -> User:
        """Convert ORM model to domain entity"""
        return User(
            id=UUID(model.uuid),
            username=model.username,
            email=model.email,
            hashed_password=model.hashed_password,
            full_name=model.full_name,
            is_active=model.is_active,
            is_superuser=model.is_superuser,
            scopes=json.loads(model.scopes) if model.scopes else [],
            created_at=model.created_at,
            updated_at=model.updated_at,
            last_login=model.last_login
        )
