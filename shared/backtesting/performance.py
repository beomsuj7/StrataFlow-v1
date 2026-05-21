"""
Performance Analytics for Backtesting
======================================

Calculate comprehensive performance metrics.

Metrics:
- Returns (total, annualized, monthly)
- Risk-adjusted returns (Sharpe, Sortino, Calmar)
- Drawdown analysis
- Trade statistics (win rate, profit factor, etc.)
- Equity curve
"""
from typing import List, Dict, Optional
from datetime import datetime
from decimal import Decimal
from dataclasses import dataclass, field
import statistics

from shared.core.logger import get_logger
from .events import FillEvent, PortfolioUpdateEvent, OrderDirection

logger = get_logger(__name__)


@dataclass
class Trade:
    """Completed trade record"""
    symbol: str
    entry_time: datetime
    entry_price: Decimal
    entry_qty: int
    exit_time: datetime
    exit_price: Decimal
    exit_qty: int
    pnl: Decimal
    return_pct: float
    hold_days: float
    commission: Decimal = Decimal('0')
    slippage: Decimal = Decimal('0')
    fees: Decimal = Decimal('0')


class PerformanceAnalyzer:
    """
    Performance analytics calculator
    
    Tracks equity curve, trades, and calculates metrics.
    """
    
    def __init__(self, initial_capital: Decimal):
        """
        Initialize performance analyzer
        
        Args:
            initial_capital: Starting capital
        """
        self.initial_capital = initial_capital
        
        # Equity curve
        self.equity_curve: List[Dict] = []
        
        # Trade tracking
        self.open_positions: Dict[str, Dict] = {}  # symbol -> {entry_time, entry_price, qty, costs}
        self.closed_trades: List[Trade] = []
        
        # Fills history
        self.fills: List[FillEvent] = []
        
    def record_snapshot(self, snapshot: PortfolioUpdateEvent, timestamp: datetime) -> None:
        """
        Record portfolio snapshot
        
        Args:
            snapshot: Portfolio state
            timestamp: Current time
        """
        # Calculate drawdown -- always include initial_capital as
        # a potential peak so that a first-trade loss is measured
        # from the correct starting equity.
        max_equity = max(
            float(self.initial_capital),
            max((point['equity'] for point in self.equity_curve), default=0),
        )
        
        equity = float(snapshot.equity)
        drawdown = equity - max_equity if equity < max_equity else 0.0
        drawdown_pct = (drawdown / max_equity * 100) if max_equity > 0 else 0.0
        
        self.equity_curve.append({
            'timestamp': timestamp,
            'equity': equity,
            'cash': float(snapshot.cash),
            'positions_value': float(snapshot.positions_value),
            'num_positions': snapshot.num_positions,
            'realized_pnl': float(snapshot.realized_pnl),
            'unrealized_pnl': float(snapshot.unrealized_pnl),
            'drawdown': drawdown,
            'drawdown_pct': drawdown_pct
        })
    
    def record_fill(self, fill: FillEvent) -> None:
        """
        Record fill and update trade tracking
        
        Args:
            fill: Fill event
        """
        self.fills.append(fill)
        
        symbol = fill.symbol
        
        if fill.direction == OrderDirection.BUY:
            # Opening long, averaging in, OR covering a short
            if symbol in self.open_positions and self.open_positions[symbol].get('is_short'):
                # Covering a SHORT position
                pos = self.open_positions[symbol]
                short_qty = abs(pos['qty'])
                cover_qty = min(fill.quantity, short_qty)
                
                # Short P&L: (entry sell price - cover buy price) * qty
                cost_basis = fill.fill_price * Decimal(cover_qty)
                proceeds = pos['entry_price'] * Decimal(cover_qty)
                gross_pnl = proceeds - cost_basis
                net_pnl = gross_pnl - fill.total_cost - (pos['total_cost'] * Decimal(cover_qty) / Decimal(short_qty))
                # Return = PnL / capital-at-risk.  For shorts the
                # capital at risk is the *entry* proceeds, not the
                # exit cover cost.
                return_pct = float(gross_pnl / proceeds * 100) if proceeds > 0 else 0.0
                hold_time = (fill.timestamp - pos['entry_time']).total_seconds() / 86400
                
                trade = Trade(
                    symbol=symbol,
                    entry_time=pos['entry_time'],
                    entry_price=pos['entry_price'],
                    entry_qty=cover_qty,
                    exit_time=fill.timestamp,
                    exit_price=fill.fill_price,
                    exit_qty=cover_qty,
                    pnl=net_pnl,
                    return_pct=return_pct,
                    hold_days=hold_time,
                    commission=fill.commission,
                    slippage=fill.slippage,
                    fees=fill.exchange_fee + fill.transaction_tax
                )
                self.closed_trades.append(trade)
                
                pos['qty'] += cover_qty  # Move toward 0 (qty is negative)
                if pos['qty'] >= 0:
                    del self.open_positions[symbol]
                return
            
            elif symbol not in self.open_positions:
                self.open_positions[symbol] = {
                    'entry_time': fill.timestamp,
                    'entry_price': fill.fill_price,
                    'qty': fill.quantity,
                    'total_cost': fill.total_cost
                }
            else:
                # Average in
                pos = self.open_positions[symbol]
                total_qty = pos['qty'] + fill.quantity
                avg_price = (pos['entry_price'] * Decimal(pos['qty']) + 
                           fill.fill_price * Decimal(fill.quantity)) / Decimal(total_qty)
                pos['entry_price'] = avg_price
                pos['qty'] = total_qty
                pos['total_cost'] += fill.total_cost
        
        else:  # SELL
            # Closing long position OR opening/adding to short position
            if symbol not in self.open_positions:
                # Opening a SHORT position (sell first, buy to cover later)
                self.open_positions[symbol] = {
                    'entry_time': fill.timestamp,
                    'entry_price': fill.fill_price,
                    'qty': -fill.quantity,  # Negative qty = short
                    'total_cost': fill.total_cost,
                    'is_short': True
                }
                return
            
            pos = self.open_positions[symbol]
            
            # Check if adding to existing short position
            if pos.get('is_short'):
                # Average into the short position
                existing_short_qty = abs(pos['qty'])
                total_qty = existing_short_qty + fill.quantity
                avg_price = (pos['entry_price'] * Decimal(existing_short_qty) +
                           fill.fill_price * Decimal(fill.quantity)) / Decimal(total_qty)
                pos['entry_price'] = avg_price
                pos['qty'] = -total_qty  # Keep negative for short
                pos['total_cost'] += fill.total_cost
                return
            
            # Closing a LONG position
            cost_basis = pos['entry_price'] * Decimal(fill.quantity)
            proceeds = fill.fill_price * Decimal(fill.quantity)
            gross_pnl = proceeds - cost_basis
            cost_share = pos['total_cost'] * Decimal(fill.quantity) / Decimal(pos['qty']) if pos['qty'] > 0 else Decimal(0)
            net_pnl = gross_pnl - fill.total_cost - cost_share
            
            # Calculate return
            return_pct = float(gross_pnl / cost_basis * 100) if cost_basis > 0 else 0.0
            
            # Hold time
            hold_time = (fill.timestamp - pos['entry_time']).total_seconds() / 86400  # days
            
            # Record trade
            trade = Trade(
                symbol=symbol,
                entry_time=pos['entry_time'],
                entry_price=pos['entry_price'],
                entry_qty=fill.quantity,
                exit_time=fill.timestamp,
                exit_price=fill.fill_price,
                exit_qty=fill.quantity,
                pnl=net_pnl,
                return_pct=return_pct,
                hold_days=hold_time,
                commission=fill.commission,
                slippage=fill.slippage,
                fees=fill.exchange_fee + fill.transaction_tax
            )
            self.closed_trades.append(trade)
            
            # Update or close position
            pos['qty'] -= fill.quantity
            if pos['qty'] <= 0:
                del self.open_positions[symbol]
    
    def calculate_metrics(self) -> Dict:
        """
        Calculate comprehensive performance metrics
        
        Returns:
            Dictionary of metrics
        """
        if not self.equity_curve:
            return {}
        
        # Basic metrics
        final_equity = self.equity_curve[-1]['equity']
        total_return = (final_equity - float(self.initial_capital)) / float(self.initial_capital) * 100
        
        # Equity curve data
        equity_values = [point['equity'] for point in self.equity_curve]
        
        # Returns
        daily_returns = []
        for i in range(1, len(equity_values)):
            if equity_values[i-1] != 0:
                ret = (equity_values[i] - equity_values[i-1]) / equity_values[i-1]
            else:
                ret = 0.0
            daily_returns.append(ret)
        
        # Annualized return (use actual timestamp span, not data-point count)
        if len(self.equity_curve) >= 2 and 'timestamp' in self.equity_curve[0]:
            first_ts = self.equity_curve[0]['timestamp']
            last_ts = self.equity_curve[-1]['timestamp']
            if hasattr(first_ts, 'timestamp') and hasattr(last_ts, 'timestamp'):
                # datetime objects
                span_days = (last_ts - first_ts).total_seconds() / 86400
            else:
                span_days = len(equity_values)  # fallback
            years = max(span_days / 365.25, 1 / 365.25)  # at least 1 day
        else:
            num_days = len(equity_values)
            years = num_days / 252  # Fallback: treat each point as a trading day
        equity_ratio = final_equity / float(self.initial_capital)
        if equity_ratio > 0 and years > 0:
            annualized_return = (equity_ratio ** (1 / years) - 1) * 100
        elif years > 0:
            annualized_return = ((equity_ratio - 1) / years) * 100  # Linear approximation for negative equity
        else:
            annualized_return = 0
        
        # Risk metrics
        sharpe = self._calculate_sharpe_ratio(daily_returns)
        sortino = self._calculate_sortino_ratio(daily_returns)
        
        # Drawdown
        max_dd = min([point['drawdown'] for point in self.equity_curve])
        max_dd_pct = min([point['drawdown_pct'] for point in self.equity_curve])
        
        calmar = annualized_return / abs(max_dd_pct) if max_dd_pct != 0 else 0
        
        # Trade statistics
        trade_stats = self._calculate_trade_statistics()
        
        # Monthly returns
        monthly_returns = self._calculate_monthly_returns()
        
        return {
            'total_return': total_return,
            'annualized_return': annualized_return,
            'sharpe_ratio': sharpe,
            'sortino_ratio': sortino,
            'calmar_ratio': calmar,
            'max_drawdown': max_dd,
            'max_drawdown_pct': max_dd_pct,
            'volatility': statistics.stdev(daily_returns) * (252 ** 0.5) if len(daily_returns) > 1 else 0,
            **trade_stats,
            'equity_curve': self.equity_curve,
            'trades': [self._trade_to_dict(t) for t in self.closed_trades],
            'monthly_returns': monthly_returns
        }
    
    def _calculate_sharpe_ratio(self, returns: List[float], risk_free_rate: float = 0.0) -> float:
        """Calculate Sharpe ratio"""
        if len(returns) < 2:
            return 0.0
        
        avg_return = statistics.mean(returns)
        std_return = statistics.stdev(returns)
        
        if std_return == 0:
            return 0.0
        
        # Annualize
        sharpe = (avg_return - risk_free_rate / 252) / std_return * (252 ** 0.5)
        return sharpe
    
    def _calculate_sortino_ratio(self, returns: List[float], risk_free_rate: float = 0.0) -> float:
        """Calculate Sortino ratio using proper downside deviation.

        Downside deviation = sqrt(mean(min(r_i − target, 0)²))
        computed over ALL data points, not just negative returns.
        """
        if len(returns) < 2:
            return 0.0

        target = risk_free_rate / 252  # Daily risk-free rate
        avg_return = statistics.mean(returns)

        # Downside deviation: root-mean-square of below-target returns
        squared_downside = [(min(r - target, 0)) ** 2 for r in returns]
        mean_sq_downside = sum(squared_downside) / len(squared_downside)

        if mean_sq_downside == 0:
            # No downside at all -- strategy never drops below target
            return float('inf') if avg_return > target else 0.0

        downside_deviation = mean_sq_downside ** 0.5

        # Annualize
        sortino = (avg_return - target) / downside_deviation * (252 ** 0.5)
        return sortino
    
    def _calculate_trade_statistics(self) -> Dict:
        """Calculate trade-level statistics"""
        if not self.closed_trades:
            return {
                'total_trades': 0,
                'winning_trades': 0,
                'losing_trades': 0,
                'win_rate': 0.0,
                'avg_win': 0.0,
                'avg_loss': 0.0,
                'win_loss_ratio': 0.0,
                'profit_factor': 0.0,
                'avg_hold_days': 0.0
            }
        
        total_trades = len(self.closed_trades)
        winning_trades = [t for t in self.closed_trades if t.pnl > 0]
        losing_trades = [t for t in self.closed_trades if t.pnl < 0]
        
        num_wins = len(winning_trades)
        num_losses = len(losing_trades)
        
        win_rate = num_wins / total_trades * 100 if total_trades > 0 else 0
        
        avg_win = statistics.mean([float(t.pnl) for t in winning_trades]) if winning_trades else 0
        avg_loss = statistics.mean([float(t.pnl) for t in losing_trades]) if losing_trades else 0
        
        win_loss_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else 0
        
        total_wins = sum(float(t.pnl) for t in winning_trades)
        total_losses = abs(sum(float(t.pnl) for t in losing_trades))
        profit_factor = total_wins / total_losses if total_losses > 0 else 0
        
        avg_hold_days = statistics.mean([t.hold_days for t in self.closed_trades])
        
        return {
            'total_trades': total_trades,
            'winning_trades': num_wins,
            'losing_trades': num_losses,
            'win_rate': win_rate,
            'avg_win': avg_win,
            'avg_loss': avg_loss,
            'win_loss_ratio': win_loss_ratio,
            'profit_factor': profit_factor,
            'avg_hold_days': avg_hold_days
        }
    
    def _calculate_monthly_returns(self) -> Dict[str, float]:
        """Calculate monthly returns"""
        monthly_returns = {}
        
        if not self.equity_curve:
            return monthly_returns
        
        current_month = None
        month_start_equity = float(self.initial_capital)
        
        for point in self.equity_curve:
            ts = point['timestamp']
            month_key = f"{ts.year}-{ts.month:02d}"
            
            if month_key != current_month:
                # New month
                if current_month is not None:
                    # Calculate previous month return
                    month_end_equity = prev_equity
                    if month_start_equity != 0:
                        monthly_ret = (month_end_equity - month_start_equity) / month_start_equity * 100
                    else:
                        monthly_ret = 0.0
                    monthly_returns[current_month] = monthly_ret
                
                current_month = month_key
                month_start_equity = point['equity']
            
            prev_equity = point['equity']
        
        # Last month
        if current_month:
            if month_start_equity != 0:
                monthly_ret = (prev_equity - month_start_equity) / month_start_equity * 100
            else:
                monthly_ret = 0.0
            monthly_returns[current_month] = monthly_ret
        
        return monthly_returns
    
    def _trade_to_dict(self, trade: Trade) -> Dict:
        """Convert trade to dictionary"""
        return {
            'symbol': trade.symbol,
            'entry_time': trade.entry_time.isoformat(),
            'entry_price': float(trade.entry_price),
            'entry_qty': trade.entry_qty,
            'exit_time': trade.exit_time.isoformat(),
            'exit_price': float(trade.exit_price),
            'exit_qty': trade.exit_qty,
            'pnl': float(trade.pnl),
            'return_pct': trade.return_pct,
            'hold_days': trade.hold_days,
            'commission': float(trade.commission),
            'slippage': float(trade.slippage),
            'fees': float(trade.fees)
        }
