"""
Sector Analysis -- Domain Entity

Pure business logic for sector classification, performance aggregation,
rotation detection, and response mapping.  Zero external dependencies.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

# -- Constants --------------------------------------------------

HOT_THRESHOLD_FACTOR: float = 0.5
"""hot_sectors threshold = mean + factor × std_dev"""

COLD_THRESHOLD_FACTOR: float = 0.5
"""cold_sectors threshold = mean − factor × std_dev"""

ROTATION_STD_DEV_THRESHOLD: float = 1.0
"""Minimum std-dev to declare rotation detected."""

DEFAULT_SECTOR: str = "Others"

SECTOR_KEYWORDS: Dict[str, List[str]] = {
    "Technology": [
        "반도체", "IT", "소프트웨어", "전자", "컴퓨터",
        "Electronics", "Samsung", "SK하이닉스", "LG전자",
    ],
    "Finance": [
        "은행", "증권", "보험", "금융",
        "Bank", "KB", "신한", "우리은행", "Financial",
    ],
    "Manufacturing": ["제조", "철강", "화학", "기계", "POSCO", "Steel"],
    "Healthcare": [
        "제약", "바이오", "의료", "헬스케어",
        "Celltrion", "셀트리온", "Bio",
    ],
    "Consumer": ["유통", "소비재", "식품", "음료", "LG생활", "Consumer"],
    "Energy": [
        "에너지", "전력", "가스", "석유",
        "한국전력", "SK에너지", "Energy",
    ],
    "Automotive": ["자동차", "부품", "Motor", "Hyundai", "현대", "기아"],
    "Telecom": ["통신", "방송", "Telecom", "SK텔레콤", "KT"],
    "Construction": ["건설", "부동산", "C&T", "Construction", "현대건설"],
    "Entertainment": [
        "엔터", "게임", "미디어",
        "HYBE", "Entertainment", "넷마블", "카카오",
    ],
}

# [REMOVED] SIMULATED_SECTORS constant and get_simulated_sector_data() deleted
# -- Zero-Mocking policy: no fake data served to clients
SIMULATED_SECTORS: List[Dict[str, Any]] = []  # kept as empty for import compatibility


# -- Value Objects ----------------------------------------------

@dataclass(frozen=True)
class SectorPerformance:
    """Immutable result of a single-sector performance calculation."""

    sector_name: str
    stock_count: int
    avg_change_percent: float
    leading_stock: Optional[str] = None
    leading_stock_change: Optional[float] = None
    total_volume: Optional[int] = None
    market_cap: Optional[Decimal] = None


@dataclass(frozen=True)
class SectorRotationResult:
    """Immutable rotation analysis result."""

    hot_sectors: Tuple[Dict, ...] = ()
    cold_sectors: Tuple[Dict, ...] = ()
    rotation_detected: bool = False
    mean_performance: float = 0.0
    volatility: float = 0.0
    analysis_time: str = ""


@dataclass(frozen=True)
class MappedSectorItem:
    """Immutable sector item mapped for the frontend response."""

    name: str
    performance_1d: float = 0.0
    performance_1w: float = 0.0
    performance_1m: float = 0.0
    market_cap: Decimal = Decimal("0")
    top_stocks: Tuple[str, ...] = ()


# -- Pure Functions: classification -----------------------------

def classify_stock_sector(
    stock_name: str,
    keywords: Dict[str, List[str]] | None = None,
) -> str:
    """Classify a stock into a sector based on its name.

    Uses ``SECTOR_KEYWORDS`` by default.  Returns ``"Others"`` when no
    keyword matches.
    """
    kw_map = keywords if keywords is not None else SECTOR_KEYWORDS
    for sector, kw_list in kw_map.items():
        for kw in kw_list:
            if kw in stock_name:
                return sector
    return DEFAULT_SECTOR


def compute_change_percent(current_price: float, previous_close: float) -> float:
    """Compute percentage change between current and previous closing prices.

    Returns 0.0 when *previous_close* ≤ 0.
    """
    if previous_close <= 0:
        return 0.0
    return (current_price - previous_close) / previous_close * 100


# -- Pure Functions: aggregation --------------------------------

def build_sector_performance(
    sector_name: str,
    stocks: List[Dict[str, Any]],
) -> SectorPerformance:
    """Build a ``SectorPerformance`` from a list of stock dicts.

    Each dict must have keys: ``change_percent``, ``volume``, ``market_cap``,
    ``name``, ``symbol``.
    """
    if not stocks:
        return SectorPerformance(sector_name=sector_name, stock_count=0, avg_change_percent=0.0)

    avg_change = sum(s["change_percent"] for s in stocks) / len(stocks)
    leading = max(stocks, key=lambda x: x["change_percent"])
    total_volume = sum(s.get("volume", 0) for s in stocks)
    total_market_cap = sum((s.get("market_cap", Decimal("0")) for s in stocks), Decimal("0"))

    return SectorPerformance(
        sector_name=sector_name,
        stock_count=len(stocks),
        avg_change_percent=avg_change,
        leading_stock=f"{leading['name']} ({leading['symbol']})",
        leading_stock_change=leading["change_percent"],
        total_volume=total_volume,
        market_cap=total_market_cap,
    )


def performance_to_dict(p: SectorPerformance) -> Dict[str, Any]:
    """Serialize ``SectorPerformance`` to an API-compatible dict."""
    return {
        "sector_name": p.sector_name,
        "stock_count": p.stock_count,
        "avg_change_percent": round(p.avg_change_percent, 2),
        "leading_stock": p.leading_stock,
        "leading_stock_change": (
            round(p.leading_stock_change, 2) if p.leading_stock_change is not None else None
        ),
        "total_volume": p.total_volume,
        "market_cap": p.market_cap,
    }


def sort_sector_performances(
    sectors: List[Dict],
    *,
    descending: bool = True,
) -> List[Dict]:
    """Sort sector dicts by ``avg_change_percent``."""
    return sorted(
        sectors,
        key=lambda x: x.get("avg_change_percent", 0),
        reverse=descending,
    )


def get_simulated_sector_data() -> List[Dict]:
    """[REMOVED] Simulated sector data removed -- Zero-Mocking policy.

    Returns empty list. Kept as stub for import compatibility.
    """
    return []


# -- Pure Functions: rotation -----------------------------------

def compute_rotation_stats(
    sector_performances: List[Dict],
) -> Tuple[float, float]:
    """Compute (mean_performance, std_dev) from a list of sector dicts.

    Returns ``(0.0, 0.0)`` for an empty list.
    """
    if not sector_performances:
        return (0.0, 0.0)
    changes = [s.get("avg_change_percent", 0) for s in sector_performances]
    mean = sum(changes) / len(changes)
    variance = sum((c - mean) ** 2 for c in changes) / len(changes)
    return (mean, math.sqrt(variance))


def classify_rotation_sectors(
    sector_performances: List[Dict],
    mean: float,
    std_dev: float,
    *,
    hot_factor: float = HOT_THRESHOLD_FACTOR,
    cold_factor: float = COLD_THRESHOLD_FACTOR,
    rotation_threshold: float = ROTATION_STD_DEV_THRESHOLD,
) -> Tuple[List[Dict], List[Dict], bool]:
    """Classify sectors into hot/cold and determine whether rotation is detected.

    Returns ``(hot_sectors, cold_sectors, rotation_detected)``.
    """
    hot_threshold = mean + hot_factor * std_dev
    cold_threshold = mean - cold_factor * std_dev

    hot = [s for s in sector_performances if s.get("avg_change_percent", 0) > hot_threshold]
    cold = [s for s in sector_performances if s.get("avg_change_percent", 0) < cold_threshold]
    detected = bool(hot) and bool(cold) and std_dev > rotation_threshold

    return (hot, cold, detected)


def build_rotation_result(
    hot_sectors: List[Dict],
    cold_sectors: List[Dict],
    rotation_detected: bool,
    mean_performance: float,
    volatility: float,
    *,
    analysis_time: str,
) -> SectorRotationResult:
    """Construct an immutable ``SectorRotationResult``."""
    return SectorRotationResult(
        hot_sectors=tuple(hot_sectors),
        cold_sectors=tuple(cold_sectors),
        rotation_detected=rotation_detected,
        mean_performance=round(mean_performance, 2),
        volatility=round(volatility, 2),
        analysis_time=analysis_time,
    )


def rotation_result_to_dict(r: SectorRotationResult) -> Dict[str, Any]:
    """Serialize ``SectorRotationResult`` to an API dict."""
    return {
        "hot_sectors": list(r.hot_sectors),
        "cold_sectors": list(r.cold_sectors),
        "rotation_detected": r.rotation_detected,
        "mean_performance": r.mean_performance,
        "volatility": r.volatility,
        "analysis_time": r.analysis_time,
    }


def build_empty_rotation_result() -> Dict[str, Any]:
    """Build the canonical empty-rotation response dict."""
    return {
        "hot_sectors": [],
        "cold_sectors": [],
        "rotation_detected": False,
        "message": "Insufficient data for rotation analysis",
    }


# -- Pure Functions: frontend mapping ---------------------------

def map_sector_to_item(raw: Dict[str, Any]) -> MappedSectorItem:
    """Map a raw sector dict to a ``MappedSectorItem`` for the frontend.

    The ``leading_stock`` field is extracted as the sole ``top_stocks`` entry.
    Until multi-timeframe support is available, ``performance_1w`` and
    ``performance_1m`` mirror ``performance_1d``.
    """
    leading = raw.get("leading_stock", "")
    top_stocks = (leading,) if leading else ()
    avg_change = raw.get("avg_change_percent", 0.0)

    return MappedSectorItem(
        name=raw.get("sector_name", ""),
        performance_1d=avg_change,
        performance_1w=avg_change,  # Same data until multi-TF support
        performance_1m=avg_change,  # Same data until multi-TF support
        market_cap=Decimal(str(raw.get("market_cap", 0) or 0)),
        top_stocks=top_stocks,
    )


def map_sectors_to_items(raw_sectors: List[Dict]) -> List[MappedSectorItem]:
    """Map a list of raw sector dicts to ``MappedSectorItem`` instances."""
    return [map_sector_to_item(s) for s in raw_sectors]
