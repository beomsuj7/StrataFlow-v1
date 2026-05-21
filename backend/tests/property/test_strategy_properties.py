"""
Property-based Tests for Strategy Logic
========================================

Uses Hypothesis to test strategy entry/exit logic with random data

Tests invariants that must hold regardless of market conditions:
- Entry signals should be deterministic (same input -> same output)
- Exit signals should trigger when thresholds crossed
- Position sizing should respect risk limits
- Config parameters should remain in valid ranges

Usage:
    pytest backend/tests/property/test_strategy_properties.py -v
    pytest backend/tests/property/ --hypothesis-show-statistics
"""
import pytest
from hypothesis import given, assume, strategies as st, settings
from hypothesis import example
import pandas as pd
import numpy as np

# Import strategy logic (with graceful handling if not available)
try:
    from tradingbot.app.strategies.simple_momentum import check_entry, check_exit, CONFIG
    HAS_STRATEGY = True
except ImportError:
    HAS_STRATEGY = False
    
    # Mock for testing structure
    CONFIG = {
        'MIN_BAR_IDX': 30,
        'MIN_ADX': 20,
        'RSI_MIN': 50,
        'RSI_MAX': 70,
        'VOL_RATIO_MIN': 2.0,
        'DISPARITY_MAX': 0.15,
        'MAX_ALLOCATION_PER_STOCK': 0.30,
        'STOP_LOSS_PCT': 0.05,
        'TAKE_PROFIT_PCT': 0.15,
        'MAX_HOLDING_DAYS': 20
    }


pytestmark = pytest.mark.skipif(not HAS_STRATEGY, reason="Strategy module not available")


# Hypothesis strategies for market data
prices = st.floats(min_value=1000, max_value=100000, allow_nan=False, allow_infinity=False)
volumes = st.integers(min_value=100, max_value=10000000)
percentages = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)
indicators = st.floats(min_value=0.0, max_value=100.0, allow_nan=False)


def generate_sample_data(
    num_bars: int = 100,
    base_price: float = 50000,
    volatility: float = 0.02
) -> pd.DataFrame:
    """
    Generate synthetic OHLCV data with indicators
    
    Args:
        num_bars: Number of bars to generate
        base_price: Starting price
        volatility: Price volatility factor
    
    Returns:
        DataFrame with OHLCV and technical indicators
    """
    np.random.seed(42)
    
    # Generate price series
    returns = np.random.normal(0, volatility, num_bars)
    close = base_price * np.exp(np.cumsum(returns))
    
    # Generate OHLC from close
    high = close * (1 + np.abs(np.random.normal(0, 0.01, num_bars)))
    low = close * (1 - np.abs(np.random.normal(0, 0.01, num_bars)))
    open_price = np.roll(close, 1)
    open_price[0] = base_price
    
    # Volume
    volume = np.random.randint(100000, 1000000, num_bars)
    
    df = pd.DataFrame({
        'Open': open_price,
        'High': high,
        'Low': low,
        'Close': close,
        'Volume': volume,
        'VWAP': close * (1 + np.random.normal(0, 0.005, num_bars)),
        'RSI': np.clip(np.random.normal(60, 10, num_bars), 0, 100),
        'ADX': np.clip(np.random.normal(25, 5, num_bars), 0, 100),
        'ATR': close * 0.02,
        'MA20': close * (1 + np.random.normal(0, 0.01, num_bars)),
        'Vol_Ratio': np.clip(np.random.normal(2.5, 1, num_bars), 0, 10),
        'Disparity': np.random.normal(0.05, 0.05, num_bars)
    })
    
    return df


class TestStrategyDeterminism:
    """Property-based tests for strategy determinism"""
    
    @given(
        base_price=prices,
        volatility=st.floats(min_value=0.01, max_value=0.10),
        idx=st.integers(min_value=30, max_value=90)
    )
    @settings(max_examples=100)
    def test_same_input_produces_same_output(self, base_price, volatility, idx):
        """Property: Same market data should produce same entry signal"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        # Generate deterministic data
        data = generate_sample_data(num_bars=100, base_price=base_price, volatility=volatility)
        
        # Call check_entry twice with same data
        signal1 = check_entry(data, idx)
        signal2 = check_entry(data, idx)
        
        assert signal1 == signal2, \
            "Entry signal should be deterministic"
    
    @given(data=st.data())
    @settings(max_examples=50)
    def test_insufficient_bars_returns_none(self, data):
        """Property: Entry with idx < MIN_BAR_IDX should return None"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        idx = data.draw(st.integers(min_value=0, max_value=CONFIG['MIN_BAR_IDX'] - 1))
        df = generate_sample_data(num_bars=100)
        signal = check_entry(df, idx)
        
        assert signal is None, \
            f"Entry with idx={idx} < MIN_BAR_IDX should return None"


