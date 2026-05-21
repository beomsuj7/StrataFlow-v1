"""
Professional Risk Management System
Implements portfolio-level risk controls and position sizing
"""
from decimal import Decimal, ROUND_HALF_UP
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import date
import math
from shared.core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class RiskLimits:
    """
    Portfolio-level risk limits
    
    These are hard constraints to prevent catastrophic losses
    """
    
    # Portfolio-level limits
    max_portfolio_risk_pct: Decimal = Decimal('0.20')  # Max 20% portfolio at risk
    max_position_size_pct: Decimal = Decimal('0.20')  # Max 20% in single position
    max_sector_exposure_pct: Decimal = Decimal('0.40')  # Max 40% in single sector
    max_correlation_exposure: Decimal = Decimal('0.50')  # Max 50% in correlated positions
    
    # Drawdown limits (circuit breakers)
    max_daily_loss_pct: Decimal = Decimal('0.05')  # Stop trading if lose 5% in a day
    max_drawdown_from_peak_pct: Decimal = Decimal('0.20')  # Stop if 20% drawdown from peak
    
    # Position limits
    min_position_value_krw: Decimal = Decimal('100000')  # Min 100k KRW per position
    max_positions: int = 10  # Max concurrent positions
    
    # Leverage limits (if using margin)
    max_leverage: Decimal = Decimal('1.0')  # 1.0 = no leverage, 2.0 = 2x leverage
    
    # Cash reserve
    min_cash_reserve_pct: Decimal = Decimal('0.10')  # Keep 10% cash at all times


