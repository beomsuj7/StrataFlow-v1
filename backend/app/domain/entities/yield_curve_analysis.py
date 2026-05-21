"""
Yield Curve Analysis - Domain Entity (Pure)

Frozen value objects, constants, and side-effect-free functions
for yield-curve retrieval and 10Y-2Y spread analysis.

No I/O, no framework imports, no database coupling.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

STANDARD_MATURITIES: Tuple[str, ...] = (
    "1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y",
)

TENOR_DB_KEYS: Tuple[str, ...] = (
    "1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y", "10Y", "20Y", "30Y",
)

DEFAULT_COUNTRY: str = "KOR"
DEFAULT_INSTRUMENT_TYPE: str = "TREASURY"

DEFAULT_SPREAD_DAYS: int = 30
MIN_SPREAD_DAYS: int = 1
MAX_SPREAD_DAYS: int = 365

SIMULATED_YIELDS: Dict[str, float] = {
    "1M": 3.20,
    "3M": 3.35,
    "6M": 3.50,
    "1Y": 3.45,
    "2Y": 3.40,
    "3Y": 3.38,
    "5Y": 3.42,
    "7Y": 3.48,
    "10Y": 3.55,
    "20Y": 3.65,
    "30Y": 3.70,
}

SIMULATED_DAILY_CHANGE: float = 0.5

SPREAD_INITIAL_VALUE: float = 0.25
SPREAD_DAILY_DECAY: float = 0.005
SPREAD_ROUND_DIGITS: int = 4


# ---------------------------------------------------------------------------
# Frozen Value Objects
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class CurvePoint:
    """A single point on the yield curve."""

    maturity: str
    yield_rate: float
    change_from_prev_day: Optional[float] = None


@dataclass(frozen=True, slots=True)
class YieldCurveData:
    """Complete yield-curve snapshot for one country/instrument."""

    country: str
    instrument_type: str
    timestamp: str
    curve: Tuple[CurvePoint, ...]
    spread_10y_2y: Optional[float] = None
    is_inverted: bool = False


@dataclass(frozen=True, slots=True)
class SpreadEntry:
    """A single historical 10Y-2Y spread data point."""

    date: str
    spread_10y_2y: float
    is_inverted: bool


# ---------------------------------------------------------------------------
# Pure helper functions
# ---------------------------------------------------------------------------

def safe_float(value: Any) -> Optional[float]:
    """Convert *value* to ``float``, returning ``None`` when impossible."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def format_date(date_obj: Any) -> str:
    """Return ISO-formatted string for a date-like object."""
    if hasattr(date_obj, "isoformat"):
        return date_obj.isoformat()
    return str(date_obj)


# ---------------------------------------------------------------------------
# Curve-point builders
# ---------------------------------------------------------------------------

def build_curve_points_from_tenors(
    tenor_data: Dict[str, Optional[float]],
    prev_tenor_data: Optional[Dict[str, Optional[float]]] = None,
) -> Tuple[CurvePoint, ...]:
    """Create ``CurvePoint`` tuple from ``{maturity: rate}`` dict.

    When *prev_tenor_data* is provided, ``change_from_prev_day`` is computed
    as ``current - previous`` for each maturity that exists in both dicts.
    Entries whose *rate* is ``None`` are silently skipped.
    """
    points = []
    for maturity, rate in tenor_data.items():
        if rate is None:
            continue
        change: Optional[float] = None
        if prev_tenor_data is not None:
            prev = prev_tenor_data.get(maturity)
            if prev is not None:
                change = round(float(rate) - float(prev), 4)
        points.append(
            CurvePoint(
                maturity=maturity,
                yield_rate=float(rate),
                change_from_prev_day=change,
            )
        )
    return tuple(points)


# ---------------------------------------------------------------------------
# Spread computation
# ---------------------------------------------------------------------------

def compute_spread(
    rate_10y: Optional[float],
    rate_2y: Optional[float],
) -> Optional[float]:
    """Compute the 10 Y-2 Y spread; ``None`` if either rate is missing."""
    if rate_10y is not None and rate_2y is not None:
        return rate_10y - rate_2y
    return None


def is_curve_inverted(spread: Optional[float]) -> bool:
    """``True`` when the 10 Y-2 Y spread is negative."""
    return spread is not None and spread < 0


# ---------------------------------------------------------------------------
# YieldCurveData builders
# ---------------------------------------------------------------------------

