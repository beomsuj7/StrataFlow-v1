"""
Backtesting Service
==================

Runs strategy backtests against historical market data

Features:
- Load historical OHLCV data from TimescaleDB
- Execute strategy logic against past market conditions
- Calculate performance metrics (P&L, Sharpe, drawdown)
- Generate trade journal for analysis
- Support multiple timeframes

Usage:
    from app.application.services.backtest import BacktestService
    
    service = BacktestService(db_session)
    result = await service.run_backtest(
        strategy_id="strategy_123",
        start_date=datetime(2024, 1, 1),
        end_date=datetime(2024, 12, 31),
        initial_capital=10000000
    )
"""
from typing import List, Dict, Optional, Any
from datetime import datetime, timedelta
from decimal import Decimal
from dataclasses import dataclass
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from shared.core.logger import get_logger
from shared.database.models import MarketDataModel, StrategyModel
from app.domain.entities import Strategy

logger = get_logger(__name__)


@dataclass
class StrategyConfig:
    """Parsed strategy configuration for backtesting"""
    strategy_id: str
    name: str
    strategy_type: str
    parameters: Dict
    entry_rules: Dict
    exit_rules: Dict
    risk_management: Dict
    symbols: List[str]


@dataclass
class BacktestTrade:
    """Simulated trade from backtest"""
    timestamp: datetime
    symbol: str
    side: str  # BUY, SELL
    quantity: int
    price: Decimal
    pnl: Optional[Decimal] = None
    reason: Optional[str] = None


@dataclass
class BacktestResult:
    """Backtest execution result"""
    strategy_id: str
    start_date: datetime
    end_date: datetime
    initial_capital: Decimal
    final_capital: Decimal
    
    # Performance metrics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    
    # P&L metrics
    total_pnl: Decimal
    total_return_percent: float
    sharpe_ratio: float
    max_drawdown: Decimal
    max_drawdown_percent: float
    
    # Trade details
    trades: List[BacktestTrade]
    
    # Equity curve
    equity_curve: List[Dict[str, Any]]  # [{timestamp, equity, drawdown}]
    
    execution_time_seconds: float
    data_points_processed: int


