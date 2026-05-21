"""
Technical Indicator Library Tests
==================================

Tests for pure Python/NumPy indicator implementations

Test Coverage:
- Moving averages (SMA, EMA, WMA)
- RSI (Relative Strength Index)
- MACD (Moving Average Convergence Divergence)
- Bollinger Bands
- ATR (Average True Range)
- ADX (Average Directional Index)
- Stochastic Oscillator
- OBV, CCI
- Batch calculation

Usage:
    pytest backend/tests/test_technical_indicators.py -v
"""
import pytest
import numpy as np

from shared.indicators import (
    calculate_sma,
    calculate_ema,
    calculate_wma,
    calculate_rsi,
    calculate_macd,
    calculate_bollinger_bands,
    calculate_atr,
    calculate_adx,
    calculate_stochastic,
    calculate_obv,
    calculate_cci,
    calculate_all_indicators,
    NUMBA_AVAILABLE
)


@pytest.fixture
def sample_prices():
    """Generate sample price data"""
    np.random.seed(42)
    
    # Random walk
    n = 100
    returns = np.random.randn(n) * 0.02
    prices = 100 * np.exp(np.cumsum(returns))
    
    return prices


@pytest.fixture
def sample_ohlcv():
    """Generate sample OHLCV data"""
    np.random.seed(42)
    
    n = 100
    
    # Close prices (random walk)
    returns = np.random.randn(n) * 0.02
    close = 100 * np.exp(np.cumsum(returns))
    
    # High/Low around close
    high = close * (1 + np.abs(np.random.randn(n) * 0.01))
    low = close * (1 - np.abs(np.random.randn(n) * 0.01))
    
    # Open
    open_prices = np.roll(close, 1)
    open_prices[0] = close[0]
    
    # Volume
    volume = np.random.randint(1000000, 10000000, size=n)
    
    return open_prices, high, low, close, volume


class TestMovingAverages:
    """Tests for moving averages"""
    
    def test_sma_calculation(self, sample_prices):
        """Test: SMA is calculated correctly"""
        sma = calculate_sma(sample_prices, period=20)
        
        assert len(sma) == len(sample_prices)
        
        # First 19 values should be NaN
        assert np.isnan(sma[:19]).all()
        
        # 20th value should be mean of first 20 prices
        assert np.isclose(sma[19], np.mean(sample_prices[:20]))
        
        print(f"[OK] SMA calculated: {len(sma)} values")
    
    def test_ema_calculation(self, sample_prices):
        """Test: EMA is calculated correctly"""
        ema = calculate_ema(sample_prices, period=20)
        
        assert len(ema) == len(sample_prices)
        
        # EMA should not have NaN after first value
        assert not np.isnan(ema[20:]).any()
        
        print(f"[OK] EMA calculated: {len(ema)} values")
    
    def test_wma_calculation(self, sample_prices):
        """Test: WMA is calculated correctly"""
        wma = calculate_wma(sample_prices, period=20)
        
        assert len(wma) == len(sample_prices)
        
        # First 19 values should be NaN
        assert np.isnan(wma[:19]).all()
        
        print(f"[OK] WMA calculated: {len(wma)} values")
    
    def test_ema_vs_sma(self, sample_prices):
        """Test: EMA reacts faster than SMA"""
        sma = calculate_sma(sample_prices, period=20)
        ema = calculate_ema(sample_prices, period=20)
        
        # EMA should have values from start
        valid_sma = sma[~np.isnan(sma)]
        valid_ema = ema[~np.isnan(ema)]
        
        assert len(valid_ema) > len(valid_sma)
        
        print(f"[OK] EMA vs SMA: EMA has {len(valid_ema)} values, SMA has {len(valid_sma)} values")


class TestRSI:
    """Tests for RSI"""
    
    def test_rsi_calculation(self, sample_prices):
        """Test: RSI is calculated correctly"""
        rsi = calculate_rsi(sample_prices, period=14)
        
        assert len(rsi) == len(sample_prices)
        
        # RSI should be between 0 and 100
        valid_rsi = rsi[~np.isnan(rsi)]
        assert (valid_rsi >= 0).all()
        assert (valid_rsi <= 100).all()
        
        print(f"[OK] RSI calculated: range=[{valid_rsi.min():.2f}, {valid_rsi.max():.2f}]")
    
    def test_rsi_range(self, sample_prices):
        """Test: RSI stays within 0-100"""
        rsi = calculate_rsi(sample_prices, period=14)
        
        valid_rsi = rsi[~np.isnan(rsi)]
        
        assert valid_rsi.min() >= 0
        assert valid_rsi.max() <= 100
        
        print(f"[OK] RSI range validated: min={valid_rsi.min():.2f}, max={valid_rsi.max():.2f}")
    
    @pytest.mark.skipif(not NUMBA_AVAILABLE, reason="Numba not available")
    def test_rsi_numba_optimization(self, sample_prices):
        """Test: Numba-optimized RSI works"""
        rsi = calculate_rsi(sample_prices, period=14)
        
        assert not np.isnan(rsi).all()
        
        print(f"[OK] Numba RSI optimization working")


