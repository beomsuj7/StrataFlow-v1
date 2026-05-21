"""
Pairs Trading Strategy
======================

Statistical arbitrage strategy that exploits mean reversion in spread between two correlated assets.

Concept:
- Find two historically correlated stocks
- When spread diverges from mean, trade the pair
- Long underperformer, short outperformer
- Exit when spread returns to mean

Key Metrics:
- Correlation coefficient (>0.7 recommended)
- Cointegration (Engle-Granger test)
- Z-score of spread
- Half-life of mean reversion

Example:
    Samsung Electronics (005930) vs. SK Hynix (000660)
    - Both semiconductor stocks, highly correlated
    - When 005930 underperforms vs 000660, buy 005930
    - Exit when ratio returns to historical mean
"""
from typing import List, Dict, Tuple, Optional
from datetime import datetime, timedelta
from decimal import Decimal
from dataclasses import dataclass
import statistics
import math

from shared.core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class PairSignal:
    """Pairs trading signal"""
    timestamp: datetime
    pair_id: str
    symbol_long: str
    symbol_short: str
    signal_type: str  # OPEN, CLOSE
    z_score: float
    spread: float
    ratio: float
    confidence: float  # 0.0 to 1.0
    
    def __repr__(self) -> str:
        return (f"PairSignal({self.signal_type}: LONG {self.symbol_long}, "
                f"SHORT {self.symbol_short}, z={self.z_score:.2f})")


