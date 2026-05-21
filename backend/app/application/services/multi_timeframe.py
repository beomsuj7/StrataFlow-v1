"""
Multi-Timeframe Data Service
Fetch and aggregate OHLCV data across multiple timeframes in a single request
"""
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from enum import Enum

from shared.core.logger import get_logger
from shared.database.models import MarketDataModel
from shared.core.timezone import KST

logger = get_logger(__name__)


class Timeframe(str, Enum):
    """Supported timeframes"""
    MINUTE_1 = "1m"
    MINUTE_5 = "5m"
    MINUTE_15 = "15m"
    MINUTE_30 = "30m"
    HOUR_1 = "1h"
    HOUR_4 = "4h"
    DAY_1 = "1d"
    WEEK_1 = "1w"
    MONTH_1 = "1M"


class OHLCVCandle(BaseModel):
    """OHLCV candle data"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "timestamp": "2024-01-01T09:00:00Z",
                "open": 70000,
                "high": 71000,
                "low": 69500,
                "close": 70500,
                "volume": 1000000
            }
        },
    )

    timestamp: datetime = Field(..., description="Candle timestamp")
    open: Decimal = Field(..., description="Opening price")
    high: Decimal = Field(..., description="Highest price")
    low: Decimal = Field(..., description="Lowest price")
    close: Decimal = Field(..., description="Closing price")
    volume: int = Field(..., description="Trading volume")


class TimeframeData(BaseModel):
    """Data for a single timeframe"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "timeframe": "1d",
                "candles": [],
                "count": 30
            }
        },
    )

    timeframe: str = Field(..., description="Timeframe identifier")
    candles: List[OHLCVCandle] = Field(..., description="List of candles")
    count: int = Field(..., description="Number of candles")


class MultiTimeframeRequest(BaseModel):
    """Request schema for multi-timeframe data"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "timeframes": ["1d", "1w", "1M"],
                "start_date": "2024-01-01T00:00:00Z",
                "end_date": "2024-12-31T23:59:59Z",
                "limit_per_timeframe": 100
            }
        },
    )

    symbol: str = Field(..., min_length=6, max_length=6, description="Stock symbol")
    timeframes: List[Timeframe] = Field(..., min_length=1, max_length=5, description="List of timeframes to fetch")
    start_date: Optional[datetime] = Field(None, description="Start date (default: 90 days ago)")
    end_date: Optional[datetime] = Field(None, description="End date (default: now)")
    limit_per_timeframe: int = Field(default=100, ge=1, le=1000, description="Max candles per timeframe")


class MultiTimeframeResponse(BaseModel):
    """Response schema for multi-timeframe data"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "data": {
                    "1d": {
                        "timeframe": "1d",
                        "candles": [],
                        "count": 30
                    },
                    "1w": {
                        "timeframe": "1w",
                        "candles": [],
                        "count": 12
                    }
                },
                "total_candles": 42,
                "request_timestamp": "2024-01-01T10:00:00Z"
            }
        },
    )

    symbol: str = Field(..., description="Stock symbol")
    data: Dict[str, TimeframeData] = Field(..., description="Timeframe data mapping")
    total_candles: int = Field(..., description="Total number of candles across all timeframes")
    request_timestamp: datetime = Field(default_factory=lambda: datetime.now(KST))


