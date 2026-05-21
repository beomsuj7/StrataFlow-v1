"""
Market Data Domain Entities

Represents real-time market data and historical candles.
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4


@dataclass
class Quote:
    """
    Real-time market quote (Level 1 data)
    
    Represents a single snapshot of market data including
    bid/ask prices and sizes, last trade information.
    """
    # Identity (fields without defaults must come first)
    symbol: str
    timestamp: datetime
    id: UUID = field(default_factory=uuid4)
    
    # Bid (Buy orders)
    bid_price: Optional[Decimal] = None
    bid_size: Optional[int] = None
    
    # Ask (Sell orders)
    ask_price: Optional[Decimal] = None
    ask_size: Optional[int] = None
    
    # Last trade
    last_price: Optional[Decimal] = None
    last_size: Optional[int] = None
    
    # Market metrics
    spread: Optional[Decimal] = field(default=None)
    spread_percent: Optional[Decimal] = field(default=None)
    
    def __post_init__(self):
        """Calculate derived fields"""
        if self.bid_price and self.ask_price:
            self.spread = self.ask_price - self.bid_price
            if self.bid_price > 0:
                self.spread_percent = (self.spread / self.bid_price) * 100
    
    @property
    def mid_price(self) -> Optional[Decimal]:
        """Calculate mid price between bid and ask"""
        if self.bid_price and self.ask_price:
            return (self.bid_price + self.ask_price) / 2
        return None
    
    def is_valid(self) -> bool:
        """Check if quote has valid data"""
        return (
            self.bid_price is not None and
            self.ask_price is not None and
            self.bid_price > 0 and
            self.ask_price > 0 and
            self.ask_price >= self.bid_price
        )


@dataclass
class Candle:
    """
    OHLCV Candle (Historical price data)
    
    Represents aggregated price data over a specific timeframe.
    """
    # Identity (fields without defaults must come first)
    symbol: str
    timestamp: datetime
    timeframe: str  # "1m", "5m", "15m", "1h", "4h", "D", "W", "M"
    
    # OHLC prices
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    
    # Fields with defaults
    id: UUID = field(default_factory=uuid4)
    
    # Volume
    volume: int = 0
    
    # Additional metrics
    trades_count: Optional[int] = None
    vwap: Optional[Decimal] = None  # Volume Weighted Average Price
    
    def __post_init__(self):
        """Validate candle data"""
        self._validate_ohlc()
    
    def _validate_ohlc(self):
        """Ensure OHLC data is consistent"""
        if not (self.low <= self.open <= self.high):
            raise ValueError(
                f"Invalid candle: Open price {self.open} must be between "
                f"Low {self.low} and High {self.high}"
            )
        if not (self.low <= self.close <= self.high):
            raise ValueError(
                f"Invalid candle: Close price {self.close} must be between "
                f"Low {self.low} and High {self.high}"
            )
    
    @property
    def body(self) -> Decimal:
        """Calculate candle body (close - open)"""
        return self.close - self.open
    
    @property
    def upper_shadow(self) -> Decimal:
        """Calculate upper shadow (high - max(open, close))"""
        return self.high - max(self.open, self.close)
    
    @property
    def lower_shadow(self) -> Decimal:
        """Calculate lower shadow (min(open, close) - low)"""
        return min(self.open, self.close) - self.low
    
    @property
    def range(self) -> Decimal:
        """Calculate full range (high - low)"""
        return self.high - self.low
    
    @property
    def is_bullish(self) -> bool:
        """Check if candle is bullish (close > open)"""
        return self.close > self.open
    
    @property
    def is_bearish(self) -> bool:
        """Check if candle is bearish (close < open)"""
        return self.close < self.open
    
    @property
    def is_doji(self) -> bool:
        """Check if candle is doji (close ≈ open)"""
        if self.range == 0:
            return True
        body_percent = abs(self.body) / self.range
        return body_percent < 0.1  # Body is less than 10% of range
    
    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization"""
        return {
            "id": str(self.id),
            "symbol": self.symbol,
            "timestamp": self.timestamp.isoformat(),
            "timeframe": self.timeframe,
            "open": float(self.open),
            "high": float(self.high),
            "low": float(self.low),
            "close": float(self.close),
            "volume": self.volume,
            "trades_count": self.trades_count,
            "vwap": float(self.vwap) if self.vwap else None
        }


@dataclass
class OrderBook:
    """
    Market Depth / Level 2 Order Book
    
    Represents the full order book with multiple price levels.
    """
    symbol: str
    timestamp: datetime
    
    # Bids (Buy orders) - sorted by price descending
    bids: list[tuple[Decimal, int]] = field(default_factory=list)
    
    # Asks (Sell orders) - sorted by price ascending
    asks: list[tuple[Decimal, int]] = field(default_factory=list)
    
    @property
    def best_bid(self) -> Optional[tuple[Decimal, int]]:
        """Get best (highest) bid"""
        return self.bids[0] if self.bids else None
    
    @property
    def best_ask(self) -> Optional[tuple[Decimal, int]]:
        """Get best (lowest) ask"""
        return self.asks[0] if self.asks else None
    
    @property
    def spread(self) -> Optional[Decimal]:
        """Calculate spread between best bid and ask"""
        best_bid = self.best_bid
        best_ask = self.best_ask
        if best_bid and best_ask:
            return best_ask[0] - best_bid[0]
        return None
    
    @property
    def mid_price(self) -> Optional[Decimal]:
        """Calculate mid price"""
        best_bid = self.best_bid
        best_ask = self.best_ask
        if best_bid and best_ask:
            return (best_bid[0] + best_ask[0]) / 2
        return None
    
    def total_bid_volume(self, depth: int = 10) -> int:
        """Calculate total bid volume up to depth levels"""
        return sum(size for _, size in self.bids[:depth])
    
    def total_ask_volume(self, depth: int = 10) -> int:
        """Calculate total ask volume up to depth levels"""
        return sum(size for _, size in self.asks[:depth])
    
    def imbalance_ratio(self, depth: int = 10) -> Optional[float]:
        """
        Calculate order book imbalance ratio
        
        Returns:
            Ratio between -1 (all asks) and 1 (all bids)
            Positive = more buy pressure, Negative = more sell pressure
        """
        bid_vol = self.total_bid_volume(depth)
        ask_vol = self.total_ask_volume(depth)
        total = bid_vol + ask_vol
        
        if total == 0:
            return None
        
        return (bid_vol - ask_vol) / total