@dataclass
class PositionSizingModel:
    """
    Professional position sizing using multiple methods
    
    Supports:
    - Fixed fractional (risk per trade)
    - Kelly Criterion (optimal f)
    - Volatility-based sizing
    """
    
    # Default sizing parameters
    default_risk_pct: Decimal = Decimal('0.02')  # Risk 2% per trade
    kelly_fraction: Decimal = Decimal('0.25')  # Use 1/4 Kelly (conservative)
    max_kelly_size_pct: Decimal = Decimal('0.10')  # Cap at 10% even with Kelly
    
    # ATR-based volatility sizing
    atr_target_risk_pct: Decimal = Decimal('0.01')  # Target 1% price risk
    
    def calculate_fixed_fractional_size(
        self,
        account_equity: Decimal,
        risk_per_trade_pct: Decimal,
        entry_price: Decimal,
        stop_loss_price: Decimal
    ) -> int:
        """
        Fixed Fractional Position Sizing
        
        Classic method: Risk fixed percentage of capital per trade
        
        Args:
            account_equity: Current account value
            risk_per_trade_pct: Percentage to risk (e.g., 0.02 for 2%)
            entry_price: Planned entry price
            stop_loss_price: Stop loss price
            
        Returns:
            Number of shares
        """
        if entry_price <= Decimal('0') or stop_loss_price <= Decimal('0'):
            logger.error("Invalid prices for position sizing")
            return 0
        
        # Calculate risk amount in currency
        risk_amount = account_equity * risk_per_trade_pct
        
        # Calculate risk per share
        risk_per_share = abs(entry_price - stop_loss_price)
        
        if risk_per_share == Decimal('0'):
            logger.warning("Zero risk per share, cannot size position")
            return 0
        
        # Calculate shares
        shares = int(risk_amount / risk_per_share)
        
        logger.debug(f"Fixed fractional: equity={account_equity}, risk={risk_amount}, "
                    f"risk/share={risk_per_share}, shares={shares}")
        
        return max(shares, 0)
    
    def calculate_kelly_size(
        self,
        account_equity: Decimal,
        win_rate: Decimal,
        avg_win_pct: Decimal,
        avg_loss_pct: Decimal,
        entry_price: Decimal
    ) -> int:
        """
        Kelly Criterion Position Sizing
        
        Optimal position size based on win rate and win/loss ratio
        Formula: f = (p * b - q) / b
        Where: p = win rate, q = loss rate, b = win/loss ratio
        
        Args:
            account_equity: Current account value
            win_rate: Historical win rate (0-1)
            avg_win_pct: Average win percentage (e.g., 0.15 for 15%)
            avg_loss_pct: Average loss percentage (absolute, e.g., 0.08 for 8%)
            entry_price: Entry price
            
        Returns:
            Number of shares
        """
        # Input validation
        if not (Decimal('0') < win_rate < Decimal('1')):
            logger.warning(f"Invalid win rate {win_rate}, using default sizing")
            return 0
        
        if avg_win_pct <= Decimal('0') or avg_loss_pct <= Decimal('0'):
            logger.warning("Invalid win/loss percentages, using default sizing")
            return 0
        
        # Calculate Kelly percentage
        loss_rate = Decimal('1') - win_rate
        win_loss_ratio = avg_win_pct / avg_loss_pct
        
        kelly_pct = (win_rate * win_loss_ratio - loss_rate) / win_loss_ratio
        
        # Apply Kelly fraction (conservative approach)
        adjusted_kelly_pct = kelly_pct * self.kelly_fraction
        
        # Cap at maximum
        position_size_pct = min(adjusted_kelly_pct, self.max_kelly_size_pct)
        
        # Ensure non-negative
        if position_size_pct <= Decimal('0'):
            logger.info("Kelly criterion suggests no position (negative expectancy)")
            return 0
        
        # Calculate shares
        position_value = account_equity * position_size_pct
        shares = int(position_value / entry_price)
        
        logger.debug(f"Kelly sizing: kelly={kelly_pct:.3f}, adjusted={adjusted_kelly_pct:.3f}, "
                    f"position_pct={position_size_pct:.3f}, shares={shares}")
        
        return max(shares, 0)
    
    def calculate_volatility_based_size(
        self,
        account_equity: Decimal,
        entry_price: Decimal,
        atr: Decimal,
        atr_multiplier: Decimal = Decimal('2.0')
    ) -> int:
        """
        ATR-Based Volatility Position Sizing
        
        Size position such that ATR-based risk equals target risk percentage
        
        Args:
            account_equity: Current account value
            entry_price: Entry price
            atr: Average True Range
            atr_multiplier: ATR multiple for stop distance (e.g., 2.0 for 2*ATR)
            
        Returns:
            Number of shares
        """
        if atr <= Decimal('0'):
            logger.error("Invalid ATR for volatility sizing")
            return 0
        
        # Calculate risk amount
        risk_amount = account_equity * self.atr_target_risk_pct
        
        # Calculate risk per share (ATR-based stop distance)
        risk_per_share = atr * atr_multiplier
        
        # Calculate shares
        shares = int(risk_amount / risk_per_share)
        
        logger.debug(f"Volatility sizing: atr={atr}, risk_per_share={risk_per_share}, "
                    f"shares={shares}")
        
        return max(shares, 0)


