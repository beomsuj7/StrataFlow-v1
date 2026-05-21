"""
Stock Repository - Database operations for stock data
Clean Architecture: Infrastructure layer implementing domain interfaces
"""
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from decimal import Decimal
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_, desc, text

from shared.database.models import (
    StockModel,
    MarketDataModel as StockPrice,  # Alias for clarity
    StockTypeDB,
    MarketStatusDB
)
from shared.core.logger import get_logger
from shared.core.exceptions import DatabaseError, NotFoundError
from app.infrastructure.cache.decorators import cache_result
from app.infrastructure.cache.cache import CacheTTL
from app.domain.repositories import IStockRepository
from app.domain.entities.stock import Stock
from app.infrastructure.database.mappers.stock_mapper import (
    stock_entity_to_model,
    stock_model_to_entity,
)

logger = get_logger(__name__)


class StockRepository(IStockRepository):
    """Repository for Stock domain entity persistence"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def create(self, stock) -> Stock:
        """Create a new stock record.
        
        Accepts a Stock domain entity or dict, persists to DB,
        and returns the created Stock domain entity.
        """
        try:
            if isinstance(stock, dict):
                model = StockModel(**stock)
            elif isinstance(stock, Stock):
                model = stock_entity_to_model(stock)
            else:
                model = stock
            self.session.add(model)
            await self.session.flush()
            await self.session.refresh(model)
            return stock_model_to_entity(model)
        except Exception as e:
            logger.error(f"Failed to create stock", error=str(e))
            raise DatabaseError(f"Failed to create stock: {str(e)}")
    
    async def get_by_id(self, stock_id) -> Optional[StockModel]:
        """Get stock by ID"""
        try:
            stmt = select(StockModel).where(StockModel.id == stock_id)
            result = await self.session.execute(stmt)
            return result.scalar_one_or_none()
        except Exception as e:
            logger.error(f"Failed to get stock by id: {stock_id}", error=str(e))
            raise DatabaseError(f"Failed to get stock: {str(e)}")
    
    async def list_all(self, skip: int = 0, limit: int = 100) -> List[StockModel]:
        """List all stocks with pagination"""
        try:
            stmt = select(StockModel).offset(skip).limit(limit).order_by(StockModel.symbol)
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to list stocks", error=str(e))
            raise DatabaseError(f"Failed to list stocks: {str(e)}")
    
    async def list_by_market(self, market: str, skip: int = 0, limit: int = 100) -> List[StockModel]:
        """List stocks by market (KOSPI, KOSDAQ, etc.)"""
        try:
            stmt = (
                select(StockModel)
                .where(StockModel.market == market)
                .offset(skip).limit(limit)
                .order_by(StockModel.symbol)
            )
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to list stocks by market: {market}", error=str(e))
            raise DatabaseError(f"Failed to list stocks by market: {str(e)}")
    
    async def list_tradable(self, skip: int = 0, limit: int = 100) -> List[StockModel]:
        """List tradable stocks"""
        try:
            stmt = (
                select(StockModel)
                .where(StockModel.is_tradable == True)
                .offset(skip).limit(limit)
                .order_by(StockModel.symbol)
            )
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to list tradable stocks", error=str(e))
            raise DatabaseError(f"Failed to list tradable stocks: {str(e)}")
    
    async def search_by_name(self, name_query: str, limit: int = 20) -> List[StockModel]:
        """Search stocks by name (delegates to search_stocks)"""
        return await self.search_stocks(name_query, limit)
    
    async def update(self, stock) -> StockModel:
        """Update a stock record"""
        try:
            if isinstance(stock, StockModel):
                merged = await self.session.merge(stock)
                await self.session.flush()
                return merged
            raise ValueError("Expected StockModel instance")
        except Exception as e:
            logger.error(f"Failed to update stock", error=str(e))
            raise DatabaseError(f"Failed to update stock: {str(e)}")
    
    async def delete(self, stock_id) -> bool:
        """Delete stock by ID"""
        try:
            from sqlalchemy import delete as sa_delete
            stmt = sa_delete(StockModel).where(StockModel.id == stock_id)
            result = await self.session.execute(stmt)
            await self.session.flush()
            return result.rowcount > 0
        except Exception as e:
            logger.error(f"Failed to delete stock: {stock_id}", error=str(e))
            raise DatabaseError(f"Failed to delete stock: {str(e)}")
    
    @cache_result("stock:by_symbol", ttl=CacheTTL.FAST)
    async def get_by_symbol(self, symbol: str) -> Optional[Dict[str, Any]]:
        """Get stock by symbol (cached for 30s)"""
        try:
            stmt = select(StockModel).where(StockModel.symbol == symbol)
            result = await self.session.execute(stmt)
            stock = result.scalar_one_or_none()
            
            # Convert to dict for caching (SQLAlchemy models aren't JSON serializable)
            if stock:
                return self._stock_to_dict(stock)
            return None
        except Exception as e:
            logger.error(f"Failed to get stock by symbol: {symbol}", error=str(e))
            raise DatabaseError(f"Failed to get stock: {str(e)}")
    
    async def get_multiple_by_symbols(self, symbols: List[str]) -> List[StockModel]:
        """Get multiple stocks by symbols"""
        try:
            stmt = select(StockModel).where(StockModel.symbol.in_(symbols))
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to get stocks by symbols", error=str(e))
            raise DatabaseError(f"Failed to get stocks: {str(e)}")
    
    async def search_stocks(
        self,
        query: str,
        limit: int = 10
    ) -> List[StockModel]:
        """
        Search stocks by symbol or name
        """
        try:
            search_pattern = f"%{query}%"
            stmt = (
                select(StockModel)
                .where(
                    or_(
                        StockModel.symbol.ilike(search_pattern),
                        StockModel.name.ilike(search_pattern)
                    )
                )
                .order_by(desc(StockModel.volume))
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to search stocks: {query}", error=str(e))
            raise DatabaseError(f"Failed to search stocks: {str(e)}")
    
    async def get_latest_prices(
        self,
        symbol: str,
        limit: int = 100
    ) -> List[StockPrice]:
        """Get latest price candles for a symbol"""
        try:
            stmt = (
                select(StockPrice)
                .where(
                    and_(
                        StockPrice.symbol == symbol,
                        StockPrice.timeframe == "1d"  # Daily candles by default
                    )
                )
                .order_by(desc(StockPrice.timestamp))
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            return list(result.scalars().all())
        except Exception as e:
            logger.error(f"Failed to get prices for {symbol}", error=str(e))
            raise DatabaseError(f"Failed to get prices: {str(e)}")
    
    async def get_market_summary(self, market: str = "KOSPI") -> Dict[str, Any]:
        """Get market-wide statistics"""
        try:
            # Get aggregate stats using TimescaleDB continuous aggregates
            stmt = text("""
                SELECT 
                    COUNT(*) as total_stocks,
                    SUM(volume) as total_volume,
                    AVG(current_price) as avg_price,
                    SUM(market_cap) as total_market_cap
                FROM stocks
                WHERE market = :market AND is_tradable = true
            """)
            
            result = await self.session.execute(
                stmt,
                {"market": market}
            )
            row = result.first()
            
            return {
                "market": market,
                "total_stocks": row.total_stocks or 0,
                "total_volume": float(row.total_volume or 0),
                "avg_price": float(row.avg_price or 0),
                "total_market_cap": float(row.total_market_cap or 0)
            }
        except Exception as e:
            logger.error(f"Failed to get market summary for {market}", error=str(e))
            raise DatabaseError(f"Failed to get market summary: {str(e)}")
    
    @staticmethod
    def _stock_to_dict(stock: StockModel) -> Dict[str, Any]:
        """Convert StockModel to dictionary for caching"""
        return {
            "id": stock.id,
            "uuid": stock.uuid,
            "symbol": stock.symbol,
            "name": stock.name,
            "stock_type": stock.stock_type if stock.stock_type else None,
            "market": stock.market,
            "currency": stock.currency,
            "current_price": float(stock.current_price) if stock.current_price else None,
            "open_price": float(stock.open_price) if stock.open_price else None,
            "high_price": float(stock.high_price) if stock.high_price else None,
            "low_price": float(stock.low_price) if stock.low_price else None,
            "close_price": float(stock.close_price) if stock.close_price else None,
            "previous_close": float(stock.previous_close) if stock.previous_close else None,
            "volume": stock.volume,
            "average_volume": stock.average_volume,
            "market_cap": float(stock.market_cap) if stock.market_cap else None,
            "shares_outstanding": stock.shares_outstanding,
            "lot_size": stock.lot_size,
            "tick_size": float(stock.tick_size) if stock.tick_size else None,
            "is_tradable": stock.is_tradable,
            "market_status": stock.market_status if stock.market_status else None,
            "is_halted": stock.is_halted,
            "halt_reason": stock.halt_reason,
            "last_trade_time": stock.last_trade_time.isoformat() if stock.last_trade_time else None,
            "last_updated": stock.last_updated.isoformat() if stock.last_updated else None,
            "created_at": stock.created_at.isoformat() if stock.created_at else None,
        }

