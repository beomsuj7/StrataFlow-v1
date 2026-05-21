"""
Position Repository - Database operations for position data
Clean Architecture: Infrastructure layer implementing domain interfaces
"""
from typing import List, Optional
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, update, delete
from sqlalchemy.exc import IntegrityError

from shared.database.models import PositionModel, AccountModel
from shared.core.logger import get_logger
from shared.core.exceptions import DatabaseError, NotFoundError, ValidationError
from app.domain.repositories import IPositionRepository
from app.domain.entities import Position
from app.infrastructure.cache.decorators import cache_result
from app.infrastructure.cache.cache import CacheTTL

logger = get_logger(__name__)


class PositionRepository(IPositionRepository):
    """Concrete implementation of IPositionRepository"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        # Cache for UUID to ID mappings to minimize queries
        self._account_uuid_to_id_cache = {}
        self._account_id_to_uuid_cache = {}
    
    async def create(self, position: Position) -> Position:
        """Create a new position"""
        try:
            account_db_id = await self._get_account_db_id(position.account_id)
            position_model = PositionModel(
                uuid=str(position.id),
                account_id=account_db_id,
                symbol=position.symbol,
                quantity=position.quantity,
                average_price=position.average_price,
                current_price=position.current_price,
                opened_at=position.opened_at,
                closed_at=position.closed_at,
            )
            
            self.session.add(position_model)
            await self.session.flush()
            await self.session.refresh(position_model)
            
            logger.info(f"Created position: {position.symbol} qty={position.quantity}")
            return await self._model_to_entity(position_model)
            
        except IntegrityError as e:
            logger.error(f"Position creation integrity error", error=str(e))
            raise ValidationError(f"Invalid position data")
        except Exception as e:
            logger.error(f"Failed to create position", error=str(e))
            raise DatabaseError(f"Failed to create position: {str(e)}")
    
    async def get_by_id(self, position_id: UUID) -> Optional[Position]:
        """Get position by UUID"""
        try:
            stmt = select(PositionModel).where(PositionModel.uuid == str(position_id))
            result = await self.session.execute(stmt)
            position_model = result.scalar_one_or_none()
            
            if position_model:
                return await self._model_to_entity(position_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get position by ID: {position_id}", error=str(e))
            raise DatabaseError(f"Failed to get position: {str(e)}")
    
    async def get_by_account_and_symbol(
        self,
        account_id: UUID,
        symbol: str
    ) -> Optional[Position]:
        """Get open position for account and symbol"""
        try:
            account_db_id = await self._get_account_db_id(str(account_id))
            stmt = (
                select(PositionModel)
                .where(
                    and_(
                        PositionModel.account_id == account_db_id,
                        PositionModel.symbol == symbol,
                        PositionModel.closed_at.is_(None)
                    )
                )
            )
            result = await self.session.execute(stmt)
            position_model = result.scalar_one_or_none()
            
            if position_model:
                return await self._model_to_entity(position_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get position: {account_id}/{symbol}", error=str(e))
            raise DatabaseError(f"Failed to get position: {str(e)}")
    
    async def list_by_account(
        self,
        account_id: UUID,
        include_closed: bool = False,
        skip: int = 0,
        limit: int = 100
    ) -> List[Position]:
        """List positions for an account"""
        try:
            account_db_id = await self._get_account_db_id(str(account_id))
            stmt = select(PositionModel).where(PositionModel.account_id == account_db_id)
            
            if not include_closed:
                stmt = stmt.where(PositionModel.closed_at.is_(None))
            
            stmt = stmt.order_by(desc(PositionModel.opened_at)).offset(skip).limit(limit)
            result = await self.session.execute(stmt)
            position_models = result.scalars().all()
            
            return [await self._model_to_entity(model) for model in position_models]
        except Exception as e:
            logger.error(f"Failed to list positions for account: {account_id}", error=str(e))
            raise DatabaseError(f"Failed to list positions: {str(e)}")
    
    async def list_open_positions(
        self,
        account_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Position]:
        """List all open positions"""
        try:
            stmt = select(PositionModel).where(PositionModel.closed_at.is_(None))
            
            if account_id:
                account_db_id = await self._get_account_db_id(str(account_id))
                stmt = stmt.where(PositionModel.account_id == account_db_id)
            
            stmt = stmt.order_by(desc(PositionModel.opened_at)).offset(skip).limit(limit)
            result = await self.session.execute(stmt)
            position_models = result.scalars().all()
            
            return [await self._model_to_entity(model) for model in position_models]
        except Exception as e:
            logger.error("Failed to list open positions", error=str(e))
            raise DatabaseError(f"Failed to list open positions: {str(e)}")
    
    async def update(self, position: Position) -> Position:
        """Update existing position"""
        try:
            stmt = (
                update(PositionModel)
                .where(PositionModel.uuid == str(position.id))
                .values(
                    quantity=position.quantity,
                    average_price=position.average_price,
                    current_price=position.current_price,
                    closed_at=position.closed_at,
                    last_updated=position.last_updated
                )
                .returning(PositionModel)
            )
            result = await self.session.execute(stmt)
            updated_model = result.scalar_one_or_none()
            
            if not updated_model:
                raise NotFoundError(f"Position not found: {position.id}")
            
            await self.session.flush()
            
            logger.info(f"Updated position: {position.symbol} qty={position.quantity}")
            return await self._model_to_entity(updated_model)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to update position: {position.id}", error=str(e))
            raise DatabaseError(f"Failed to update position: {str(e)}")
    
    async def delete(self, position_id: UUID) -> bool:
        """Delete position by UUID"""
        try:
            stmt = delete(PositionModel).where(PositionModel.uuid == str(position_id))
            result = await self.session.execute(stmt)
            await self.session.flush()
            
            deleted = result.rowcount > 0
            if deleted:
                logger.info(f"Deleted position: {position_id}")
            return deleted
            
        except Exception as e:
            logger.error(f"Failed to delete position: {position_id}", error=str(e))
            raise DatabaseError(f"Failed to delete position: {str(e)}")
    
    async def _get_account_db_id(self, account_uuid: str) -> int:
        """Get database ID from account UUID with caching"""
        account_uuid = str(account_uuid)
        if account_uuid in self._account_uuid_to_id_cache:
            return self._account_uuid_to_id_cache[account_uuid]
        
        try:
            stmt = select(AccountModel.id).where(AccountModel.uuid == account_uuid)
            result = await self.session.execute(stmt)
            db_id = result.scalar_one_or_none()
            
            if db_id is None:
                raise NotFoundError(f"Account not found: {account_uuid}")
            
            # Cache the mapping
            self._account_uuid_to_id_cache[account_uuid] = db_id
            self._account_id_to_uuid_cache[db_id] = account_uuid
            
            return db_id
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to lookup account UUID: {account_uuid}", error=str(e))
            raise DatabaseError(f"Failed to lookup account: {str(e)}")
    
    async def _get_account_uuid(self, account_id: int) -> str:
        """Get account UUID from database ID with caching"""
        if account_id in self._account_id_to_uuid_cache:
            return self._account_id_to_uuid_cache[account_id]
        
        try:
            stmt = select(AccountModel.uuid).where(AccountModel.id == account_id)
            result = await self.session.execute(stmt)
            uuid = result.scalar_one_or_none()
            
            if uuid is None:
                logger.warning(f"Account ID not found: {account_id}")
                return str(account_id)  # Fallback
            
            # Cache the mapping
            self._account_id_to_uuid_cache[account_id] = uuid
            self._account_uuid_to_id_cache[uuid] = account_id
            
            return uuid
        except Exception as e:
            logger.error(f"Failed to lookup account ID: {account_id}", error=str(e))
            return str(account_id)  # Fallback to ID as string
    
    async def _model_to_entity(self, model: PositionModel) -> Position:
        """Convert ORM model to domain entity"""
        from uuid import UUID
        
        # Get account UUID
        account_uuid = await self._get_account_uuid(model.account_id)

        return Position(
            id=UUID(model.uuid),
            account_id=UUID(account_uuid) if isinstance(account_uuid, str) else account_uuid,
            symbol=model.symbol,
            quantity=model.quantity,
            average_price=model.average_price,
            current_price=model.current_price,
            last_updated=model.last_updated,
            opened_at=model.opened_at,
            closed_at=model.closed_at,
            strategy_name=getattr(model, 'strategy_name', None),
            notes=getattr(model, 'notes', None),
        )
