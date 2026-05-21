"""
BSCustom Strategy Module
Refactored strategy logic from strategy_logic.py into a modular, configurable class.
Implements Trend Power Breakout strategy with Pyramiding and Averaging Down capabilities.
"""
import pandas as pd
import numpy as np
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Optional, List, Any
from datetime import datetime, date
from shared.core.logger import get_logger

from shared.core.config import settings

logger = get_logger(__name__)


@dataclass
class StrategyConfig:
    """Configuration for BSCustom Strategy"""
    # Capital Management
    initial_capital: Decimal = Decimal("10000000")
    max_positions: int = 10
    commission_rate: float = 0.003  # KRXFeeRates.BACKTEST_COMMISSION_RATE (conservative 0.3%)
    risk_pct_per_trade: float = 0.04
    max_allocation_per_stock: float = 0.20
    base_slippage: float = 0.0030
    
    def __post_init__(self):
        if not isinstance(self.initial_capital, Decimal):
            self.initial_capital = Decimal(str(self.initial_capital))
    
    # Strategy Parameters
    min_adx: float = 20
    atr_multiplier_sl: float = 1.5
    atr_multiplier_tp: float = 8.0
    
    # Entry Filters
    min_bar_idx: int = 5
    vol_ratio_min: float = 2
    rsi_min: float = 45
    rsi_max: float = 70
    disparity_max: float = 0.15
    upper_shadow_ratio: float = 0.5
    
    # Pyramiding & Averaging
    enable_add_on: bool = False
    max_pyramid_count: int = 2
    max_water_count: int = 1
    pyramid_roi_trigger: float = 0.03
    water_roi_trigger: float = -0.05
    add_size_factor: float = 1.0
    
    # Exit Rules
    trailing_big_roi: float = 0.25
    trailing_big_drawdown: float = 0.05
    trailing_mid_roi: float = 0.10
    trailing_mid_drawdown: float = 0.05
    profit_guard_roi: float = 0.05
    profit_guard_buffer: float = 0.01
    hard_stop_pct: float = -0.10
    time_cut_stall_days: int = 5
    time_cut_max_days: int = 20
    
    @classmethod
    def from_centralized_config(cls) -> "StrategyConfig":
        """Create StrategyConfig from centralized settings"""
        return cls(
            initial_capital=settings.strategy_initial_capital,
            max_positions=settings.strategy_max_positions,
            commission_rate=settings.strategy_commission_rate,
            risk_pct_per_trade=settings.strategy_risk_pct_per_trade,
            max_allocation_per_stock=settings.strategy_max_allocation_per_stock,
            base_slippage=settings.strategy_base_slippage,
            min_adx=settings.strategy_min_adx,
            atr_multiplier_sl=settings.strategy_atr_multiplier_sl,
            atr_multiplier_tp=settings.strategy_atr_multiplier_tp,
            min_bar_idx=settings.strategy_min_bar_idx,
            vol_ratio_min=settings.strategy_vol_ratio_min,
            rsi_min=settings.strategy_rsi_min,
            rsi_max=settings.strategy_rsi_max,
            disparity_max=settings.strategy_disparity_max,
            upper_shadow_ratio=settings.strategy_upper_shadow_ratio,
            enable_add_on=settings.strategy_enable_add_on,
            max_pyramid_count=settings.strategy_max_pyramid_count,
            max_water_count=settings.strategy_max_water_count,
            pyramid_roi_trigger=settings.strategy_pyramid_roi_trigger,
            water_roi_trigger=settings.strategy_water_roi_trigger,
            add_size_factor=settings.strategy_add_size_factor,
            trailing_big_roi=settings.strategy_trailing_big_roi,
            trailing_big_drawdown=settings.strategy_trailing_big_drawdown,
            trailing_mid_roi=settings.strategy_trailing_mid_roi,
            trailing_mid_drawdown=settings.strategy_trailing_mid_drawdown,
            profit_guard_roi=settings.strategy_profit_guard_roi,
            profit_guard_buffer=settings.strategy_profit_guard_buffer,
            hard_stop_pct=settings.strategy_hard_stop_pct,
            time_cut_stall_days=settings.strategy_time_cut_stall_days,
            time_cut_max_days=settings.strategy_time_cut_max_days,
        )