class RiskManager:
    """
    Portfolio Risk Manager
    
    Enforces portfolio-level risk limits and validates orders
    """
    
    def __init__(self, limits: Optional[RiskLimits] = None):
        """
        Initialize risk manager
        
        Args:
            limits: Risk limits configuration
        """
        self.limits = limits or RiskLimits()
        self.peak_equity = Decimal('0')
        self.daily_start_equity = Decimal('0')
        self.trading_halted = False
        self.halt_reason = ""
        
        logger.info("Initialized Risk Manager with limits: "
                   f"max_position={self.limits.max_position_size_pct*100}%, "
                   f"max_drawdown={self.limits.max_drawdown_from_peak_pct*100}%")
    
    def update_peak_equity(self, current_equity: Decimal) -> None:
        """Update peak equity for drawdown tracking"""
        if current_equity > self.peak_equity:
            self.peak_equity = current_equity
            logger.debug(f"New peak equity: {self.peak_equity:,.0f}")
    
    def start_trading_day(self, starting_equity: Decimal) -> None:
        """Mark start of trading day"""
        self.daily_start_equity = starting_equity
        self.update_peak_equity(starting_equity)
        logger.debug(f"Trading day started with equity: {starting_equity:,.0f}")
    
    def check_circuit_breakers(
        self, 
        current_equity: Decimal,
        current_date: date
    ) -> Tuple[bool, str]:
        """
        Check if any circuit breakers should halt trading
        
        Args:
            current_equity: Current portfolio value
            current_date: Current trading date
            
        Returns:
            Tuple of (should_halt, reason)
        """
        # Check if already halted
        if self.trading_halted:
            return True, self.halt_reason
        
        # Check daily loss limit
        if self.daily_start_equity > Decimal('0'):
            daily_loss_pct = (current_equity - self.daily_start_equity) / self.daily_start_equity
            if daily_loss_pct <= -self.limits.max_daily_loss_pct:
                self.trading_halted = True
                self.halt_reason = f"Daily loss limit exceeded: {daily_loss_pct*100:.2f}% on {current_date}"
                logger.critical(f"CIRCUIT BREAKER: {self.halt_reason}")
                return True, self.halt_reason
        
        # Check drawdown from peak
        if self.peak_equity > Decimal('0'):
            drawdown_pct = (current_equity - self.peak_equity) / self.peak_equity
            if drawdown_pct <= -self.limits.max_drawdown_from_peak_pct:
                self.trading_halted = True
                self.halt_reason = f"Max drawdown exceeded: {drawdown_pct*100:.2f}% from peak"
                logger.critical(f"CIRCUIT BREAKER: {self.halt_reason}")
                return True, self.halt_reason
        
        return False, ""
    
    def validate_order(
        self,
        symbol: str,
        order_value: Decimal,
        current_equity: Decimal,
        current_cash: Decimal,
        existing_positions_value: Decimal,
        num_positions: int
    ) -> Tuple[bool, str]:
        """
        Validate if order meets risk limits
        
        Args:
            symbol: Symbol to trade
            order_value: Value of proposed order
            current_equity: Current portfolio value
            current_cash: Available cash
            existing_positions_value: Value of existing positions
            num_positions: Number of current positions
            
        Returns:
            Tuple of (is_valid, reason)
        """
        # Check if trading is halted
        if self.trading_halted:
            return False, f"Trading halted: {self.halt_reason}"
        
        # Check minimum position size
        if order_value < self.limits.min_position_value_krw:
            return False, f"Order value {order_value:,.0f} below minimum {self.limits.min_position_value_krw:,.0f}"
        
        # Check max positions
        if num_positions >= self.limits.max_positions:
            return False, f"Maximum positions ({self.limits.max_positions}) reached"
        
        # Check position size limit
        position_size_pct = order_value / current_equity
        if position_size_pct > self.limits.max_position_size_pct:
            return False, (f"Position size {position_size_pct*100:.1f}% exceeds limit "
                          f"{self.limits.max_position_size_pct*100:.0f}%")
        
        # Check cash availability (including reserve)
        required_cash_reserve = current_equity * self.limits.min_cash_reserve_pct
        available_for_trading = current_cash - required_cash_reserve
        
        if order_value > available_for_trading:
            return False, (f"Insufficient cash: need {order_value:,.0f}, "
                          f"available {available_for_trading:,.0f} (after reserve)")
        
        # Check leverage
        total_position_value = existing_positions_value + order_value
        leverage = total_position_value / current_equity
        if leverage > self.limits.max_leverage:
            return False, f"Leverage {leverage:.2f}x exceeds limit {self.limits.max_leverage:.1f}x"
        
        return True, "Order validated"
    
    def calculate_safe_position_size(
        self,
        requested_shares: int,
        price: Decimal,
        current_equity: Decimal,
        current_cash: Decimal
    ) -> int:
        """
        Adjust position size to meet risk limits
        
        Args:
            requested_shares: Desired number of shares
            price: Entry price
            current_equity: Current portfolio value
            current_cash: Available cash
            
        Returns:
            Adjusted number of shares
        """
        # Calculate max by position size limit
        max_value_by_size = current_equity * self.limits.max_position_size_pct
        max_shares_by_size = int(max_value_by_size / price)
        
        # Calculate max by cash (with reserve)
        required_reserve = current_equity * self.limits.min_cash_reserve_pct
        available_cash = current_cash - required_reserve
        max_shares_by_cash = int(available_cash / price) if price > Decimal('0') else 0
        
        # Take minimum
        safe_shares = min(requested_shares, max_shares_by_size, max_shares_by_cash)
        
        if safe_shares < requested_shares:
            logger.info(f"Adjusted position size from {requested_shares} to {safe_shares} "
                       f"to meet risk limits")
        
        return max(safe_shares, 0)
    
    def reset_for_new_period(self) -> None:
        """Reset risk manager state for new trading period"""
        self.trading_halted = False
        self.halt_reason = ""
        logger.info("Risk manager reset for new period")


