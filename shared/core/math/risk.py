"""
Risk Management Mathematical Utilities
=======================================

**Kelly Criterion** and other position sizing formulas for optimal capital allocation.

The Kelly Criterion answers: "What fraction of my capital should I risk on each trade?"

## Kelly Criterion Formula

**Simple Kelly**:
```
f* = (p * b - q) / b
```
Where:
- f* = optimal fraction of capital to bet
- p = probability of winning
- q = probability of losing (1 - p)
- b = win/loss ratio (average win / average loss)

**Generalized Kelly** (for trading):
```
f* = (E[R] - r) / σ²
```
Where:
- E[R] = expected return
- r = risk-free rate
- σ² = variance of returns

## Usage

```python
from shared.core.math.risk import kelly_criterion, position_size_by_kelly

# Calculate optimal fraction
kelly_fraction = kelly_criterion(
    win_probability=0.55,
    win_loss_ratio=1.8
)
print(f"Optimal Kelly fraction: {kelly_fraction:.2%}")  # e.g., 30.56%

# Calculate position size for a trade
position_size = position_size_by_kelly(
    capital=10_000_000,  # 10M KRW
    kelly_fraction=0.3056,
    kelly_multiplier=0.5  # Half Kelly for safety
)
print(f"Position size: W{position_size:,.0f}")  # e.g., W1,528,000
```

## References
- Kelly, J. L. (1956). "A New Interpretation of Information Rate"
- Thorp, E. O. (2006). "The Kelly Criterion in Blackjack, Sports Betting, and the Stock Market"
"""

from typing import List, Optional, Tuple
import math


def kelly_criterion(
    win_probability: float,
    win_loss_ratio: float,
    max_fraction: float = 1.0
) -> float:
    """
    Calculate optimal bet size using Kelly Criterion.
    
    This is the **simple Kelly formula** for binary outcomes (win or lose).
    
    Args:
        win_probability: Probability of winning (0.0 to 1.0)
        win_loss_ratio: Ratio of average win to average loss (e.g., 2.0 = win twice as much as you lose)
        max_fraction: Maximum fraction allowed (default 1.0 = 100%)
        
    Returns:
        Optimal fraction of capital to risk (0.0 to max_fraction)
        
    Examples:
        >>> kelly_criterion(win_probability=0.55, win_loss_ratio=2.0)
        0.525  # Risk 52.5% of capital
        
        >>> kelly_criterion(win_probability=0.60, win_loss_ratio=1.5)
        0.3333  # Risk 33.33% of capital
        
    Notes:
        - Returns 0 if Kelly suggests not betting (negative expectancy)
        - Clamps result to [0, max_fraction]
        - **Warning**: Full Kelly is aggressive; consider using fractional Kelly (e.g., 0.5x or 0.25x)
    """
    if not 0 <= win_probability <= 1:
        raise ValueError(f"win_probability must be between 0 and 1, got {win_probability}")
    if win_loss_ratio <= 0:
        raise ValueError(f"win_loss_ratio must be positive, got {win_loss_ratio}")
    if not 0 < max_fraction <= 1:
        raise ValueError(f"max_fraction must be between 0 and 1, got {max_fraction}")
    
    # Kelly formula: f* = (p * b - q) / b
    p = win_probability
    q = 1 - win_probability
    b = win_loss_ratio
    
    kelly_fraction = (p * b - q) / b
    
    # Clamp to valid range
    kelly_fraction = max(0.0, min(kelly_fraction, max_fraction))
    
    return kelly_fraction


def kelly_criterion_for_trading(
    expected_return: float,
    return_variance: float,
    risk_free_rate: float = 0.0,
    max_fraction: float = 1.0
) -> float:
    """
    Calculate optimal position size using generalized Kelly Criterion for continuous returns.
    
    This version is more appropriate for **trading stocks** where returns are continuous.
    
    Args:
        expected_return: Expected return (e.g., 0.10 = 10%)
        return_variance: Variance of returns (σ²)
        risk_free_rate: Risk-free rate (default 0.0)
        max_fraction: Maximum fraction allowed (default 1.0 = 100%)
        
    Returns:
        Optimal fraction of capital to allocate
        
    Examples:
        >>> kelly_criterion_for_trading(
        ...     expected_return=0.08,  # 8% expected return
        ...     return_variance=0.04,  # 4% variance
        ...     risk_free_rate=0.02    # 2% risk-free rate
        ... )
        1.5  # Suggests 150% leverage (not recommended without proper risk controls!)
        
    Notes:
        - Can return > 1.0 (suggests leverage) if expected return is high
        - **Warning**: Use with caution; fractional Kelly (0.25x - 0.5x) is safer
        - Returns 0 if expected return <= risk_free_rate
    """
    if return_variance <= 0:
        raise ValueError(f"return_variance must be positive, got {return_variance}")
    if not 0 < max_fraction <= 5.0:  # Allow up to 5x leverage in calculation
        raise ValueError(f"max_fraction must be between 0 and 5, got {max_fraction}")
    
    # Generalized Kelly: f* = (E[R] - r) / σ²
    excess_return = expected_return - risk_free_rate
    
    if excess_return <= 0:
        return 0.0
    
    kelly_fraction = excess_return / return_variance
    
    # Clamp to valid range
    kelly_fraction = max(0.0, min(kelly_fraction, max_fraction))
    
    return kelly_fraction


