"""
Backtesting Simulator Engine
Runs trading strategies on historical 3-minute candle data with realistic execution simulation.

ENHANCED: Professional-grade financial execution with:
- Decimal precision for all monetary calculations
- Dynamic slippage based on market microstructure
- Comprehensive transaction costs (commissions, fees, taxes)
- Portfolio-level risk management
- Liquidity constraints validation
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, date, timedelta
from dataclasses import dataclass, field
from enum import Enum
from decimal import Decimal
from shared.core.logger import get_logger

from .bs_custom import BSCustom, StrategyConfig, Position

# Import professional financial models using relative imports
from ..services.financial_models import (
    TransactionCostModel, SlippageModel, LiquidityConstraints,
    MarketRegime, to_decimal, validate_price, validate_volume
)
from ..services.risk_management import RiskManager, RiskLimits, PositionSizingModel

logger = get_logger(__name__)


class OrderType(Enum):
    """Order types"""
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP = "STOP"


class OrderSide(Enum):
    """Order sides"""
    BUY = "BUY"
    SELL = "SELL"


@dataclass
class Order:
    """Represents a trading order - ENHANCED with Decimal precision"""
    symbol: str
    order_type: OrderType
    side: OrderSide
    qty: int
    price: Decimal  # Changed to Decimal for precision
    timestamp: datetime
    executed_price: Optional[Decimal] = None  # Changed to Decimal
    executed_qty: int = 0
    commission: Decimal = Decimal('0')  # Changed to Decimal
    slippage: Decimal = Decimal('0')  # Changed to Decimal
    exchange_fee: Decimal = Decimal('0')  # NEW: Exchange fees
    transaction_tax: Decimal = Decimal('0')  # NEW: Transaction tax
    status: str = "PENDING"  # PENDING, EXECUTED, CANCELLED
    signal_name: str = ""
    daily_volume: int = 0  # NEW: For liquidity validation


@dataclass
class Trade:
    """Represents a completed trade - ENHANCED with detailed cost breakdown"""
    symbol: str
    strategy: str
    entry_time: datetime
    entry_price: Decimal  # Changed to Decimal
    entry_qty: int
    exit_time: datetime
    exit_price: Decimal  # Changed to Decimal
    exit_qty: int
    pnl: Decimal  # Changed to Decimal
    return_pct: float
    hold_days: int
    exit_reason: str
    commission: Decimal = Decimal('0')  # Changed to Decimal
    slippage: Decimal = Decimal('0')  # Changed to Decimal
    exchange_fee: Decimal = Decimal('0')  # NEW: Exchange fees
    transaction_tax: Decimal = Decimal('0')  # NEW: Transaction tax
    pyramid_count: int = 0
    water_count: int = 0


@dataclass
class PortfolioSnapshot:
    """Portfolio state at a point in time - ENHANCED with Decimal precision"""
    timestamp: datetime
    cash: Decimal  # Changed to Decimal
    positions_value: Decimal  # Changed to Decimal
    equity: Decimal  # Changed to Decimal
    num_positions: int
    cumulative_max: Decimal = Decimal('0')  # Changed to Decimal
    drawdown_pct: float = 0.0
    daily_return_pct: float = 0.0


class BacktestingSimulator:
    """
    Backtesting Simulator Engine - PROFESSIONAL GRADE
    
    Features:
    - Supports multiple strategies (currently BSCustom)
    - 3-minute candle data simulation
    - ENHANCED: Decimal precision for all monetary calculations
    - ENHANCED: Dynamic slippage based on market microstructure
    - ENHANCED: Comprehensive transaction costs (commissions, fees, taxes)
    - ENHANCED: Portfolio-level risk management with circuit breakers
    - ENHANCED: Liquidity constraints validation
    - Position management with pyramiding and averaging
    - Comprehensive performance tracking
    """
    
    def __init__(
        self,
        strategy: BSCustom,
        initial_capital: float = 10_000_000,
        commission_rate: float = 0.003,  # KRXFeeRates.BACKTEST_COMMISSION_RATE (conservative 0.3%)
        slippage_rate: float = 0.003,  # Conservative backtest slippage
        use_enhanced_models: bool = True  # NEW: Toggle professional models
    ):
        """
        Initialize backtesting simulator
        
        Args:
            strategy: Trading strategy instance
            initial_capital: Starting capital
            commission_rate: Commission rate per trade (legacy, used if not enhanced)
            slippage_rate: Slippage rate per trade (legacy, used if not enhanced)
            use_enhanced_models: Use professional-grade financial models
        """
        self.strategy = strategy
        self.initial_capital = to_decimal(initial_capital)
        self.use_enhanced_models = use_enhanced_models
        
        # Legacy rates for backward compatibility
        self.legacy_commission_rate = commission_rate
        self.legacy_slippage_rate = slippage_rate
        
        # Professional financial models (ENHANCED)
        if use_enhanced_models:
            self.transaction_model = TransactionCostModel()
            self.slippage_model = SlippageModel()
            self.liquidity_constraints = LiquidityConstraints()
            self.risk_manager = RiskManager()
            self.position_sizer = PositionSizingModel()
            logger.info("Initialized with PROFESSIONAL-GRADE financial models")
        else:
            logger.info("Initialized with legacy financial models")
        
        # Portfolio state (ENHANCED with Decimal)
        self.cash = self.initial_capital
        self.equity = self.initial_capital
        self.positions: Dict[str, Position] = {}
        
        # Trading history
        self.orders: List[Order] = []
        self.trades: List[Trade] = []
        self.snapshots: List[PortfolioSnapshot] = []
        
        # Performance tracking (ENHANCED with Decimal)
        self.cumulative_max_equity = self.initial_capital
        self.max_drawdown_pct = Decimal('0')  # Most negative drawdown observed
        
        # Risk tracking
        self.total_commission_paid = Decimal('0')
        self.total_slippage_cost = Decimal('0')
        self.total_tax_paid = Decimal('0')
        
        logger.info(f"Initialized BacktestingSimulator with strategy: {strategy.name}, "
                   f"capital: {initial_capital:,.0f}")
    
    def load_candle_data(
        self,
        symbol: str,
        start_date: date,
        end_date: date,
        db_connection
    ) -> pd.DataFrame:
        """
        Load 3-minute candle data from database
        
        Args:
            symbol: Stock symbol
            start_date: Start date
            end_date: End date
            db_connection: Database connection
            
        Returns:
            DataFrame with candle data
        """
        query = """
        SELECT 
            time, symbol, open_price, high_price, low_price, close_price,
            volume, vwap, bar_index
        FROM stock_candles_3m
        WHERE symbol = %s 
            AND time >= %s 
            AND time < %s + INTERVAL '1 day'
        ORDER BY time
        """
        
        df = pd.read_sql_query(
            query, 
            db_connection,
            params=[symbol, start_date, end_date]
        )
        
        if df.empty:
            logger.warning(f"No candle data found for {symbol} between {start_date} and {end_date}")
        
        return df
    
    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate technical indicators for candle data
        
        Args:
            df: DataFrame with OHLCV data
            
        Returns:
            DataFrame with added indicators
        """
        # Moving averages
        df['ma5'] = df['close_price'].rolling(window=5).mean()
        df['ma10'] = df['close_price'].rolling(window=10).mean()
        df['ma20'] = df['close_price'].rolling(window=20).mean()
        df['ma60'] = df['close_price'].rolling(window=60).mean()
        
        # RSI
        delta = df['close_price'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / (loss + 1e-10)
        df['rsi'] = 100 - (100 / (1 + rs))
        
        # ATR
        high_low = df['high_price'] - df['low_price']
        high_close = np.abs(df['high_price'] - df['close_price'].shift())
        low_close = np.abs(df['low_price'] - df['close_price'].shift())
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = ranges.max(axis=1)
        df['atr'] = true_range.rolling(14).mean()
        
        # ADX
        df['adx'] = self._calculate_adx(df)
        
        # Volume ratio
        df['vol_ma20'] = df['volume'].rolling(window=20).mean()
        df['vol_ratio'] = df['volume'] / df['vol_ma20']
        
        return df
    
    def _calculate_adx(self, df: pd.DataFrame, period: int = 14) -> pd.Series:
        """Calculate ADX indicator"""
        high_diff = df['high_price'].diff()
        low_diff = -df['low_price'].diff()
        
        pos_dm = high_diff.where((high_diff > low_diff) & (high_diff > 0), 0)
        neg_dm = low_diff.where((low_diff > high_diff) & (low_diff > 0), 0)
        
        tr = pd.concat([
            df['high_price'] - df['low_price'],
            (df['high_price'] - df['close_price'].shift()).abs(),
            (df['low_price'] - df['close_price'].shift()).abs()
        ], axis=1).max(axis=1)
        
        atr = tr.rolling(period).mean()
        pos_di = 100 * (pos_dm.rolling(period).mean() / atr)
        neg_di = 100 * (neg_dm.rolling(period).mean() / atr)
        
        dx = 100 * (pos_di - neg_di).abs() / (pos_di + neg_di)
        adx = dx.rolling(period).mean()
        
        return adx
    
    def execute_order(
        self,
        order: Order,
        current_bar: pd.Series
    ) -> bool:
        """
        Execute a trading order - ENHANCED with professional financial models
        
        Args:
            order: Order to execute
            current_bar: Current market data bar
            
        Returns:
            True if order executed successfully
        """
        try:
            # Validate price and volume (ENHANCED)
            price_decimal = to_decimal(order.price)
            if not validate_price(price_decimal, order.symbol):
                order.status = "CANCELLED"
                logger.warning(f"Order cancelled: Invalid price {price_decimal} for {order.symbol}")
                return False
            
            volume = int(current_bar.get('volume', 0))
            if not validate_volume(volume, order.symbol):
                logger.warning(f"Suspicious volume {volume} for {order.symbol}")
            
            if self.use_enhanced_models:
                # PROFESSIONAL EXECUTION with dynamic costs
                return self._execute_order_enhanced(order, current_bar, price_decimal, volume)
            else:
                # Legacy execution (backward compatibility)
                return self._execute_order_legacy(order, current_bar, price_decimal)
                
        except Exception as e:
            logger.error(f"Error executing order: {e}", exc_info=True)
            order.status = "FAILED"
            return False
    
    def _execute_order_enhanced(
        self,
        order: Order,
        current_bar: pd.Series,
        price: Decimal,
        volume: int
    ) -> bool:
        """Execute order with professional financial models"""
        
        # 1. Validate liquidity constraints
        daily_volume = int(current_bar.get('vol_ma20', volume) * 20)  # Approximate daily volume
        liquidity_check = self.liquidity_constraints.validate_order_size(
            order.qty, daily_volume
        )
        
        if not liquidity_check['is_valid']:
            logger.warning(f"Liquidity constraint: {liquidity_check['reason']}")
            # Adjust to recommended size
            order.qty = liquidity_check['recommended_qty']
            if order.qty == 0:
                order.status = "CANCELLED"
                return False
        
        # 2. Determine market regime (for slippage calculation)
        # Heuristic: based on daily volume
        if daily_volume > 1_000_000:
            regime = MarketRegime.HIGH_LIQUIDITY
        elif daily_volume > 100_000:
            regime = MarketRegime.MEDIUM_LIQUIDITY
        else:
            regime = MarketRegime.LOW_LIQUIDITY
        
        # 3. Calculate dynamic slippage
        slippage_result = self.slippage_model.calculate_slippage(
            price=price,
            quantity=order.qty,
            daily_volume=daily_volume,
            market_regime=regime,
            is_buy=(order.side == OrderSide.BUY)
        )
        
        execution_price = slippage_result['execution_price']
        total_slippage_cost = slippage_result['total_slippage'] * Decimal(str(order.qty))
        
        # 4. Calculate transaction costs
        trade_value = execution_price * Decimal(str(order.qty))
        
        if order.side == OrderSide.BUY:
            costs = self.transaction_model.calculate_buy_costs(
                execution_price, order.qty, trade_value
            )
            total_cost = trade_value + costs['total_cost']
            
            # Check if enough cash (CRITICAL: prevent trading with non-existent funds)
            if total_cost > self.cash:
                logger.warning(f"Insufficient cash for order: {order.symbol}, "
                             f"required={float(total_cost):,.0f}, available={float(self.cash):,.0f}")
                order.status = "CANCELLED"
                return False
            
            # Validate with risk manager
            is_valid, reason = self.risk_manager.validate_order(
                symbol=order.symbol,
                order_value=trade_value,
                current_equity=self.equity,
                current_cash=self.cash,
                existing_positions_value=sum(
                    to_decimal(pos.qty * pos.entry_price) for pos in self.positions.values()
                ),
                num_positions=len(self.positions)
            )
            
            if not is_valid:
                logger.warning(f"Risk check failed: {reason}")
                order.status = "CANCELLED"
                return False
            
            # Execute buy
            self.cash -= total_cost
            order.executed_price = execution_price
            order.executed_qty = order.qty
            order.commission = costs['commission']
            order.exchange_fee = costs['exchange_fee']
            order.slippage = total_slippage_cost
            order.status = "EXECUTED"
            
            # Track costs
            self.total_commission_paid += costs['commission']
            self.total_slippage_cost += abs(total_slippage_cost)
            
            logger.debug(f"BUY executed: {order.symbol} {order.qty}@{float(execution_price):.2f}, "
                        f"costs={float(costs['total_cost']):,.0f}")
            
        else:  # SELL
            # Calculate realized gain for tax purposes
            position = self.positions.get(order.symbol)
            realized_gain = None
            if position:
                entry_value = to_decimal(position.entry_price * position.qty)
                exit_value = execution_price * Decimal(str(order.qty))
                realized_gain = exit_value - entry_value
            
            costs = self.transaction_model.calculate_sell_costs(
                execution_price, order.qty, trade_value, realized_gain
            )
            
            total_proceeds = trade_value - costs['total_cost']
            
            # Execute sell
            self.cash += total_proceeds
            order.executed_price = execution_price
            order.executed_qty = order.qty
            order.commission = costs['commission']
            order.exchange_fee = costs['exchange_fee']
            order.transaction_tax = costs['transaction_tax']
            order.slippage = total_slippage_cost
            order.status = "EXECUTED"
            
            # Track costs
            self.total_commission_paid += costs['commission']
            self.total_slippage_cost += abs(total_slippage_cost)
            self.total_tax_paid += costs['transaction_tax']
            if 'capital_gains_tax' in costs:
                self.total_tax_paid += costs['capital_gains_tax']
            
            logger.debug(f"SELL executed: {order.symbol} {order.qty}@{float(execution_price):.2f}, "
                        f"proceeds={float(total_proceeds):,.0f}")
        
        return True
    
    def _execute_order_legacy(
        self,
        order: Order,
        current_bar: pd.Series,
        price: Decimal
    ) -> bool:
        """Legacy execution method for backward compatibility"""
        # Calculate execution price with fixed slippage
        if order.side == OrderSide.BUY:
            slippage = price * Decimal(str(self.legacy_slippage_rate))
            execution_price = price + slippage
        else:
            slippage = price * Decimal(str(self.legacy_slippage_rate))
            execution_price = price - slippage
        
        # Calculate commission
        commission = execution_price * Decimal(str(order.qty)) * Decimal(str(self.legacy_commission_rate))
        
        # Calculate total cost/proceeds
        if order.side == OrderSide.BUY:
            total_cost = execution_price * Decimal(str(order.qty)) + commission
            
            # Check if enough cash
            if total_cost > self.cash:
                logger.warning(f"Insufficient cash for order: {order.symbol}, "
                             f"required={float(total_cost):.2f}, available={float(self.cash):.2f}")
                order.status = "CANCELLED"
                return False
            
            # Execute buy
            self.cash -= total_cost
            order.executed_price = execution_price
            order.executed_qty = order.qty
            order.commission = commission
            order.slippage = slippage * Decimal(str(order.qty))
            order.status = "EXECUTED"
            
            logger.debug(f"BUY executed: {order.symbol} {order.qty}@{float(execution_price):.2f}")
            
        else:  # SELL
            total_proceeds = execution_price * Decimal(str(order.qty)) - commission
            
            # Execute sell
            self.cash += total_proceeds
            order.executed_price = execution_price
            order.executed_qty = order.qty
            order.commission = commission
            order.slippage = slippage * Decimal(str(order.qty))
            order.status = "EXECUTED"
            
            logger.debug(f"SELL executed: {order.symbol} {order.qty}@{float(execution_price):.2f}")
        
        return True
    
    def run_backtest(
        self,
        symbols: List[str],
        start_date: date,
        end_date: date,
        db_connection
    ) -> Dict[str, Any]:
        """
        Run backtest simulation - ENHANCED with risk management
        
        Args:
            symbols: List of symbols to trade
            start_date: Backtest start date
            end_date: Backtest end date
            db_connection: Database connection for loading data
            
        Returns:
            Dictionary with backtest results
        """
        logger.info(f"Starting backtest: {start_date} to {end_date}, symbols: {symbols}")
        
        # Reset strategy and simulator
        self.strategy.reset()
        self.cash = self.initial_capital
        self.equity = self.initial_capital
        self.positions = {}
        self.orders = []
        self.trades = []
        self.snapshots = []
        
        # Reset cost tracking
        self.total_commission_paid = Decimal('0')
        self.total_slippage_cost = Decimal('0')
        self.total_tax_paid = Decimal('0')
        
        # Initialize risk management
        if self.use_enhanced_models:
            self.risk_manager.update_peak_equity(self.initial_capital)
            self.risk_manager.start_trading_day(self.initial_capital)
        
        # Load and process data for each symbol
        symbol_data = {}
        for symbol in symbols:
            df = self.load_candle_data(symbol, start_date, end_date, db_connection)
            if not df.empty:
                df = self.calculate_indicators(df)
                symbol_data[symbol] = df
                logger.info(f"Loaded {len(df)} candles for {symbol}")
        
        if not symbol_data:
            logger.error("No data loaded for any symbols")
            return self._generate_results()
        
        # Simulate trading day by day
        current_date = start_date
        while current_date <= end_date:
            # Start of trading day (ENHANCED)
            if self.use_enhanced_models:
                self.risk_manager.start_trading_day(self.equity)
            
            # Check circuit breakers (ENHANCED)
            if self.use_enhanced_models:
                should_halt, reason = self.risk_manager.check_circuit_breakers(
                    self.equity, current_date
                )
                if should_halt:
                    logger.critical(f"Trading halted on {current_date}: {reason}")
                    break
            
            self._simulate_trading_day(current_date, symbol_data)
            current_date += timedelta(days=1)
        
        # Close all remaining positions
        self._close_all_positions(end_date, symbol_data)
        
        results = self._generate_results()
        logger.info(f"Backtest completed: {len(self.trades)} trades, "
                   f"final equity: {float(self.equity):,.0f}")
        
        return results
    
    def _simulate_trading_day(
        self,
        trade_date: date,
        symbol_data: Dict[str, pd.DataFrame]
    ) -> None:
        """Simulate one trading day"""
        # Process each symbol's candles for this day
        for symbol, df in symbol_data.items():
            day_df = df[df['time'].dt.date == trade_date]
            
            if day_df.empty:
                continue
            
            # Process each 3-minute bar
            for idx, bar in day_df.iterrows():
                self._process_bar(symbol, bar, trade_date)
        
        # Take daily snapshot
        self._take_snapshot(trade_date)
    
    def _process_bar(
        self,
        symbol: str,
        bar: pd.Series,
        trade_date: date
    ) -> None:
        """Process a single 3-minute bar"""
        # Check for exit signals on existing positions
        if symbol in self.positions:
            position = self.positions[symbol]
            
            # Prepare data dict for strategy
            data_dict = self._prepare_data_dict(bar)
            
            exit_signal = self.strategy.check_exit_signal(
                position, data_dict, 0, trade_date
            )
            
            if exit_signal:
                self._close_position(symbol, bar, exit_signal)
                return
            
            # Check for add-on signals
            add_signal = self.strategy.check_add_on_signal(
                position, data_dict, 0
            )
            
            if add_signal:
                self._add_to_position(symbol, bar, add_signal)
        
        # Check for entry signals
        else:
            data_dict = self._prepare_data_dict(bar)
            entry_signal = self.strategy.check_entry_signal(
                data_dict, 0, symbol, trade_date
            )
            
            if entry_signal:
                self._open_position(symbol, bar, entry_signal, trade_date)
    
    def _prepare_data_dict(self, bar: pd.Series) -> Dict[str, Any]:
        """Prepare data dictionary for strategy methods"""
        return {
            'close': [bar['close_price']],
            'open': [bar['open_price']],
            'high': [bar['high_price']],
            'low': [bar['low_price']],
            'volume': [bar['volume']],
            'vwap': [bar.get('vwap', bar['close_price'])],
            'vol_ratio': [bar.get('vol_ratio', 1.0)],
            'ma20': bar.get('ma20', bar['close_price']),
            'ma60': bar.get('ma60', bar['close_price']),
            'rsi': bar.get('rsi', 50),
            'adx': bar.get('adx', 20),
            'atr': bar.get('atr', bar['close_price'] * 0.02),
        }
    
    def _open_position(
        self,
        symbol: str,
        bar: pd.Series,
        signal: str,
        trade_date: date
    ) -> None:
        """Open a new position - ENHANCED with Decimal precision"""
        price = to_decimal(bar['close_price'])
        # Keep ATR in Decimal precision
        atr_value = bar.get('atr')
        if atr_value is None or pd.isna(atr_value):
            atr = price * Decimal('0.02')  # Fallback: 2% of price
        else:
            atr = to_decimal(atr_value)
        
        # Calculate position size
        qty = self.strategy.calculate_position_size(price, float(atr), self.equity)
        
        if qty <= 0:
            logger.debug(f"Skip entry for {symbol}: qty={qty}")
            return
        
        # ENHANCED: Adjust position size with risk manager
        if self.use_enhanced_models:
            qty = self.risk_manager.calculate_safe_position_size(
                qty, price, self.equity, self.cash
            )
            if qty <= 0:
                logger.debug(f"Skip entry for {symbol}: qty adjusted to 0 by risk manager")
                return
        
        # Create and execute buy order
        order = Order(
            symbol=symbol,
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            qty=qty,
            price=price,
            timestamp=bar['time'],
            signal_name=signal,
            daily_volume=int(bar.get('vol_ma20', bar.get('volume', 0)) * 20)
        )
        
        if self.execute_order(order, bar):
            # Create position
            position = self.strategy.create_position(
                symbol, trade_date, order.executed_price, qty, float(atr)
            )
            self.positions[symbol] = position
            self.strategy.last_entry_dates[symbol] = trade_date
            self.orders.append(order)
            
            logger.info(f"Opened position: {symbol} {qty}@{float(order.executed_price):.2f}, "
                       f"signal={signal}")
    
    def _add_to_position(
        self,
        symbol: str,
        bar: pd.Series,
        signal: str
    ) -> None:
        """Add to existing position (pyramid/water) - ENHANCED"""
        position = self.positions[symbol]
        price = to_decimal(bar['close_price'])
        
        # Calculate add size (same as initial or scaled)
        add_qty = int(position.qty * self.strategy.config.add_size_factor)
        
        if add_qty <= 0:
            return
        
        # Create and execute buy order
        order = Order(
            symbol=symbol,
            order_type=OrderType.MARKET,
            side=OrderSide.BUY,
            qty=add_qty,
            price=price,
            timestamp=bar['time'],
            signal_name=signal,
            daily_volume=int(bar.get('vol_ma20', bar.get('volume', 0)) * 20)
        )
        
        if self.execute_order(order, bar):
            # Update position
            self.strategy.update_position_on_add(
                position, order.executed_price, add_qty, signal
            )
            self.orders.append(order)
            
            logger.info(f"Added to position: {symbol} +{add_qty}@{float(order.executed_price):.2f}, "
                       f"signal={signal}")
    
    def _close_position(
        self,
        symbol: str,
        bar: pd.Series,
        exit_reason: str
    ) -> None:
        """Close an existing position - ENHANCED with detailed cost tracking"""
        position = self.positions[symbol]
        price = to_decimal(bar['close_price'])
        
        # Create and execute sell order
        order = Order(
            symbol=symbol,
            order_type=OrderType.MARKET,
            side=OrderSide.SELL,
            qty=position.qty,
            price=price,
            timestamp=bar['time'],
            signal_name=exit_reason,
            daily_volume=int(bar.get('vol_ma20', bar.get('volume', 0)) * 20)
        )
        
        if self.execute_order(order, bar):
            # Calculate P&L with Decimal precision
            entry_price_dec = to_decimal(position.entry_price)
            pnl = (order.executed_price - entry_price_dec) * Decimal(str(position.qty))
            pnl -= order.commission + order.slippage + order.exchange_fee + order.transaction_tax
            return_pct = float((order.executed_price - entry_price_dec) / entry_price_dec)
            
            # Create trade record
            trade = Trade(
                symbol=symbol,
                strategy=self.strategy.name,
                entry_time=bar['time'],  # Simplified, should track actual entry time
                entry_price=entry_price_dec,
                entry_qty=position.qty,
                exit_time=bar['time'],
                exit_price=order.executed_price,
                exit_qty=position.qty,
                pnl=pnl,
                return_pct=return_pct,
                hold_days=(bar['time'].date() - position.entry_date).days,
                exit_reason=exit_reason,
                commission=order.commission,
                slippage=order.slippage,
                exchange_fee=order.exchange_fee,
                transaction_tax=order.transaction_tax,
                pyramid_count=position.pyramid_count,
                water_count=position.water_count
            )
            
            self.trades.append(trade)
            self.orders.append(order)
            del self.positions[symbol]
            
            logger.info(f"Closed position: {symbol} {position.qty}@{float(order.executed_price):.2f}, "
                       f"pnl={float(pnl):,.0f}, reason={exit_reason}")
    
    def _close_all_positions(
        self,
        end_date: date,
        symbol_data: Dict[str, pd.DataFrame]
    ) -> None:
        """Close all remaining positions at end of backtest"""
        for symbol in list(self.positions.keys()):
            df = symbol_data.get(symbol)
            if df is not None and not df.empty:
                last_bar = df.iloc[-1]
                self._close_position(symbol, last_bar, "Backtest_End")
    
    def _take_snapshot(self, trade_date: date) -> None:
        """Take portfolio snapshot - ENHANCED with Decimal precision"""
        positions_value = sum(
            to_decimal(pos.qty * pos.entry_price) for pos in self.positions.values()
        )
        equity = self.cash + positions_value
        
        # Update risk manager (ENHANCED)
        if self.use_enhanced_models:
            self.risk_manager.update_peak_equity(equity)
        
        # Update cumulative max and drawdown
        self.cumulative_max_equity = max(self.cumulative_max_equity, equity)
        drawdown_pct = float((equity - self.cumulative_max_equity) / self.cumulative_max_equity * 100)
        self.max_drawdown_pct = min(to_decimal(self.max_drawdown_pct), to_decimal(drawdown_pct))
        
        # Calculate daily return
        daily_return = 0.0
        if self.snapshots:
            prev_equity = self.snapshots[-1].equity
            daily_return = float((equity - prev_equity) / prev_equity * 100)
        
        snapshot = PortfolioSnapshot(
            timestamp=datetime.combine(trade_date, datetime.min.time()),
            cash=self.cash,
            positions_value=positions_value,
            equity=equity,
            num_positions=len(self.positions),
            cumulative_max=self.cumulative_max_equity,
            drawdown_pct=drawdown_pct,
            daily_return_pct=daily_return
        )
        
        self.snapshots.append(snapshot)
        self.equity = equity
    
    def _generate_results(self) -> Dict[str, Any]:
        """Generate backtest results summary - ENHANCED with detailed cost breakdown"""
        if not self.trades:
            return {
                "summary": {
                    "total_trades": 0,
                    "final_equity": float(self.equity),
                    "total_return_pct": 0,
                },
                "trades": [],
                "snapshots": []
            }
        
        # Calculate metrics
        winning_trades = [t for t in self.trades if t.pnl > Decimal('0')]
        losing_trades = [t for t in self.trades if t.pnl <= Decimal('0')]
        
        total_pnl = sum(t.pnl for t in self.trades)
        avg_pnl = total_pnl / Decimal(str(len(self.trades)))
        
        win_rate = len(winning_trades) / len(self.trades) * 100 if self.trades else 0
        
        avg_win = sum(t.pnl for t in winning_trades) / Decimal(str(len(winning_trades))) if winning_trades else Decimal('0')
        avg_loss = sum(t.pnl for t in losing_trades) / Decimal(str(len(losing_trades))) if losing_trades else Decimal('0')
        
        losing_sum = sum(t.pnl for t in losing_trades)
        profit_factor = abs(float(sum(t.pnl for t in winning_trades) / losing_sum)) if losing_trades and losing_sum != Decimal('0') else 0
        
        total_return_pct = float((self.equity - self.initial_capital) / self.initial_capital * 100)
        
        # Calculate total costs (ENHANCED)
        total_commission = sum(o.commission for o in self.orders)
        total_slippage = sum(abs(o.slippage) for o in self.orders)
        total_exchange_fee = sum(o.exchange_fee for o in self.orders)
        total_transaction_tax = sum(o.transaction_tax for o in self.orders)
        
        # Cost as percentage of total trade value
        total_trade_value = sum(
            o.executed_price * Decimal(str(o.qty)) for o in self.orders if o.executed_price
        )
        cost_pct = float((total_commission + total_slippage + total_exchange_fee + total_transaction_tax) / total_trade_value * 100) if total_trade_value > Decimal('0') else 0
        
        return {
            "summary": {
                "initial_capital": float(self.initial_capital),
                "final_equity": float(self.equity),
                "total_return_pct": total_return_pct,
                "total_pnl": float(total_pnl),
                "max_drawdown_pct": float(self.max_drawdown_pct),
                "total_trades": len(self.trades),
                "winning_trades": len(winning_trades),
                "losing_trades": len(losing_trades),
                "win_rate_pct": win_rate,
                "avg_pnl": float(avg_pnl),
                "avg_win": float(avg_win),
                "avg_loss": float(avg_loss),
                "profit_factor": profit_factor,
                # ENHANCED: Detailed cost breakdown
                "total_commission": float(total_commission),
                "total_slippage": float(total_slippage),
                "total_exchange_fee": float(total_exchange_fee),
                "total_transaction_tax": float(total_transaction_tax),
                "total_all_costs": float(total_commission + total_slippage + total_exchange_fee + total_transaction_tax),
                "cost_pct_of_trades": cost_pct,
                "enhanced_mode": self.use_enhanced_models,
            },
            "trades": [
                {
                    "symbol": t.symbol,
                    "entry_time": t.entry_time.isoformat(),
                    "exit_time": t.exit_time.isoformat(),
                    "entry_price": float(t.entry_price),
                    "exit_price": float(t.exit_price),
                    "qty": t.entry_qty,
                    "pnl": float(t.pnl),
                    "return_pct": t.return_pct * 100,
                    "hold_days": t.hold_days,
                    "exit_reason": t.exit_reason,
                    "commission": float(t.commission),
                    "slippage": float(t.slippage),
                    "exchange_fee": float(t.exchange_fee),
                    "transaction_tax": float(t.transaction_tax),
                    "pyramid_count": t.pyramid_count,
                    "water_count": t.water_count,
                }
                for t in self.trades
            ],
            "snapshots": [
                {
                    "date": s.timestamp.date().isoformat(),
                    "equity": float(s.equity),
                    "cash": float(s.cash),
                    "positions_value": float(s.positions_value),
                    "num_positions": s.num_positions,
                    "drawdown_pct": s.drawdown_pct,
                    "daily_return_pct": s.daily_return_pct,
                }
                for s in self.snapshots
            ]
        }
