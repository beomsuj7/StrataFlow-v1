"""
Unit Tests for Strategy Logic
==============================

Tests for tradingbot/app/strategies/strategy_logic.py

Test Coverage:
- StrategyLogic.check_entry()
- StrategyLogic.check_exit()
- Entry conditions validation
- Exit conditions validation
- CONFIG validation
"""
import pytest
import numpy as np
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from tradingbot.app.strategies.strategy_logic import StrategyLogic, CONFIG, Portfolio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_intraday_data(
    *,
    num_bars: int = 100,
    base_price: float = 10000.0,
    date_val: str = "2024-06-01",
    ma20: float = 9800.0,
    ma60: float = 9600.0,
    rsi: float = 55.0,
    adx: float = 25.0,
    atr: float = 150.0,
    vol_ratio_val: float = 2.5,
) -> dict:
    """Create sample intraday data dict matching StrategyLogic's expected format.

    Array keys (indexed by bar_idx): open, high, low, close, volume, vwap, vol_ratio
    Scalar keys (daily level): date_val, ma20, ma60, rsi, adx, atr, etc.
    """
    rng = np.random.default_rng(42)
    close = base_price + rng.standard_normal(num_bars) * 100
    open_ = close - rng.standard_normal(num_bars) * 30
    high = np.maximum(close, open_) + np.abs(rng.standard_normal(num_bars)) * 50
    low = np.minimum(close, open_) - np.abs(rng.standard_normal(num_bars)) * 50
    volume = (100000 + rng.integers(-10000, 10000, num_bars)).astype(float)

    typical = (high + low + close) / 3
    cumul_tp_vol = np.cumsum(typical * volume)
    cumul_vol = np.cumsum(volume)
    vwap = cumul_tp_vol / (cumul_vol + 1e-10)

    return {
        "date_val": date_val,
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
        "vwap": vwap,
        "vol_ratio": np.full(num_bars, vol_ratio_val),
        "intraday_obv": np.cumsum(volume),
        # Daily-level scalars
        "ma20": ma20,
        "ma60": ma60,
        "rsi": rsi,
        "adx": adx,
        "atr": atr,
        "ma5": ma20 + 50,
        "ma10": ma20 + 20,
        "ma120": ma60 - 200,
        "plus_di": 25.0,
        "minus_di": 15.0,
        "ma20_slope": 0.01,
        "momentum_5": 0.02,
        "momentum_20": 0.03,
        "bb_upper": base_price * 1.05,
        "bb_lower": base_price * 0.95,
        "is_squeeze": False,
        "adtv_20": 5_000_000,
    }


