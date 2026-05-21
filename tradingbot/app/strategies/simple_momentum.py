"""
Simple Momentum Strategy -- Public Facade
==========================================

Thin adapter over :class:`strategy_logic.StrategyLogic` that exposes a
simplified, DataFrame-oriented API used by property-based tests.

The canonical strategy parameters live in ``strategy_logic.CONFIG``; this
module re-exports them as a **flat dictionary** so callers don't need to
know the nested structure.

Public API
----------
- ``CONFIG`` -- flat dict of key parameters
- ``check_entry(data, idx)`` -> ``dict | None``
- ``check_exit(data, idx, entry_price, stop_loss, take_profit, holding_days)``
  -> ``dict | None``
"""

from __future__ import annotations

from decimal import Decimal
from typing import Optional, Dict, Any

import pandas as pd

from tradingbot.app.strategies.strategy_logic import (
    CONFIG as _RAW_CONFIG,
    StrategyLogic as _Logic,
)

# -- Flat CONFIG re-export ------------------------------------------------
_entry = _RAW_CONFIG.get("ENTRY", {})
_strategy = _RAW_CONFIG.get("STRATEGY", {})
_exit = _RAW_CONFIG.get("EXIT", {})

CONFIG: Dict[str, Any] = {
    # Entry parameters
    "MIN_BAR_IDX": _entry.get("MIN_BAR_IDX", 5),
    "MIN_ADX": _strategy.get("MIN_ADX", 20),
    "RSI_MIN": _entry.get("RSI_MIN", 45),
    "RSI_MAX": _entry.get("RSI_MAX", 70),
    "VOL_RATIO_MIN": _entry.get("VOL_RATIO_MIN", 2),
    "DISPARITY_MAX": _entry.get("DISPARITY_MAX", 0.15),
    # Position sizing
    "MAX_ALLOCATION_PER_STOCK": _RAW_CONFIG.get("MAX_ALLOCATION_PER_STOCK", 0.20),
    # Exit parameters
    "STOP_LOSS_PCT": abs(_exit.get("HARD_STOP_PCT", -0.10)),
    "TAKE_PROFIT_PCT": _exit.get("TRAILING_BIG_ROI", 0.25),
    "MAX_HOLDING_DAYS": _exit.get("TIME_CUT_MAX_DAYS", 20),
}


# -- Public helpers --------------------------------------------------------

def check_entry(data: pd.DataFrame, idx: int) -> Optional[Dict[str, Any]]:
    """Determine whether to enter a position at bar *idx*.

    Parameters
    ----------
    data : pd.DataFrame
        OHLCV DataFrame with indicator columns.  Accepts **either** uppercase
        column names (``RSI``, ``ADX``, ``Close``, …) or the lowercase names
        used by ``StrategyLogic`` internally.
    idx : int
        Bar index to evaluate.

    Returns
    -------
    dict or None
        A signal dict ``{"action": "buy", ...}`` when conditions are met,
        otherwise ``None``.
    """
    if idx < CONFIG["MIN_BAR_IDX"]:
        return None

    # Resolve column values (uppercase first, fallback to lowercase)
    rsi = _col(data, idx, "RSI", "rsi")
    adx = _col(data, idx, "ADX", "adx")
    vol_ratio = _col(data, idx, "Vol_Ratio", "vol_ratio")
    disparity = _col(data, idx, "Disparity", "disparity")

    # Filter conditions -- any violation -> no entry
    if rsi is None or rsi < CONFIG["RSI_MIN"] or rsi > CONFIG["RSI_MAX"]:
        return None
    if adx is None or adx < CONFIG["MIN_ADX"]:
        return None
    if vol_ratio is None or vol_ratio < CONFIG["VOL_RATIO_MIN"]:
        return None
    if disparity is not None and abs(disparity) > CONFIG["DISPARITY_MAX"]:
        return None

    close = _col(data, idx, "Close", "close")
    return {
        "action": "buy",
        "price": close,
        "idx": idx,
        "rsi": rsi,
        "adx": adx,
    }


def check_exit(
    data: pd.DataFrame,
    idx: int,
    entry_price: Decimal,
    stop_loss: Decimal,
    take_profit: Decimal,
    holding_days: int,
) -> Optional[Dict[str, Any]]:
    """Determine whether to exit a position at bar *idx*.

    Parameters
    ----------
    data : pd.DataFrame
        OHLCV DataFrame.
    idx : int
        Current bar index.
    entry_price : Decimal
        Original entry price.
    stop_loss : Decimal
        Absolute stop-loss price level.
    take_profit : Decimal
        Absolute take-profit price level.
    holding_days : int
        Number of calendar days the position has been held.

    Returns
    -------
    dict or None
        ``{"reason": "stop_loss"|"take_profit"|"time_cut", ...}``
        or ``None`` when the position should be held.
    """
    _stop = float(stop_loss)
    _target = float(take_profit)
    close = _col(data, idx, "Close", "close")

    # Stop-loss
    if close <= _stop:
        return {"reason": "stop_loss", "price": close, "idx": idx}

    # Take-profit
    if close >= _target:
        return {"reason": "take_profit", "price": close, "idx": idx}

    # Time-cut
    if holding_days > CONFIG["MAX_HOLDING_DAYS"]:
        return {"reason": "time_cut", "price": close, "idx": idx}

    return None


# -- Internal helpers ------------------------------------------------------

def _col(
    data: pd.DataFrame, idx: int, upper: str, lower: str
) -> Any:
    """Return the value at *idx* for the first matching column name."""
    for name in (upper, lower):
        if name in data.columns:
            return data[name].iloc[idx] if hasattr(data[name], "iloc") else data[name][idx]
    return None
