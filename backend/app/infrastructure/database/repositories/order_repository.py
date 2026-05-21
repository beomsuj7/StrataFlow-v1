"""
Order Repository - Database operations for order data
Clean Architecture: Infrastructure layer implementing domain interfaces
"""
from typing import List, Optional
from uuid import UUID
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, desc, update, delete
from sqlalchemy.exc import IntegrityError

from shared.database.models import OrderModel, AccountModel, StrategyModel
from shared.core.logger import get_logger
from shared.core.exceptions import DatabaseError, NotFoundError, ValidationError
from app.domain.repositories import IOrderRepository
from app.domain.entities import Order, OrderStatus, OrderType, OrderSide
from app.infrastructure.cache.decorators import cache_result
from app.infrastructure.cache.cache import CacheTTL
from app.infrastructure.database.mappers.enum_mappers import order_status_to_db

logger = get_logger(__name__)


class OrderRepository(IOrderRepository):
    """Concrete implementation of IOrderRepository"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        # Cache for UUID to ID mappings to minimize queries
        self._account_uuid_to_id_cache = {}
        self._account_id_to_uuid_cache = {}
        self._strategy_uuid_to_id_cache = {}
        self._strategy_id_to_uuid_cache = {}
    
    async def create(self, order: Order) -> Order:
        """Create a new order in the database"""
        try:
            # Convert domain entity to ORM model
            order_model = OrderModel(
                uuid=str(order.id),
                account_id=await self._get_account_db_id(order.account_id),
                strategy_id=await self._get_strategy_db_id(order.strategy_id) if order.strategy_id else None,
                symbol=order.symbol,
                order_side=order.side.value,
                order_type=order.order_type.value,
                quantity=order.quantity,
                filled_quantity=order.filled_quantity,
                price=order.price,
                stop_price=order.stop_price,
                stop_loss=getattr(order, "stop_loss", None),
                take_profit=getattr(order, "take_profit", None),
                status=order_status_to_db(order.status).value,
                external_order_id=order.broker_order_id,
                order_branch=order.order_branch,
                submitted_at=order.submitted_at,
                filled_at=order.filled_at,
                cancelled_at=order.cancelled_at,
                average_fill_price=order.average_fill_price,
                error_message=order.rejection_reason,
                created_at=order.created_at,
                updated_at=order.updated_at
            )
            
            self.session.add(order_model)
            await self.session.flush()
            await self.session.refresh(order_model)
            
            logger.info(f"Created order: {order.symbol} {order.side.value} {order.quantity}")
            return await self._model_to_entity(order_model)
            
        except IntegrityError as e:
            logger.error("Order creation integrity error", error=str(e))
            raise ValidationError("Invalid order data")
        except Exception as e:
            logger.error("Failed to create order", error=str(e))
            raise DatabaseError(f"Failed to create order: {str(e)}")
    
    async def get_by_id(self, order_id: UUID) -> Optional[Order]:
        """Get order by UUID"""
        try:
            stmt = select(OrderModel).where(OrderModel.uuid == str(order_id))
            result = await self.session.execute(stmt)
            order_model = result.scalar_one_or_none()
            
            if order_model:
                return await self._model_to_entity(order_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get order by ID: {order_id}", error=str(e))
            raise DatabaseError(f"Failed to get order: {str(e)}")
    
    async def get_by_external_id(self, external_order_id: str) -> Optional[Order]:
        """Get order by external broker order ID"""
        try:
            stmt = select(OrderModel).where(OrderModel.external_order_id == external_order_id)
            result = await self.session.execute(stmt)
            order_model = result.scalar_one_or_none()
            
            if order_model:
                return await self._model_to_entity(order_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get order by external ID: {external_order_id}", error=str(e))
            raise DatabaseError(f"Failed to get order: {str(e)}")
    
    async def list_by_account(
        self,
        account_id: UUID,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """List orders for an account"""
        try:
            account_db_id = await self._get_account_db_id(str(account_id))
            stmt = (
                select(OrderModel)
                .where(OrderModel.account_id == account_db_id)
                .order_by(desc(OrderModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            order_models = result.scalars().all()
            
            return [await self._model_to_entity(model) for model in order_models]
        except Exception as e:
            logger.error(f"Failed to list orders for account: {account_id}", error=str(e))
            raise DatabaseError(f"Failed to list orders: {str(e)}")
    
    async def list_by_symbol(
        self,
        symbol: str,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """List orders for a symbol"""
        try:
            stmt = (
                select(OrderModel)
                .where(OrderModel.symbol == symbol)
                .order_by(desc(OrderModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            order_models = result.scalars().all()
            
            return [await self._model_to_entity(model) for model in order_models]
        except Exception as e:
            logger.error(f"Failed to list orders for symbol: {symbol}", error=str(e))
            raise DatabaseError(f"Failed to list orders: {str(e)}")
    
    async def list_by_status(
        self,
        status: OrderStatus,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """List orders by status"""
        try:
            stmt = (
                select(OrderModel)
                .where(OrderModel.status == status.value)
                .order_by(desc(OrderModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            order_models = result.scalars().all()
            
            return [await self._model_to_entity(model) for model in order_models]
        except Exception as e:
            logger.error(f"Failed to list orders by status: {status}", error=str(e))
            raise DatabaseError(f"Failed to list orders: {str(e)}")
    
    async def list_open_orders(
        self,
        account_id: Optional[UUID] = None,
        skip: int = 0,
        limit: int = 100
    ) -> List[Order]:
        """List all open orders (submitted, accepted, partially filled)"""
        try:
            open_statuses = [
                OrderStatus.SUBMITTED.value,
                OrderStatus.ACCEPTED.value,
                OrderStatus.PARTIALLY_FILLED.value
            ]
            
            stmt = select(OrderModel).where(OrderModel.status.in_(open_statuses))
            
            if account_id:
                account_db_id = await self._get_account_db_id(str(account_id))
                stmt = stmt.where(OrderModel.account_id == account_db_id)
            
            stmt = stmt.order_by(desc(OrderModel.created_at)).offset(skip).limit(limit)
            result = await self.session.execute(stmt)
            order_models = result.scalars().all()
            
            return [await self._model_to_entity(model) for model in order_models]
        except Exception as e:
            logger.error("Failed to list open orders", error=str(e))
            raise DatabaseError(f"Failed to list open orders: {str(e)}")
    
    async def update(self, order: Order) -> Order:
        """Update existing order"""
        try:
            stmt = (
                update(OrderModel)
                .where(OrderModel.uuid == str(order.id))
                .values(
                    status=order_status_to_db(order.status).value,
                    filled_quantity=order.filled_quantity,
                    average_fill_price=order.average_fill_price,
                    quantity=order.quantity,
                    price=order.price,
                    order_type=order.order_type.value if hasattr(order.order_type, 'value') else str(order.order_type),
                    filled_at=order.filled_at,
                    cancelled_at=order.cancelled_at,
                    error_message=order.rejection_reason,
                    updated_at=order.updated_at
                )
                .returning(OrderModel)
            )
            result = await self.session.execute(stmt)
            updated_model = result.scalar_one_or_none()
            
            if not updated_model:
                raise NotFoundError(f"Order not found: {order.id}")
            
            await self.session.flush()
            
            logger.info(f"Updated order: {order.id} -> {order.status.value}")
            return await self._model_to_entity(updated_model)
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to update order: {order.id}", error=str(e))
            raise DatabaseError(f"Failed to update order: {str(e)}")
    
    async def delete(self, order_id: UUID) -> bool:
        """Delete order by UUID"""
        try:
            stmt = delete(OrderModel).where(OrderModel.uuid == str(order_id))
            result = await self.session.execute(stmt)
            await self.session.flush()
            
            deleted = result.rowcount > 0
            if deleted:
                logger.info(f"Deleted order: {order_id}")
            return deleted
            
        except Exception as e:
            logger.error(f"Failed to delete order: {order_id}", error=str(e))
            raise DatabaseError(f"Failed to delete order: {str(e)}")
    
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
    
    async def _get_strategy_db_id(self, strategy_uuid: str) -> Optional[int]:
        """Get database ID from strategy UUID with caching"""
        if not strategy_uuid:
            return None
        
        if strategy_uuid in self._strategy_uuid_to_id_cache:
            return self._strategy_uuid_to_id_cache[strategy_uuid]
        
        try:
            stmt = select(StrategyModel.id).where(StrategyModel.uuid == strategy_uuid)
            result = await self.session.execute(stmt)
            db_id = result.scalar_one_or_none()
            
            if db_id is None:
                logger.warning(f"Strategy not found: {strategy_uuid}")
                return None
            
            # Cache the mapping
            self._strategy_uuid_to_id_cache[strategy_uuid] = db_id
            self._strategy_id_to_uuid_cache[db_id] = strategy_uuid
            
            return db_id
        except Exception as e:
            logger.error(f"Failed to lookup strategy UUID: {strategy_uuid}", error=str(e))
            return None
    
    async def _get_strategy_uuid(self, strategy_id: int) -> Optional[str]:
        """Get strategy UUID from database ID with caching"""
        if not strategy_id:
            return None
        
        if strategy_id in self._strategy_id_to_uuid_cache:
            return self._strategy_id_to_uuid_cache[strategy_id]
        
        try:
            stmt = select(StrategyModel.uuid).where(StrategyModel.id == strategy_id)
            result = await self.session.execute(stmt)
            uuid = result.scalar_one_or_none()
            
            if uuid is None:
                logger.warning(f"Strategy ID not found: {strategy_id}")
                return None
            
            # Cache the mapping
            self._strategy_id_to_uuid_cache[strategy_id] = uuid
            self._strategy_uuid_to_id_cache[uuid] = strategy_id
            
            return uuid
        except Exception as e:
            logger.error(f"Failed to lookup strategy ID: {strategy_id}", error=str(e))
            return None
    
    async def _model_to_entity(self, model: OrderModel) -> Order:
        """Convert ORM model to domain entity"""
        from uuid import UUID
        from shared.database.models.enums import OrderStatusDB, OrderSideDB, OrderTypeDB
        from app.infrastructure.database.mappers.enum_mappers import (
            order_status_from_db,
            order_side_from_db,
            order_type_from_db,
        )
        
        # Get account and strategy UUIDs
        account_uuid = await self._get_account_uuid(model.account_id)
        strategy_uuid = await self._get_strategy_uuid(model.strategy_id) if model.strategy_id else None
        
        return Order(
            id=UUID(model.uuid),
            account_id=account_uuid,
            strategy_id=strategy_uuid,
            symbol=model.symbol,
            side=order_side_from_db(OrderSideDB(model.order_side)),
            order_type=order_type_from_db(OrderTypeDB(model.order_type)),
            quantity=model.quantity,
            filled_quantity=model.filled_quantity,
            price=model.price,
            stop_price=model.stop_price,
            stop_loss=getattr(model, "stop_loss", None),
            take_profit=getattr(model, "take_profit", None),
            status=order_status_from_db(OrderStatusDB(model.status)),
            broker_order_id=model.external_order_id,
            order_branch=model.order_branch,
            submitted_at=model.submitted_at,
            filled_at=model.filled_at,
            cancelled_at=model.cancelled_at,
            average_fill_price=model.average_fill_price,
            rejection_reason=model.error_message,
            created_at=model.created_at,
            updated_at=model.updated_at
        )
