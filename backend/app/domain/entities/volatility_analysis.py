"""
Volatility Analysis -- Domain Entity

Pure business logic for historical volatility computation, percentile ranking,
and batch volatility aggregation.  Zero external dependencies.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

# -- Constants --------------------------------------------------

TRADING_DAYS_PER_YEAR: int = 252
DEFAULT_PERIOD_DAYS: int = 30
MIN_PERIOD_DAYS: int = 5
MAX_PERIOD_DAYS: int = 252

LOW_VOL_THRESHOLD: float = 15.0
MODERATE_VOL_THRESHOLD: float = 30.0
HIGH_VOL_THRESHOLD: float = 50.0

SIMULATED_BASE_VOL: float = 25.0      # [DEPRECATED] No longer used -- Zero-Mocking policy
SIMULATED_VOL_RANGE: int = 20         # [DEPRECATED] No longer used -- Zero-Mocking policy
SIMULATED_MIN_PRICE: Decimal = Decimal("50000")    # [DEPRECATED]
SIMULATED_MAX_PRICE: Decimal = Decimal("70000")    # [DEPRECATED]
SIMULATED_CURRENT_PRICE: Decimal = Decimal("60000") # [DEPRECATED]
SIMULATED_AVG_DAILY_RETURN: float = 0.05            # [DEPRECATED]

PERCENTILE_VERY_LOW: float = 20.0
PERCENTILE_LOW: float = 40.0
PERCENTILE_AVERAGE: float = 60.0
PERCENTILE_HIGH: float = 80.0

DEFAULT_PERCENTILE: float = 50.0
DEFAULT_MARKET_SAMPLE_LIMIT: int = 100
MIN_RETURNS_REQUIRED: int = 1
MIN_PRICES_REQUIRED: int = 2
DATE_BUFFER_DAYS: int = 10


# -- Value Objects ----------------------------------------------

@dataclass(frozen=True)
class VolatilityMetrics:
    """Immutable result of a single-symbol volatility computation."""

    symbol: str
    historical_volatility: float
    annualized_volatility: float
    period_days: int
    average_daily_return: float
    return_std_dev: float
    min_price: Decimal
    max_price: Decimal
    current_price: Decimal
    price_range_percent: float
    interpretation: str
    timestamp: str


@dataclass(frozen=True)
class PercentileRanking:
    """Immutable percentile ranking of a symbol vs. market."""

    percentile: float
    rank: str
    sample_size: int
    market_avg_volatility: float


@dataclass(frozen=True)
class BatchVolatilityItem:
    """Immutable result for a single symbol in a batch request."""

    symbol: str
    volatility: float = 0.0
    annualized_volatility: float = 0.0
    period_days: int = DEFAULT_PERIOD_DAYS
    timestamp: str = ""


# -- Pure Functions ---------------------------------------------

def compute_daily_returns(prices: List[float]) -> List[float]:
    """Compute percentage daily returns from a price series.

    >>> compute_daily_returns([100.0, 110.0, 99.0])
    [0.1, -0.1]
    """
    if len(prices) < MIN_PRICES_REQUIRED:
        return []
    return [
        (prices[i] - prices[i - 1]) / prices[i - 1]
        for i in range(1, len(prices))
    ]


def compute_volatility_stats(
    returns: List[float],
) -> Tuple[float, float, float]:
    """Compute (avg_return_pct, std_dev_pct, annualized_vol_pct) from daily returns.

    Returns are already expressed as ratios (0.01 = 1%).
    Output values are in **percentage** form.

    Raises ``ValueError`` when *returns* is empty.
    """
    if not returns:
        raise ValueError("Cannot compute volatility stats from empty returns")

    avg_return = sum(returns) / len(returns)
    if len(returns) > 1:
        variance = sum((r - avg_return) ** 2 for r in returns) / (len(returns) - 1)
    else:
        variance = 0.0
    std_dev = math.sqrt(variance)
    annualized_vol = std_dev * math.sqrt(TRADING_DAYS_PER_YEAR) * 100

    return (avg_return * 100, std_dev * 100, annualized_vol)


def interpret_volatility(annualized_vol: float) -> str:
    """Human-readable label for an annualized volatility percentage."""
    if annualized_vol < LOW_VOL_THRESHOLD:
        return "Low (Stable)"
    if annualized_vol < MODERATE_VOL_THRESHOLD:
        return "Moderate (Normal)"
    if annualized_vol < HIGH_VOL_THRESHOLD:
        return "High (Volatile)"
    return "Very High (Extreme)"


def compute_price_range_percent(min_price: Decimal, max_price: Decimal) -> float:
    """Price range as a percentage of *min_price*.  Returns 0 when min_price ≤ 0."""
    if min_price <= 0:
        return 0.0
    return round(float((max_price - min_price) / min_price * 100), 2)


def build_volatility_metrics(
    symbol: str,
    prices: List[float],
    period_days: int,
    *,
    timestamp: str,
) -> VolatilityMetrics:
    """Build ``VolatilityMetrics`` from a raw price series.

    Raises ``ValueError`` when *prices* has fewer than 2 elements.
    """
    returns = compute_daily_returns(prices)
    if not returns:
        raise ValueError(f"Insufficient price data for {symbol}")

    avg_ret_pct, std_dev_pct, ann_vol = compute_volatility_stats(returns)
    min_p = Decimal(str(round(min(prices), 2)))
    max_p = Decimal(str(round(max(prices), 2)))

    return VolatilityMetrics(
        symbol=symbol,
        historical_volatility=round(std_dev_pct, 4),
        annualized_volatility=round(ann_vol, 4),
        period_days=len(returns),
        average_daily_return=round(avg_ret_pct, 4),
        return_std_dev=round(std_dev_pct, 4),
        min_price=min_p,
        max_price=max_p,
        current_price=Decimal(str(round(prices[-1], 2))),
        price_range_percent=compute_price_range_percent(min_p, max_p),
        interpretation=interpret_volatility(ann_vol),
        timestamp=timestamp,
    )


def build_simulated_metrics(
    symbol: str,
    period_days: int,
    *,
    timestamp: str,
) -> VolatilityMetrics:
    """[REMOVED] Simulated volatility metrics removed -- Zero-Mocking policy.

    Raises ValueError instead of returning fake data.
    """
    raise ValueError(
        f"Simulated volatility for {symbol} is disabled. "
        f"Populate market_data table via OHLCV sync to get real volatility."
    )


def metrics_to_dict(m: VolatilityMetrics) -> Dict:
    """Serialize ``VolatilityMetrics`` to an API-compatible dict."""
    return {
        "symbol": m.symbol,
        "historical_volatility": m.historical_volatility,
        "annualized_volatility": m.annualized_volatility,
        "period_days": m.period_days,
        "average_daily_return": m.average_daily_return,
        "return_std_dev": m.return_std_dev,
        "min_price": float(m.min_price),
        "max_price": float(m.max_price),
        "current_price": float(m.current_price),
        "price_range_percent": m.price_range_percent,
        "volatility_interpretation": m.interpretation,
        "timestamp": m.timestamp,
    }


# -- Percentile helpers -----------------------------------------

def classify_percentile_rank(percentile: float) -> str:
    """Human-readable rank label for a percentile value."""
    if percentile < PERCENTILE_VERY_LOW:
        return "Very Low (Bottom 20%)"
    if percentile < PERCENTILE_LOW:
        return "Low (20-40%)"
    if percentile < PERCENTILE_AVERAGE:
        return "Average (40-60%)"
    if percentile < PERCENTILE_HIGH:
        return "High (60-80%)"
    return "Very High (Top 20%)"


def compute_percentile(target_vol: float, all_vols: List[float]) -> float:
    """Compute the percentile of *target_vol* within *all_vols*.

    Returns ``DEFAULT_PERCENTILE`` when *all_vols* is empty.
    """
    if not all_vols:
        return DEFAULT_PERCENTILE
    lower_count = sum(1 for v in all_vols if v < target_vol)
    return round((lower_count / len(all_vols)) * 100, 1)


def build_percentile_ranking(
    target_vol: float,
    all_vols: List[float],
) -> PercentileRanking:
    """Build a ``PercentileRanking`` from target volatility and market data."""
    if not all_vols:
        return PercentileRanking(
            percentile=DEFAULT_PERCENTILE,
            rank="N/A",
            sample_size=0,
            market_avg_volatility=0.0,
        )
    pct = compute_percentile(target_vol, all_vols)
    return PercentileRanking(
        percentile=pct,
        rank=classify_percentile_rank(pct),
        sample_size=len(all_vols),
        market_avg_volatility=round(sum(all_vols) / len(all_vols), 2),
    )


def build_percentile_response(
    metrics_dict: Dict,
    ranking: PercentileRanking,
) -> Dict:
    """Merge volatility metrics dict with percentile ranking for the API."""
    return {
        **metrics_dict,
        "percentile": ranking.percentile,
        "rank": ranking.rank,
        "sample_size": ranking.sample_size,
        "market_avg_volatility": ranking.market_avg_volatility,
    }


def build_insufficient_percentile_response(metrics_dict: Dict) -> Dict:
    """Return a percentile response when market data is insufficient."""
    return {
        **metrics_dict,
        "percentile": DEFAULT_PERCENTILE,
        "rank": "N/A",
        "interpretation": "Insufficient market data for comparison",
    }


# -- Batch helpers ----------------------------------------------

def build_batch_item(
    symbol: str,
    metrics: VolatilityMetrics,
) -> BatchVolatilityItem:
    """Build a successful batch item from computed metrics."""
    return BatchVolatilityItem(
        symbol=symbol,
        volatility=metrics.historical_volatility,
        annualized_volatility=metrics.annualized_volatility,
        period_days=metrics.period_days,
        timestamp=metrics.timestamp,
    )


def build_failed_batch_item(
    symbol: str,
    period_days: int,
    *,
    timestamp: str,
) -> BatchVolatilityItem:
    """Build a zero-valued fallback batch item for a failed symbol."""
    return BatchVolatilityItem(
        symbol=symbol,
        volatility=0.0,
        annualized_volatility=0.0,
        period_days=period_days,
        timestamp=timestamp,
    )


def sort_by_annualized_vol(items: List[Dict], *, descending: bool = True) -> List[Dict]:
    """Sort volatility dicts by ``annualized_volatility``."""
    return sorted(
        items,
        key=lambda x: x.get("annualized_volatility", 0),
        reverse=descending,
    )
