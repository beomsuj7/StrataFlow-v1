"""
Kronos Price Predictor — Financial Foundation Model Integration

Wraps the Kronos K-line foundation model (NeoQuasar/Kronos-base) for
multi-day OHLCV price forecasting. Returns a normalised 0–100 score
compatible with the ensemble scoring engine's ``ml_prediction`` signal.

Architecture:
    market_data (DB) → OHLCV DataFrame → Kronos predict → predicted
    close-price change → PredictionResult (BUY / SELL / HOLD)

Reference: https://github.com/shiyu-coder/Kronos
Model: Kronos-base (102.3M params, max_context=512)
Fallback: Kronos-small (24.7M params) → Kronos-mini (4.1M params)
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from shared.core.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Lazy model loading (singleton)
# ---------------------------------------------------------------------------

_kronos_predictor: Optional[Any] = None
_load_attempted = False
_active_model_name: str = "none"


def _ensure_kronos_on_path() -> None:
    """Add the vendored Kronos repo to sys.path if not already present."""
    kronos_paths = [
        "/app/kronos",                          # Docker container
        os.path.join(os.path.dirname(__file__), "..", "..", "kronos"),  # dev
    ]
    for p in kronos_paths:
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)


def get_kronos_predictor() -> Optional[Any]:
    """Return the singleton KronosPredictor (lazy-loaded, thread-safe-ish).

    Tries models in order: Kronos-base (102.3M) → Kronos-small (24.7M) → Kronos-mini (4.1M).
    """
    global _kronos_predictor, _load_attempted, _active_model_name
    if _load_attempted:
        return _kronos_predictor
    _load_attempted = True

    try:
        _ensure_kronos_on_path()
        import torch
        from model import Kronos, KronosTokenizer, KronosPredictor  # type: ignore[import-untyped]

        # Determine device
        device = "cuda:0" if torch.cuda.is_available() else "cpu"

        # Try models in descending size order
        model_configs = [
            ("Kronos-base", "NeoQuasar/Kronos-base", "NeoQuasar/Kronos-Tokenizer-base", 512),
            ("Kronos-small", "NeoQuasar/Kronos-small", "NeoQuasar/Kronos-Tokenizer-base", 512),
            ("Kronos-mini", "NeoQuasar/Kronos-mini", "NeoQuasar/Kronos-Tokenizer-2k", 2048),
        ]

        for name, model_id, tokenizer_id, max_ctx in model_configs:
            try:
                logger.info("Loading %s model (%s) …", name, device)
                tokenizer = KronosTokenizer.from_pretrained(tokenizer_id)
                model = Kronos.from_pretrained(model_id)

                _kronos_predictor = KronosPredictor(
                    model,
                    tokenizer,
                    device=device,
                    max_context=max_ctx,
                    clip=5,
                )
                _active_model_name = name
                logger.info("%s loaded successfully (%s)", name, device)
                break
            except Exception as exc:
                logger.warning("%s loading failed: %s — trying next model", name, exc)
                continue

        if _kronos_predictor is None:
            logger.warning("All Kronos models failed — ML signal disabled")

    except Exception as exc:
        logger.warning("Kronos model loading failed — ML signal disabled: %s", exc)
        _kronos_predictor = None

    return _kronos_predictor


# ---------------------------------------------------------------------------
# Price prediction
# ---------------------------------------------------------------------------

# Prediction horizon in trading days
FORECAST_DAYS = 5

# Lookback window — max daily bars to feed into the model
# Kronos-base/small max_context=512, so cap at 500
LOOKBACK = 500

# Score thresholds for converting predicted return to BUY / SELL
# Korean market daily limit is ±30%, typical stock moves 1-3% per day
BUY_RETURN_THRESHOLD = 0.015   # predicted +1.5% → BUY
SELL_RETURN_THRESHOLD = -0.015  # predicted –1.5% → SELL

# Multiple samples for probabilistic forecasting (reduces noise)
SAMPLE_COUNT = 5


def _ohlcv_rows_to_df(rows: List[Dict[str, Any]]) -> Optional[pd.DataFrame]:
    """Convert raw DB rows (list of dicts) to the DataFrame format Kronos expects.

    Required columns: open, high, low, close, volume.
    Rows are assumed **oldest-first** (ascending timestamp).
    """
    if not rows or len(rows) < 30:
        return None

    df = pd.DataFrame(rows)

    required = {"open", "high", "low", "close", "volume", "timestamp"}
    if not required.issubset(df.columns):
        return None

    df = df.sort_values("timestamp").reset_index(drop=True)

    # Keep the most recent LOOKBACK bars
    if len(df) > LOOKBACK:
        df = df.iloc[-LOOKBACK:].reset_index(drop=True)

    return df


def predict_symbol(
    ohlcv_rows: List[Dict[str, Any]],
    symbol: str = "",
) -> Optional[Dict[str, Any]]:
    """Predict the next FORECAST_DAYS for a single symbol.

    Uses multiple samples for probabilistic forecasting and
    volatility-adjusted score calibration for Korean market.

    Args:
        ohlcv_rows: Daily OHLCV rows (list of dicts with open/high/low/close/volume/timestamp).
        symbol: Stock symbol (for logging only).

    Returns:
        Dict with keys: predicted_return, score, signal, confidence, volatility
        or None if prediction fails.
    """
    predictor = get_kronos_predictor()
    if predictor is None:
        return None

    df = _ohlcv_rows_to_df(ohlcv_rows)
    if df is None:
        return None

    try:
        x_df = df[["open", "high", "low", "close", "volume"]].copy()
        x_timestamps = pd.to_datetime(df["timestamp"])

        # Generate future timestamps (skip weekends)
        last_date = x_timestamps.iloc[-1]
        future_dates = []
        d = last_date
        while len(future_dates) < FORECAST_DAYS:
            d = d + timedelta(days=1)
            if d.weekday() < 5:  # Mon-Fri
                future_dates.append(d)
        y_timestamps = pd.Series(future_dates)

        # Calculate historical volatility for adaptive calibration
        close_series = df["close"].astype(float)
        daily_returns = close_series.pct_change().dropna()
        hist_volatility = float(daily_returns.std()) if len(daily_returns) > 10 else 0.02
        # Annualized volatility
        ann_volatility = hist_volatility * np.sqrt(252)

        pred_df = predictor.predict(
            df=x_df,
            x_timestamp=x_timestamps,
            y_timestamp=y_timestamps,
            pred_len=FORECAST_DAYS,
            T=0.8,           # Slightly lower temperature for more focused predictions
            top_p=0.9,
            sample_count=SAMPLE_COUNT,  # Multiple samples for noise reduction
            verbose=False,
        )

        # Compute predicted return (last actual close → average predicted close)
        last_close = float(df["close"].iloc[-1])
        if last_close <= 0:
            return None

        avg_predicted_close = float(pred_df["close"].mean())
        predicted_return = (avg_predicted_close - last_close) / last_close

        # Sanity check: reject unreasonable predictions (>±30% for 5 days)
        if abs(predicted_return) > 0.30:
            logger.info(
                "Kronos prediction unreasonable for %s: %.1f%%, clamping",
                symbol, predicted_return * 100,
            )
            predicted_return = np.clip(predicted_return, -0.15, 0.15)

        # Volatility-adaptive score calibration
        # Scale factor based on historical volatility
        # High-vol stocks: need larger predicted return to move score
        # Low-vol stocks: even small predicted returns are meaningful
        vol_scale = max(hist_volatility * np.sqrt(FORECAST_DAYS), 0.01)
        # Normalized return: how many "expected standard deviations" is the prediction?
        z_score = predicted_return / vol_scale

        # Convert z-score to 0–100 using sigmoid-like mapping
        # z=0 → 50, z=±2 → ~88/12, z=±3 → ~95/5
        score = 50.0 + 50.0 * np.tanh(z_score / 2.0)
        score = float(np.clip(score, 0, 100))

        # Determine signal using volatility-adjusted thresholds
        adj_buy = max(BUY_RETURN_THRESHOLD, hist_volatility * 0.5)
        adj_sell = -adj_buy
        if predicted_return >= adj_buy:
            signal = "BUY"
        elif predicted_return <= adj_sell:
            signal = "SELL"
        else:
            signal = "HOLD"

        # Confidence based on:
        # 1. Magnitude of predicted return relative to volatility
        # 2. Consistency of multi-sample predictions (if available)
        magnitude_conf = float(min(abs(z_score) / 2.0, 1.0))

        # Cross-validate with trend consistency
        pred_closes = pred_df["close"].values
        if len(pred_closes) >= 3:
            # Check if prediction direction is consistent across forecast horizon
            diffs = np.diff(pred_closes)
            direction_consistency = abs(np.sum(np.sign(diffs))) / len(diffs)
            trend_conf = float(direction_consistency)
        else:
            trend_conf = 0.5

        confidence = 0.6 * magnitude_conf + 0.4 * trend_conf

        logger.info(
            "Kronos[%s] %s: return=%.2f%% z=%.2f score=%.0f signal=%s conf=%.2f vol=%.1f%%",
            _active_model_name, symbol, predicted_return * 100, z_score,
            score, signal, confidence, ann_volatility * 100,
        )

        return {
            "predicted_return": predicted_return,
            "score": score,
            "signal": signal,
            "confidence": confidence,
            "volatility": ann_volatility,
        }

    except Exception as exc:
        logger.debug("Kronos prediction failed for %s: %s", symbol, exc)
        return None


def predict_batch(
    ohlcv_map: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Dict[str, Any]]:
    """Batch prediction for multiple symbols.

    Args:
        ohlcv_map: {symbol: [ohlcv_rows]} mapping.

    Returns:
        {symbol: prediction_result} mapping (symbols with failed predictions omitted).
    """
    predictor = get_kronos_predictor()
    if predictor is None:
        return {}

    results: Dict[str, Dict[str, Any]] = {}

    # Prepare valid DataFrames
    valid_symbols: List[str] = []
    df_list: List[pd.DataFrame] = []
    x_ts_list: List[pd.Series] = []
    y_ts_list: List[pd.Series] = []
    last_closes: List[float] = []
    volatilities: List[float] = []

    for symbol, rows in ohlcv_map.items():
        df = _ohlcv_rows_to_df(rows)
        if df is None:
            continue

        x_df = df[["open", "high", "low", "close", "volume"]].copy()
        x_timestamps = pd.to_datetime(df["timestamp"])

        last_date = x_timestamps.iloc[-1]
        future_dates = []
        d = last_date
        while len(future_dates) < FORECAST_DAYS:
            d = d + timedelta(days=1)
            if d.weekday() < 5:
                future_dates.append(d)
        y_timestamps = pd.Series(future_dates)

        last_close = float(df["close"].iloc[-1])
        if last_close <= 0:
            continue

        # Historical volatility for adaptive calibration
        close_series = df["close"].astype(float)
        daily_returns = close_series.pct_change().dropna()
        hist_vol = float(daily_returns.std()) if len(daily_returns) > 10 else 0.02

        valid_symbols.append(symbol)
        df_list.append(x_df)
        x_ts_list.append(x_timestamps)
        y_ts_list.append(y_timestamps)
        last_closes.append(last_close)
        volatilities.append(hist_vol)

    if not valid_symbols:
        return {}

    # All lookback lengths must match for batch prediction.
    # Find the minimum length and truncate all to that.
    min_len = min(len(d) for d in df_list)
    for i in range(len(df_list)):
        if len(df_list[i]) > min_len:
            df_list[i] = df_list[i].iloc[-min_len:].reset_index(drop=True)
            x_ts_list[i] = x_ts_list[i].iloc[-min_len:].reset_index(drop=True)

    try:
        pred_dfs = predictor.predict_batch(
            df_list=df_list,
            x_timestamp_list=x_ts_list,
            y_timestamp_list=y_ts_list,
            pred_len=FORECAST_DAYS,
            T=0.8,
            top_p=0.9,
            sample_count=SAMPLE_COUNT,
            verbose=False,
        )

        for i, symbol in enumerate(valid_symbols):
            avg_predicted_close = float(pred_dfs[i]["close"].mean())
            predicted_return = (avg_predicted_close - last_closes[i]) / last_closes[i]

            # Sanity check
            if abs(predicted_return) > 0.30:
                predicted_return = np.clip(predicted_return, -0.15, 0.15)

            # Volatility-adaptive calibration
            vol = volatilities[i]
            vol_scale = max(vol * np.sqrt(FORECAST_DAYS), 0.01)
            z_score = predicted_return / vol_scale

            score = 50.0 + 50.0 * np.tanh(z_score / 2.0)
            score = float(np.clip(score, 0, 100))

            adj_buy = max(BUY_RETURN_THRESHOLD, vol * 0.5)
            if predicted_return >= adj_buy:
                signal = "BUY"
            elif predicted_return <= -adj_buy:
                signal = "SELL"
            else:
                signal = "HOLD"

            magnitude_conf = float(min(abs(z_score) / 2.0, 1.0))
            pred_closes = pred_dfs[i]["close"].values
            if len(pred_closes) >= 3:
                diffs = np.diff(pred_closes)
                direction_consistency = abs(np.sum(np.sign(diffs))) / len(diffs)
                trend_conf = float(direction_consistency)
            else:
                trend_conf = 0.5
            confidence = 0.6 * magnitude_conf + 0.4 * trend_conf

            results[symbol] = {
                "predicted_return": predicted_return,
                "score": score,
                "signal": signal,
                "confidence": confidence,
                "volatility": vol * np.sqrt(252),
            }

    except Exception as exc:
        logger.warning("Kronos batch prediction failed: %s", exc)
        # Fallback: predict individually
        for symbol, rows in ohlcv_map.items():
            result = predict_symbol(rows, symbol)
            if result is not None:
                results[symbol] = result

    logger.info(
        "Kronos predictions: %d/%d symbols (BUY=%d, SELL=%d, HOLD=%d)",
        len(results),
        len(ohlcv_map),
        sum(1 for r in results.values() if r["signal"] == "BUY"),
        sum(1 for r in results.values() if r["signal"] == "SELL"),
        sum(1 for r in results.values() if r["signal"] == "HOLD"),
    )

    return results