# ============================================================
# Advanced Risk Management Features (NEW)
# ============================================================

@dataclass
class AdaptiveStopLoss:
    """
    Adaptive stop-loss system that adjusts based on market volatility
    """
    initial_stop_price: Decimal
    trailing_stop_price: Decimal
    atr_multiplier: Decimal = Decimal('2.0')
    chandelier_exit: bool = True  # Use Chandelier Exit method
    
    def update_trailing_stop(
        self,
        current_price: Decimal,
        current_atr: Decimal,
        highest_price: Decimal,
        is_long: bool = True,
        lowest_price: Decimal | None = None,
    ) -> Decimal:
        """
        Update trailing stop based on ATR and price action
        
        Uses Chandelier Exit method:
          Long:  Stop = Highest High - (ATR × Multiplier)
          Short: Stop = Lowest Low  + (ATR × Multiplier)
        
        Args:
            current_price: Current market price
            current_atr: Current ATR value
            highest_price: Highest price since entry (used for longs)
            is_long: True for long position
            lowest_price: Lowest price since entry (used for shorts);
                          falls back to current_price if not provided.
            
        Returns:
            New stop price
        """
        if lowest_price is None:
            lowest_price = current_price

        if self.chandelier_exit:
            # Chandelier Exit
            if is_long:
                new_stop = highest_price - (current_atr * self.atr_multiplier)
            else:
                # Short: trail above the lowest low
                new_stop = lowest_price + (current_atr * self.atr_multiplier)
            
            # Only move stop in favorable direction
            if is_long:
                self.trailing_stop_price = max(self.trailing_stop_price, new_stop)
            else:
                self.trailing_stop_price = min(self.trailing_stop_price, new_stop)
        else:
            # Simple ATR trailing stop from current price
            if is_long:
                new_stop = current_price - (current_atr * self.atr_multiplier)
                self.trailing_stop_price = max(self.trailing_stop_price, new_stop)
            else:
                new_stop = current_price + (current_atr * self.atr_multiplier)
                self.trailing_stop_price = min(self.trailing_stop_price, new_stop)
        
        return self.trailing_stop_price
    
    def should_exit(self, current_price: Decimal, is_long: bool = True) -> bool:
        """Check if stop has been hit"""
        if is_long:
            return current_price <= self.trailing_stop_price
        else:
            return current_price >= self.trailing_stop_price