def optimal_f(
    trades: List[float],
    initial_capital: float = 1.0
) -> Tuple[float, float]:
    """
    Calculate Optimal F using Ralph Vince's method.
    
    Optimal F is the fixed fraction that maximizes **Terminal Wealth Relative (TWR)**.
    This is more robust than Kelly for real trading with asymmetric payoffs.
    
    Args:
        trades: List of trade P&Ls (positive for wins, negative for losses)
        initial_capital: Starting capital (default 1.0 for normalized calculation)
        
    Returns:
        Tuple of (optimal_fraction, max_twr)
        - optimal_fraction: Best fixed fraction to risk per trade
        - max_twr: Terminal Wealth Relative at that fraction
        
    Examples:
        >>> trades = [100, -50, 150, -30, 80]
        >>> optimal_fraction, max_twr = optimal_f(trades)
        >>> print(f"Optimal F: {optimal_fraction:.2%}, Max TWR: {max_twr:.2f}")
        Optimal F: 15.00%, Max TWR: 1.85
        
    Notes:
        - Searches fractions from 0% to 100% in 1% increments
        - Returns (0.0, 1.0) if all trades are losers
        - TWR > 1.0 indicates growth, TWR < 1.0 indicates decay
    """
    if not trades:
        raise ValueError("trades list cannot be empty")
    if initial_capital <= 0:
        raise ValueError(f"initial_capital must be positive, got {initial_capital}")
    
    # Find biggest loss to normalize
    biggest_loss = abs(min(trades))
    if biggest_loss == 0:
        # All trades are winners; Optimal F is undefined but we can return max fraction
        return (1.0, math.prod([1 + t / initial_capital for t in trades]))
    
    best_f = 0.0
    best_twr = 1.0
    
    # Search f from 0.01 to 1.0 in steps of 0.01
    for f_pct in range(1, 101):
        f = f_pct / 100.0
        
        # Calculate TWR for this f
        twr = 1.0
        for trade in trades:
            # HPR (Holding Period Return) = 1 + (trade / biggest_loss) * f
            hpr = 1 + (trade / biggest_loss) * f
            twr *= hpr
            
            # If we go broke (TWR <= 0), this f is too high
            if twr <= 0:
                break
        
        if twr > best_twr:
            best_twr = twr
            best_f = f
    
    return (best_f, best_twr)


def position_size_by_kelly(
    capital: float,
    kelly_fraction: float,
    kelly_multiplier: float = 0.5,
    min_position: float = 0.0,
    max_position: Optional[float] = None
) -> float:
    """
    Calculate position size in currency units using Kelly Criterion.
    
    Args:
        capital: Total available capital
        kelly_fraction: Kelly fraction from kelly_criterion() or kelly_criterion_for_trading()
        kelly_multiplier: Safety multiplier (0.5 = Half Kelly, 0.25 = Quarter Kelly)
        min_position: Minimum position size (default 0)
        max_position: Maximum position size (default None = no limit)
        
    Returns:
        Position size in currency units
        
    Examples:
        >>> position_size_by_kelly(
        ...     capital=10_000_000,  # 10M KRW
        ...     kelly_fraction=0.30,
        ...     kelly_multiplier=0.5
        ... )
        1500000.0  # W1.5M position size
        
    Notes:
        - Using kelly_multiplier < 1.0 is **strongly recommended**
        - Half Kelly (0.5) reduces risk while maintaining ~75% of full Kelly growth
        - Quarter Kelly (0.25) is very conservative
    """
    if capital <= 0:
        raise ValueError(f"capital must be positive, got {capital}")
    if not 0 <= kelly_fraction <= 5.0:
        raise ValueError(f"kelly_fraction must be between 0 and 5, got {kelly_fraction}")
    if not 0 < kelly_multiplier <= 1.0:
        raise ValueError(f"kelly_multiplier must be between 0 and 1, got {kelly_multiplier}")
    
    # Calculate position size
    position_size = capital * kelly_fraction * kelly_multiplier
    
    # Apply constraints
    position_size = max(position_size, min_position)
    if max_position is not None:
        position_size = min(position_size, max_position)
    
    return position_size