def build_yield_curve_data(
    country: str,
    instrument_type: str,
    timestamp: str,
    curve: Tuple[CurvePoint, ...],
    spread_10y_2y: Optional[float] = None,
    is_inverted: bool = False,
) -> YieldCurveData:
    """Assemble a ``YieldCurveData`` value object."""
    return YieldCurveData(
        country=country,
        instrument_type=instrument_type,
        timestamp=timestamp,
        curve=curve,
        spread_10y_2y=spread_10y_2y,
        is_inverted=is_inverted,
    )


def build_simulated_curve(
    country: str,
    instrument_type: str,
    now_str: str,
) -> YieldCurveData:
    """Return a realistic simulated Korean-treasury yield curve."""
    curve = tuple(
        CurvePoint(
            maturity=m,
            yield_rate=r,
            change_from_prev_day=SIMULATED_DAILY_CHANGE,
        )
        for m, r in SIMULATED_YIELDS.items()
    )
    spread = SIMULATED_YIELDS["10Y"] - SIMULATED_YIELDS["2Y"]
    return YieldCurveData(
        country=country,
        instrument_type=instrument_type,
        timestamp=now_str,
        curve=curve,
        spread_10y_2y=spread,
        is_inverted=spread < 0,
    )


# ---------------------------------------------------------------------------
# SpreadEntry builders
# ---------------------------------------------------------------------------

def build_spread_entry(
    index: int,
    date_str: str,
) -> SpreadEntry:
    """Build a single simulated spread entry at *index* offset."""
    spread = round(
        SPREAD_INITIAL_VALUE - (index * SPREAD_DAILY_DECAY),
        SPREAD_ROUND_DIGITS,
    )
    return SpreadEntry(
        date=date_str,
        spread_10y_2y=spread,
        is_inverted=spread < 0,
    )


def build_simulated_historical_spreads(
    date_strings: Sequence[str],
) -> Tuple[SpreadEntry, ...]:
    """Build simulated spread entries with a gradually narrowing spread."""
    return tuple(
        build_spread_entry(i, d) for i, d in enumerate(date_strings)
    )


def compute_spread_from_row(
    tenor_10y: Any,
    tenor_2y: Any,
    date_str: str,
) -> Optional[SpreadEntry]:
    """Compute a ``SpreadEntry`` from raw tenor values.

    Returns ``None`` when either tenor is missing.
    """
    rate_10y = safe_float(tenor_10y)
    rate_2y = safe_float(tenor_2y)
    if rate_10y is not None and rate_2y is not None:
        spread = round(rate_10y - rate_2y, SPREAD_ROUND_DIGITS)
        return SpreadEntry(
            date=date_str,
            spread_10y_2y=spread,
            is_inverted=spread < 0,
        )
    return None


def compute_historical_spreads(
    rows_data: Sequence[Dict[str, Any]],
) -> Tuple[SpreadEntry, ...]:
    """Compute spread entries from DB-row dicts.

    Each dict must carry ``tenor_10y``, ``tenor_2y``, and ``date`` keys.
    """
    entries: List[SpreadEntry] = []
    for row in rows_data:
        entry = compute_spread_from_row(
            row.get("tenor_10y"),
            row.get("tenor_2y"),
            row.get("date", ""),
        )
        if entry is not None:
            entries.append(entry)
    return tuple(entries)


# ---------------------------------------------------------------------------
# Serialisation helpers (VO -> dict)
# ---------------------------------------------------------------------------

def curve_point_to_dict(point: CurvePoint) -> Dict[str, Any]:
    """Serialise a ``CurvePoint`` to an API-compatible dict."""
    return {
        "maturity": point.maturity,
        "yieldRate": point.yield_rate,
        "changeFromPrevDay": point.change_from_prev_day,
    }


def yield_curve_data_to_dict(data: YieldCurveData) -> Dict[str, Any]:
    """Serialise a ``YieldCurveData`` to an API-compatible dict."""
    return {
        "country": data.country,
        "instrumentType": data.instrument_type,
        "timestamp": data.timestamp,
        "curve": [curve_point_to_dict(p) for p in data.curve],
        "spread_10y_2y": data.spread_10y_2y,
        "isInverted": data.is_inverted,
    }


def spread_entry_to_dict(entry: SpreadEntry) -> Dict[str, Any]:
    """Serialise a ``SpreadEntry`` to an API-compatible dict."""
    return {
        "date": entry.date,
        "spread_10y_2y": entry.spread_10y_2y,
        "is_inverted": entry.is_inverted,
    }


def spread_entries_to_dicts(
    entries: Sequence[SpreadEntry],
) -> List[Dict[str, Any]]:
    """Serialise a sequence of ``SpreadEntry`` objects."""
    return [spread_entry_to_dict(e) for e in entries]