@dataclass
class ProfitLadder:
    """
    Tiered profit-taking system (scaling out of positions)
    
    Example: Take 33% profit at +10%, 33% at +20%, 33% at +30%
    """
    tiers: List[Tuple[Decimal, Decimal]]  # [(profit_pct, size_pct)]
    executed_tiers: List[int] = field(default_factory=list)
    initial_position_size: Optional[int] = None  # Captured on first execution
    
    def check_tier_execution(
        self,
        current_roi: Decimal,
        position_size: int
    ) -> Optional[Tuple[int, int, Decimal]]:
        """
        Check if any profit tier should be executed
        
        Args:
            current_roi: Current return on investment (e.g., 0.15 for 15%)
            position_size: Current position size in shares
            
        Returns:
            Tuple of (tier_index, shares_to_sell, profit_target) or None
        """
        # Capture the original position size on the very first call
        # so that every tier calculates shares from the same base.
        if self.initial_position_size is None:
            self.initial_position_size = position_size

        for i, (profit_target, size_pct) in enumerate(self.tiers):
            if i not in self.executed_tiers and current_roi >= profit_target:
                shares_to_sell = int(self.initial_position_size * size_pct)
                # Clamp to what is actually available
                shares_to_sell = min(shares_to_sell, position_size)
                self.executed_tiers.append(i)
                logger.info(f"Profit tier {i+1} triggered: selling {shares_to_sell} shares "
                           f"at {profit_target*100:.1f}% profit")
                return (i, shares_to_sell, profit_target)
        
        return None
    
    def reset(self):
        """Reset for new position"""
        self.executed_tiers.clear()
        self.initial_position_size = None
    
    @classmethod
    def create_aggressive_ladder(cls) -> 'ProfitLadder':
        """Quick profit-taking ladder"""
        return cls(tiers=[
            (Decimal('0.05'), Decimal('0.50')),  # 50% at +5%
            (Decimal('0.10'), Decimal('0.30')),  # 30% at +10%
            (Decimal('0.20'), Decimal('0.20')),  # 20% at +20%
        ])
    
    @classmethod
    def create_conservative_ladder(cls) -> 'ProfitLadder':
        """Let profits run ladder"""
        return cls(tiers=[
            (Decimal('0.15'), Decimal('0.33')),  # 33% at +15%
            (Decimal('0.30'), Decimal('0.33')),  # 33% at +30%
            (Decimal('0.50'), Decimal('0.34')),  # 34% at +50%
        ])
    
    @classmethod
    def create_balanced_ladder(cls) -> 'ProfitLadder':
        """Balanced approach"""
        return cls(tiers=[
            (Decimal('0.10'), Decimal('0.40')),  # 40% at +10%
            (Decimal('0.20'), Decimal('0.35')),  # 35% at +20%
            (Decimal('0.35'), Decimal('0.25')),  # 25% at +35%
        ])


@dataclass
class MAETracker:
    """
    Maximum Adverse Excursion (MAE) Tracker
    
    Tracks the worst drawdown experienced during a trade to optimize
    stop-loss placement in future trades.
    """
    entry_price: Decimal
    lowest_price: Decimal  # For long positions
    highest_price: Decimal  # For short positions
    max_adverse_excursion: Decimal = Decimal('0')
    max_favorable_excursion: Decimal = Decimal('0')
    is_long: bool = True
    
    def update(self, current_price: Decimal) -> None:
        """
        Update MAE/MFE tracking
        
        Args:
            current_price: Current market price
        """
        if self.is_long:
            # Track lowest price (worst case for long)
            if current_price < self.lowest_price:
                self.lowest_price = current_price
            
            # Track highest price (best case for long)
            if current_price > self.highest_price:
                self.highest_price = current_price
            
            # Calculate MAE (how far into the red did we go?)
            mae = (self.entry_price - self.lowest_price) / self.entry_price
            self.max_adverse_excursion = max(self.max_adverse_excursion, mae)
            
            # Calculate MFE (how far into profit did we go?)
            mfe = (self.highest_price - self.entry_price) / self.entry_price
            self.max_favorable_excursion = max(self.max_favorable_excursion, mfe)
        else:
            # Inverse logic for short positions
            if current_price > self.highest_price:
                self.highest_price = current_price
            
            if current_price < self.lowest_price:
                self.lowest_price = current_price
            
            mae = (self.highest_price - self.entry_price) / self.entry_price
            self.max_adverse_excursion = max(self.max_adverse_excursion, mae)
            
            mfe = (self.entry_price - self.lowest_price) / self.entry_price
            self.max_favorable_excursion = max(self.max_favorable_excursion, mfe)
    
    def get_summary(self) -> Dict[str, Decimal]:
        """
        Get MAE/MFE summary
        
        Returns:
            Dictionary with MAE and MFE percentages
        """
        return {
            'mae': self.max_adverse_excursion,
            'mfe': self.max_favorable_excursion,
            'mae_pct': self.max_adverse_excursion * Decimal('100'),
            'mfe_pct': self.max_favorable_excursion * Decimal('100'),
            'efficiency': (self.max_favorable_excursion / 
                          max(self.max_adverse_excursion, Decimal('0.001')))
        }
    
    @classmethod
    def analyze_trade_history(
        cls,
        trades: List['MAETracker']
    ) -> Dict[str, any]:
        """
        Analyze MAE across multiple trades to optimize stop-loss
        
        Args:
            trades: List of completed trades with MAE data
            
        Returns:
            Dictionary with statistics and recommendations
        """
        if not trades:
            return {}
        
        mae_values = [t.max_adverse_excursion for t in trades]
        mfe_values = [t.max_favorable_excursion for t in trades]
        
        # Separate winning and losing trades
        winning_trades = [t for t in trades if t.max_favorable_excursion > Decimal('0')]
        losing_trades = [t for t in trades if t.max_favorable_excursion <= Decimal('0')]
        
        # Calculate optimal stop (where it would have saved most losing trades
        # without stopping out winning trades)
        mae_sorted = sorted(mae_values)
        percentile_90 = mae_sorted[int(len(mae_sorted) * 0.9)] if mae_sorted else Decimal('0')
        
        return {
            'total_trades': len(trades),
            'avg_mae': sum(mae_values) / len(mae_values),
            'avg_mfe': sum(mfe_values) / len(mfe_values),
            'max_mae': max(mae_values),
            'max_mfe': max(mfe_values),
            'mae_90th_percentile': percentile_90,
            'recommended_stop_loss': percentile_90 * Decimal('1.1'),  # 10% buffer
            'win_rate': len(winning_trades) / len(trades) if trades else 0,
            'avg_winner_mae': (sum(t.max_adverse_excursion for t in winning_trades) / 
                              len(winning_trades) if winning_trades else Decimal('0')),
            'avg_loser_mae': (sum(t.max_adverse_excursion for t in losing_trades) / 
                             len(losing_trades) if losing_trades else Decimal('0')),
        }


