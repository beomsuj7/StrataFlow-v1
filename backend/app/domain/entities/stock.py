"""
Stock Domain Entity

Represents a tradable stock/security.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional
from uuid import UUID, uuid4
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class MarketStatus(str, Enum):
    """Market status enumeration"""
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    PRE_MARKET = "PRE_MARKET"
    AFTER_HOURS = "AFTER_HOURS"
    HALTED = "HALTED"


class StockType(str, Enum):
    """Stock type enumeration"""
    COMMON = "COMMON"
    PREFERRED = "PREFERRED"
    ETF = "ETF"
    INDEX = "INDEX"


@dataclass
class Stock:
    """
    Domain entity representing a stock/security.
    
    Pure business logic without infrastructure dependencies.
    """
    # Required fields first
    symbol: str
    name: str
    
    # Identity
    id: UUID = field(default_factory=uuid4)
    
    # Basic info
    stock_type: StockType = StockType.COMMON
    market: str = "KOSPI"  # KOSPI, KOSDAQ, NYSE, NASDAQ, etc.
    currency: str = "KRW"
    
    # Price data
    current_price: Optional[Decimal] = None
    open_price: Optional[Decimal] = None
    high_price: Optional[Decimal] = None
    low_price: Optional[Decimal] = None
    close_price: Optional[Decimal] = None
    previous_close: Optional[Decimal] = None
    
    # Volume
    volume: Optional[int] = None
    average_volume: Optional[int] = None
    
    # Market cap and fundamentals
    market_cap: Optional[Decimal] = None
    shares_outstanding: Optional[int] = None
    
    # Trading info
    lot_size: int = 1  # Minimum trading unit
    tick_size: Decimal = Decimal("1")  # Minimum price increment
    is_tradable: bool = True
    
    # Status
    market_status: MarketStatus = MarketStatus.CLOSED
    is_halted: bool = False
    halt_reason: Optional[str] = None
    
    # Timestamps
    last_trade_time: Optional[datetime] = None
    last_updated: datetime = field(default_factory=_now_kst)
    
    def __post_init__(self):
        """Validate stock after initialization"""
        self.validate()
    
    def validate(self):
        """Validate stock business rules"""
        if not self.symbol:
            raise ValueError("Symbol is required")
        
        if not self.name:
            raise ValueError("Name is required")
        
        if self.lot_size <= 0:
            raise ValueError("Lot size must be positive")
        
        if self.tick_size <= 0:
            raise ValueError("Tick size must be positive")
        
        # Validate prices if provided
        if self.current_price is not None and self.current_price < 0:
            raise ValueError("Current price cannot be negative")
        
        if self.market_cap is not None and self.market_cap < 0:
            raise ValueError("Market cap cannot be negative")
    
    @property
    def price_change(self) -> Optional[Decimal]:
        """Calculate price change from previous close"""
        if self.current_price is None or self.previous_close is None:
            return None
        return self.current_price - self.previous_close
    
    @property
    def price_change_percentage(self) -> Optional[Decimal]:
        """Calculate price change percentage from previous close"""
        if self.previous_close is None or self.previous_close == 0:
            return None
        
        change = self.price_change
        if change is None:
            return None
        
        return (change / self.previous_close) * Decimal("100")
    
    @property
    def intraday_range(self) -> Optional[Decimal]:
        """Calculate intraday price range (high - low)"""
        if self.high_price is None or self.low_price is None:
            return None
        return self.high_price - self.low_price
    
    @property
    def intraday_range_percentage(self) -> Optional[Decimal]:
        """Calculate intraday range as percentage of current price"""
        if self.current_price is None or self.current_price == 0:
            return None
        
        range_value = self.intraday_range
        if range_value is None:
            return None
        
        return (range_value / self.current_price) * Decimal("100")
    
    @property
    def is_market_open(self) -> bool:
        """Check if market is currently open for trading"""
        return self.market_status == MarketStatus.OPEN
    
    def update_price(
        self,
        price: Decimal,
        volume: Optional[int] = None,
        timestamp: Optional[datetime] = None
    ):
        """
        Update current price and related data.
        
        Args:
            price: New price
            volume: Current volume
            timestamp: Time of the price update
        """
        if price < 0:
            raise ValueError("Price cannot be negative")
        
        self.current_price = price
        
        if volume is not None:
            if volume < 0:
                raise ValueError("Volume cannot be negative")
            self.volume = volume
        
        self.last_trade_time = timestamp or _now_kst()
        self.last_updated = _now_kst()
    
    def update_ohlc(
        self,
        open_price: Decimal,
        high_price: Decimal,
        low_price: Decimal,
        close_price: Decimal,
        volume: int
    ):
        """
        Update OHLC (Open, High, Low, Close) data.
        
        Args:
            open_price: Opening price
            high_price: Highest price
            low_price: Lowest price
            close_price: Closing price
            volume: Trading volume
        """
        if any(p < 0 for p in [open_price, high_price, low_price, close_price]):
            raise ValueError("Prices cannot be negative")
        
        if high_price < low_price:
            raise ValueError("High price cannot be less than low price")
        
        if volume < 0:
            raise ValueError("Volume cannot be negative")
        
        self.open_price = open_price
        self.high_price = high_price
        self.low_price = low_price
        self.close_price = close_price
        self.volume = volume
        self.current_price = close_price
        self.last_updated = _now_kst()
    
    def halt_trading(self, reason: str):
        """
        Halt trading for this stock.
        
        Args:
            reason: Reason for the halt
        """
        self.is_halted = True
        self.halt_reason = reason
        self.market_status = MarketStatus.HALTED
        self.last_updated = _now_kst()
    
    def resume_trading(self):
        """Resume trading after a halt"""
        self.is_halted = False
        self.halt_reason = None
        self.market_status = MarketStatus.OPEN
        self.last_updated = _now_kst()
    
    def set_market_status(self, status: MarketStatus):
        """Update market status"""
        self.market_status = status
        self.last_updated = _now_kst()
    
    def calculate_position_value(self, quantity: int) -> Optional[Decimal]:
        """
        Calculate value of a position in this stock.
        
        Args:
            quantity: Number of shares
            
        Returns:
            Total value or None if no current price
        """
        if self.current_price is None:
            return None
        
        return self.current_price * abs(quantity)
    
    def round_to_tick_size(self, price: Decimal) -> Decimal:
        """
        Round price to valid tick size.
        
        Args:
            price: Price to round
            
        Returns:
            Rounded price
        """
        if self.tick_size == 0:
            return price
        
        # Round to nearest tick
        ticks = price / self.tick_size
        rounded_ticks = round(ticks)
        return rounded_ticks * self.tick_size
    
    def validate_quantity(self, quantity: int) -> bool:
        """
        Validate if quantity is valid (multiple of lot size).
        
        Args:
            quantity: Quantity to validate
            
        Returns:
            True if valid, False otherwise
        """
        return quantity % self.lot_size == 0
    
    def __repr__(self) -> str:
        return (
            f"Stock(symbol={self.symbol}, name={self.name}, "
            f"price={self.current_price}, market={self.market}, "
            f"status={self.market_status})"
        )
