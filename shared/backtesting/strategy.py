"""
Strategy Base Class for Event-Driven Backtesting
=================================================

Abstract base class for trading strategies.

Strategies must implement:
- on_market_data(): Process new market data
- on_fill(): React to order fills
- calculate_signals(): Generate trading signals
"""
from abc import ABC, abstractmethod
from typing import List, Dict, Optional, Any
from datetime import datetime
from decimal import Decimal

from shared.core.logger import get_logger
from .events import (
    Event, MarketDataEvent, SignalEvent, FillEvent,
    SignalType, OrderDirection
)

logger = get_logger(__name__)


class StrategyBase(ABC):
    """
    Abstract base class for trading strategies
    
    Subclass this to implement your own strategies.
    """
    
    def __init__(self, name: str = "Strategy"):
        """
        Initialize strategy
        
        Args:
            name: Strategy name
        """
        self.name = name
        self.bars: Dict[str, List[MarketDataEvent]] = {}
        self.positions: Dict[str, int] = {}  # symbol -> quantity
        self.signals_generated = 0
        
    @abstractmethod
    def calculate_signals(self, event: MarketDataEvent) -> List[SignalEvent]:
        """
        Generate trading signals based on market data
        
        Args:
            event: New market data event
            
        Returns:
            List of signal events (can be empty)
        """
        pass
    
    def on_market_data(self, event: MarketDataEvent) -> List[SignalEvent]:
        """
        Called when new market data arrives
        
        Args:
            event: Market data event
            
        Returns:
            List of generated signals
        """
        # Store bar data
        if event.symbol not in self.bars:
            self.bars[event.symbol] = []
        self.bars[event.symbol].append(event)
        
        # Calculate signals
        signals = self.calculate_signals(event)
        self.signals_generated += len(signals)
        
        return signals
    
    def on_fill(self, event: FillEvent) -> None:
        """
        Called when order is filled
        
        Update internal position tracking.
        
        Args:
            event: Fill event
        """
        if event.symbol not in self.positions:
            self.positions[event.symbol] = 0
        
        if event.direction == OrderDirection.BUY:
            self.positions[event.symbol] += event.quantity
        else:  # SELL
            self.positions[event.symbol] -= event.quantity
        
        logger.debug(f"{self.name}: Fill {event.symbol} {event.direction.value} "
                    f"{event.quantity} @ {event.fill_price}, "
                    f"new position: {self.positions[event.symbol]}")
    
    def get_latest_bars(self, symbol: str, n: int = 1) -> List[MarketDataEvent]:
        """
        Get latest n bars for symbol
        
        Args:
            symbol: Stock symbol
            n: Number of bars
            
        Returns:
            List of bars (newest first)
        """
        if symbol not in self.bars:
            return []
        return self.bars[symbol][-n:]
    
    def get_position(self, symbol: str) -> int:
        """Get current position quantity for symbol"""
        return self.positions.get(symbol, 0)
    
    def has_position(self, symbol: str) -> bool:
        """Check if has open position"""
        return self.get_position(symbol) != 0
    
    def create_signal(
        self,
        symbol: str,
        signal_type: SignalType,
        timestamp: datetime,
        strength: float = 1.0,
        reason: str = "",
        **kwargs
    ) -> SignalEvent:
        """
        Helper to create signal event
        
        Args:
            symbol: Stock symbol
            signal_type: Signal type (LONG, SHORT, EXIT)
            timestamp: Signal timestamp
            strength: Signal strength (0.0 to 1.0)
            reason: Signal reason/description
            **kwargs: Additional signal parameters
            
        Returns:
            SignalEvent
        """
        return SignalEvent(
            timestamp=timestamp,
            symbol=symbol,
            signal_type=signal_type,
            strength=strength,
            strategy_id=self.name,
            reason=reason,
            **kwargs
        )