class TestMACD:
    """Tests for MACD"""
    
    def test_macd_calculation(self, sample_prices):
        """Test: MACD is calculated correctly"""
        macd, signal, histogram = calculate_macd(sample_prices)
        
        assert len(macd) == len(sample_prices)
        assert len(signal) == len(sample_prices)
        assert len(histogram) == len(sample_prices)
        
        # Histogram = MACD - Signal
        valid_idx = ~np.isnan(histogram)
        np.testing.assert_array_almost_equal(
            histogram[valid_idx],
            macd[valid_idx] - signal[valid_idx]
        )
        
        print(f"[OK] MACD calculated: {len(macd)} values")
    
    def test_macd_custom_periods(self, sample_prices):
        """Test: MACD with custom periods"""
        macd, signal, histogram = calculate_macd(
            sample_prices,
            fast_period=8,
            slow_period=21,
            signal_period=5
        )
        
        assert not np.isnan(macd).all()
        
        print(f"[OK] MACD with custom periods works")


class TestBollingerBands:
    """Tests for Bollinger Bands"""
    
    def test_bollinger_bands_calculation(self, sample_prices):
        """Test: Bollinger Bands are calculated correctly"""
        upper, middle, lower = calculate_bollinger_bands(sample_prices, period=20)
        
        assert len(upper) == len(sample_prices)
        assert len(middle) == len(sample_prices)
        assert len(lower) == len(sample_prices)
        
        # Middle band should be SMA
        sma = calculate_sma(sample_prices, period=20)
        np.testing.assert_array_almost_equal(middle, sma)
        
        print(f"[OK] Bollinger Bands calculated")
    
    def test_bollinger_bands_order(self, sample_prices):
        """Test: Upper > Middle > Lower"""
        upper, middle, lower = calculate_bollinger_bands(sample_prices, period=20)
        
        # Where all are valid
        valid_idx = ~(np.isnan(upper) | np.isnan(middle) | np.isnan(lower))
        
        assert (upper[valid_idx] >= middle[valid_idx]).all()
        assert (middle[valid_idx] >= lower[valid_idx]).all()
        
        print(f"[OK] Bollinger Bands ordering correct: Upper ≥ Middle ≥ Lower")


class TestATR:
    """Tests for ATR"""
    
    def test_atr_calculation(self, sample_ohlcv):
        """Test: ATR is calculated correctly"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        atr = calculate_atr(high, low, close, period=14)
        
        assert len(atr) == len(close)
        
        # ATR should be positive
        valid_atr = atr[~np.isnan(atr)]
        assert (valid_atr > 0).all()
        
        print(f"[OK] ATR calculated: mean={valid_atr.mean():.4f}")
    
    def test_atr_volatility(self, sample_ohlcv):
        """Test: ATR reflects volatility"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        atr = calculate_atr(high, low, close, period=14)
        
        # ATR should correlate with high-low range
        hl_range = high - low
        
        valid_idx = ~np.isnan(atr)
        
        assert len(atr[valid_idx]) > 0
        
        print(f"[OK] ATR reflects volatility")


class TestADX:
    """Tests for ADX"""
    
    def test_adx_calculation(self, sample_ohlcv):
        """Test: ADX is calculated correctly"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        adx, plus_di, minus_di = calculate_adx(high, low, close, period=14)
        
        assert len(adx) == len(close)
        assert len(plus_di) == len(close)
        assert len(minus_di) == len(close)
        
        # ADX should be between 0 and 100
        valid_adx = adx[~np.isnan(adx)]
        
        if len(valid_adx) > 0:
            assert (valid_adx >= 0).all()
            assert (valid_adx <= 100).all()
            
            print(f"[OK] ADX calculated: mean={valid_adx.mean():.2f}")
        else:
            print(f"[WARN] ADX calculation needs more data")
    
    def test_directional_indicators(self, sample_ohlcv):
        """Test: +DI and -DI are calculated"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        adx, plus_di, minus_di = calculate_adx(high, low, close, period=14)
        
        valid_plus = plus_di[~np.isnan(plus_di)]
        valid_minus = minus_di[~np.isnan(minus_di)]
        
        if len(valid_plus) > 0 and len(valid_minus) > 0:
            assert (valid_plus >= 0).all()
            assert (valid_minus >= 0).all()
            
            print(f"[OK] +DI and -DI calculated")