@dataclass
class Position:
    """Represents an open position"""
    symbol: str
    entry_date: date
    entry_price: Decimal
    qty: int
    atr_at_entry: float
    initial_stop_price: Decimal
    target_price: Decimal
    highest_price: Decimal
    last_add_price: Decimal
    pyramid_count: int = 0
    water_count: int = 0
    strategy_name: str = "BSCustom"
    
    def __post_init__(self):
        for field_name in ("entry_price", "initial_stop_price", "target_price", "highest_price", "last_add_price"):
            val = getattr(self, field_name)
            if not isinstance(val, Decimal):
                setattr(self, field_name, Decimal(str(val)))


class BSCustom:
    """
    BSCustom Backtesting Strategy
    
    Implements Trend Power Breakout strategy with:
    - Entry: 6-point scoring system (trend, volume, momentum, price action)
    - Position Management: Pyramiding (불타기) and Averaging Down (물타기)
    - Exit: Multi-tier trailing stops, ATR-based stop loss, time-based exits
    """
    
    def __init__(self, config: Optional[StrategyConfig] = None, use_centralized_config: bool = True):
        """
        Initialize BSCustom strategy
        
        Args:
            config: Strategy configuration. If None and use_centralized_config is True, 
                   loads from centralized settings. Otherwise uses default config.
            use_centralized_config: Whether to load from centralized config when config is None
        """
        if config is None:
            if use_centralized_config:
                self.config = StrategyConfig.from_centralized_config()
                logger.info("Loaded strategy configuration from centralized settings")
            else:
                self.config = StrategyConfig()
                logger.info("Using default strategy configuration")
        else:
            self.config = config
        
        self.name = "BSCustom"
        self.description = "Trend Power Breakout with Pyramiding/Averaging"
        
        # State tracking
        self.positions: Dict[str, Position] = {}
        self.last_entry_dates: Dict[str, date] = {}
        self.equity = self.config.initial_capital
        self.cash = self.config.initial_capital
        
        logger.info(f"Initialized {self.name} strategy with config: initial_capital={self.config.initial_capital:,.0f}")
    
    def check_entry_signal(
        self, 
        data: Dict[str, Any], 
        idx: int, 
        symbol: str,
        current_date: date
    ) -> Optional[str]:
        """
        Check if entry conditions are met
        
        Args:
            data: Market data dict with OHLCV and indicators
            idx: Current bar index
            symbol: Stock symbol
            current_date: Current date
            
        Returns:
            Signal name if entry conditions met, None otherwise
        """
        # 1. Basic filters
        if idx < self.config.min_bar_idx:
            return None
        
        # Prevent multiple entries same day
        if self.last_entry_dates.get(symbol) == current_date:
            return None
        
        # 2. Extract data
        close = data['close'][idx]
        open_p = data['open'][idx]
        high = data['high'][idx]
        low = data['low'][idx]
        vol_ratio = data['vol_ratio'][idx]
        
        ma20 = data['ma20']
        ma60 = data['ma60']
        rsi = data['rsi']
        adx = data['adx']
        vwap = data['vwap'][idx]
        
        # 3. Scoring system (6 conditions)
        score = 0
        
        # Check 1: Price alignment (close > ma20 > ma60)
        if close > ma20 > ma60:
            score += 1
        
        # Check 2: Trend strength (ADX)
        if adx >= self.config.min_adx:
            score += 1
        
        # Check 3: Safe oscillator levels (disparity & RSI)
        disparity = (close - ma20) / ma20
        if (disparity <= self.config.disparity_max and 
            self.config.rsi_min <= rsi <= self.config.rsi_max):
            score += 1
        
        # Check 4: Candle power (bullish with small upper shadow)
        body = close - open_p
        upper_shadow = high - close
        if (close > open_p and 
            close >= open_p * 1.008 and
            body > 0 and upper_shadow <= body * self.config.upper_shadow_ratio):
            score += 1
        
        # Check 5: Volume surge
        if vol_ratio >= self.config.vol_ratio_min:
            score += 1
        
        # Check 6: VWAP breakout
        if close >= vwap * 1.001:
            score += 1
        
        # Entry decision: Score >= 5 (5 of 6 conditions)
        if score >= 5:
            return "Trend_Power_Breakout"
        
        return None
    
    def check_add_on_signal(
        self, 
        position: Position, 
        data: Dict[str, Any], 
        idx: int
    ) -> Optional[str]:
        """
        Check if add-on (pyramid/water) conditions are met
        
        Args:
            position: Current position
            data: Market data
            idx: Current bar index
            
        Returns:
            Signal name if add-on conditions met, None otherwise
        """
        if not self.config.enable_add_on:
            return None
        
        # Extract data
        current_price = data['close'][idx]
        current_open = data['open'][idx]
        vwap = data['vwap'][idx]
        
        # Calculate ROI since last add (ratio -> float)
        _last_add = float(position.last_add_price)
        roi_since_last = (current_price - _last_add) / _last_add
        
        # 1. Pyramiding (불타기): Add to winning positions
        if position.pyramid_count < self.config.max_pyramid_count:
            if roi_since_last >= self.config.pyramid_roi_trigger:
                # Filters: Price above VWAP and bullish candle
                if current_price > vwap and current_price >= current_open:
                    return "Pyramid_Trend_Follow"
        
        # 2. Averaging Down (물타기): Add to losing positions at support
        if position.water_count < self.config.max_water_count:
            if roi_since_last <= self.config.water_roi_trigger:
                ma60 = data['ma60']
                rsi = data['rsi']
                
                # Safety check A: Price still above MA60 (trend intact)
                if current_price > ma60:
                    # Safety check B: Oversold RSI and bullish reversal candle
                    if rsi < 50 and current_price >= current_open:
                        return "Water_Dip_Buying"
        
        return None
    
    def check_exit_signal(
        self, 
        position: Position, 
        data: Dict[str, Any], 
        idx: int,
        current_date: date
    ) -> Optional[str]:
        """
        Check if exit conditions are met
        
        Args:
            position: Current position
            data: Market data
            idx: Current bar index
            current_date: Current date
            
        Returns:
            Exit signal name if conditions met, None otherwise
        """
        current_price = data['close'][idx]
        
        # Calculate hold period
        hold_days = (current_date - position.entry_date).days
        
        # Calculate ROI from average entry price (ratio -> float)
        _entry = float(position.entry_price)
        roi_pct = (current_price - _entry) / _entry
        
        # Update highest price
        if current_price > position.highest_price:
            position.highest_price = Decimal(str(current_price))
        
        # 1. Trailing Stop (profit protection)
        _highest = float(position.highest_price)
        if roi_pct >= self.config.trailing_big_roi:  # 25%+ profit
            if current_price <= _highest * (1 - self.config.trailing_big_drawdown):
                return "Trailing_Win_Big"
        
        elif roi_pct >= self.config.trailing_mid_roi:  # 10%+ profit
            if current_price <= _highest * (1 - self.config.trailing_mid_drawdown):
                return "Trailing_Win_Mid"
        
        elif roi_pct >= self.config.profit_guard_roi:  # 5%+ profit
            # Protect against break-even
            if current_price <= _entry * (1 + self.config.profit_guard_buffer):
                return "Profit_Guard"
        
        # 2. Stop Loss (loss limitation)
        # ATR-based dynamic stop
        if current_price <= float(position.initial_stop_price):
            return "Stop_Loss_ATR"
        
        # Hard stop loss
        if roi_pct <= self.config.hard_stop_pct:
            return "Hard_Stop_Limit"
        
        # 3. Time-based exits
        # Stalled position (no movement after N days)
        if hold_days >= self.config.time_cut_stall_days:
            if -0.01 <= roi_pct <= 0.01:
                return "Time_Cut_Stalled"
        
        # Maximum hold period exceeded
        if hold_days >= self.config.time_cut_max_days:
            return "Time_Cut_Max"
        
        return None
    
    def calculate_position_size(
        self, 
        price: Decimal, 
        atr: float,
        current_equity: Decimal
    ) -> int:
        """
        Calculate position size based on ATR and risk parameters
        
        Args:
            price: Entry price
            atr: Average True Range
            current_equity: Current portfolio equity
            
        Returns:
            Number of shares to buy
        """
        _price = price if isinstance(price, Decimal) else Decimal(str(price))
        _equity = current_equity if isinstance(current_equity, Decimal) else Decimal(str(current_equity))
        
        # Calculate risk amount
        risk_amount = _equity * Decimal(str(self.config.risk_pct_per_trade))
        
        # Calculate stop distance
        stop_distance = Decimal(str(atr * self.config.atr_multiplier_sl))
        
        # Calculate shares based on risk
        shares_by_risk = int(risk_amount / stop_distance) if stop_distance > 0 else 0
        
        # Calculate max allocation
        max_position_value = _equity * Decimal(str(self.config.max_allocation_per_stock))
        shares_by_allocation = int(max_position_value / _price) if _price > 0 else 0
        
        # Take the minimum
        shares = min(shares_by_risk, shares_by_allocation)
        
        return max(shares, 0)
    
    def create_position(
        self,
        symbol: str,
        entry_date: date,
        entry_price: Decimal,
        qty: int,
        atr: float
    ) -> Position:
        """
        Create a new position
        
        Args:
            symbol: Stock symbol
            entry_date: Entry date
            entry_price: Entry price
            qty: Quantity
            atr: Average True Range
            
        Returns:
            Position object
        """
        _entry = entry_price if isinstance(entry_price, Decimal) else Decimal(str(entry_price))
        # Calculate stop loss and target
        stop_distance = Decimal(str(atr * self.config.atr_multiplier_sl))
        target_distance = Decimal(str(atr * self.config.atr_multiplier_tp))
        
        position = Position(
            symbol=symbol,
            entry_date=entry_date,
            entry_price=_entry,
            qty=qty,
            atr_at_entry=atr,
            initial_stop_price=_entry - stop_distance,
            target_price=_entry + target_distance,
            highest_price=_entry,
            last_add_price=_entry,
            pyramid_count=0,
            water_count=0
        )
        
        return position
    
    def update_position_on_add(
        self,
        position: Position,
        add_price: Decimal,
        add_qty: int,
        signal_type: str
    ) -> None:
        """
        Update position after pyramiding or averaging down
        
        Args:
            position: Current position
            add_price: Additional buy price
            add_qty: Additional quantity
            signal_type: Type of add-on signal
        """
        _add = add_price if isinstance(add_price, Decimal) else Decimal(str(add_price))
        # Update average entry price
        total_cost = position.entry_price * position.qty + _add * add_qty
        total_qty = position.qty + add_qty
        position.entry_price = total_cost / total_qty
        position.qty = total_qty
        
        # Update last add price
        position.last_add_price = _add
        
        # Update counts
        if "Pyramid" in signal_type:
            position.pyramid_count += 1
        elif "Water" in signal_type:
            position.water_count += 1
        
        logger.info(f"Updated position {position.symbol}: {signal_type}, "
                   f"new avg price={position.entry_price:.2f}, qty={position.qty}")
    
    def get_filters(self) -> Dict[str, Any]:
        """
        Get current filter values for UI configuration
        
        Returns:
            Dictionary of filter parameters
        """
        return {
            "min_adx": self.config.min_adx,
            "rsi_range": [self.config.rsi_min, self.config.rsi_max],
            "vol_ratio_min": self.config.vol_ratio_min,
            "disparity_max": self.config.disparity_max,
            "atr_multiplier_sl": self.config.atr_multiplier_sl,
            "atr_multiplier_tp": self.config.atr_multiplier_tp,
            "enable_pyramiding": self.config.enable_add_on and self.config.max_pyramid_count > 0,
            "enable_averaging": self.config.enable_add_on and self.config.max_water_count > 0,
            "max_pyramid": self.config.max_pyramid_count,
            "max_water": self.config.max_water_count,
        }
    
    def update_filters(self, filters: Dict[str, Any]) -> None:
        """
        Update strategy filters from UI
        
        Args:
            filters: Dictionary of filter parameters to update
        """
        if "min_adx" in filters:
            self.config.min_adx = filters["min_adx"]
        if "rsi_range" in filters:
            self.config.rsi_min, self.config.rsi_max = filters["rsi_range"]
        if "vol_ratio_min" in filters:
            self.config.vol_ratio_min = filters["vol_ratio_min"]
        if "disparity_max" in filters:
            self.config.disparity_max = filters["disparity_max"]
        if "atr_multiplier_sl" in filters:
            self.config.atr_multiplier_sl = filters["atr_multiplier_sl"]
        if "atr_multiplier_tp" in filters:
            self.config.atr_multiplier_tp = filters["atr_multiplier_tp"]
        
        logger.info(f"Updated strategy filters: {filters}")
    
    def reset(self) -> None:
        """Reset strategy state"""
        self.positions = {}
        self.last_entry_dates = {}
        self.equity = self.config.initial_capital
        self.cash = self.config.initial_capital
        logger.info(f"Reset {self.name} strategy")
    
    def get_state(self) -> Dict[str, Any]:
        """
        Get current strategy state
        
        Returns:
            Dictionary with strategy state
        """
        return {
            "name": self.name,
            "description": self.description,
            "equity": float(self.equity),
            "cash": float(self.cash),
            "num_positions": len(self.positions),
            "config": self.config.__dict__
        }