class PairsTradingStrategy:
    """
    Pairs Trading Strategy
    
    Identifies and trades statistical arbitrage opportunities in correlated pairs.
    """
    
    def __init__(
        self,
        symbol_a: str,
        symbol_b: str,
        lookback_days: int = 60,
        entry_z_score: float = 2.0,
        exit_z_score: float = 0.5,
        stop_loss_z_score: float = 4.0,
        min_correlation: float = 0.7
    ):
        """
        Initialize pairs trading strategy
        
        Args:
            symbol_a: First symbol in pair
            symbol_b: Second symbol in pair
            lookback_days: Days of history for calibration
            entry_z_score: Z-score threshold to open position
            exit_z_score: Z-score threshold to close position
            stop_loss_z_score: Stop loss z-score
            min_correlation: Minimum correlation to trade
        """
        self.symbol_a = symbol_a
        self.symbol_b = symbol_b
        self.pair_id = f"{symbol_a}_{symbol_b}"
        self.lookback_days = lookback_days
        self.entry_z_score = entry_z_score
        self.exit_z_score = exit_z_score
        self.stop_loss_z_score = stop_loss_z_score
        self.min_correlation = min_correlation
        
        # Historical data
        self.prices_a: List[Decimal] = []
        self.prices_b: List[Decimal] = []
        self.timestamps: List[datetime] = []
        
        # Calibration parameters
        self.spread_mean: Optional[float] = None
        self.spread_std: Optional[float] = None
        self.correlation: Optional[float] = None
        self.hedge_ratio: Optional[float] = None  # Beta from regression
        
        # Position state
        self.in_position = False
        self.position_type: Optional[str] = None  # "A_LONG_B_SHORT" or "A_SHORT_B_LONG"
        self.entry_spread: Optional[float] = None
        
    def update_prices(
        self,
        timestamp: datetime,
        price_a: Decimal,
        price_b: Decimal
    ) -> None:
        """
        Update price history
        
        Args:
            timestamp: Current time
            price_a: Price of symbol A
            price_b: Price of symbol B
        """
        self.timestamps.append(timestamp)
        self.prices_a.append(price_a)
        self.prices_b.append(price_b)
        
        # Keep only lookback period
        max_length = self.lookback_days * 24  # Assuming hourly or more frequent data
        if len(self.prices_a) > max_length:
            self.prices_a = self.prices_a[-max_length:]
            self.prices_b = self.prices_b[-max_length:]
            self.timestamps = self.timestamps[-max_length:]
        
        # Recalibrate if we have enough data
        if len(self.prices_a) >= min(20, self.lookback_days):
            self.calibrate()
    
    def calibrate(self) -> None:
        """
        Calibrate spread parameters
        
        Calculates:
        - Correlation between A and B
        - Hedge ratio (beta) via linear regression
        - Mean and std of spread
        """
        if len(self.prices_a) < 20:
            return
        
        # Convert to floats
        pa = [float(p) for p in self.prices_a]
        pb = [float(p) for p in self.prices_b]
        
        # Calculate returns (for correlation) -- guard against zero prices
        # Both series must be non-zero at same index to keep temporal alignment
        returns_a = []
        returns_b = []
        for i in range(1, len(pa)):
            if pa[i-1] != 0 and pb[i-1] != 0:
                returns_a.append((pa[i] - pa[i-1]) / pa[i-1])
                returns_b.append((pb[i] - pb[i-1]) / pb[i-1])
        
        # Correlation
        self.correlation = self._calculate_correlation(returns_a, returns_b)
        
        # Hedge ratio (simple: ratio of prices, or could use OLS regression)
        # Using ratio approach for simplicity
        ratios = [pa[i] / pb[i] for i in range(len(pa)) if pb[i] != 0]
        if ratios:
            self.hedge_ratio = statistics.mean(ratios)
        else:
            self.hedge_ratio = 1.0  # safe fallback when all pb values are zero
        
        # Calculate spread (price_a - hedge_ratio * price_b)
        spreads = [pa[i] - self.hedge_ratio * pb[i] for i in range(len(pa))]
        
        # Spread statistics
        self.spread_mean = statistics.mean(spreads)
        self.spread_std = statistics.stdev(spreads) if len(spreads) > 1 else 0
        
        logger.debug(f"Calibrated {self.pair_id}: corr={self.correlation:.3f}, "
                    f"hedge={self.hedge_ratio:.3f}, spread_mean={self.spread_mean:.1f}, "
                    f"spread_std={self.spread_std:.1f}")
    
    def _calculate_correlation(self, x: List[float], y: List[float]) -> float:
        """Calculate Pearson correlation coefficient"""
        if len(x) != len(y) or len(x) < 2:
            return 0.0
        
        n = len(x)
        mean_x = sum(x) / n
        mean_y = sum(y) / n
        
        numerator = sum((x[i] - mean_x) * (y[i] - mean_y) for i in range(n))
        
        var_x = sum((x[i] - mean_x) ** 2 for i in range(n))
        var_y = sum((y[i] - mean_y) ** 2 for i in range(n))
        
        if var_x == 0 or var_y == 0:
            return 0.0
        
        denominator = math.sqrt(var_x * var_y)
        return numerator / denominator if denominator != 0 else 0.0
    
    def calculate_z_score(self, price_a: Decimal, price_b: Decimal) -> Optional[float]:
        """
        Calculate z-score of current spread
        
        Z-score = (current_spread - mean_spread) / std_spread
        
        Args:
            price_a: Current price of A
            price_b: Current price of B
            
        Returns:
            Z-score, or None if not calibrated
        """
        if self.spread_mean is None or self.spread_std is None or self.hedge_ratio is None:
            return None
        
        if self.spread_std == 0:
            return 0.0
        
        # Current spread
        spread = float(price_a) - self.hedge_ratio * float(price_b)
        
        # Z-score
        z_score = (spread - self.spread_mean) / self.spread_std
        return z_score
    
    def generate_signal(
        self,
        timestamp: datetime,
        price_a: Decimal,
        price_b: Decimal
    ) -> Optional[PairSignal]:
        """
        Generate trading signal
        
        Args:
            timestamp: Current time
            price_a: Current price of A
            price_b: Current price of B
            
        Returns:
            PairSignal if signal generated, None otherwise
        """
        # Check if calibrated
        if self.correlation is None or self.correlation < self.min_correlation:
            return None
        
        # Calculate z-score
        z_score = self.calculate_z_score(price_a, price_b)
        if z_score is None:
            return None
        
        # Current spread and ratio
        spread = float(price_a) - self.hedge_ratio * float(price_b)
        ratio = float(price_a) / float(price_b) if price_b != 0 else 1.0
        
        signal = None
        
        # Entry signals
        if not self.in_position:
            # Spread too high: A overvalued, B undervalued -> SHORT A, LONG B
            if z_score > self.entry_z_score:
                signal = PairSignal(
                    timestamp=timestamp,
                    pair_id=self.pair_id,
                    symbol_long=self.symbol_b,
                    symbol_short=self.symbol_a,
                    signal_type="OPEN",
                    z_score=z_score,
                    spread=spread,
                    ratio=ratio,
                    confidence=min(abs(z_score) / 5.0, 1.0)
                )
                self.in_position = True
                self.position_type = "A_SHORT_B_LONG"
                self.entry_spread = spread
            
            # Spread too low: A undervalued, B overvalued -> LONG A, SHORT B
            elif z_score < -self.entry_z_score:
                signal = PairSignal(
                    timestamp=timestamp,
                    pair_id=self.pair_id,
                    symbol_long=self.symbol_a,
                    symbol_short=self.symbol_b,
                    signal_type="OPEN",
                    z_score=z_score,
                    spread=spread,
                    ratio=ratio,
                    confidence=min(abs(z_score) / 5.0, 1.0)
                )
                self.in_position = True
                self.position_type = "A_LONG_B_SHORT"
                self.entry_spread = spread
        
        # Exit signals
        else:
            should_exit = False
            
            # Mean reversion: spread returned to mean
            if abs(z_score) < self.exit_z_score:
                should_exit = True
            
            # Stop loss: spread diverged further
            elif abs(z_score) > self.stop_loss_z_score:
                should_exit = True
                logger.warning(f"Pairs trade stop loss: z-score={z_score:.2f}")
            
            # Position reversal: z-score crossed zero
            elif (self.position_type == "A_LONG_B_SHORT" and z_score > 0) or \
                 (self.position_type == "A_SHORT_B_LONG" and z_score < 0):
                should_exit = True
            
            if should_exit:
                # Close existing position
                if self.position_type == "A_LONG_B_SHORT":
                    symbol_long = self.symbol_a
                    symbol_short = self.symbol_b
                else:
                    symbol_long = self.symbol_b
                    symbol_short = self.symbol_a
                
                signal = PairSignal(
                    timestamp=timestamp,
                    pair_id=self.pair_id,
                    symbol_long=symbol_long,
                    symbol_short=symbol_short,
                    signal_type="CLOSE",
                    z_score=z_score,
                    spread=spread,
                    ratio=ratio,
                    confidence=1.0
                )
                self.in_position = False
                self.position_type = None
                self.entry_spread = None
        
        if signal:
            logger.info(f"Pairs signal: {signal}")
        
        return signal
    
    def get_hedge_quantities(
        self,
        position_value: Decimal
    ) -> Tuple[int, int]:
        """
        Calculate hedge quantities for dollar-neutral position
        
        Args:
            position_value: Total value to allocate to pair (e.g., 1M KRW)
            
        Returns:
            (quantity_a, quantity_b) for dollar-neutral hedge
        """
        if self.hedge_ratio is None or len(self.prices_a) == 0 or len(self.prices_b) == 0:
            return (0, 0)
        
        price_a = float(self.prices_a[-1])
        price_b = float(self.prices_b[-1])
        
        # Dollar-neutral: value_a = hedge_ratio * value_b
        # value_a + value_b = position_value
        # Solving: value_b = position_value / (1 + hedge_ratio)
        
        value_b = float(position_value) / (1 + self.hedge_ratio)
        value_a = float(position_value) - value_b
        
        qty_a = int(value_a / price_a) if price_a > 0 else 0
        qty_b = int(value_b / price_b) if price_b > 0 else 0
        
        return (qty_a, qty_b)


