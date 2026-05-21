"""
Strategy Computation Domain Module

Pure domain value objects and functions for strategy performance computation,
FIFO trade matching, optimization parameter generation, and date validation.

No infrastructure dependencies -- only stdlib and domain types.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple


# -- Constants ------------------------------------------------------------------

BASE_CAPITAL: Decimal = Decimal("100_000_000")
"""Default base capital (1억 KRW) for P&L percentage calculation."""

MAX_OPTIMIZATION_COMBINATIONS: int = 10_000
"""Maximum allowed parameter combinations in grid-search optimization."""

ANNUALIZATION_FACTOR: float = 252.0
"""Trading days per year for annualizing Sharpe ratio."""

BACKTEST_CACHE_TTL: int = 86_400
"""Default TTL (24 h) for cached backtest results in Redis."""


# -- Value Objects --------------------------------------------------------------


@dataclass(frozen=True)
class OrderFillData:
    """Raw order fill data consumed by FIFO matching.

    Attributes:
        order_side: ``"BUY"`` or ``"SELL"``.
        symbol: Stock symbol code.
        quantity: Filled quantity.
        price: Fill price.
        filled_at: Optional fill timestamp.
    """

    order_side: str
    symbol: str
    quantity: Decimal
    price: Decimal
    filled_at: Optional[datetime] = None


@dataclass(frozen=True)
class TradeMatch:
    """A matched buy -> sell trade pair produced by :func:`match_trades_fifo`.

    Attributes:
        symbol: Stock symbol code.
        quantity: Matched quantity.
        buy_price: Entry price.
        sell_price: Exit price.
    """

    symbol: str
    quantity: Decimal
    buy_price: Decimal
    sell_price: Decimal

    @property
    def pnl(self) -> Decimal:
        """Per-trade profit / loss."""
        return (self.sell_price - self.buy_price) * self.quantity

    @property
    def is_winning(self) -> bool:
        """``True`` when P&L ≥ 0."""
        return self.pnl >= Decimal("0")


@dataclass(frozen=True)
class PerformanceMetrics:
    """Aggregated performance metrics computed from matched trades.

    All monetary values use :class:`~decimal.Decimal`; ratios use ``float``.
    """

    total_trades: int
    winning_trades: int
    losing_trades: int
    total_pnl: Decimal
    win_rate: float
    average_win: Decimal
    average_loss: Decimal
    sharpe_ratio: float
    max_drawdown: Decimal
    pnl_percent: float


@dataclass(frozen=True)
class ParameterRangeData:
    """Range specification for a single optimization parameter.

    Raises:
        ValueError: If *step* ≤ 0 or *min_value* > *max_value*.
    """

    min_value: float
    max_value: float
    step: float

    def __post_init__(self) -> None:
        if self.step <= 0:
            raise ValueError("Step must be positive")
        if self.min_value > self.max_value:
            raise ValueError("min_value must be <= max_value")


# -- Pure Domain Functions ------------------------------------------------------


def match_trades_fifo(fills: List[OrderFillData]) -> List[TradeMatch]:
    """Match buy -> sell orders using a First-In-First-Out queue.

    Args:
        fills: Chronologically ordered list of order fills.

    Returns:
        List of matched trade pairs with computed P&L.
    """
    matches: List[TradeMatch] = []
    buy_queue: List[Tuple[Decimal, Decimal, str]] = []  # (price, qty, symbol)

    for fill in fills:
        price = fill.price
        qty = fill.quantity

        if fill.order_side == "BUY":
            buy_queue.append((price, qty, fill.symbol))
        elif fill.order_side == "SELL" and buy_queue:
            remaining = qty
            while remaining > Decimal("0") and buy_queue:
                buy_price, buy_qty, symbol = buy_queue[0]
                matched = min(remaining, buy_qty)

                matches.append(
                    TradeMatch(
                        symbol=symbol,
                        quantity=matched,
                        buy_price=buy_price,
                        sell_price=price,
                    )
                )

                remaining -= matched
                if matched >= buy_qty:
                    buy_queue.pop(0)
                else:
                    buy_queue[0] = (buy_price, buy_qty - matched, symbol)

    return matches


def compute_sharpe_ratio(pnls: List[Decimal]) -> float:
    """Compute annualized Sharpe ratio from per-trade P&Ls.

    Args:
        pnls: List of per-trade P&L values.

    Returns:
        Annualized Sharpe ratio.  Returns ``0.0`` when fewer than 2 trades
        or when standard deviation is zero.
    """
    if len(pnls) < 2:
        return 0.0

    float_pnls = [float(p) for p in pnls]
    mean_pnl = sum(float_pnls) / len(float_pnls)
    variance = sum((p - mean_pnl) ** 2 for p in float_pnls) / (len(float_pnls) - 1)
    std_pnl = math.sqrt(variance)

    if std_pnl <= 0:
        return 0.0

    return (mean_pnl / std_pnl) * math.sqrt(ANNUALIZATION_FACTOR)


def compute_max_drawdown(pnls: List[Decimal]) -> Decimal:
    """Compute maximum drawdown from sequential trade P&Ls.

    Args:
        pnls: List of per-trade P&L values.

    Returns:
        Maximum peak-to-trough decline as a positive :class:`~decimal.Decimal`.
    """
    if not pnls:
        return Decimal("0")

    cumulative = Decimal("0")
    peak = Decimal("0")
    max_dd = Decimal("0")

    for p in pnls:
        cumulative += p
        if cumulative > peak:
            peak = cumulative
        dd = peak - cumulative
        if dd > max_dd:
            max_dd = dd

    return max_dd


def compute_performance_metrics(
    matches: List[TradeMatch],
    base_capital: Decimal = BASE_CAPITAL,
) -> PerformanceMetrics:
    """Compute aggregate performance metrics from FIFO-matched trades.

    Args:
        matches: List of matched trade pairs.
        base_capital: Base capital for P&L-percent calculation.

    Returns:
        Immutable :class:`PerformanceMetrics` value object.
    """
    if not matches:
        return PerformanceMetrics(
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            total_pnl=Decimal("0"),
            win_rate=0.0,
            average_win=Decimal("0"),
            average_loss=Decimal("0"),
            sharpe_ratio=0.0,
            max_drawdown=Decimal("0"),
            pnl_percent=0.0,
        )

    pnls = [m.pnl for m in matches]
    total_trades = len(matches)
    win_amounts = [m.pnl for m in matches if m.is_winning]
    loss_amounts = [abs(m.pnl) for m in matches if not m.is_winning]

    winning_trades = len(win_amounts)
    losing_trades = len(loss_amounts)
    total_pnl = sum(pnls, Decimal("0"))

    win_rate = (winning_trades / total_trades * 100) if total_trades > 0 else 0.0
    avg_win = (
        sum(win_amounts, Decimal("0")) / Decimal(winning_trades)
        if winning_trades
        else Decimal("0")
    )
    avg_loss = (
        sum(loss_amounts, Decimal("0")) / Decimal(losing_trades)
        if losing_trades
        else Decimal("0")
    )

    sharpe = compute_sharpe_ratio(pnls)
    max_dd = compute_max_drawdown(pnls)

    pnl_pct = (
        (float(total_pnl) / float(base_capital)) * 100 if total_pnl else 0.0
    )

    return PerformanceMetrics(
        total_trades=total_trades,
        winning_trades=winning_trades,
        losing_trades=losing_trades,
        total_pnl=total_pnl,
        win_rate=round(win_rate, 2),
        average_win=avg_win,
        average_loss=avg_loss,
        sharpe_ratio=round(sharpe, 2),
        max_drawdown=max_dd,
        pnl_percent=round(pnl_pct, 2),
    )


def validate_date_range(start_date: datetime, end_date: datetime) -> None:
    """Validate that *start_date* < *end_date*.

    Raises:
        ValueError: When *start_date* ≥ *end_date*.
    """
    if start_date >= end_date:
        raise ValueError("시작일은 종료일보다 이전이어야 합니다")


def generate_param_combinations(
    parameter_ranges: Dict[str, ParameterRangeData],
) -> List[Dict[str, float]]:
    """Generate all parameter combinations for grid-search optimisation.

    Args:
        parameter_ranges: Mapping of parameter name -> range specification.

    Returns:
        List of parameter-combination dicts.

    Raises:
        ValueError: If no valid combinations are produced or count exceeds
            :data:`MAX_OPTIMIZATION_COMBINATIONS`.
    """
    if not parameter_ranges:
        return []

    param_names = list(parameter_ranges.keys())
    param_values: List[List[float]] = []

    for name in param_names:
        r = parameter_ranges[name]
        values: List[float] = []
        v = r.min_value
        while v <= r.max_value + 1e-9:
            values.append(round(v, 6))
            v += r.step
        param_values.append(values)

    combinations: List[Dict[str, float]] = []
    for combo in itertools.product(*param_values):
        combinations.append(dict(zip(param_names, combo)))

    if not combinations:
        raise ValueError("제공된 범위에서 유효한 파라미터 조합이 없습니다")

    if len(combinations) > MAX_OPTIMIZATION_COMBINATIONS:
        raise ValueError(
            f"조합이 너무 많습니다 ({len(combinations)}개). "
            f"최대 {MAX_OPTIMIZATION_COMBINATIONS:,}개. 스텝 크기를 늘려주세요."
        )

    return combinations