class MultiTimeframeService:
    """
    Service for fetching OHLCV data across multiple timeframes.
    
    Benefits:
    - Single API call for multiple timeframes (reduces network overhead)
    - Consistent timestamp alignment across timeframes
    - Optimized database queries
    - Automatic aggregation for missing timeframes
    
    Use cases:
    - Chart applications displaying multiple timeframes simultaneously
    - Multi-timeframe analysis strategies
    - Performance comparison across different intervals
    """
    
    def __init__(self, db_session: AsyncSession):
        """
        Initialize multi-timeframe service
        
        Args:
            db_session: Database session for querying market data
        """
        self.db_session = db_session
    
    async def fetch_multi_timeframe(
        self,
        request: MultiTimeframeRequest
    ) -> MultiTimeframeResponse:
        """
        Fetch OHLCV data for multiple timeframes
        
        Args:
            request: Multi-timeframe request with symbol and timeframes
            
        Returns:
            MultiTimeframeResponse with data for each requested timeframe
        """
        logger.info(
            f"Fetching multi-timeframe data for {request.symbol}: "
            f"timeframes={[tf.value for tf in request.timeframes]}"
        )
        
        # Set default date range if not provided
        end_date = request.end_date or datetime.now()
        start_date = request.start_date or (end_date - timedelta(days=90))
        
        # Fetch all timeframes sequentially (AsyncSession is not safe for concurrent use)
        fetched = []
        for tf in request.timeframes:
            try:
                result = await self._fetch_timeframe_data(
                    symbol=request.symbol,
                    timeframe=tf.value,
                    start_date=start_date,
                    end_date=end_date,
                    limit=request.limit_per_timeframe,
                )
                fetched.append(result)
            except Exception as exc:
                logger.error("Failed to fetch %s data for %s: %s", tf.value, request.symbol, exc)
                fetched.append(exc)

        data_map = {}
        total_candles = 0

        for tf, candles in zip(request.timeframes, fetched):
            if isinstance(candles, Exception):
                logger.warning("Failed to fetch %s @ %s: %s", request.symbol, tf.value, candles)
                candles = []

            timeframe_data = TimeframeData(
                timeframe=tf.value,
                candles=candles,
                count=len(candles),
            )
            data_map[tf.value] = timeframe_data
            total_candles += len(candles)

            logger.debug(
                "Fetched %d candles for %s @ %s", len(candles), request.symbol, tf.value
            )
        
        return MultiTimeframeResponse(
            symbol=request.symbol,
            data=data_map,
            total_candles=total_candles,
            request_timestamp=datetime.now(KST)
        )
    
    async def _fetch_timeframe_data(
        self,
        symbol: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
        limit: int
    ) -> List[OHLCVCandle]:
        """
        Fetch OHLCV data for a single timeframe from database
        
        Args:
            symbol: Stock symbol
            timeframe: Timeframe identifier (e.g., "1d", "1w")
            start_date: Start date for data range
            end_date: End date for data range
            limit: Maximum number of candles to return
            
        Returns:
            List of OHLCV candles
        """
        try:
            # Query database for market data
            query = select(MarketDataModel).where(
                and_(
                    MarketDataModel.symbol == symbol,
                    MarketDataModel.timeframe == timeframe,
                    MarketDataModel.timestamp >= start_date,
                    MarketDataModel.timestamp <= end_date
                )
            ).order_by(MarketDataModel.timestamp.desc()).limit(limit)
            
            result = await self.db_session.execute(query)
            records = result.scalars().all()
            
            # Convert to OHLCVCandle objects
            candles = [
                OHLCVCandle(
                    timestamp=record.timestamp,
                    open=record.open,
                    high=record.high,
                    low=record.low,
                    close=record.close,
                    volume=record.volume
                )
                for record in reversed(records)  # Return in chronological order
            ]
            
            return candles
            
        except Exception as e:
            logger.error(
                f"Failed to fetch {timeframe} data for {symbol}: {e}",
                exc_info=True
            )
            # Return empty list on error instead of failing entire request
            return []
    
    async def aggregate_timeframe(
        self,
        symbol: str,
        source_timeframe: str,
        target_timeframe: str,
        start_date: datetime,
        end_date: datetime
    ) -> List[OHLCVCandle]:
        """
        Aggregate lower timeframe data into higher timeframe
        
        Example: Aggregate 1d candles into 1w candles
        
        Args:
            symbol: Stock symbol
            source_timeframe: Source timeframe (e.g., "1d")
            target_timeframe: Target timeframe (e.g., "1w")
            start_date: Start date
            end_date: End date
            
        Returns:
            List of aggregated candles
        """
        logger.info(
            f"Aggregating {source_timeframe} -> {target_timeframe} for {symbol}"
        )
        
        # Fetch source data
        source_candles = await self._fetch_timeframe_data(
            symbol=symbol,
            timeframe=source_timeframe,
            start_date=start_date,
            end_date=end_date,
            limit=10000  # Large limit for aggregation
        )
        
        if not source_candles:
            return []
        
        # Determine aggregation period
        period_days = self._get_period_days(target_timeframe)
        
        # Group and aggregate candles
        aggregated = []
        current_group = []
        current_period_start = source_candles[0].timestamp
        
        for candle in source_candles:
            # Check if we need to start a new period
            if (candle.timestamp - current_period_start).days >= period_days:
                if current_group:
                    aggregated.append(self._aggregate_candles(current_group))
                current_group = [candle]
                current_period_start = candle.timestamp
            else:
                current_group.append(candle)
        
        # Aggregate last group
        if current_group:
            aggregated.append(self._aggregate_candles(current_group))
        
        logger.info(
            f"Aggregated {len(source_candles)} candles into {len(aggregated)} {target_timeframe} candles"
        )
        
        return aggregated
    
    def _get_period_days(self, timeframe: str) -> int:
        """Get number of days for a timeframe period"""
        mapping = {
            "1d": 1,
            "1w": 7,
            "1M": 30,
        }
        return mapping.get(timeframe, 1)
    
    def _aggregate_candles(self, candles: List[OHLCVCandle]) -> OHLCVCandle:
        """
        Aggregate multiple candles into one
        
        Args:
            candles: List of candles to aggregate
            
        Returns:
            Aggregated candle
        """
        if not candles:
            raise ValueError("Cannot aggregate empty candle list")
        
        return OHLCVCandle(
            timestamp=candles[0].timestamp,  # Use first timestamp
            open=candles[0].open,  # First candle's open
            high=max(c.high for c in candles),  # Highest high
            low=min(c.low for c in candles),  # Lowest low
            close=candles[-1].close,  # Last candle's close
            volume=sum(c.volume for c in candles)  # Sum of volumes
        )

    # ------------------------------------------------------------------
    # KIS Data Fallback for Time Charts
    # ------------------------------------------------------------------

    async def _fetch_timeframe_data_from_kis(
        self,
        symbol: str,
        period: str = "D",
    ) -> List[OHLCVCandle]:
        """Fallback: fetch OHLCV from KIS ``inquire_daily_price`` or ``inquire_time_itemchartprice``.

        Args:
            symbol: Stock symbol.
            period: "D" (daily), "W" (weekly), "M" (monthly).
        """
        import asyncio
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka
            from decimal import Decimal

            df = await asyncio.to_thread(
                dsf.inquire_daily_price,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
                fid_input_date_1=(datetime.now() - timedelta(days=365)).strftime("%Y%m%d"),
                fid_input_date_2=datetime.now().strftime("%Y%m%d"),
                fid_period_div_code=period,
                fid_org_adj_prc="0",
            )
            ka.smart_sleep()

            if df is None or df.empty:
                return []

            df = df.iloc[::-1].reset_index(drop=True)
            date_col = next((c for c in df.columns if "stck_bsop_date" in c.lower()), None)
            open_col = next((c for c in df.columns if "stck_oprc" in c.lower()), None)
            high_col = next((c for c in df.columns if "stck_hgpr" in c.lower()), None)
            low_col = next((c for c in df.columns if "stck_lwpr" in c.lower()), None)
            close_col = next((c for c in df.columns if "stck_clpr" in c.lower()), None)
            vol_col = next((c for c in df.columns if "acml_vol" in c.lower()), None)

            if close_col is None:
                return []

            candles = []
            for _, row in df.iterrows():
                d = str(row.get(date_col, "")) if date_col else ""
                ts = datetime.strptime(d, "%Y%m%d") if len(d) == 8 else datetime.now()
                candles.append(OHLCVCandle(
                    timestamp=ts,
                    open=Decimal(str(row.get(open_col, 0)).replace(",", "")) if open_col else Decimal("0"),
                    high=Decimal(str(row.get(high_col, 0)).replace(",", "")) if high_col else Decimal("0"),
                    low=Decimal(str(row.get(low_col, 0)).replace(",", "")) if low_col else Decimal("0"),
                    close=Decimal(str(row.get(close_col, 0)).replace(",", "")),
                    volume=int(float(str(row.get(vol_col, 0)).replace(",", ""))) if vol_col else 0,
                ))
            logger.info("KIS multi-timeframe fallback loaded %d %s candles for %s", len(candles), period, symbol)
            return candles
        except Exception as exc:
            logger.warning("KIS multi-timeframe fallback failed for %s: %s", symbol, exc)
        return []