class AdvancedRiskManager(RiskManager):
    """
    Extended Risk Manager with advanced features:
    - Adaptive ATR-based trailing stops
    - Tiered profit-taking (laddering)
    - MAE/MFE tracking for stop optimization
    """
    
    def __init__(self, limits: Optional[RiskLimits] = None):
        super().__init__(limits)
        self.mae_history: List[MAETracker] = []
        self._max_mae_history = 5000
        logger.info("Initialized Advanced Risk Manager with adaptive stops and profit ladders")
    
    def create_adaptive_stop(
        self,
        entry_price: Decimal,
        initial_atr: Decimal,
        atr_multiplier: Decimal = Decimal('2.0'),
        use_chandelier: bool = True,
        is_long: bool = True,
    ) -> AdaptiveStopLoss:
        """
        Create adaptive stop-loss for a new position
        
        Args:
            entry_price: Entry price
            initial_atr: ATR at entry
            atr_multiplier: ATR multiple for stop distance
            use_chandelier: Use Chandelier Exit method
            is_long: True for long position, False for short
            
        Returns:
            AdaptiveStopLoss instance
        """
        if is_long:
            initial_stop = entry_price - (initial_atr * atr_multiplier)
        else:
            # Short: stop ABOVE entry
            initial_stop = entry_price + (initial_atr * atr_multiplier)
        
        return AdaptiveStopLoss(
            initial_stop_price=initial_stop,
            trailing_stop_price=initial_stop,
            atr_multiplier=atr_multiplier,
            chandelier_exit=use_chandelier
        )
    
    def create_profit_ladder(
        self,
        style: str = 'balanced'
    ) -> ProfitLadder:
        """
        Create profit-taking ladder
        
        Args:
            style: 'aggressive', 'conservative', or 'balanced'
            
        Returns:
            ProfitLadder instance
        """
        if style == 'aggressive':
            return ProfitLadder.create_aggressive_ladder()
        elif style == 'conservative':
            return ProfitLadder.create_conservative_ladder()
        else:
            return ProfitLadder.create_balanced_ladder()
    
    def start_mae_tracking(
        self,
        entry_price: Decimal,
        is_long: bool = True
    ) -> MAETracker:
        """
        Start MAE/MFE tracking for new position
        
        Args:
            entry_price: Entry price
            is_long: True for long position
            
        Returns:
            MAETracker instance
        """
        return MAETracker(
            entry_price=entry_price,
            lowest_price=entry_price,
            highest_price=entry_price,
            is_long=is_long
        )
    
    def complete_mae_tracking(self, tracker: MAETracker) -> None:
        """Add completed trade to MAE history"""
        self.mae_history.append(tracker)
        if len(self.mae_history) > self._max_mae_history:
            self.mae_history = self.mae_history[-self._max_mae_history:]
        logger.debug(f"Trade completed: MAE={tracker.max_adverse_excursion*100:.2f}%, "
                    f"MFE={tracker.max_favorable_excursion*100:.2f}%")
    
    def get_optimized_stop_loss(self) -> Optional[Decimal]:
        """
        Get recommended stop-loss based on historical MAE analysis
        
        Returns:
            Recommended stop-loss percentage or None if insufficient data
        """
        if len(self.mae_history) < 20:  # Need at least 20 trades
            return None
        
        analysis = MAETracker.analyze_trade_history(self.mae_history)
        return analysis.get('recommended_stop_loss')
    
    def get_performance_metrics(self) -> Dict[str, any]:
        """
        Get comprehensive risk-adjusted performance metrics
        
        Returns:
            Dictionary with various performance metrics
        """
        if not self.mae_history:
            return {}
        
        mae_analysis = MAETracker.analyze_trade_history(self.mae_history)
        
        # Calculate Sharpe-like efficiency metric
        mfe_values = [t.max_favorable_excursion for t in self.mae_history]
        mae_values = [t.max_adverse_excursion for t in self.mae_history]
        
        avg_return = sum(mfe_values) / len(mfe_values) if mfe_values else Decimal('0')
        # Calculate standard deviation without numpy
        if len(mfe_values) > 1:
            mean_val = sum(float(v) for v in mfe_values) / len(mfe_values)
            variance = sum((float(v) - mean_val) ** 2 for v in mfe_values) / len(mfe_values)
            std_dev = Decimal(str(variance ** 0.5))
        else:
            std_dev = Decimal('1')
        
        risk_adjusted_return = avg_return / std_dev if std_dev > Decimal('0') else Decimal('0')
        
        return {
            **mae_analysis,
            'risk_adjusted_return': risk_adjusted_return,
            'avg_risk_reward_ratio': (mae_analysis.get('avg_mfe', Decimal('0')) / 
                                     max(mae_analysis.get('avg_mae', Decimal('0.001')), Decimal('0.001'))),
            'total_tracked_trades': len(self.mae_history)
        }


