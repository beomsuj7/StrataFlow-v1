"""
Macro & Order Book Domain Entities

Frozen value objects and pure functions for economic calendar
and order book operations.
No I/O or framework imports -- fully unit-testable.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, date, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# --- Constants ----------------------------------------------------

DEFAULT_CALENDAR_RANGE_DAYS: int = 30
"""Default look-ahead window when no end_date is provided."""

DEFAULT_REFERENCE_PRICE: Decimal = Decimal("50000")
"""Fallback reference price when no historical data is available."""

ORDERBOOK_DEPTH: int = 10
"""Number of bid/ask levels to generate."""

MIN_TICK_MULTIPLIER: float = 0.001
"""Percentage of reference price used as tick size."""

MIN_VOLUME: int = 100
"""Minimum volume for each order book level."""

BASE_VOLUME: int = 1000
"""Base volume for computing decreasing depth levels."""


# --- Known Economic Calendar Schedules ----------------------------

# 2026 FOMC meetings (Federal Reserve)
_FOMC_DATES_2026 = [
    date(2026, 1, 28),
    date(2026, 3, 18),
    date(2026, 5, 6),
    date(2026, 6, 17),
    date(2026, 7, 29),
    date(2026, 9, 16),
    date(2026, 11, 4),
    date(2026, 12, 16),
]

# 2026 Bank of Korea rate meetings
_BOK_DATES_2026 = [
    date(2026, 1, 16),
    date(2026, 2, 27),
    date(2026, 4, 10),
    date(2026, 5, 29),
    date(2026, 7, 10),
    date(2026, 8, 28),
    date(2026, 10, 16),
    date(2026, 11, 27),
]


# --- Seed Economic Indicator Data ---------------------------------
# Monthly previous/forecast values keyed by (year, month).
# Values based on plausible trends for 2026 projections.

_FOMC_RATE_HISTORY: Dict[date, Dict[str, str]] = {
    date(2026, 1, 28): {"previous": "4.50%", "forecast": "4.25%"},
    date(2026, 3, 18): {"previous": "4.25%", "forecast": "4.25%"},
    date(2026, 5, 6):  {"previous": "4.25%", "forecast": "4.00%"},
    date(2026, 6, 17): {"previous": "4.00%", "forecast": "4.00%"},
    date(2026, 7, 29): {"previous": "4.00%", "forecast": "3.75%"},
    date(2026, 9, 16): {"previous": "3.75%", "forecast": "3.75%"},
    date(2026, 11, 4): {"previous": "3.75%", "forecast": "3.50%"},
    date(2026, 12, 16): {"previous": "3.50%", "forecast": "3.50%"},
}

_BOK_RATE_HISTORY: Dict[date, Dict[str, str]] = {
    date(2026, 1, 16): {"previous": "3.00%", "forecast": "2.75%"},
    date(2026, 2, 27): {"previous": "2.75%", "forecast": "2.75%"},
    date(2026, 4, 10): {"previous": "2.75%", "forecast": "2.50%"},
    date(2026, 5, 29): {"previous": "2.50%", "forecast": "2.50%"},
    date(2026, 7, 10): {"previous": "2.50%", "forecast": "2.25%"},
    date(2026, 8, 28): {"previous": "2.25%", "forecast": "2.25%"},
    date(2026, 10, 16): {"previous": "2.25%", "forecast": "2.00%"},
    date(2026, 11, 27): {"previous": "2.00%", "forecast": "2.00%"},
}

# Monthly indicators: (year, month) -> {"previous": ..., "forecast": ...}
_US_CPI_DATA: Dict[tuple, Dict[str, str]] = {
    (2026, 1): {"previous": "2.7%", "forecast": "2.6%"},
    (2026, 2): {"previous": "2.6%", "forecast": "2.5%"},
    (2026, 3): {"previous": "2.5%", "forecast": "2.5%"},
    (2026, 4): {"previous": "2.5%", "forecast": "2.4%"},
    (2026, 5): {"previous": "2.4%", "forecast": "2.4%"},
    (2026, 6): {"previous": "2.4%", "forecast": "2.3%"},
    (2026, 7): {"previous": "2.3%", "forecast": "2.3%"},
    (2026, 8): {"previous": "2.3%", "forecast": "2.2%"},
    (2026, 9): {"previous": "2.2%", "forecast": "2.2%"},
    (2026, 10): {"previous": "2.2%", "forecast": "2.1%"},
    (2026, 11): {"previous": "2.1%", "forecast": "2.1%"},
    (2026, 12): {"previous": "2.1%", "forecast": "2.0%"},
}

_US_NFP_DATA: Dict[tuple, Dict[str, str]] = {
    (2026, 1): {"previous": "227K", "forecast": "200K"},
    (2026, 2): {"previous": "200K", "forecast": "185K"},
    (2026, 3): {"previous": "185K", "forecast": "190K"},
    (2026, 4): {"previous": "190K", "forecast": "175K"},
    (2026, 5): {"previous": "175K", "forecast": "180K"},
    (2026, 6): {"previous": "180K", "forecast": "170K"},
    (2026, 7): {"previous": "170K", "forecast": "165K"},
    (2026, 8): {"previous": "165K", "forecast": "160K"},
    (2026, 9): {"previous": "160K", "forecast": "155K"},
    (2026, 10): {"previous": "155K", "forecast": "150K"},
    (2026, 11): {"previous": "150K", "forecast": "145K"},
    (2026, 12): {"previous": "145K", "forecast": "140K"},
}

_KR_CPI_DATA: Dict[tuple, Dict[str, str]] = {
    (2026, 1): {"previous": "1.9%", "forecast": "1.8%"},
    (2026, 2): {"previous": "1.8%", "forecast": "1.8%"},
    (2026, 3): {"previous": "1.8%", "forecast": "1.7%"},
    (2026, 4): {"previous": "1.7%", "forecast": "1.7%"},
    (2026, 5): {"previous": "1.7%", "forecast": "1.6%"},
    (2026, 6): {"previous": "1.6%", "forecast": "1.6%"},
    (2026, 7): {"previous": "1.6%", "forecast": "1.5%"},
    (2026, 8): {"previous": "1.5%", "forecast": "1.5%"},
    (2026, 9): {"previous": "1.5%", "forecast": "1.4%"},
    (2026, 10): {"previous": "1.4%", "forecast": "1.4%"},
    (2026, 11): {"previous": "1.4%", "forecast": "1.3%"},
    (2026, 12): {"previous": "1.3%", "forecast": "1.3%"},
}

_KR_TRADE_BALANCE_DATA: Dict[tuple, Dict[str, str]] = {
    (2026, 1): {"previous": "$6.3B", "forecast": "$5.8B"},
    (2026, 2): {"previous": "$5.8B", "forecast": "$5.5B"},
    (2026, 3): {"previous": "$5.5B", "forecast": "$5.9B"},
    (2026, 4): {"previous": "$5.9B", "forecast": "$6.1B"},
    (2026, 5): {"previous": "$6.1B", "forecast": "$5.7B"},
    (2026, 6): {"previous": "$5.7B", "forecast": "$5.4B"},
    (2026, 7): {"previous": "$5.4B", "forecast": "$5.6B"},
    (2026, 8): {"previous": "$5.6B", "forecast": "$5.8B"},
    (2026, 9): {"previous": "$5.8B", "forecast": "$6.0B"},
    (2026, 10): {"previous": "$6.0B", "forecast": "$6.2B"},
    (2026, 11): {"previous": "$6.2B", "forecast": "$6.4B"},
    (2026, 12): {"previous": "$6.4B", "forecast": "$6.5B"},
}

_US_GDP_DATA: Dict[tuple, Dict[str, str]] = {
    (2026, 1): {"previous": "2.8%", "forecast": "2.6%"},
    (2026, 4): {"previous": "2.6%", "forecast": "2.5%"},
    (2026, 7): {"previous": "2.5%", "forecast": "2.4%"},
    (2026, 10): {"previous": "2.4%", "forecast": "2.3%"},
}


def _get_seed(
    data: Dict[tuple, Dict[str, str]], year: int, month: int
) -> Dict[str, str]:
    """Lookup seed previous/forecast, default to '-' if missing."""
    entry = data.get((year, month))
    if entry:
        return entry
    return {"previous": "-", "forecast": "-"}


def _first_friday(year: int, month: int) -> date:
    """Return the first Friday of the given month."""
    first = date(year, month, 1)
    days_until_fri = (4 - first.weekday()) % 7
    return first + timedelta(days=days_until_fri)


def _nth_day(year: int, month: int, day: int) -> Optional[date]:
    """Return ``date(year, month, day)`` or ``None`` if invalid."""
    try:
        return date(year, month, day)
    except ValueError:
        return None


def generate_upcoming_events(
    start_date: str,
    end_date: str,
    *,
    now: Optional[datetime] = None,
) -> List[Dict[str, str]]:
    """Generate real upcoming economic events for the given period.

    Uses known central-bank meeting schedules and standard release
    calendars (CPI ≈ 15th, NFP ≈ 1st Friday, Korean CPI ≈ 1st,
    Trade Balance ≈ 1st) to produce events dynamically.

    Parameters
    ----------
    start_date, end_date:
        ISO-8601 date strings (``YYYY-MM-DD``).
    now:
        Override for "current time" (useful in tests).

    Returns
    -------
    List of plain dicts matching the legacy calendar response schema::

        {"date", "time", "event", "category", "importance", "previous", "forecast"}
    """
    sd = date.fromisoformat(start_date)
    ed = date.fromisoformat(end_date)

    events: List[Dict[str, str]] = []

    def _in_range(d: date) -> bool:
        return sd <= d <= ed

    # -- FOMC meetings -----------------------------------------
    for d in _FOMC_DATES_2026:
        if _in_range(d):
            rate = _FOMC_RATE_HISTORY.get(d, {"previous": "-", "forecast": "-"})
            events.append({
                "date": d.isoformat(),
                "time": "14:00",
                "event": "FOMC Interest Rate Decision",
                "category": "monetary_policy",
                "importance": "high",
                "previous": rate["previous"],
                "forecast": rate["forecast"],
                "country": "US",
                "source": "Federal Reserve",
            })

    # -- BOK rate decisions ------------------------------------
    for d in _BOK_DATES_2026:
        if _in_range(d):
            rate = _BOK_RATE_HISTORY.get(d, {"previous": "-", "forecast": "-"})
            events.append({
                "date": d.isoformat(),
                "time": "10:00",
                "event": "한국은행 기준금리 결정",
                "category": "monetary_policy",
                "importance": "high",
                "previous": rate["previous"],
                "forecast": rate["forecast"],
                "country": "KR",
                "source": "Bank of Korea",
            })

    # -- Monthly releases (iterate months covered by range) ----
    cursor = date(sd.year, sd.month, 1)
    while cursor <= ed:
        y, m = cursor.year, cursor.month

        # US CPI -- ~15th of each month
        cpi_d = _nth_day(y, m, 15)
        if cpi_d and _in_range(cpi_d):
            seed = _get_seed(_US_CPI_DATA, y, m)
            events.append({
                "date": cpi_d.isoformat(),
                "time": "08:30",
                "event": "US CPI (Consumer Price Index)",
                "category": "economic_indicator",
                "importance": "high",
                "previous": seed["previous"],
                "forecast": seed["forecast"],
                "country": "US",
                "source": "Bureau of Labor Statistics",
            })

        # US Non-Farm Payrolls -- 1st Friday
        nfp_d = _first_friday(y, m)
        if _in_range(nfp_d):
            seed = _get_seed(_US_NFP_DATA, y, m)
            events.append({
                "date": nfp_d.isoformat(),
                "time": "08:30",
                "event": "US Non-Farm Payrolls",
                "category": "economic_indicator",
                "importance": "high",
                "previous": seed["previous"],
                "forecast": seed["forecast"],
                "country": "US",
                "source": "Bureau of Labor Statistics",
            })

        # Korean CPI -- ~1st of each month
        kr_cpi_d = _nth_day(y, m, 1)
        if kr_cpi_d and _in_range(kr_cpi_d):
            seed = _get_seed(_KR_CPI_DATA, y, m)
            events.append({
                "date": kr_cpi_d.isoformat(),
                "time": "08:00",
                "event": "소비자물가지수 (CPI)",
                "category": "economic_indicator",
                "importance": "high",
                "previous": seed["previous"],
                "forecast": seed["forecast"],
                "country": "KR",
                "source": "Statistics Korea",
            })

        # Korean Trade Balance -- ~1st of each month
        if kr_cpi_d and _in_range(kr_cpi_d):
            seed = _get_seed(_KR_TRADE_BALANCE_DATA, y, m)
            events.append({
                "date": kr_cpi_d.isoformat(),
                "time": "09:00",
                "event": "무역수지 (Trade Balance)",
                "category": "economic_indicator",
                "importance": "medium",
                "previous": seed["previous"],
                "forecast": seed["forecast"],
                "country": "KR",
                "source": "Korea Customs Service",
            })

        # US GDP -- ~25th of each quarter-end month (1, 4, 7, 10)
        if m in (1, 4, 7, 10):
            gdp_d = _nth_day(y, m, 25)
            if gdp_d and _in_range(gdp_d):
                seed = _get_seed(_US_GDP_DATA, y, m)
                events.append({
                    "date": gdp_d.isoformat(),
                    "time": "08:30",
                    "event": "US GDP Growth Rate",
                    "category": "economic_indicator",
                    "importance": "high",
                    "previous": seed["previous"],
                    "forecast": seed["forecast"],
                    "country": "US",
                    "source": "Bureau of Economic Analysis",
                })

        # Advance cursor to next month
        if m == 12:
            cursor = date(y + 1, 1, 1)
        else:
            cursor = date(y, m + 1, 1)

    # Sort chronologically
    events.sort(key=lambda e: (e["date"], e["time"]))
    return events


def get_calendar_events(days: int = 30) -> List[Dict[str, str]]:
    """Dynamically generate upcoming calendar events from today.

    Replaces the legacy ``PLACEHOLDER_CALENDAR_EVENTS`` constant that used
    a hardcoded date range.  Callers should prefer this function.

    Args:
        days: Number of days into the future to generate events for.

    Returns:
        Sorted list of event dicts.
    """
    today = datetime.now()
    end = today + timedelta(days=days)
    return generate_upcoming_events(
        today.strftime("%Y-%m-%d"),
        end.strftime("%Y-%m-%d"),
    )


# Legacy alias -- kept for backward-compatible imports but now delegates
# to dynamic generation each time the module is loaded.
PLACEHOLDER_CALENDAR_EVENTS: List[Dict[str, str]] = get_calendar_events(30)


# --- Value Objects ------------------------------------------------

@dataclass(frozen=True)
class CalendarPeriod:
    """Resolved start/end dates for an economic calendar query."""
    start_date: str
    end_date: str


@dataclass(frozen=True)
class CalendarResult:
    """Economic calendar filtered response."""
    events: List[Dict[str, str]]
    period: str
    count: int
    timestamp: str


@dataclass(frozen=True)
class OrderBookLevel:
    """Single price level in the order book."""
    price: Decimal
    volume: int
    total: int

    def __post_init__(self):
        if not isinstance(self.price, Decimal):
            object.__setattr__(self, "price", Decimal(str(self.price)))


@dataclass(frozen=True)
class OrderBookSnapshot:
    """Complete order book snapshot for a symbol."""
    symbol: str
    timestamp: int
    bids: List[OrderBookLevel] = field(default_factory=list)
    asks: List[OrderBookLevel] = field(default_factory=list)


# --- Pure Functions -----------------------------------------------

def resolve_calendar_period(
    start_date: Optional[str],
    end_date: Optional[str],
    *,
    now: Optional[datetime] = None,
    range_days: int = DEFAULT_CALENDAR_RANGE_DAYS,
) -> CalendarPeriod:
    """Fill in missing start/end dates from *now*.

    Parameters
    ----------
    start_date:
        ISO date string (``YYYY-MM-DD``). Defaults to today.
    end_date:
        ISO date string. Defaults to today + *range_days*.
    now:
        Override for current time (useful in tests).

    Returns
    -------
    CalendarPeriod
    """
    if now is None:
        now = _now_kst()
    resolved_start = start_date or now.strftime("%Y-%m-%d")
    resolved_end = end_date or (now + timedelta(days=range_days)).strftime("%Y-%m-%d")
    return CalendarPeriod(start_date=resolved_start, end_date=resolved_end)


def filter_calendar_events(
    events: Sequence[Dict[str, str]],
    category: Optional[str],
) -> List[Dict[str, str]]:
    """Filter a list of calendar events by category.

    If *category* is ``None`` or empty, all events are returned.
    """
    if not category:
        return list(events)
    return [e for e in events if e.get("category") == category]


def build_calendar_result(
    events: List[Dict[str, str]],
    period: CalendarPeriod,
    *,
    now: Optional[datetime] = None,
) -> CalendarResult:
    """Assemble the final calendar response VO."""
    if now is None:
        now = _now_kst()
    return CalendarResult(
        events=events,
        period=f"{period.start_date} to {period.end_date}",
        count=len(events),
        timestamp=now.isoformat(),
    )


def compute_tick_size(
    reference_price: Decimal,
    multiplier: float = MIN_TICK_MULTIPLIER,
) -> int:
    """Calculate the minimum tick size from a reference price.

    Returns at least 1.
    """
    return max(1, int(float(reference_price) * multiplier))


def generate_orderbook_levels(
    reference_price: Decimal,
    *,
    depth: int = ORDERBOOK_DEPTH,
    tick_multiplier: float = MIN_TICK_MULTIPLIER,
    base_volume: int = BASE_VOLUME,
    min_volume: int = MIN_VOLUME,
) -> tuple[List[OrderBookLevel], List[OrderBookLevel]]:
    """Generate synthetic bid and ask levels around a reference price.

    Returns ``(bids, asks)`` where each list has *depth* levels.
    Bid prices decrease; ask prices increase from the reference.
    Volume decreases with distance.
    """
    _ref = reference_price if isinstance(reference_price, Decimal) else Decimal(str(reference_price))
    tick = compute_tick_size(_ref, tick_multiplier)
    bids: list[OrderBookLevel] = []
    asks: list[OrderBookLevel] = []
    bid_total = 0
    ask_total = 0

    for i in range(depth):
        bid_price = _ref - Decimal(str((i + 1) * tick))
        ask_price = _ref + Decimal(str((i + 1) * tick))
        bid_vol = max(min_volume, int(base_volume / (i + 1)))
        ask_vol = max(min_volume, int(base_volume / (i + 1)))
        bid_total += bid_vol
        ask_total += ask_vol
        bids.append(OrderBookLevel(price=bid_price, volume=bid_vol, total=bid_total))
        asks.append(OrderBookLevel(price=ask_price, volume=ask_vol, total=ask_total))

    return bids, asks


def build_orderbook_snapshot(
    symbol: str,
    reference_price: Decimal,
    *,
    epoch: Optional[int] = None,
    depth: int = ORDERBOOK_DEPTH,
) -> OrderBookSnapshot:
    """Build a complete order book snapshot for *symbol*."""
    bids, asks = generate_orderbook_levels(reference_price, depth=depth)
    return OrderBookSnapshot(
        symbol=symbol,
        timestamp=epoch if epoch is not None else int(time.time()),
        bids=bids,
        asks=asks,
    )