class PairsPortfolio:
    """
    Portfolio of multiple pairs
    
    Manages multiple pairs trading strategies simultaneously.
    """
    
    def __init__(self, max_pairs: int = 5):
        """
        Initialize pairs portfolio
        
        Args:
            max_pairs: Maximum concurrent pairs
        """
        self.max_pairs = max_pairs
        self.strategies: Dict[str, PairsTradingStrategy] = {}
        
    def add_pair(self, strategy: PairsTradingStrategy) -> None:
        """Add pairs trading strategy"""
        self.strategies[strategy.pair_id] = strategy
        logger.info(f"Added pair: {strategy.pair_id}")
    
    def remove_pair(self, pair_id: str) -> None:
        """Remove pair"""
        if pair_id in self.strategies:
            del self.strategies[pair_id]
            logger.info(f"Removed pair: {pair_id}")
    
    def update_all(
        self,
        timestamp: datetime,
        prices: Dict[str, Decimal]
    ) -> List[PairSignal]:
        """
        Update all pairs and collect signals
        
        Args:
            timestamp: Current time
            prices: Dict of symbol -> price
            
        Returns:
            List of signals from all pairs
        """
        signals = []
        
        for strategy in self.strategies.values():
            # Update prices
            if strategy.symbol_a in prices and strategy.symbol_b in prices:
                strategy.update_prices(
                    timestamp,
                    prices[strategy.symbol_a],
                    prices[strategy.symbol_b]
                )
                
                # Generate signal
                signal = strategy.generate_signal(
                    timestamp,
                    prices[strategy.symbol_a],
                    prices[strategy.symbol_b]
                )
                
                if signal:
                    signals.append(signal)
        
        return signals
    
    @property
    def active_pairs_count(self) -> int:
        """Number of pairs currently in position"""
        return sum(1 for s in self.strategies.values() if s.in_position)
