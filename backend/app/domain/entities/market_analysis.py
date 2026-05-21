"""
Market Analysis Domain Entities & Pure Functions

Value Objects:
  - HeatmapStockEntry: single stock entry in sector heatmap
  - SectorHeatmap: sector-level heatmap aggregate
  - MarketHeatmapResult: complete heatmap result
  - CorrelationMatrixResult: N×N correlation matrix
  - CointegrationInput: validated cointegration request
  - CointegrationAnalysisResult: pair cointegration output
  - ScannerFilter: validated scanner criteria
  - ScannerHit: single stock match
  - ScannerResult: complete scanner output

Pure Functions:
  - compute_daily_change_pct
  - compute_sector_avg_change
  - build_heatmap_stock_entry
  - build_sector_heatmap
  - build_market_heatmap
  - build_identity_matrix
  - build_correlation_result
  - validate_correlation_symbols
  - validate_cointegration_input
  - build_cointegration_result
  - build_cointegration_insufficient_data
  - compute_change_n_days
  - compute_sma_simple
  - build_scanner_hit
  - apply_scanner_filters
  - sort_scanner_hits

All functions are stateless with no I/O dependencies.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from shared.core.exceptions import ValidationError
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# -- Constants --------------------------------------------------

MIN_CORRELATION_SYMBOLS = 2
MAX_CORRELATION_SYMBOLS = 20
MIN_CORRELATION_DATA_POINTS = 5
MIN_COINTEGRATION_DATA_POINTS = 20
MIN_SCANNER_DATA_POINTS = 5
DEFAULT_SCANNER_LIMIT = 20

# KRX sector-to-symbols mapping (domain configuration)
KRX_SECTORS: Dict[str, List[str]] = {
    "반도체": ["005930", "000660", "042700"],
    "IT/소프트웨어": ["035420", "035720", "263750"],
    "자동차": ["005380", "000270", "012330"],
    "바이오": ["207940", "068270", "326030"],
    "금융": ["055550", "105560", "086790"],
    "화학/소재": ["051910", "006400", "010130"],
    "유통/운송": ["004170", "032640", "030200"],
    "철강/에너지": ["005490", "096770", "034020"],
}


# -- Value Objects ----------------------------------------------

@dataclass(frozen=True)
class HeatmapStockEntry:
    """Single stock in a sector heatmap."""
    symbol: str
    price: Optional[Decimal]
    change_pct: float


@dataclass(frozen=True)
class SectorHeatmap:
    """Aggregated sector performance."""
    sector_name: str
    stocks: List[HeatmapStockEntry]
    avg_change_pct: float


@dataclass(frozen=True)
class MarketHeatmapResult:
    """Complete market heatmap."""
    sectors: List[SectorHeatmap]
    timestamp: str
    market_status: str = "open"


@dataclass(frozen=True)
class CorrelationMatrixResult:
    """N×N correlation matrix result."""
    symbols: List[str]
    matrix: List[List[float]]
    period_days: int
    timestamp: str
    data_points: int
    note: Optional[str] = None


@dataclass(frozen=True)
class CointegrationInput:
    """Validated cointegration request."""
    symbols: List[str]
    period_days: int
    significance_level: float


@dataclass(frozen=True)
class CointegrationAnalysisResult:
    """Cointegration analysis output."""
    symbols: List[str]
    is_cointegrated: bool
    test_statistic: float
    p_value: float
    critical_values: Dict[str, float]
    hedge_ratio: Optional[float]
    half_life_days: Optional[float]
    spread_mean: Optional[float]
    spread_std: Optional[float]
    period_days: int
    data_points: int
    timestamp: str
    note: Optional[str] = None


@dataclass(frozen=True)
class ScannerFilter:
    """Validated scanner filter criteria."""
    min_change_pct: Optional[float] = None
    max_change_pct: Optional[float] = None
    min_volume_surge: Optional[float] = None
    trend: Optional[str] = None  # "up" or "down"


@dataclass(frozen=True)
class ScannerHit:
    """Single scanner match."""
    symbol: str
    price: Decimal
    change_5d_pct: float
    sma_10: Decimal
    above_sma: bool
    data_points: int


@dataclass(frozen=True)
class ScannerResult:
    """Complete scanner output."""
    matches: List[ScannerHit]
    total: int
    filters_applied: ScannerFilter
    timestamp: str
    note: Optional[str] = None


# -- Pure Functions: Heatmap ------------------------------------

def compute_daily_change_pct(prices: List[Decimal]) -> float:
    """Compute daily change percentage from last two prices.

    Returns 0.0 if insufficient data or denominator is zero.
    """
    if len(prices) < 2 or prices[-2] == 0:
        return 0.0
    return float(round(((prices[-1] - prices[-2]) / prices[-2]) * 100, 2))


def compute_sector_avg_change(entries: List[HeatmapStockEntry]) -> float:
    """Compute average change_pct among stocks with valid prices."""
    valid = [e.change_pct for e in entries if e.price is not None]
    if not valid:
        return 0.0
    return round(sum(valid) / len(valid), 2)


def build_heatmap_stock_entry(symbol: str, prices: List[Decimal]) -> HeatmapStockEntry:
    """Build a single heatmap stock entry from price data."""
    if len(prices) >= 2:
        return HeatmapStockEntry(
            symbol=symbol,
            price=prices[-1],
            change_pct=compute_daily_change_pct(prices),
        )
    return HeatmapStockEntry(symbol=symbol, price=None, change_pct=0.0)


def build_sector_heatmap(
    sector_name: str,
    sector_symbols: List[str],
    price_map: Dict[str, List[Decimal]],
) -> SectorHeatmap:
    """Build a sector heatmap from price data."""
    entries = [build_heatmap_stock_entry(sym, price_map.get(sym, [])) for sym in sector_symbols]
    return SectorHeatmap(
        sector_name=sector_name,
        stocks=entries,
        avg_change_pct=compute_sector_avg_change(entries),
    )


def build_market_heatmap(
    price_map: Dict[str, List[Decimal]],
    sectors: Dict[str, List[str]] = KRX_SECTORS,
) -> MarketHeatmapResult:
    """Build the complete market heatmap from price data."""
    sector_list = [
        build_sector_heatmap(name, syms, price_map) for name, syms in sectors.items()
    ]
    return MarketHeatmapResult(
        sectors=sector_list,
        timestamp=_now_kst().isoformat(),
    )


# -- Pure Functions: Correlation --------------------------------

def validate_correlation_symbols(raw_symbols: str) -> List[str]:
    """Parse and validate comma-separated symbols string.

    Raises ValidationError if < 2 or > 20 symbols.
    """
    symbol_list = [s.strip().upper() for s in raw_symbols.split(",") if s.strip()]

    if len(symbol_list) < MIN_CORRELATION_SYMBOLS:
        raise ValidationError(
            "At least 2 symbols required for correlation analysis",
            context={"symbol_count": len(symbol_list)},
        )
    if len(symbol_list) > MAX_CORRELATION_SYMBOLS:
        raise ValidationError(
            f"Maximum {MAX_CORRELATION_SYMBOLS} symbols allowed",
            context={"symbol_count": len(symbol_list)},
        )
    return symbol_list


def build_identity_matrix(symbols: List[str], period_days: int, note: str) -> CorrelationMatrixResult:
    """Build an identity-matrix fallback result."""
    n = len(symbols)
    return CorrelationMatrixResult(
        symbols=symbols,
        matrix=[[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)],
        period_days=period_days,
        timestamp=_now_kst().isoformat(),
        data_points=0,
        note=note,
    )


def build_correlation_result(
    ordered_symbols: List[str],
    raw_matrix: List[List[float]],
    period_days: int,
    min_data_points: int,
) -> CorrelationMatrixResult:
    """Build a correlation matrix result with rounding."""
    rounded_matrix = [[round(v, 4) for v in row] for row in raw_matrix]
    return CorrelationMatrixResult(
        symbols=ordered_symbols,
        matrix=rounded_matrix,
        period_days=period_days,
        timestamp=_now_kst().isoformat(),
        data_points=min_data_points,
    )


# -- Pure Functions: Cointegration ------------------------------

def validate_cointegration_input(raw: Dict[str, Any]) -> CointegrationInput:
    """Validate and parse raw cointegration request dict.

    Raises ValidationError if symbols list has < 2 entries.
    """
    symbols = raw.get("symbols", [])
    if len(symbols) < 2:
        raise ValidationError(
            "At least 2 symbols required for cointegration analysis",
            context={"symbol_count": len(symbols)},
        )
    return CointegrationInput(
        symbols=[s.upper() for s in symbols[:2]],
        period_days=raw.get("period_days", 90),
        significance_level=raw.get("significance_level", 0.05),
    )


def build_cointegration_insufficient_data(
    symbols: List[str],
    period_days: int,
    data_points: int,
) -> CointegrationAnalysisResult:
    """Build a fallback result when data is insufficient."""
    return CointegrationAnalysisResult(
        symbols=symbols,
        is_cointegrated=False,
        test_statistic=0.0,
        p_value=1.0,
        critical_values={"1%": -3.43, "5%": -2.86, "10%": -2.57},
        hedge_ratio=None,
        half_life_days=None,
        spread_mean=None,
        spread_std=None,
        period_days=period_days,
        data_points=data_points,
        timestamp=_now_kst().isoformat(),
        note=f"Insufficient data ({data_points} points, need ≥{MIN_COINTEGRATION_DATA_POINTS})",
    )


def build_cointegration_result(
    result: Any,  # CointegrationResult from shared.analysis
    period_days: int,
    data_points: int,
) -> CointegrationAnalysisResult:
    """Build CointegrationAnalysisResult from shared.analysis CointegrationResult."""
    return CointegrationAnalysisResult(
        symbols=[result.symbol1, result.symbol2],
        is_cointegrated=result.is_cointegrated,
        test_statistic=round(float(result.test_statistic), 4),
        p_value=round(float(result.p_value), 6),
        critical_values={k: round(float(v), 4) for k, v in result.critical_values.items()},
        hedge_ratio=round(float(result.hedge_ratio), 4) if result.hedge_ratio else None,
        half_life_days=round(float(result.half_life), 2) if result.half_life else None,
        spread_mean=round(float(result.spread_mean), 4),
        spread_std=round(float(result.spread_std), 4),
        period_days=period_days,
        data_points=data_points,
        timestamp=_now_kst().isoformat(),
    )


# -- Pure Functions: Scanner ------------------------------------

def parse_scanner_filter(raw: Dict[str, Any]) -> ScannerFilter:
    """Parse raw dict into validated ScannerFilter."""
    return ScannerFilter(
        min_change_pct=raw.get("min_change_pct"),
        max_change_pct=raw.get("max_change_pct"),
        min_volume_surge=raw.get("min_volume_surge"),
        trend=raw.get("trend"),
    )


def compute_change_n_days(prices: List[Decimal], n: int = 5) -> float:
    """Compute N-day change percentage.

    Uses the price at index -n vs last price.
    Returns 0.0 if denominator is zero.
    """
    if len(prices) < n:
        prev = prices[0]
    else:
        prev = prices[-n]
    if prev == 0:
        return 0.0
    return float(round(((prices[-1] - prev) / prev) * 100, 2))


def compute_sma_simple(prices: List[Decimal], period: int = 10) -> Decimal:
    """Compute simple moving average over last *period* values.

    Falls back to all data if fewer than *period* values available.
    Returns Decimal since SMA is a price-derived value.
    """
    window = prices[-period:] if len(prices) >= period else prices
    if not window:
        return Decimal("0")
    return Decimal(str(round(sum(window) / len(window), 2)))


def build_scanner_hit(symbol: str, prices: List[Decimal]) -> Optional[ScannerHit]:
    """Build a ScannerHit from price data. Returns None if insufficient data."""
    if len(prices) < MIN_SCANNER_DATA_POINTS:
        return None
    current = prices[-1]
    change_5d = compute_change_n_days(prices, 5)
    sma_10 = compute_sma_simple(prices, 10)
    return ScannerHit(
        symbol=symbol,
        price=current,
        change_5d_pct=change_5d,
        sma_10=sma_10,
        above_sma=current > sma_10,
        data_points=len(prices),
    )


def apply_scanner_filters(hits: List[ScannerHit], f: ScannerFilter) -> List[ScannerHit]:
    """Apply filter criteria, returning only matching hits."""
    result: List[ScannerHit] = []
    for hit in hits:
        if f.min_change_pct is not None and hit.change_5d_pct < f.min_change_pct:
            continue
        if f.max_change_pct is not None and hit.change_5d_pct > f.max_change_pct:
            continue
        if f.trend == "up" and not hit.above_sma:
            continue
        if f.trend == "down" and hit.above_sma:
            continue
        result.append(hit)
    return result


def sort_scanner_hits(hits: List[ScannerHit]) -> List[ScannerHit]:
    """Sort scanner hits by absolute 5-day change (most volatile first)."""
    return sorted(hits, key=lambda h: abs(h.change_5d_pct), reverse=True)