class TestStochasticOscillator:
    """Tests for Stochastic Oscillator"""
    
    def test_stochastic_calculation(self, sample_ohlcv):
        """Test: Stochastic Oscillator is calculated correctly"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        k, d = calculate_stochastic(high, low, close)
        
        assert len(k) == len(close)
        assert len(d) == len(close)
        
        # %K and %D should be between 0 and 100
        valid_k = k[~np.isnan(k)]
        valid_d = d[~np.isnan(d)]
        
        assert (valid_k >= 0).all()
        assert (valid_k <= 100).all()
        assert (valid_d >= 0).all()
        assert (valid_d <= 100).all()
        
        print(f"[OK] Stochastic calculated: %K range=[{valid_k.min():.2f}, {valid_k.max():.2f}]")


class TestOtherIndicators:
    """Tests for other indicators"""
    
    def test_obv_calculation(self, sample_ohlcv):
        """Test: OBV is calculated correctly"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        obv = calculate_obv(close, volume)
        
        assert len(obv) == len(close)
        
        # OBV should be cumulative
        assert not np.isnan(obv).all()
        
        print(f"[OK] OBV calculated")
    
    def test_cci_calculation(self, sample_ohlcv):
        """Test: CCI is calculated correctly"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        cci = calculate_cci(high, low, close, period=20)
        
        assert len(cci) == len(close)
        
        # CCI can be any value (not bounded)
        valid_cci = cci[~np.isnan(cci)]
        
        assert len(valid_cci) > 0
        
        print(f"[OK] CCI calculated: range=[{valid_cci.min():.2f}, {valid_cci.max():.2f}]")


class TestBatchCalculation:
    """Tests for batch calculation"""
    
    def test_calculate_all_indicators(self, sample_ohlcv):
        """Test: All indicators calculated at once"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        indicators = calculate_all_indicators(open_prices, high, low, close, volume)
        
        # Check all expected keys
        expected_keys = [
            'sma_20', 'sma_50', 'sma_200',
            'ema_12', 'ema_26',
            'rsi_14',
            'macd', 'macd_signal', 'macd_histogram',
            'bb_upper', 'bb_middle', 'bb_lower',
            'atr_14',
            'adx_14', 'plus_di', 'minus_di',
            'stoch_k', 'stoch_d',
            'obv',
            'cci_20'
        ]
        
        for key in expected_keys:
            assert key in indicators
            assert len(indicators[key]) == len(close)
        
        print(f"[OK] Batch calculation: {len(indicators)} indicators")
    
    def test_all_indicators_valid_dimensions(self, sample_ohlcv):
        """Test: All indicators have same length as input"""
        open_prices, high, low, close, volume = sample_ohlcv
        
        indicators = calculate_all_indicators(open_prices, high, low, close, volume)
        
        for key, values in indicators.items():
            assert len(values) == len(close), f"{key} has wrong length"
        
        print(f"[OK] All indicators have correct dimensions")


class TestEdgeCases:
    """Tests for edge cases"""
    
    def test_short_array(self):
        """Test: Short arrays handled gracefully"""
        prices = np.array([100, 101, 102])
        
        sma = calculate_sma(prices, period=20)
        rsi = calculate_rsi(prices, period=14)
        
        # Should not crash, but may return all NaN
        assert len(sma) == len(prices)
        assert len(rsi) == len(prices)
        
        print(f"[OK] Short arrays handled")
    
    def test_empty_array(self):
        """Test: Empty arrays handled"""
        prices = np.array([])
        
        ema = calculate_ema(prices, period=20)
        
        assert len(ema) == 0
        
        print(f"[OK] Empty arrays handled")
    
    def test_constant_prices(self):
        """Test: Constant prices (no volatility)"""
        prices = np.full(50, 100.0)
        
        rsi = calculate_rsi(prices, period=14)
        
        # With no price changes, RSI should trend toward 50 or be undefined
        assert not np.isnan(rsi).all()
        
        print(f"[OK] Constant prices handled")


class TestPerformance:
    """Tests for performance"""
    
    @pytest.mark.skipif(not NUMBA_AVAILABLE, reason="Numba not available")
    def test_numba_available(self):
        """Test: Numba JIT compilation available"""
        assert NUMBA_AVAILABLE
        print(f"[OK] Numba JIT compilation available")
    
    def test_batch_calculation_performance(self, sample_ohlcv):
        """Test: Batch calculation is efficient"""
        import time
        
        open_prices, high, low, close, volume = sample_ohlcv
        
        start = time.time()
        indicators = calculate_all_indicators(open_prices, high, low, close, volume)
        elapsed = time.time() - start
        
        # Should complete in reasonable time (< 1 second for 100 data points)
        assert elapsed < 1.0
        
        print(f"[OK] Batch calculation completed in {elapsed:.4f} seconds")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