# ======================================================================
# KIS API Risk Data Helpers
# ======================================================================

class KISRiskDataProvider:
    """Fetch real-time risk-relevant data from KIS OpenAPI.

    Methods are all static + async so they can be called from the
    engine's async context without needing a persistent instance.
    """

    @staticmethod
    async def get_vi_status(symbol: str) -> Optional[Dict]:
        """Query VI (Volatility Interruption) status for a symbol.

        Uses ``inquire_vi_status`` (tr_id: FHKST130000C0).
        """
        try:
            import asyncio as _aio
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            result = await _aio.to_thread(dsf.inquire_vi_status, pdno=symbol)
            ka.smart_sleep()
            if result is not None and hasattr(result, "to_dict"):
                return result.to_dict(orient="records")[0] if not result.empty else None
            return result
        except Exception as exc:
            logger.warning("KIS VI status failed for %s: %s", symbol, exc)
            return None

    @staticmethod
    async def get_credit_balance(symbol: str) -> Optional[Dict]:
        """Fetch credit (margin) balance for a symbol.

        Uses ``credit_balance`` (tr_id: FHKST01010400).
        """
        try:
            import asyncio as _aio
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            result = await _aio.to_thread(dsf.credit_balance, pdno=symbol)
            ka.smart_sleep()
            if result is not None and hasattr(result, "to_dict"):
                return result.to_dict(orient="records")[0] if not result.empty else None
            return result
        except Exception as exc:
            logger.warning("KIS credit_balance failed for %s: %s", symbol, exc)
            return None

    @staticmethod
    async def get_short_sale_data(symbol: str) -> Optional[list]:
        """Fetch daily short sale data for a symbol.

        Uses ``daily_short_sale`` (tr_id: FHKST03010800).
        """
        try:
            import asyncio as _aio
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await _aio.to_thread(dsf.daily_short_sale, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS daily_short_sale failed for %s: %s", symbol, exc)
        return None
