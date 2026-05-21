"""
Strategy Repository - Database operations for strategy data
Clean Architecture: Infrastructure layer implementing domain interfaces
"""
import json
from typing import List, Optional
from uuid import UUID
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, update, delete
from sqlalchemy.exc import IntegrityError

from shared.database.models import StrategyModel, StrategyStatusDB, StrategyTypeDB
from shared.core.logger import get_logger
from shared.core.exceptions import DatabaseError, NotFoundError, ValidationError
from app.domain.repositories import IStrategyRepository
from app.domain.entities import Strategy, StrategyStatus, StrategyType, StrategyParameter, StrategyPerformance

logger = get_logger(__name__)


class StrategyRepository(IStrategyRepository):
    """Concrete implementation of IStrategyRepository"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, strategy: Strategy, account_id: Optional[int] = None) -> Strategy:
        """
        Create a new strategy.
        
        Args:
            strategy: Strategy entity to create
            account_id: Database account ID to associate the strategy with
            
        Returns:
            Created strategy with generated ID
            
        Raises:
            DatabaseError: If creation fails
            ValidationError: If strategy data is invalid
        """
        try:
            # Serialize parameters and target symbols
            parameters_json = json.dumps([
                {
                    "name": p.name,
                    "value": p.value,
                    "data_type": p.data_type,
                    "description": p.description,
                    "min_value": p.min_value,
                    "max_value": p.max_value
                }
                for p in strategy.parameters
            ])
            
            target_symbols_json = json.dumps(strategy.target_symbols)
            tags_json = json.dumps(strategy.tags)
            
            # Convert domain entity to ORM model
            strategy_model = StrategyModel(
                uuid=str(strategy.id),
                account_id=account_id,  # Required: passed from caller
                name=strategy.name,
                description=strategy.description,
                strategy_type=StrategyTypeDB[strategy.strategy_type.value],
                parameters=json.loads(parameters_json),
                symbols=strategy.target_symbols,
                risk_management={
                    "max_position_size": float(strategy.max_position_size) if strategy.max_position_size else None,
                    "max_daily_loss": float(strategy.max_daily_loss) if strategy.max_daily_loss else None,
                    "max_drawdown_limit": float(strategy.max_drawdown_limit) if strategy.max_drawdown_limit else None,
                    "position_sizing_method": strategy.position_sizing_method,
                },
                status=StrategyStatusDB[strategy.status.value],
                is_enabled=strategy.is_enabled,
                is_paper_trading=getattr(strategy, 'is_paper_trading', True),
                total_trades=strategy.performance.total_trades,
                winning_trades=strategy.performance.winning_trades,
                losing_trades=strategy.performance.losing_trades,
                total_pnl=strategy.performance.total_pnl,
                win_rate=strategy.performance.win_rate,
                sharpe_ratio=strategy.performance.sharpe_ratio,
                max_drawdown=strategy.performance.max_drawdown,
                last_run_at=strategy.last_executed,
                created_at=strategy.created_at,
                updated_at=strategy.updated_at,
            )
            
            self.session.add(strategy_model)
            await self.session.flush()
            await self.session.refresh(strategy_model)
            
            logger.info(f"Created strategy: {strategy.name}")
            return self._model_to_entity(strategy_model)
            
        except IntegrityError as e:
            logger.error(f"Strategy creation failed - integrity error: {strategy.name}")
            raise ValidationError(f"Strategy {strategy.name} creation failed")
        except Exception as e:
            logger.error("Failed to create strategy", error=str(e))
            raise DatabaseError(f"Failed to create strategy: {str(e)}")
    
    async def get_by_id(self, strategy_id: UUID) -> Optional[Strategy]:
        """
        Get strategy by UUID.
        
        Args:
            strategy_id: Strategy UUID
            
        Returns:
            Strategy if found, None otherwise
        """
        try:
            stmt = select(StrategyModel).where(StrategyModel.uuid == str(strategy_id))
            result = await self.session.execute(stmt)
            strategy_model = result.scalar_one_or_none()
            
            if strategy_model:
                return self._model_to_entity(strategy_model)
            return None
        except Exception as e:
            logger.error(f"Failed to get strategy by ID: {strategy_id}", error=str(e))
            raise DatabaseError(f"Failed to get strategy: {str(e)}")
    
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
        try:
            # Note: Would need to convert account UUID to DB ID
            # For now, return empty list or all strategies
            logger.warning("list_by_account needs proper account UUID to ID mapping")
            stmt = (
                select(StrategyModel)
                .order_by(desc(StrategyModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            strategy_models = result.scalars().all()
            
            return [self._model_to_entity(model) for model in strategy_models]
        except Exception as e:
            logger.error("Failed to list strategies by account", error=str(e))
            raise DatabaseError(f"Failed to list strategies: {str(e)}")
    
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
        try:
            stmt = (
                select(StrategyModel)
                .where(StrategyModel.status == StrategyStatusDB[status.value])
                .order_by(desc(StrategyModel.created_at))
                .offset(skip)
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            strategy_models = result.scalars().all()
            
            return [self._model_to_entity(model) for model in strategy_models]
        except Exception as e:
            logger.error("Failed to list strategies by status", error=str(e))
            raise DatabaseError(f"Failed to list strategies: {str(e)}")
    
    async def update(self, strategy: Strategy) -> Strategy:
        """
        Update existing strategy.
        
        Args:
            strategy: Strategy entity with updates
            
        Returns:
            Updated strategy
            
        Raises:
            NotFoundError: If strategy not found
            DatabaseError: If update fails
        """
        try:
            # Serialize complex fields
            parameters_json = json.dumps([
                {
                    "name": p.name,
                    "value": p.value,
                    "data_type": p.data_type,
                    "description": p.description,
                    "min_value": p.min_value,
                    "max_value": p.max_value
                }
                for p in strategy.parameters
            ])
            target_symbols_json = json.dumps(strategy.target_symbols)
            tags_json = json.dumps(strategy.tags)
            
            stmt = (
                update(StrategyModel)
                .where(StrategyModel.uuid == str(strategy.id))
                .values(
                    name=strategy.name,
                    description=strategy.description,
                    strategy_type=StrategyTypeDB[strategy.strategy_type.value],
                    parameters=json.loads(parameters_json),
                    symbols=strategy.target_symbols,
                    risk_management={
                        "max_position_size": float(strategy.max_position_size) if strategy.max_position_size else None,
                        "max_daily_loss": float(strategy.max_daily_loss) if strategy.max_daily_loss else None,
                        "max_drawdown_limit": float(strategy.max_drawdown_limit) if strategy.max_drawdown_limit else None,
                        "position_sizing_method": strategy.position_sizing_method,
                    },
                    status=StrategyStatusDB[strategy.status.value],
                    is_enabled=strategy.is_enabled,
                    is_paper_trading=getattr(strategy, 'is_paper_trading', True),
                    total_trades=strategy.performance.total_trades,
                    winning_trades=strategy.performance.winning_trades,
                    losing_trades=strategy.performance.losing_trades,
                    total_pnl=strategy.performance.total_pnl,
                    win_rate=strategy.performance.win_rate,
                    sharpe_ratio=strategy.performance.sharpe_ratio,
                    max_drawdown=strategy.performance.max_drawdown,
                    last_run_at=strategy.last_executed,
                )
                .execution_options(synchronize_session="fetch")
            )
            
            result = await self.session.execute(stmt)
            
            if result.rowcount == 0:
                raise NotFoundError(f"Strategy not found: {strategy.id}")
            
            await self.session.flush()
            
            # Fetch updated strategy
            updated_strategy = await self.get_by_id(strategy.id)
            logger.info(f"Updated strategy: {strategy.name}")
            return updated_strategy
            
        except NotFoundError:
            raise
        except Exception as e:
            logger.error("Failed to update strategy", error=str(e))
            raise DatabaseError(f"Failed to update strategy: {str(e)}")
    
    async def delete(self, strategy_id: UUID) -> bool:
        """
        Delete strategy by UUID.
        
        Args:
            strategy_id: Strategy UUID
            
        Returns:
            True if deleted, False if not found
        """
        try:
            stmt = delete(StrategyModel).where(StrategyModel.uuid == str(strategy_id))
            result = await self.session.execute(stmt)
            await self.session.flush()
            
            deleted = result.rowcount > 0
            if deleted:
                logger.info(f"Deleted strategy: {strategy_id}")
            return deleted
            
        except Exception as e:
            logger.error(f"Failed to delete strategy: {strategy_id}", error=str(e))
            raise DatabaseError(f"Failed to delete strategy: {str(e)}")
    
    async def get_by_name(self, name: str) -> Optional[Strategy]:
        """
        Get strategy by name.
        
        Args:
            name: Strategy name
            
        Returns:
            Strategy if found, None otherwise
        """
        try:
            stmt = select(StrategyModel).where(StrategyModel.name == name)
            result = await self.session.execute(stmt)
            model = result.scalar_one_or_none()
            
            if model:
                return self._model_to_entity(model)
            return None
            
        except Exception as e:
            logger.error(f"Failed to get strategy by name: {name}", error=str(e))
            raise DatabaseError(f"Failed to get strategy by name: {str(e)}")
    
    async def list_by_type(
        self,
        strategy_type,
        skip: int = 0,
        limit: int = 100
    ) -> List[Strategy]:
        """
        List strategies by type.
        
        Args:
            strategy_type: Strategy type to filter by
            skip: Number of records to skip
            limit: Maximum number of records
            
        Returns:
            List of matching strategies
        """
        try:
            # Convert domain type to DB type
            db_type = StrategyTypeDB[strategy_type.value] if hasattr(strategy_type, 'value') else strategy_type
            
            stmt = (
                select(StrategyModel)
                .where(StrategyModel.strategy_type == db_type)
                .offset(skip)
                .limit(limit)
                .order_by(desc(StrategyModel.created_at))
            )
            result = await self.session.execute(stmt)
            models = result.scalars().all()
            
            return [self._model_to_entity(m) for m in models]
            
        except Exception as e:
            logger.error(f"Failed to list strategies by type", error=str(e))
            raise DatabaseError(f"Failed to list strategies by type: {str(e)}")
    
    async def list_active_strategies(self) -> List[Strategy]:
        """
        List all active strategies.
        
        Returns:
            List of active strategies
        """
        try:
            stmt = (
                select(StrategyModel)
                .where(
                    and_(
                        StrategyModel.status == StrategyStatusDB.ACTIVE,
                        StrategyModel.is_enabled == True
                    )
                )
                .order_by(desc(StrategyModel.created_at))
            )
            result = await self.session.execute(stmt)
            models = result.scalars().all()
            
            return [self._model_to_entity(m) for m in models]
            
        except Exception as e:
            logger.error(f"Failed to list active strategies", error=str(e))
            raise DatabaseError(f"Failed to list active strategies: {str(e)}")
    
    def _model_to_entity(self, model: StrategyModel) -> Strategy:
        """Convert ORM model to domain entity"""
        # Deserialize JSON fields
        parameters = []
        if model.parameters:
            params_data = model.parameters if isinstance(model.parameters, list) else []
            parameters = [
                StrategyParameter(
                    name=p["name"],
                    value=p["value"],
                    data_type=p["data_type"],
                    description=p.get("description"),
                    min_value=p.get("min_value"),
                    max_value=p.get("max_value")
                )
                for p in params_data
            ]
        
        target_symbols = model.symbols if model.symbols else []
        risk_mgmt = model.risk_management or {}
        
        # Create performance object
        performance = StrategyPerformance(
            total_trades=model.total_trades or 0,
            winning_trades=model.winning_trades or 0,
            losing_trades=model.losing_trades or 0,
            total_pnl=model.total_pnl or Decimal("0"),
            win_rate=model.win_rate or Decimal("0"),
            sharpe_ratio=model.sharpe_ratio,
            max_drawdown=model.max_drawdown or Decimal("0"),
            last_calculated=model.updated_at
        )
        
        return Strategy(
            id=UUID(model.uuid),
            name=model.name,
            description=model.description,
            strategy_type=StrategyType[model.strategy_type],
            parameters=parameters,
            target_symbols=target_symbols,
            max_position_size=risk_mgmt.get("max_position_size"),
            max_daily_loss=risk_mgmt.get("max_daily_loss"),
            max_drawdown_limit=risk_mgmt.get("max_drawdown_limit"),
            position_sizing_method=risk_mgmt.get("position_sizing_method"),
            status=StrategyStatus[model.status],
            is_enabled=model.is_enabled,
            performance=performance,
            created_at=model.created_at,
            updated_at=model.updated_at,
            last_executed=model.last_run_at,
        )