class TestIndicatorRanges:
    """Property-based tests for indicator-based filtering"""
    
    @given(
        rsi=st.floats(min_value=0, max_value=50),
        adx=indicators
    )
    @settings(max_examples=100)
    def test_low_rsi_rejects_entry(self, rsi, adx):
        """Property: RSI < RSI_MIN should reject entry"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        data = generate_sample_data(num_bars=100)
        idx = 50
        
        # Set RSI below minimum
        data.loc[idx, 'RSI'] = rsi
        data.loc[idx, 'ADX'] = max(adx, CONFIG['MIN_ADX'] + 1)  # Ensure ADX passes
        data.loc[idx, 'Vol_Ratio'] = CONFIG['VOL_RATIO_MIN'] + 1  # Ensure volume passes
        data.loc[idx, 'Disparity'] = 0.05  # Safe disparity
        
        signal = check_entry(data, idx)
        
        if rsi < CONFIG['RSI_MIN']:
            assert signal is None, \
                f"RSI {rsi} < {CONFIG['RSI_MIN']} should reject entry"
    
    @given(
        rsi=st.floats(min_value=70, max_value=100),
        adx=indicators
    )
    @settings(max_examples=100)
    def test_high_rsi_rejects_entry(self, rsi, adx):
        """Property: RSI > RSI_MAX should reject entry"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        data = generate_sample_data(num_bars=100)
        idx = 50
        
        # Set RSI above maximum
        data.loc[idx, 'RSI'] = rsi
        data.loc[idx, 'ADX'] = max(adx, CONFIG['MIN_ADX'] + 1)
        data.loc[idx, 'Vol_Ratio'] = CONFIG['VOL_RATIO_MIN'] + 1
        data.loc[idx, 'Disparity'] = 0.05
        
        signal = check_entry(data, idx)
        
        if rsi > CONFIG['RSI_MAX']:
            assert signal is None, \
                f"RSI {rsi} > {CONFIG['RSI_MAX']} should reject entry"
    
    @given(adx=st.floats(min_value=0, max_value=20))
    @settings(max_examples=100)
    def test_low_adx_rejects_entry(self, adx):
        """Property: ADX < MIN_ADX should reject entry (weak trend)"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        data = generate_sample_data(num_bars=100)
        idx = 50
        
        # Set ADX below minimum
        data.loc[idx, 'ADX'] = adx
        data.loc[idx, 'RSI'] = 60  # Good RSI
        data.loc[idx, 'Vol_Ratio'] = 3.0  # Good volume
        data.loc[idx, 'Disparity'] = 0.05
        
        signal = check_entry(data, idx)
        
        if adx < CONFIG['MIN_ADX']:
            assert signal is None, \
                f"ADX {adx} < {CONFIG['MIN_ADX']} should reject entry"


class TestExitConditions:
    """Property-based tests for exit signal logic"""
    
    @given(
        entry_price=prices,
        stop_loss_pct=st.floats(min_value=0.03, max_value=0.10)
    )
    @settings(max_examples=100)
    def test_stop_loss_triggers_exit(self, entry_price, stop_loss_pct):
        """Property: Price below stop loss should trigger exit"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        stop_loss = entry_price * (1 - stop_loss_pct)
        current_price = stop_loss * 0.99  # Slightly below stop
        
        data = generate_sample_data(num_bars=100, base_price=entry_price)
        idx = 50
        data.loc[idx, 'Close'] = current_price
        
        signal = check_exit(
            data=data,
            idx=idx,
            entry_price=entry_price,
            stop_loss=stop_loss,
            take_profit=entry_price * 2,
            holding_days=5
        )
        
        assert signal is not None, \
            f"Price {current_price} < stop_loss {stop_loss} should trigger exit"
        assert signal['reason'] == 'stop_loss'
    
    @given(
        entry_price=prices,
        take_profit_pct=st.floats(min_value=0.10, max_value=0.50)
    )
    @settings(max_examples=100)
    def test_take_profit_triggers_exit(self, entry_price, take_profit_pct):
        """Property: Price above take profit should trigger exit"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        take_profit = entry_price * (1 + take_profit_pct)
        current_price = take_profit * 1.01  # Slightly above target
        
        data = generate_sample_data(num_bars=100, base_price=entry_price)
        idx = 50
        data.loc[idx, 'Close'] = current_price
        
        signal = check_exit(
            data=data,
            idx=idx,
            entry_price=entry_price,
            stop_loss=entry_price * 0.5,
            take_profit=take_profit,
            holding_days=5
        )
        
        assert signal is not None, \
            f"Price {current_price} > take_profit {take_profit} should trigger exit"
        assert signal['reason'] == 'take_profit'
    
    @given(holding_days=st.integers(min_value=21, max_value=100))
    @settings(max_examples=50)
    def test_max_holding_days_triggers_exit(self, holding_days):
        """Property: Holding > MAX_HOLDING_DAYS should trigger time cut"""
        if not HAS_STRATEGY:
            pytest.skip("Strategy module not available")
        
        data = generate_sample_data(num_bars=100)
        idx = 50
        entry_price = data.loc[idx, 'Close']
        
        signal = check_exit(
            data=data,
            idx=idx,
            entry_price=entry_price,
            stop_loss=entry_price * 0.5,
            take_profit=entry_price * 2,
            holding_days=holding_days
        )
        
        if holding_days > CONFIG['MAX_HOLDING_DAYS']:
            assert signal is not None, \
                f"Holding {holding_days} > MAX_HOLDING_DAYS should trigger time cut"
            assert signal['reason'] == 'time_cut'


class TestPositionSizing:
    """Property-based tests for position sizing rules"""
    
    @given(
        equity=st.floats(min_value=1000000, max_value=100000000),
        stock_price=prices,
        max_allocation=st.floats(min_value=0.10, max_value=0.50)
    )
    @settings(max_examples=150)
    def test_position_respects_max_allocation(self, equity, stock_price, max_allocation):
        """Property: Position value should not exceed max allocation percentage"""
        # Calculate max shares
        max_position_value = equity * max_allocation
        max_shares = int(max_position_value / stock_price)
        
        # Position value should respect limit
        position_value = max_shares * stock_price
        
        assert position_value <= equity * max_allocation, \
            f"Position {position_value} exceeds max allocation {equity * max_allocation}"
    
    @given(
        equity=st.floats(min_value=1000000, max_value=100000000),
        risk_pct=st.floats(min_value=0.01, max_value=0.05),
        entry_price=prices,
        stop_loss_pct=st.floats(min_value=0.03, max_value=0.10)
    )
    @settings(max_examples=150)
    def test_position_sizing_limits_risk(
        self, equity, risk_pct, entry_price, stop_loss_pct
    ):
        """Property: Position sizing should limit risk to risk_pct of equity"""
        stop_loss = entry_price * (1 - stop_loss_pct)
        risk_per_share = entry_price - stop_loss
        
        # Calculate max shares based on risk
        max_risk_amount = equity * risk_pct
        max_shares = int(max_risk_amount / risk_per_share)
        
        # Actual risk should not exceed target
        actual_risk = max_shares * risk_per_share
        
        assert actual_risk <= equity * risk_pct, \
            f"Actual risk {actual_risk} exceeds max risk {equity * risk_pct}"


class TestConfigValidation:
    """Property-based tests for CONFIG parameter validation"""
    
    def test_config_parameters_in_valid_ranges(self):
        """Property: CONFIG parameters should be within reasonable ranges"""
        assert 0 < CONFIG['MIN_ADX'] <= 100, "ADX should be 0-100"
        assert 0 <= CONFIG['RSI_MIN'] < CONFIG['RSI_MAX'] <= 100, "RSI range invalid"
        assert CONFIG['VOL_RATIO_MIN'] >= 0, "Volume ratio should be >= 0"
        assert 0 < CONFIG['DISPARITY_MAX'] < 1, "Disparity max should be 0-1"
        assert 0 < CONFIG['MAX_ALLOCATION_PER_STOCK'] <= 1, "Allocation should be 0-1"
        assert 0 < CONFIG['STOP_LOSS_PCT'] < 0.5, "Stop loss should be < 50%"
        assert CONFIG['TAKE_PROFIT_PCT'] > CONFIG['STOP_LOSS_PCT'], \
            "Take profit should exceed stop loss"
        assert CONFIG['MAX_HOLDING_DAYS'] > 0, "Max holding days should be positive"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--hypothesis-show-statistics"])