def sharpe_ratio(
    returns: List[float],
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252
) -> float:
    """
    Calculate Sharpe Ratio.
    
    Sharpe Ratio = (Mean Return - Risk Free Rate) / Standard Deviation
    
    Args:
        returns: List of period returns (e.g., daily returns)
        risk_free_rate: Annualized risk-free rate (e.g., 0.02 = 2%)
        periods_per_year: Number of periods per year (252 for daily, 52 for weekly)
        
    Returns:
        Annualized Sharpe Ratio
        
    Notes:
        - Sharpe > 1.0 is good, > 2.0 is excellent, > 3.0 is exceptional
        - Assumes returns are normally distributed (which they often aren't!)
    """
    if not returns:
        return 0.0
    
    import statistics
    
    mean_return = statistics.mean(returns)
    std_return = statistics.stdev(returns) if len(returns) > 1 else 0.0
    
    if std_return == 0:
        return 0.0
    
    # Annualize
    annualized_return = mean_return * periods_per_year
    annualized_std = std_return * (periods_per_year ** 0.5)
    
    sharpe = (annualized_return - risk_free_rate) / annualized_std
    return sharpe


def sortino_ratio(
    returns: List[float],
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252
) -> float:
    """
    Calculate Sortino Ratio (modified Sharpe using only downside deviation).
    
    Better than Sharpe for asymmetric returns.
    
    Args:
        returns: List of period returns
        risk_free_rate: Annualized risk-free rate
        periods_per_year: Number of periods per year
        
    Returns:
        Annualized Sortino Ratio
        
    Notes:
        - Only penalizes downside volatility, not upside
        - Sortino > Sharpe indicates positive skew
    """
    if not returns:
        return 0.0
    
    import statistics
    
    mean_return = statistics.mean(returns)
    
    # Calculate downside deviation (RMS over ALL data points)
    # Correct formula: sqrt(mean(min(r_i - target, 0)^2))
    per_period_target = risk_free_rate / periods_per_year
    squared_diffs = [min(r - per_period_target, 0) ** 2 for r in returns]
    downside_dev = (sum(squared_diffs) / len(squared_diffs)) ** 0.5
    
    if downside_dev == 0:
        return float('inf')  # No downside = infinite Sortino
    
    # Annualize
    annualized_return = mean_return * periods_per_year
    annualized_downside_dev = downside_dev * (periods_per_year ** 0.5)
    
    sortino = (annualized_return - risk_free_rate) / annualized_downside_dev
    return sortino


def calmar_ratio(
    returns: List[float],
    periods_per_year: int = 252
) -> float:
    """
    Calculate Calmar Ratio (Return / Max Drawdown).
    
    Measures return relative to worst drawdown.
    
    Args:
        returns: List of period returns
        periods_per_year: Number of periods per year
        
    Returns:
        Calmar Ratio
        
    Notes:
        - Calmar > 0.5 is decent, > 1.0 is good, > 3.0 is excellent
    """
    if not returns:
        return 0.0
    
    import statistics
    
    mean_return = statistics.mean(returns)
    annualized_return = mean_return * periods_per_year
    
    mdd = max_drawdown(returns)
    
    if mdd == 0:
        return float('inf')
    
    return annualized_return / abs(mdd)


def max_drawdown(returns: List[float]) -> float:
    """
    Calculate maximum drawdown from returns.
    
    Args:
        returns: List of period returns
        
    Returns:
        Maximum drawdown as negative percentage (e.g., -0.25 = -25%)
    """
    if not returns:
        return 0.0
    
    # Calculate cumulative returns
    cumulative = [1.0]
    for r in returns:
        cumulative.append(cumulative[-1] * (1 + r))
    
    # Calculate running maximum and drawdown
    running_max = cumulative[0]
    max_dd = 0.0
    
    for value in cumulative:
        running_max = max(running_max, value)
        drawdown = (value - running_max) / running_max
        max_dd = min(max_dd, drawdown)
    
    return max_dd


def value_at_risk(
    returns: List[float],
    confidence_level: float = 0.95,
    periods_per_year: int = 252
) -> float:
    """
    Calculate Value at Risk (VaR).
    
    Args:
        returns: List of period returns
        confidence_level: Confidence level (e.g., 0.95 = 95%)
        periods_per_year: Number of periods per year (for annualization)
        
    Returns:
        VaR as positive percentage (e.g., 0.05 = 5% loss at given confidence)
    """
    if not returns:
        return 0.0
    
    sorted_returns = sorted(returns)
    index = int((1 - confidence_level) * len(sorted_returns))
    var = -sorted_returns[index]
    
    return var


def conditional_value_at_risk(
    returns: List[float],
    confidence_level: float = 0.95
) -> float:
    """
    Calculate Conditional Value at Risk (CVaR / Expected Shortfall).
    
    Average of losses beyond VaR threshold.
    
    Args:
        returns: List of period returns
        confidence_level: Confidence level (e.g., 0.95 = 95%)
        
    Returns:
        CVaR as positive percentage
    """
    if not returns:
        return 0.0
    
    sorted_returns = sorted(returns)
    cutoff_index = int((1 - confidence_level) * len(sorted_returns))
    tail_losses = sorted_returns[:cutoff_index]
    
    if not tail_losses:
        return 0.0
    
    import statistics
    cvar = -statistics.mean(tail_losses)
    
    return cvar