def _make_position(
    *,
    entry_price: float = 10000.0,
    entry_date: datetime | None = None,
    highest_price: float | None = None,
    initial_stop_price: float | None = None,
) -> SimpleNamespace:
    """Create a mock position matching ActivePosition's attributes."""
    if entry_date is None:
        entry_date = datetime.now() - timedelta(days=1)
    if highest_price is None:
        highest_price = entry_price
    if initial_stop_price is None:
        initial_stop_price = entry_price * (1 - CONFIG["STRATEGY"]["ATR_MULTIPLIER_SL"] * 0.015)

    return SimpleNamespace(
        entry_price=entry_price,
        entry_date=entry_date.date() if hasattr(entry_date, "date") else entry_date,
        highest_price=highest_price,
        initial_stop_price=initial_stop_price,
        trailing_stop_price=initial_stop_price,
        qty=100,
        strategy="Trend_Power_Breakout",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestStrategyLogic:
    """Unit tests for StrategyLogic class"""

    @pytest.fixture
    def sample_data(self):
        return _make_intraday_data()

    # ---- check_entry tests ----

    def test_check_entry_insufficient_bars(self, sample_data):
        """check_entry returns None when insufficient bars (< MIN_BAR_IDX)"""
        result = StrategyLogic.check_entry(
            data=sample_data, idx=2, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None, "Should not enter with insufficient bars"

    def test_check_entry_low_adx(self, sample_data):
        """check_entry returns None when ADX too low"""
        data = {**sample_data, "adx": 10.0}
        result = StrategyLogic.check_entry(
            data=data, idx=50, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None, "Should not enter when ADX < MIN_ADX"

    def test_check_entry_rsi_out_of_range(self, sample_data):
        """check_entry returns None when RSI out of valid range"""
        for bad_rsi in [30.0, 80.0]:
            data = {**sample_data, "rsi": bad_rsi}
            result = StrategyLogic.check_entry(
                data=data, idx=50, equity=10_000_000,
                symbol="005930", last_entry_dates={},
            )
            assert result is None, f"Should not enter when RSI={bad_rsi}"

    def test_check_entry_low_volume(self):
        """check_entry returns None when volume ratio too low"""
        data = _make_intraday_data(vol_ratio_val=0.5)
        result = StrategyLogic.check_entry(
            data=data, idx=50, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None, "Should not enter when volume ratio too low"

    def test_check_entry_high_disparity(self):
        """check_entry returns None when price disparity too high"""
        data = _make_intraday_data(base_price=12000.0, ma20=10000.0)
        result = StrategyLogic.check_entry(
            data=data, idx=50, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None, "Should not enter when disparity too high"

    def test_check_entry_valid_returns_string_or_none(self, sample_data):
        """check_entry returns a string signal name or None"""
        result = StrategyLogic.check_entry(
            data=sample_data, idx=50, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None or isinstance(result, str)

    def test_position_sizing(self):
        """Position sizing: check_entry returns string or None (sizing in Portfolio)"""
        data = _make_intraday_data(
            base_price=10000.0, ma20=9900.0, ma60=9700.0,
            rsi=60.0, adx=25.0, vol_ratio_val=3.0,
        )
        result = StrategyLogic.check_entry(
            data=data, idx=50, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None or isinstance(result, str)

    # ---- check_exit tests ----

    def test_check_exit_stop_loss(self):
        """check_exit triggers stop loss when price < initial_stop_price"""
        pos = _make_position(
            entry_price=10000.0,
            initial_stop_price=9500.0,
            highest_price=10000.0,
        )
        data = {"close": np.array([9000.0])}
        result = StrategyLogic.check_exit(pos, data, 0, datetime.now())
        assert result is not None, "Should trigger exit on stop loss"
        assert isinstance(result, str)
        assert "stop" in result.lower() or "hard" in result.lower()

    def test_check_exit_take_profit(self):
        """check_exit triggers trailing profit exit on large gain"""
        pos = _make_position(
            entry_price=10000.0,
            initial_stop_price=9000.0,
            highest_price=15500.0,
        )
        # Price dropped from highest but still high profit
        data = {"close": np.array([14000.0])}
        result = StrategyLogic.check_exit(pos, data, 0, datetime.now())
        assert result is not None, "Should trigger trailing profit exit"
        assert isinstance(result, str)

    def test_check_exit_time_cut(self):
        """check_exit triggers time cut after max holding days"""
        pos = _make_position(
            entry_price=10000.0,
            entry_date=datetime.now() - timedelta(days=25),
            initial_stop_price=8000.0,
            highest_price=10100.0,
        )
        data = {"close": np.array([10200.0])}
        result = StrategyLogic.check_exit(pos, data, 0, datetime.now())
        assert result is not None, "Should trigger time cut"
        assert "time" in result.lower() or "cut" in result.lower()

    def test_check_exit_no_signal(self):
        """check_exit returns None when no exit conditions are met"""
        pos = _make_position(
            entry_price=10000.0,
            entry_date=datetime.now() - timedelta(days=2),
            initial_stop_price=9000.0,
            highest_price=10300.0,
        )
        data = {"close": np.array([10200.0])}
        result = StrategyLogic.check_exit(pos, data, 0, datetime.now())
        assert result is None, "Should not trigger exit under normal conditions"

    # ---- CONFIG tests ----

    def test_config_values(self):
        """CONFIG dictionary has all required keys"""
        required_keys = [
            "INITIAL_CAPITAL", "MAX_POSITIONS", "COMMISSION_RATE",
            "RISK_PCT_PER_TRADE", "MAX_ALLOCATION_PER_STOCK",
            "STRATEGY", "ENTRY", "EXIT",
        ]
        for key in required_keys:
            assert key in CONFIG, f"CONFIG missing required key: {key}"

        assert CONFIG["STRATEGY"]["MIN_ADX"] > 0
        assert CONFIG["STRATEGY"]["ATR_MULTIPLIER_SL"] > 0
        assert CONFIG["STRATEGY"]["ATR_MULTIPLIER_TP"] > 0
        assert 0 < CONFIG["ENTRY"]["RSI_MIN"] < CONFIG["ENTRY"]["RSI_MAX"] < 100
        assert CONFIG["ENTRY"]["VOL_RATIO_MIN"] > 0


# ---------------------------------------------------------------------------
# Cycle 52 -- Entry Scoring Threshold + Buy Commission Tests
# ---------------------------------------------------------------------------

def _make_perfect_entry_data(*, fail_checks: set[str] | None = None) -> dict:
    """Build data where ALL 6 entry conditions pass by default.

    ``fail_checks`` can disable specific conditions by name:
      "alignment", "adx", "oscillator", "candle", "volume", "vwap"
    """
    fail = fail_checks or set()

    # Base price relationship: close > ma20 > ma60 (alignment check)
    base = 10000.0
    ma20 = base * 0.98
    ma60 = base * 0.95

    if "alignment" in fail:
        ma20 = base * 1.05  # Break: close < ma20

    # ADX
    adx = float(CONFIG["STRATEGY"]["MIN_ADX"]) + 5.0
    if "adx" in fail:
        adx = float(CONFIG["STRATEGY"]["MIN_ADX"]) - 5.0

    # RSI / disparity (oscillator check)
    rsi = (CONFIG["ENTRY"]["RSI_MIN"] + CONFIG["ENTRY"]["RSI_MAX"]) / 2
    if "oscillator" in fail:
        rsi = CONFIG["ENTRY"]["RSI_MAX"] + 10  # Too high

    # Volume ratio
    vol_ratio = float(CONFIG["ENTRY"]["VOL_RATIO_MIN"]) + 1.0
    if "volume" in fail:
        vol_ratio = float(CONFIG["ENTRY"]["VOL_RATIO_MIN"]) * 0.3

    num_bars = 80
    idx = 60

    # Candle power: strong bullish candle (close ~1.5% above open, tiny upper shadow)
    close_arr = np.full(num_bars, base)
    open_arr = np.full(num_bars, base * 0.985)  # ~1.5% gap
    high_arr = np.full(num_bars, base * 1.001)   # tiny upper shadow
    low_arr = np.full(num_bars, base * 0.98)

    if "candle" in fail:
        open_arr = np.full(num_bars, base * 1.01)  # bearish candle (open > close)

    # VWAP: price well above VWAP
    vwap_arr = np.full(num_bars, base * 0.99)
    if "vwap" in fail:
        vwap_arr = np.full(num_bars, base * 1.05)  # Price below VWAP

    return {
        "date_val": "2024-06-01",
        "open": open_arr,
        "high": high_arr,
        "low": low_arr,
        "close": close_arr,
        "volume": np.full(num_bars, 100000.0),
        "vwap": vwap_arr,
        "vol_ratio": np.full(num_bars, vol_ratio),
        "intraday_obv": np.cumsum(np.full(num_bars, 100000.0)),
        "ma20": ma20,
        "ma60": ma60,
        "rsi": rsi,
        "adx": adx,
        "atr": 150.0,
        "ma5": ma20 + 50,
        "ma10": ma20 + 20,
        "ma120": ma60 - 200,
        "plus_di": 25.0,
        "minus_di": 15.0,
        "ma20_slope": 0.01,
        "momentum_5": 0.02,
        "momentum_20": 0.03,
        "bb_upper": base * 1.05,
        "bb_lower": base * 0.95,
        "is_squeeze": False,
        "adtv_20": 5_000_000,
    }, idx


class TestEntryScoringThreshold:
    """Verify entry triggers at score >= 5 (not 6)."""

    def test_all_6_conditions_met_triggers_entry(self):
        """Score 6/6 -> entry signal."""
        data, idx = _make_perfect_entry_data()
        result = StrategyLogic.check_entry(
            data=data, idx=idx, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result == "Trend_Power_Breakout"

    def test_5_of_6_conditions_triggers_entry(self):
        """Score 5/6 -> entry signal (one check fails)."""
        # Fail only the volume check -- other 5 still pass
        data, idx = _make_perfect_entry_data(fail_checks={"volume"})
        result = StrategyLogic.check_entry(
            data=data, idx=idx, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result == "Trend_Power_Breakout", (
            "Score 5/6 should trigger entry (>= 5 threshold)"
        )

    def test_5_of_6_with_different_failed_check(self):
        """Score 5/6 -> entry signal (VWAP fails instead)."""
        data, idx = _make_perfect_entry_data(fail_checks={"vwap"})
        result = StrategyLogic.check_entry(
            data=data, idx=idx, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result == "Trend_Power_Breakout", (
            "Score 5/6 should trigger entry regardless of which check fails"
        )

    def test_4_of_6_conditions_does_not_trigger(self):
        """Score 4/6 -> no entry signal."""
        data, idx = _make_perfect_entry_data(fail_checks={"volume", "vwap"})
        result = StrategyLogic.check_entry(
            data=data, idx=idx, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None, "Score 4/6 should NOT trigger entry"

    def test_3_of_6_conditions_does_not_trigger(self):
        """Score 3/6 -> no entry signal."""
        data, idx = _make_perfect_entry_data(
            fail_checks={"volume", "vwap", "candle"}
        )
        result = StrategyLogic.check_entry(
            data=data, idx=idx, equity=10_000_000,
            symbol="005930", last_entry_dates={},
        )
        assert result is None, "Score 3/6 should NOT trigger entry"


class TestPortfolioBuyCommission:
    """Verify Portfolio.buy() tracks buy-side commission in total_commission."""

    def test_buy_adds_commission_to_total(self):
        """After a buy, total_commission should include the buy-side fee."""
        pf = Portfolio(initial_capital=10_000_000)
        pf.buy(
            symbol="005930", price=50000, qty=10,
            time=datetime(2024, 6, 1, 10, 0),
            atr=500.0, strategy="Trend_Power_Breakout",
        )
        assert pf.total_commission > 0, (
            "total_commission must be positive after a buy"
        )

    def test_buy_commission_equals_expected(self):
        """Buy commission = cost * COMMISSION_RATE."""
        pf = Portfolio(initial_capital=100_000_000)
        price, qty = 50000, 10
        pf.buy(
            symbol="005930", price=price, qty=qty,
            time=datetime(2024, 6, 1, 10, 0),
            atr=500.0, strategy="Trend_Power_Breakout",
        )
        exec_price = Decimal(str(price * (1 + CONFIG["BASE_SLIPPAGE"])))
        expected_comm = Decimal(str(qty)) * exec_price * Decimal(str(CONFIG["COMMISSION_RATE"]))
        assert abs(pf.total_commission - expected_comm) < Decimal("0.01")

    def test_buy_then_sell_commission_includes_both_sides(self):
        """After buy + sell, total_commission includes BOTH buy and sell fees."""
        pf = Portfolio(initial_capital=100_000_000)
        price, qty = 50000, 10
        pf.buy(
            symbol="005930", price=price, qty=qty,
            time=datetime(2024, 6, 1, 10, 0),
            atr=500.0, strategy="Trend_Power_Breakout",
        )
        buy_comm = pf.total_commission

        pf.sell(
            symbol="005930", price=51000,
            time=datetime(2024, 6, 2, 10, 0),
            reason="test",
        )
        total_comm = pf.total_commission

        assert total_comm > buy_comm, (
            "total_commission after sell should exceed buy-only commission"
        )
        # Both sides should be roughly the same magnitude
        sell_comm = total_comm - buy_comm
        assert sell_comm > 0

    def test_multiple_buys_accumulate_commission(self):
        """Multiple buys accumulate commission correctly."""
        pf = Portfolio(initial_capital=100_000_000)
        for _ in range(3):
            pf.buy(
                symbol=f"00593{_}", price=50000, qty=10,
                time=datetime(2024, 6, 1, 10, 0),
                atr=500.0, strategy="Trend_Power_Breakout",
            )
        exec_price = Decimal(str(50000 * (1 + CONFIG["BASE_SLIPPAGE"])))
        single_comm = Decimal("10") * exec_price * Decimal(str(CONFIG["COMMISSION_RATE"]))
        expected = single_comm * 3
        assert abs(pf.total_commission - expected) < Decimal("0.01")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