class BacktestService:
    """
    Service for running strategy backtests
    
    Simulates strategy execution against historical market data
    """
    
    def __init__(self, db_session: AsyncSession):
        """
        Initialize backtest service
        
        Args:
            db_session: Database session for loading historical data
        """
        self.db_session = db_session
    
    async def run_backtest(
        self,
        strategy_id: str,
        start_date: datetime,
        end_date: datetime,
        symbols: List[str],
        initial_capital: Decimal = Decimal("10000000"),  # 10M KRW default
        timeframe: str = "1m",  # 1m, 5m, 15m, 1h, 1d
        strategy_config_override: Optional[StrategyConfig] = None,
    ) -> BacktestResult:
        """
        Run backtest for a strategy
        
        Args:
            strategy_id: Strategy identifier
            start_date: Backtest start date
            end_date: Backtest end date
            symbols: List of symbols to backtest
            initial_capital: Starting capital
            timeframe: Data timeframe
            strategy_config_override: Optional pre-built config (for ad-hoc backtests)
        
        Returns:
            BacktestResult with performance metrics and trade log
        """
        start_time = datetime.now()
        logger.info(
            f"Starting backtest: {strategy_id}",
            start_date=start_date,
            end_date=end_date,
            symbols=symbols,
            initial_capital=float(initial_capital)
        )
        
        try:
            # Load historical market data
            market_data = await self._load_historical_data(
                symbols=symbols,
                start_date=start_date,
                end_date=end_date,
                timeframe=timeframe
            )
            
            data_points = sum(len(data) for data in market_data.values())
            logger.debug(f"Loaded {data_points} data points for backtest")
            
            # Load strategy configuration
            if strategy_config_override:
                strategy_config = strategy_config_override
                logger.info(f"Using provided strategy config: {strategy_config.name} ({strategy_config.strategy_type})")
            else:
                strategy_config = await self._load_strategy(strategy_id)
                if strategy_config:
                    logger.info(f"Loaded strategy: {strategy_config.name} ({strategy_config.strategy_type})")
                else:
                    logger.warning(f"Strategy {strategy_id} not found, using default SMA crossover")
                    strategy_config = StrategyConfig(
                        strategy_id=strategy_id,
                        name="Default SMA Crossover",
                        strategy_type="MOMENTUM",
                        parameters={"short_window": 5, "long_window": 20},
                        entry_rules={},
                        exit_rules={},
                        risk_management={"stop_loss_pct": 3.0, "take_profit_pct": 5.0},
                        symbols=symbols,
                    )
            
            # Run simulation
            trades, equity_curve = await self._simulate_strategy(
                market_data=market_data,
                initial_capital=initial_capital,
                strategy_config=strategy_config,
            )
            
            # Calculate performance metrics
            result = self._calculate_performance(
                strategy_id=strategy_id,
                start_date=start_date,
                end_date=end_date,
                initial_capital=initial_capital,
                trades=trades,
                equity_curve=equity_curve,
                data_points=data_points,
                execution_time=(datetime.now() - start_time).total_seconds()
            )
            
            logger.info(
                f"Backtest completed: {strategy_id}",
                total_trades=result.total_trades,
                win_rate=result.win_rate,
                total_return_pct=result.total_return_percent,
                execution_time=result.execution_time_seconds
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Backtest failed: {e}", exc_info=True)
            raise
    
    async def _load_historical_data(
        self,
        symbols: List[str],
        start_date: datetime,
        end_date: datetime,
        timeframe: str
    ) -> Dict[str, List[Dict]]:
        """
        Load historical OHLCV data from database
        
        Returns:
            Dict mapping symbol to list of OHLCV candles
        """
        market_data = {}
        
        for symbol in symbols:
            try:
                # Query TimescaleDB for historical data
                stmt = select(MarketDataModel).where(
                    and_(
                        MarketDataModel.symbol == symbol,
                        MarketDataModel.timestamp >= start_date,
                        MarketDataModel.timestamp <= end_date
                    )
                ).order_by(MarketDataModel.timestamp)
                
                result = await self.db_session.execute(stmt)
                rows = result.scalars().all()
                
                # Convert to dict format (preserve Decimal precision)
                market_data[symbol] = [
                    {
                        "timestamp": row.timestamp,
                        "open": str(row.open),
                        "high": str(row.high),
                        "low": str(row.low),
                        "close": str(row.close),
                        "volume": int(row.volume)
                    }
                    for row in rows
                ]
                
                logger.debug(f"Loaded {len(market_data[symbol])} candles for {symbol}")
                
            except Exception as e:
                logger.error(f"Failed to load data for {symbol}: {e}")
                market_data[symbol] = []
        
        return market_data
    
    async def _load_strategy(self, strategy_id: str) -> Optional[StrategyConfig]:
        """
        Load strategy configuration from database.
        
        Args:
            strategy_id: Strategy UUID string
            
        Returns:
            StrategyConfig if found, None otherwise
        """
        try:
            stmt = select(StrategyModel).where(StrategyModel.uuid == strategy_id)
            result = await self.db_session.execute(stmt)
            row = result.scalar_one_or_none()
            
            if row is None:
                return None
            
            return StrategyConfig(
                strategy_id=strategy_id,
                name=row.name,
                strategy_type=row.strategy_type.value if hasattr(row.strategy_type, 'value') else (row.strategy_type or "CUSTOM"),
                parameters=row.parameters or {},
                entry_rules=row.entry_rules or {},
                exit_rules=row.exit_rules or {},
                risk_management=row.risk_management or {},
                symbols=row.symbols or [],
            )
        except Exception as e:
            logger.error(f"Failed to load strategy {strategy_id}: {e}")
            return None

    async def _simulate_strategy(
        self,
        market_data: Dict[str, List[Dict]],
        initial_capital: Decimal,
        strategy_config: StrategyConfig,
    ) -> tuple[List[BacktestTrade], List[Dict]]:
        """
        Dispatch to the appropriate simulation based on strategy_type.
        
        Supported types:
        - MOMENTUM / MA_CROSSOVER / MA_CROSS → SMA crossover
        - RSI / MEAN_REVERSION → RSI overbought/oversold
        - MACD → MACD line crossover
        
        Returns:
            (trades, equity_curve)
        """
        stype = (strategy_config.strategy_type or "").upper()

        if stype in ("RSI", "MEAN_REVERSION"):
            return await self._simulate_rsi(market_data, initial_capital, strategy_config)
        elif stype == "MACD":
            return await self._simulate_macd(market_data, initial_capital, strategy_config)
        else:
            # Default: SMA crossover (MOMENTUM, MA_CROSSOVER, MA_CROSS, CUSTOM, etc.)
            return await self._simulate_sma(market_data, initial_capital, strategy_config)

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    def _check_stop_take(
        self,
        price: Decimal,
        positions: Dict[str, Dict],
        symbol: str,
        timestamp,
        stop_loss_pct: Decimal,
        take_profit_pct: Decimal,
        trades: List[BacktestTrade],
    ) -> tuple[Decimal, bool]:
        """Check stop-loss / take-profit for an open position.

        Returns (capital_change, was_closed).
        """
        if symbol not in positions:
            return Decimal("0"), False
        pos = positions[symbol]
        entry_price = pos["entry_price"]
        change_pct = ((price - entry_price) / entry_price) * 100

        if change_pct <= -stop_loss_pct:
            reason = "stop_loss"
        elif change_pct >= take_profit_pct:
            reason = "take_profit"
        else:
            return Decimal("0"), False

        pnl = (price - entry_price) * pos["quantity"]
        trades.append(BacktestTrade(
            timestamp=timestamp, symbol=symbol, side="SELL",
            quantity=pos["quantity"], price=price, pnl=pnl, reason=reason,
        ))
        capital_back = price * pos["quantity"]
        del positions[symbol]
        return capital_back, True

    def _record_equity(
        self,
        equity_curve: List[Dict],
        timestamp,
        current_capital: Decimal,
        positions: Dict[str, Dict],
        market_data: Dict[str, List[Dict]],
        candle_idx: int,
    ):
        position_value = Decimal("0")
        for s, p in positions.items():
            if s in market_data:
                idx = min(candle_idx, len(market_data[s]) - 1)
                position_value += Decimal(str(market_data[s][idx]["close"])) * p["quantity"]
        equity = current_capital + position_value
        equity_curve.append({
            "timestamp": timestamp.isoformat() if hasattr(timestamp, 'isoformat') else str(timestamp),
            "equity": float(equity),
            "drawdown": 0.0,
        })

    def _close_remaining(
        self,
        positions: Dict[str, Dict],
        market_data: Dict[str, List[Dict]],
        trades: List[BacktestTrade],
    ) -> Decimal:
        capital_back = Decimal("0")
        for symbol, pos in list(positions.items()):
            if market_data.get(symbol):
                last_price = Decimal(str(market_data[symbol][-1]["close"]))
                pnl = (last_price - pos["entry_price"]) * pos["quantity"]
                trades.append(BacktestTrade(
                    timestamp=market_data[symbol][-1]["timestamp"],
                    symbol=symbol, side="SELL",
                    quantity=pos["quantity"], price=last_price,
                    pnl=pnl, reason="backtest_end",
                ))
                capital_back += last_price * pos["quantity"]
        return capital_back

    def _allocation(self, market_data: Dict) -> Decimal:
        max_symbols = max(len(market_data), 1)
        return min(Decimal("0.20"), Decimal("1.0") / Decimal(str(max_symbols)))

    # ------------------------------------------------------------------
    # SMA Crossover Strategy
    # ------------------------------------------------------------------

    async def _simulate_sma(
        self,
        market_data: Dict[str, List[Dict]],
        initial_capital: Decimal,
        strategy_config: StrategyConfig,
    ) -> tuple[List[BacktestTrade], List[Dict]]:
        """SMA golden cross / death cross strategy."""
        trades: List[BacktestTrade] = []
        equity_curve: List[Dict] = []
        current_capital = initial_capital
        positions: Dict[str, Dict] = {}

        params = strategy_config.parameters
        short_window = int(params.get("short_window", params.get("ma_short", 5)))
        long_window = int(params.get("long_window", params.get("ma_long", 20)))
        risk_mgmt = strategy_config.risk_management
        stop_loss_pct = Decimal(str(risk_mgmt.get("stop_loss_pct", 3.0)))
        take_profit_pct = Decimal(str(risk_mgmt.get("take_profit_pct", 5.0)))
        allocation = self._allocation(market_data)

        for symbol, candles in market_data.items():
            if len(candles) < long_window + 1:
                logger.debug(f"Skipping {symbol}: insufficient data ({len(candles)} < {long_window + 1})")
                continue

            closes = [c["close"] for c in candles]
            cum_sum = [Decimal(0)] * (len(closes) + 1)
            for j in range(len(closes)):
                cum_sum[j + 1] = cum_sum[j] + Decimal(str(closes[j]))

            def _sma(end: int, window: int) -> Decimal:
                start = end - window + 1
                return (cum_sum[end + 1] - cum_sum[start]) / window

            for i in range(long_window, len(candles)):
                candle = candles[i]
                price = Decimal(str(closes[i]))
                timestamp = candle["timestamp"]

                cap_back, closed = self._check_stop_take(
                    price, positions, symbol, timestamp,
                    stop_loss_pct, take_profit_pct, trades,
                )
                if closed:
                    current_capital += cap_back
                    self._record_equity(equity_curve, timestamp, current_capital, positions, market_data, i)
                    continue

                short_sma = _sma(i, short_window)
                long_sma = _sma(i, long_window)
                prev_short_sma = _sma(i - 1, short_window)
                prev_long_sma = _sma(i - 1, long_window)

                # Golden cross → BUY
                if (prev_short_sma <= prev_long_sma and short_sma > long_sma
                        and symbol not in positions and price > 0):
                    budget = current_capital * allocation
                    quantity = int(budget / price)
                    if quantity > 0:
                        current_capital -= price * quantity
                        positions[symbol] = {"quantity": quantity, "entry_price": price}
                        trades.append(BacktestTrade(
                            timestamp=timestamp, symbol=symbol, side="BUY",
                            quantity=quantity, price=price, reason="golden_cross",
                        ))

                # Death cross → SELL
                elif (prev_short_sma >= prev_long_sma and short_sma < long_sma
                      and symbol in positions):
                    pos = positions[symbol]
                    pnl = (price - pos["entry_price"]) * pos["quantity"]
                    trades.append(BacktestTrade(
                        timestamp=timestamp, symbol=symbol, side="SELL",
                        quantity=pos["quantity"], price=price, pnl=pnl, reason="death_cross",
                    ))
                    current_capital += price * pos["quantity"]
                    del positions[symbol]

                self._record_equity(equity_curve, timestamp, current_capital, positions, market_data, i)

        current_capital += self._close_remaining(positions, market_data, trades)
        if not equity_curve:
            equity_curve.append({"timestamp": datetime.now().isoformat(), "equity": float(current_capital), "drawdown": 0.0})
        return trades, equity_curve

    # ------------------------------------------------------------------
    # RSI Strategy
    # ------------------------------------------------------------------

    async def _simulate_rsi(
        self,
        market_data: Dict[str, List[Dict]],
        initial_capital: Decimal,
        strategy_config: StrategyConfig,
    ) -> tuple[List[BacktestTrade], List[Dict]]:
        """RSI overbought/oversold mean-reversion strategy.

        BUY when RSI crosses below oversold threshold (from above).
        SELL when RSI crosses above overbought threshold (from below).
        """
        trades: List[BacktestTrade] = []
        equity_curve: List[Dict] = []
        current_capital = initial_capital
        positions: Dict[str, Dict] = {}

        params = strategy_config.parameters
        rsi_period = int(params.get("rsi_period", 14))
        rsi_overbought = float(params.get("rsi_overbought", 70))
        rsi_oversold = float(params.get("rsi_oversold", 30))
        risk_mgmt = strategy_config.risk_management
        stop_loss_pct = Decimal(str(risk_mgmt.get("stop_loss_pct", 3.0)))
        take_profit_pct = Decimal(str(risk_mgmt.get("take_profit_pct", 5.0)))
        allocation = self._allocation(market_data)

        for symbol, candles in market_data.items():
            if len(candles) < rsi_period + 2:
                logger.debug(f"RSI: Skipping {symbol}: insufficient data")
                continue

            closes = [Decimal(str(c["close"])) for c in candles]

            # Compute RSI series
            rsi_values = self._compute_rsi(closes, rsi_period)

            for i in range(rsi_period + 1, len(candles)):
                candle = candles[i]
                price = closes[i]
                timestamp = candle["timestamp"]
                rsi = rsi_values[i]
                prev_rsi = rsi_values[i - 1]

                cap_back, closed = self._check_stop_take(
                    price, positions, symbol, timestamp,
                    stop_loss_pct, take_profit_pct, trades,
                )
                if closed:
                    current_capital += cap_back
                    self._record_equity(equity_curve, timestamp, current_capital, positions, market_data, i)
                    continue

                # RSI crosses below oversold → BUY (mean reversion: expect bounce)
                if prev_rsi >= rsi_oversold and rsi < rsi_oversold and symbol not in positions and price > 0:
                    budget = current_capital * allocation
                    quantity = int(budget / price)
                    if quantity > 0:
                        current_capital -= price * quantity
                        positions[symbol] = {"quantity": quantity, "entry_price": price}
                        trades.append(BacktestTrade(
                            timestamp=timestamp, symbol=symbol, side="BUY",
                            quantity=quantity, price=price, reason="rsi_oversold",
                        ))

                # RSI crosses above overbought → SELL
                elif prev_rsi <= rsi_overbought and rsi > rsi_overbought and symbol in positions:
                    pos = positions[symbol]
                    pnl = (price - pos["entry_price"]) * pos["quantity"]
                    trades.append(BacktestTrade(
                        timestamp=timestamp, symbol=symbol, side="SELL",
                        quantity=pos["quantity"], price=price, pnl=pnl, reason="rsi_overbought",
                    ))
                    current_capital += price * pos["quantity"]
                    del positions[symbol]

                self._record_equity(equity_curve, timestamp, current_capital, positions, market_data, i)

        current_capital += self._close_remaining(positions, market_data, trades)
        if not equity_curve:
            equity_curve.append({"timestamp": datetime.now().isoformat(), "equity": float(current_capital), "drawdown": 0.0})
        return trades, equity_curve

    @staticmethod
    def _compute_rsi(closes: List[Decimal], period: int) -> List[float]:
        """Compute RSI using Wilder's smoothed moving average."""
        rsi = [50.0] * len(closes)  # default neutral
        if len(closes) < period + 1:
            return rsi

        # Initial average gain/loss
        gains = []
        losses = []
        for i in range(1, period + 1):
            change = closes[i] - closes[i - 1]
            if change > 0:
                gains.append(float(change))
                losses.append(0.0)
            else:
                gains.append(0.0)
                losses.append(abs(float(change)))

        avg_gain = sum(gains) / period
        avg_loss = sum(losses) / period

        for i in range(period, len(closes)):
            if i > period:
                change = float(closes[i] - closes[i - 1])
                current_gain = max(change, 0.0)
                current_loss = abs(min(change, 0.0))
                avg_gain = (avg_gain * (period - 1) + current_gain) / period
                avg_loss = (avg_loss * (period - 1) + current_loss) / period

            if avg_loss == 0:
                rsi[i] = 100.0
            else:
                rs = avg_gain / avg_loss
                rsi[i] = 100.0 - (100.0 / (1.0 + rs))

        return rsi

    # ------------------------------------------------------------------
    # MACD Strategy
    # ------------------------------------------------------------------

    async def _simulate_macd(
        self,
        market_data: Dict[str, List[Dict]],
        initial_capital: Decimal,
        strategy_config: StrategyConfig,
    ) -> tuple[List[BacktestTrade], List[Dict]]:
        """MACD crossover strategy.

        BUY when MACD line crosses above signal line.
        SELL when MACD line crosses below signal line.
        """
        trades: List[BacktestTrade] = []
        equity_curve: List[Dict] = []
        current_capital = initial_capital
        positions: Dict[str, Dict] = {}

        params = strategy_config.parameters
        fast_period = int(params.get("macd_fast", 12))
        slow_period = int(params.get("macd_slow", 26))
        signal_period = int(params.get("macd_signal", 9))
        risk_mgmt = strategy_config.risk_management
        stop_loss_pct = Decimal(str(risk_mgmt.get("stop_loss_pct", 3.0)))
        take_profit_pct = Decimal(str(risk_mgmt.get("take_profit_pct", 5.0)))
        allocation = self._allocation(market_data)

        min_data = slow_period + signal_period + 1

        for symbol, candles in market_data.items():
            if len(candles) < min_data:
                logger.debug(f"MACD: Skipping {symbol}: insufficient data ({len(candles)} < {min_data})")
                continue

            closes = [float(Decimal(str(c["close"]))) for c in candles]

            # Compute MACD
            macd_line, signal_line = self._compute_macd(closes, fast_period, slow_period, signal_period)

            start_idx = slow_period + signal_period - 1
            for i in range(start_idx, len(candles)):
                candle = candles[i]
                price = Decimal(str(closes[i]))
                timestamp = candle["timestamp"]

                cap_back, closed = self._check_stop_take(
                    price, positions, symbol, timestamp,
                    stop_loss_pct, take_profit_pct, trades,
                )
                if closed:
                    current_capital += cap_back
                    self._record_equity(equity_curve, timestamp, current_capital, positions, market_data, i)
                    continue

                macd = macd_line[i]
                signal = signal_line[i]
                prev_macd = macd_line[i - 1]
                prev_signal = signal_line[i - 1]

                # MACD crosses above signal → BUY
                if prev_macd <= prev_signal and macd > signal and symbol not in positions and price > 0:
                    budget = current_capital * allocation
                    quantity = int(budget / price)
                    if quantity > 0:
                        current_capital -= price * quantity
                        positions[symbol] = {"quantity": quantity, "entry_price": price}
                        trades.append(BacktestTrade(
                            timestamp=timestamp, symbol=symbol, side="BUY",
                            quantity=quantity, price=price, reason="macd_crossover",
                        ))

                # MACD crosses below signal → SELL
                elif prev_macd >= prev_signal and macd < signal and symbol in positions:
                    pos = positions[symbol]
                    pnl = (price - pos["entry_price"]) * pos["quantity"]
                    trades.append(BacktestTrade(
                        timestamp=timestamp, symbol=symbol, side="SELL",
                        quantity=pos["quantity"], price=price, pnl=pnl, reason="macd_crossunder",
                    ))
                    current_capital += price * pos["quantity"]
                    del positions[symbol]

                self._record_equity(equity_curve, timestamp, current_capital, positions, market_data, i)

        current_capital += self._close_remaining(positions, market_data, trades)
        if not equity_curve:
            equity_curve.append({"timestamp": datetime.now().isoformat(), "equity": float(current_capital), "drawdown": 0.0})
        return trades, equity_curve

    @staticmethod
    def _compute_macd(
        closes: List[float],
        fast_period: int,
        slow_period: int,
        signal_period: int,
    ) -> tuple[List[float], List[float]]:
        """Compute MACD line and signal line using EMA."""
        def _ema(data: List[float], period: int) -> List[float]:
            result = [0.0] * len(data)
            if not data:
                return result
            k = 2.0 / (period + 1)
            result[0] = data[0]
            for i in range(1, len(data)):
                result[i] = data[i] * k + result[i - 1] * (1 - k)
            return result

        fast_ema = _ema(closes, fast_period)
        slow_ema = _ema(closes, slow_period)

        macd_line = [f - s for f, s in zip(fast_ema, slow_ema)]
        signal_line = _ema(macd_line, signal_period)

        return macd_line, signal_line

    # ------------------------------------------------------------------
    # KIS Historical Data Fallback
    # ------------------------------------------------------------------

    async def _load_historical_data_from_kis(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Fallback: fetch OHLCV candles from KIS when local DB is empty.

        Uses ``inquire_daily_price`` (tr_id: FHKST01010400).
        """
        import asyncio
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.inquire_daily_price,
                fid_cond_mrkt_div_code="J",
                fid_input_iscd=symbol,
                fid_input_date_1=start_date.strftime("%Y%m%d"),
                fid_input_date_2=end_date.strftime("%Y%m%d"),
                fid_period_div_code="D",
                fid_org_adj_prc="0",
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                df = df.iloc[::-1].reset_index(drop=True)
                candles = []
                date_col = next((c for c in df.columns if "stck_bsop_date" in c.lower()), None)
                open_col = next((c for c in df.columns if "stck_oprc" in c.lower()), None)
                high_col = next((c for c in df.columns if "stck_hgpr" in c.lower()), None)
                low_col = next((c for c in df.columns if "stck_lwpr" in c.lower()), None)
                close_col = next((c for c in df.columns if "stck_clpr" in c.lower()), None)
                vol_col = next((c for c in df.columns if "acml_vol" in c.lower()), None)

                if close_col is None:
                    return []

                for _, row in df.iterrows():
                    date_str = str(row.get(date_col, "")) if date_col else ""
                    ts = datetime.strptime(date_str, "%Y%m%d") if len(date_str) == 8 else datetime.now()
                    candles.append({
                        "timestamp": ts,
                        "open": str(row.get(open_col, 0)) if open_col else "0",
                        "high": str(row.get(high_col, 0)) if high_col else "0",
                        "low": str(row.get(low_col, 0)) if low_col else "0",
                        "close": str(row.get(close_col, 0)),
                        "volume": int(float(str(row.get(vol_col, 0)).replace(",", ""))) if vol_col else 0,
                    })
                logger.info("KIS fallback: loaded %d candles for %s", len(candles), symbol)
                return candles
        except Exception as exc:
            logger.warning("KIS historical data fallback failed for %s: %s", symbol, exc)
        return []
    def _calculate_performance(
        self,
        strategy_id: str,
        start_date: datetime,
        end_date: datetime,
        initial_capital: Decimal,
        trades: List[BacktestTrade],
        equity_curve: List[Dict],
        data_points: int,
        execution_time: float
    ) -> BacktestResult:
        """Calculate performance metrics from backtest results"""
        
        final_capital = equity_curve[-1]["equity"] if equity_curve else float(initial_capital)
        
        total_trades = len(trades)
        winning_trades = sum(1 for t in trades if t.pnl and t.pnl > 0)
        losing_trades = sum(1 for t in trades if t.pnl and t.pnl < 0)
        
        win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0.0
        
        total_pnl = Decimal(str(final_capital)) - initial_capital
        total_return_percent = (float(total_pnl) / float(initial_capital) * 100) if initial_capital > 0 else 0.0
        
        # Calculate max drawdown
        max_equity = float(initial_capital)
        max_drawdown = Decimal("0")
        max_drawdown_percent = 0.0
        
        for point in equity_curve:
            equity = point["equity"]
            if equity > max_equity:
                max_equity = equity
            drawdown = Decimal(str(max_equity - equity))
            if drawdown > max_drawdown:
                max_drawdown = drawdown
                max_drawdown_percent = (float(drawdown) / max_equity * 100)
            point["drawdown"] = float(drawdown)
        
        # Calculate Sharpe Ratio from equity curve returns
        sharpe_ratio = 0.0
        if len(equity_curve) >= 2:
            returns = []
            for i in range(1, len(equity_curve)):
                prev_eq = equity_curve[i - 1]["equity"]
                curr_eq = equity_curve[i]["equity"]
                if prev_eq > 0:
                    returns.append((curr_eq - prev_eq) / prev_eq)
            if returns and len(returns) > 1:
                import math
                mean_return = sum(returns) / len(returns)
                std_return = math.sqrt(sum((r - mean_return) ** 2 for r in returns) / (len(returns) - 1))
                risk_free_rate = 0.035 / 252  # ~3.5% annualized, daily
                if std_return > 0:
                    sharpe_ratio = round((mean_return - risk_free_rate) / std_return * math.sqrt(252), 4)
        
        return BacktestResult(
            strategy_id=strategy_id,
            start_date=start_date,
            end_date=end_date,
            initial_capital=initial_capital,
            final_capital=Decimal(str(final_capital)),
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            total_pnl=total_pnl,
            total_return_percent=total_return_percent,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            max_drawdown_percent=max_drawdown_percent,
            trades=trades,
            equity_curve=equity_curve,
            execution_time_seconds=execution_time,
            data_points_processed=data_points
        )