class MovingAverageCrossStrategy(StrategyBase):
    """
    Example: Simple Moving Average Crossover Strategy
    
    Buy when fast MA crosses above slow MA.
    Sell when fast MA crosses below slow MA.
    """
    
    def __init__(
        self,
        fast_period: int = 5,
        slow_period: int = 20,
        name: str = "MA_Cross"
    ):
        """
        Initialize MA cross strategy
        
        Args:
            fast_period: Fast MA period
            slow_period: Slow MA period
            name: Strategy name
        """
        super().__init__(name)
        self.fast_period = fast_period
        self.slow_period = slow_period
        
        # Track previous MA crossover state
        self.prev_cross: Dict[str, Optional[bool]] = {}  # True = bullish, False = bearish
    
    def calculate_signals(self, event: MarketDataEvent) -> List[SignalEvent]:
        """Generate signals based on MA crossover"""
        symbol = event.symbol
        bars = self.get_latest_bars(symbol, self.slow_period)
        
        if len(bars) < self.slow_period:
            return []  # Not enough data
        
        # Calculate MAs
        closes = [bar.close for bar in bars]
        fast_ma = sum(closes[-self.fast_period:]) / self.fast_period
        slow_ma = sum(closes) / self.slow_period
        
        # Detect crossover
        signals = []
        is_bullish = fast_ma > slow_ma
        prev_state = self.prev_cross.get(symbol)
        
        # Bullish crossover: fast crosses above slow
        if is_bullish and prev_state == False:
            if not self.has_position(symbol):
                signals.append(self.create_signal(
                    symbol=symbol,
                    signal_type=SignalType.LONG,
                    timestamp=event.timestamp,
                    reason=f"MA Bullish Crossover (fast={fast_ma:.2f}, slow={slow_ma:.2f})"
                ))
        
        # Bearish crossover: fast crosses below slow
        elif not is_bullish and prev_state == True:
            if self.has_position(symbol):
                signals.append(self.create_signal(
                    symbol=symbol,
                    signal_type=SignalType.EXIT,
                    timestamp=event.timestamp,
                    reason=f"MA Bearish Crossover (fast={fast_ma:.2f}, slow={slow_ma:.2f})"
                ))
        
        self.prev_cross[symbol] = is_bullish
        return signals


class RSIOversoldStrategy(StrategyBase):
    """
    Example: RSI Oversold/Overbought Strategy
    
    Buy when RSI < oversold_threshold
    Sell when RSI > overbought_threshold
    """
    
    def __init__(
        self,
        period: int = 14,
        oversold: float = 30.0,
        overbought: float = 70.0,
        name: str = "RSI_Strategy"
    ):
        """
        Initialize RSI strategy
        
        Args:
            period: RSI period
            oversold: Oversold threshold
            overbought: Overbought threshold
        """
        super().__init__(name)
        self.period = period
        self.oversold = oversold
        self.overbought = overbought
    
    def calculate_rsi(self, closes: List[Decimal]) -> Optional[float]:
        """Calculate RSI"""
        if len(closes) < self.period + 1:
            return None
        
        # Calculate price changes
        deltas = [float(closes[i] - closes[i-1]) for i in range(1, len(closes))]
        
        # Separate gains and losses
        gains = [d if d > 0 else 0 for d in deltas]
        losses = [-d if d < 0 else 0 for d in deltas]
        
        # Average gains and losses
        avg_gain = sum(gains[-self.period:]) / self.period
        avg_loss = sum(losses[-self.period:]) / self.period
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def calculate_signals(self, event: MarketDataEvent) -> List[SignalEvent]:
        """Generate signals based on RSI"""
        symbol = event.symbol
        bars = self.get_latest_bars(symbol, self.period + 1)
        
        if len(bars) < self.period + 1:
            return []
        
        closes = [bar.close for bar in bars]
        rsi = self.calculate_rsi(closes)
        
        if rsi is None:
            return []
        
        signals = []
        
        # Oversold: buy signal
        if rsi < self.oversold and not self.has_position(symbol):
            signals.append(self.create_signal(
                symbol=symbol,
                signal_type=SignalType.LONG,
                timestamp=event.timestamp,
                reason=f"RSI Oversold ({rsi:.1f} < {self.oversold})"
            ))
        
        # Overbought: sell signal
        elif rsi > self.overbought and self.has_position(symbol):
            signals.append(self.create_signal(
                symbol=symbol,
                signal_type=SignalType.EXIT,
                timestamp=event.timestamp,
                reason=f"RSI Overbought ({rsi:.1f} > {self.overbought})"
            ))
        
        return signals
