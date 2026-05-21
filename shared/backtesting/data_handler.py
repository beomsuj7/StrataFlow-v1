"""
Data Handler for Event-Driven Backtesting
==========================================

Provides market data to the backtesting engine in event-driven manner.

Supports:
- Historical bar data (OHLCV)
- Multiple symbols and timeframes
- Database integration (TimescaleDB, PostgreSQL)
- CSV/parquet file loading
- Forward-looking data prevention (no lookahead bias)
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Optional, Iterator
from datetime import datetime, date, timedelta
from decimal import Decimal
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from shared.database.models import MarketDataModel
from shared.core.logger import get_logger
from .events import MarketDataEvent

logger = get_logger(__name__)


class DataHandler(ABC):
    """
    Abstract base class for data handlers
    
    Data handlers are responsible for:
    1. Loading historical market data
    2. Providing data bar-by-bar to avoid lookahead bias
    3. Supporting multiple symbols and timeframes
    """
    
    def __init__(self, symbols: List[str], start_date: datetime, end_date: datetime):
        """
        Initialize data handler
        
        Args:
            symbols: List of symbols to load
            start_date: Start date for backtest
            end_date: End date for backtest
        """
        self.symbols = symbols
        self.start_date = start_date
        self.end_date = end_date
        self.current_index = 0
        self.data_loaded = False
        
    @abstractmethod
    async def load_data(self) -> None:
        """Load historical data from source"""
        pass
    
    @abstractmethod
    def get_latest_bars(self, symbol: str, n: int = 1) -> List[MarketDataEvent]:
        """
        Get latest n bars for symbol
        
        Args:
            symbol: Stock symbol
            n: Number of bars (1 = latest bar only)
            
        Returns:
            List of MarketDataEvent (newest first)
        """
        pass
    
    @abstractmethod
    def update_bars(self) -> List[MarketDataEvent]:
        """
        Advance to next bar(s) and return new data
        
        Returns:
            List of new MarketDataEvent for all symbols
        """
        pass
    
    @abstractmethod
    def has_more_data(self) -> bool:
        """Check if more data is available"""
        pass
    
    def get_current_datetime(self) -> Optional[datetime]:
        """Get current backtest datetime"""
        return None


class MarketDataHandler(DataHandler):
    """
    Market data handler using TimescaleDB/PostgreSQL
    
    Loads OHLCV data from database and provides bar-by-bar iteration.
    """
    
    def __init__(
        self,
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
        db_session: Optional[AsyncSession] = None,
        timeframe: str = "3m"
    ):
        """
        Initialize market data handler
        
        Args:
            symbols: List of symbols
            start_date: Backtest start date
            end_date: Backtest end date
            db_session: Database session
            timeframe: Data timeframe (3m, 1d, etc.)
        """
        super().__init__(symbols, start_date, end_date)
        self.db_session = db_session
        self.timeframe = timeframe
        self.data: Dict[str, pd.DataFrame] = {}
        self.latest_data: Dict[str, List[MarketDataEvent]] = {}
        self.continue_backtest = True
        self.bar_index = 0
        
        # Combined timeline for all symbols
        self.timeline: List[datetime] = []
        self.timeline_index = 0
        
    async def load_data(self) -> None:
        """Load data from database"""
        if not self.db_session:
            raise ValueError("Database session required for MarketDataHandler")
        
        logger.info(f"Loading data for {len(self.symbols)} symbols from "
                   f"{self.start_date} to {self.end_date}")
        
        for symbol in self.symbols:
            df = await self._load_symbol_data(symbol)
            if df.empty:
                logger.warning(f"No data loaded for {symbol}")
                continue
                
            self.data[symbol] = df
            self.latest_data[symbol] = []
            logger.info(f"Loaded {len(df)} bars for {symbol}")
        
        # Create unified timeline
        self._create_timeline()
        self.data_loaded = True
        logger.info(f"Data loading complete. Timeline: {len(self.timeline)} bars")
    
    async def _load_symbol_data(self, symbol: str) -> pd.DataFrame:
        """Load data for single symbol"""
        # Adjust table name based on timeframe
        if self.timeframe == "3m":
            table = MarketDataModel  # Assuming stock_candles_3m
        else:
            # Add support for other timeframes if needed
            table = MarketDataModel
        
        query = select(table).where(
            and_(
                table.symbol == symbol,
                table.timestamp >= self.start_date,
                table.timestamp <= self.end_date
            )
        ).order_by(table.timestamp)
        
        result = await self.db_session.execute(query)
        rows = result.scalars().all()
        
        if not rows:
            return pd.DataFrame()
        
        # Convert to DataFrame
        data = []
        for row in rows:
            data.append({
                'timestamp': row.timestamp,
                'symbol': row.symbol,
                'open': Decimal(str(row.open)),
                'high': Decimal(str(row.high)),
                'low': Decimal(str(row.low)),
                'close': Decimal(str(row.close)),
                'volume': row.volume,
                'vwap': Decimal(str(row.vwap)) if hasattr(row, 'vwap') and row.vwap else None
            })
        
        df = pd.DataFrame(data)
        df.set_index('timestamp', inplace=True)
        return df
    
    def _create_timeline(self) -> None:
        """Create unified timeline from all symbols"""
        all_timestamps = set()
        for df in self.data.values():
            all_timestamps.update(df.index.tolist())
        
        self.timeline = sorted(list(all_timestamps))
        logger.info(f"Created timeline with {len(self.timeline)} unique timestamps")
    
    def get_latest_bars(self, symbol: str, n: int = 1) -> List[MarketDataEvent]:
        """Get latest n bars for symbol"""
        if symbol not in self.latest_data:
            return []
        
        return self.latest_data[symbol][-n:]
    
    def update_bars(self) -> List[MarketDataEvent]:
        """
        Move to next bar and generate MarketDataEvents
        
        Returns:
            List of new MarketDataEvent (one per symbol at this timestamp)
        """
        if self.timeline_index >= len(self.timeline):
            self.continue_backtest = False
            return []
        
        current_time = self.timeline[self.timeline_index]
        events = []
        
        # Generate events for all symbols at this timestamp
        for symbol, df in self.data.items():
            if current_time not in df.index:
                continue
            
            row = df.loc[current_time]
            event = MarketDataEvent(
                timestamp=current_time,
                symbol=symbol,
                open=row['open'],
                high=row['high'],
                low=row['low'],
                close=row['close'],
                volume=int(row['volume']),
                vwap=row.get('vwap'),
                bar_index=self.timeline_index,
                timeframe=self.timeframe
            )
            
            events.append(event)
            
            # Update latest data history
            self.latest_data[symbol].append(event)
        
        self.timeline_index += 1
        self.bar_index += 1
        
        return events
    
    def has_more_data(self) -> bool:
        """Check if more data available"""
        return self.continue_backtest and self.timeline_index < len(self.timeline)
    
    def get_current_datetime(self) -> Optional[datetime]:
        """Get current backtest datetime"""
        if self.timeline_index > 0 and self.timeline_index <= len(self.timeline):
            return self.timeline[self.timeline_index - 1]
        return None


class CSVDataHandler(DataHandler):
    """
    CSV data handler
    
    Loads data from CSV files (one file per symbol).
    """
    
    def __init__(
        self,
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
        data_dir: str
    ):
        """
        Initialize CSV data handler
        
        Args:
            symbols: List of symbols
            start_date: Backtest start
            end_date: Backtest end
            data_dir: Directory containing CSV files (e.g., SYMBOL.csv)
        """
        super().__init__(symbols, start_date, end_date)
        self.data_dir = data_dir
        self.data: Dict[str, pd.DataFrame] = {}
        self.latest_data: Dict[str, List[MarketDataEvent]] = {}
        self.timeline: List[datetime] = []
        self.timeline_index = 0
    
    async def load_data(self) -> None:
        """Load data from CSV files"""
        import os
        
        logger.info(f"Loading CSV data from {self.data_dir}")
        
        for symbol in self.symbols:
            csv_path = os.path.join(self.data_dir, f"{symbol}.csv")
            if not os.path.exists(csv_path):
                logger.warning(f"CSV file not found: {csv_path}")
                continue
            
            df = pd.read_csv(csv_path, parse_dates=['timestamp'])
            df.set_index('timestamp', inplace=True)
            
            # Filter by date range
            df = df[(df.index >= self.start_date) & (df.index <= self.end_date)]
            
            # Convert to Decimal
            for col in ['open', 'high', 'low', 'close', 'vwap']:
                if col in df.columns:
                    df[col] = df[col].apply(lambda x: Decimal(str(x)))
            
            self.data[symbol] = df
            self.latest_data[symbol] = []
            logger.info(f"Loaded {len(df)} bars from {csv_path}")
        
        self._create_timeline()
        self.data_loaded = True
    
    def _create_timeline(self) -> None:
        """Create unified timeline"""
        all_timestamps = set()
        for df in self.data.values():
            all_timestamps.update(df.index.tolist())
        
        self.timeline = sorted(list(all_timestamps))
    
    def get_latest_bars(self, symbol: str, n: int = 1) -> List[MarketDataEvent]:
        """Get latest n bars"""
        if symbol not in self.latest_data:
            return []
        return self.latest_data[symbol][-n:]
    
    def update_bars(self) -> List[MarketDataEvent]:
        """Move to next bar"""
        if self.timeline_index >= len(self.timeline):
            return []
        
        current_time = self.timeline[self.timeline_index]
        events = []
        
        for symbol, df in self.data.items():
            if current_time not in df.index:
                continue
            
            row = df.loc[current_time]
            event = MarketDataEvent(
                timestamp=current_time,
                symbol=symbol,
                open=row['open'],
                high=row['high'],
                low=row['low'],
                close=row['close'],
                volume=int(row.get('volume', 0)),
                vwap=row.get('vwap'),
                bar_index=self.timeline_index
            )
            
            events.append(event)
            self.latest_data[symbol].append(event)
        
        self.timeline_index += 1
        return events
    
    def has_more_data(self) -> bool:
        """Check if more data"""
        return self.timeline_index < len(self.timeline)
    
    def get_current_datetime(self) -> Optional[datetime]:
        """Get current datetime"""
        if 0 < self.timeline_index <= len(self.timeline):
            return self.timeline[self.timeline_index - 1]
        return None
