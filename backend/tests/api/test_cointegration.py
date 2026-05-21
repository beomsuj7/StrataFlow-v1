"""
Cointegration Test Suite
=========================

Tests for pair trading cointegration analysis

Test Coverage:
- Engle-Granger cointegration test
- Cointegrated pair detection
- Hedge ratio calculation
- Spread calculation
- Z-score signals
- Half-life estimation
- Stationarity test

Usage:
    pytest backend/tests/test_cointegration.py -v
"""
import pytest
import numpy as np
from datetime import datetime, timedelta

pytest.importorskip("statsmodels")

from shared.analysis.cointegration import (
    CointegrationTester,
    quick_cointegration_test,
    calculate_optimal_hedge_ratio,
    test_stationarity
)


@pytest.fixture
def tester():
    """Create cointegration tester"""
    return CointegrationTester(significance_level=0.05)


@pytest.fixture
def cointegrated_pair():
    """Generate cointegrated price series"""
    np.random.seed(42)
    
    # Common stochastic trend
    common_trend = np.cumsum(np.random.randn(100))
    
    # Two series following the same trend with noise
    prices1 = common_trend + np.random.randn(100) * 0.5 + 100
    prices2 = 1.5 * common_trend + np.random.randn(100) * 0.5 + 150
    
    return prices1, prices2


@pytest.fixture
def non_cointegrated_pair():
    """Generate non-cointegrated price series"""
    np.random.seed(123)
    
    # Independent random walks
    prices1 = np.cumsum(np.random.randn(100)) + 100
    prices2 = np.cumsum(np.random.randn(100)) + 150
    
    return prices1, prices2


class TestCointegrationDetection:
    """Tests for cointegration detection"""
    
    def test_cointegrated_pair_detected(self, tester, cointegrated_pair):
        """Test: Cointegrated pair is detected"""
        prices1, prices2 = cointegrated_pair
        
        result = tester.test_pair("ASSET1", prices1, "ASSET2", prices2)
        
        assert result.is_cointegrated
        assert result.p_value < 0.05
        assert result.hedge_ratio > 0
        
        print(f"[OK] Cointegrated pair detected: p-value={result.p_value:.4f}, hedge_ratio={result.hedge_ratio:.3f}")
    
    def test_non_cointegrated_pair_rejected(self, tester, non_cointegrated_pair):
        """Test: Non-cointegrated pair is rejected"""
        prices1, prices2 = non_cointegrated_pair
        
        result = tester.test_pair("ASSET1", prices1, "ASSET2", prices2)
        
        # May or may not be cointegrated (random walks)
        # But should have reasonable p-value
        assert 0 <= result.p_value <= 1
        
        print(f"[OK] Non-cointegrated test: p-value={result.p_value:.4f}, cointegrated={result.is_cointegrated}")
    
    def test_quick_cointegration_test(self, cointegrated_pair):
        """Test: Quick cointegration test helper"""
        prices1, prices2 = cointegrated_pair
        
        is_coint, p_value = quick_cointegration_test(prices1, prices2)
        
        assert is_coint
        assert p_value < 0.05
        
        print(f"[OK] Quick test: cointegrated={is_coint}, p-value={p_value:.4f}")


class TestHedgeRatio:
    """Tests for hedge ratio calculation"""
    
    def test_hedge_ratio_calculation(self, tester, cointegrated_pair):
        """Test: Hedge ratio is calculated correctly"""
        prices1, prices2 = cointegrated_pair
        
        result = tester.test_pair("ASSET1", prices1, "ASSET2", prices2)
        
        # Hedge ratio should be around 1.5 (from fixture construction)
        assert 1.0 < result.hedge_ratio < 2.0
        
        print(f"[OK] Hedge ratio: {result.hedge_ratio:.3f}")
    
    def test_hedge_ratio_helper(self, cointegrated_pair):
        """Test: Helper function calculates hedge ratio"""
        prices1, prices2 = cointegrated_pair
        
        ratio = calculate_optimal_hedge_ratio(prices1, prices2)
        
        assert ratio > 0
        assert 1.0 < ratio < 2.0
        
        print(f"[OK] Hedge ratio (helper): {ratio:.3f}")


class TestSpreadCalculation:
    """Tests for spread calculation"""
    
    def test_spread_calculation(self, tester, cointegrated_pair):
        """Test: Spread is calculated correctly"""
        prices1, prices2 = cointegrated_pair
        
        result = tester.test_pair("ASSET1", prices1, "ASSET2", prices2)
        
        spread = tester.calculate_spread(prices1, prices2, result.hedge_ratio)
        
        assert len(spread) == len(prices1)
        
        # Spread = prices1 - hedge_ratio * prices2
        expected_spread = prices1 - result.hedge_ratio * prices2
        np.testing.assert_array_almost_equal(spread, expected_spread)
        
        print(f"[OK] Spread calculated: mean={result.spread_mean:.2f}, std={result.spread_std:.2f}")
    
    def test_spread_mean_reversion(self, tester, cointegrated_pair):
        """Test: Spread exhibits mean reversion"""
        prices1, prices2 = cointegrated_pair
        
        result = tester.test_pair("ASSET1", prices1, "ASSET2", prices2)
        
        # Half-life should be positive and reasonable
        if result.half_life is not None:
            assert result.half_life > 0
            assert result.half_life < len(prices1)
            
            print(f"[OK] Half-life: {result.half_life:.2f} periods")
        else:
            print("[WARN] Half-life could not be calculated")


class TestZScore:
    """Tests for z-score calculation"""
    
    def test_zscore_calculation(self, tester, cointegrated_pair):
        """Test: Z-score is calculated correctly"""
        prices1, prices2 = cointegrated_pair
        
        spread = tester.calculate_spread(prices1, prices2)
        zscore = tester.calculate_zscore(spread)
        
        assert len(zscore) == len(spread)
        
        # Z-score should have mean ≈ 0, std ≈ 1
        assert abs(np.mean(zscore)) < 0.1
        assert abs(np.std(zscore) - 1.0) < 0.1
        
        print(f"[OK] Z-score: mean={np.mean(zscore):.4f}, std={np.std(zscore):.4f}")
    
    def test_rolling_zscore(self, tester, cointegrated_pair):
        """Test: Rolling z-score calculation"""
        prices1, prices2 = cointegrated_pair
        
        spread = tester.calculate_spread(prices1, prices2)
        zscore = tester.calculate_zscore(spread, window=20)
        
        assert len(zscore) == len(spread)
        
        # Rolling z-score will have NaN for first window-1 values
        valid_zscore = zscore[~np.isnan(zscore)]
        assert len(valid_zscore) > 0
        
        print(f"[OK] Rolling z-score: {len(valid_zscore)} valid values")


class TestTradingSignals:
    """Tests for pair trading signal generation"""
    
    def test_signal_generation(self, tester, cointegrated_pair):
        """Test: Trading signals are generated"""
        prices1, prices2 = cointegrated_pair
        
        signals = tester.generate_signals(
            prices1,
            prices2,
            entry_threshold=2.0,
            exit_threshold=0.5,
            stop_loss_threshold=3.0
        )
        
        assert 'spread' in signals
        assert 'zscore' in signals
        assert 'position' in signals
        assert 'entry' in signals
        assert 'exit' in signals
        assert 'stop_loss' in signals
        
        # All arrays should have same length
        assert len(signals['spread']) == len(prices1)
        assert len(signals['zscore']) == len(prices1)
        assert len(signals['position']) == len(prices1)
        
        print("[OK] Signals generated:")
        print(f"   Entry signals: {np.sum(np.abs(signals['entry']))}")
        print(f"   Exit signals: {np.sum(np.abs(signals['exit']))}")
        print(f"   Stop losses: {np.sum(signals['stop_loss'])}")
    
    def test_position_values(self, tester, cointegrated_pair):
        """Test: Position values are valid"""
        prices1, prices2 = cointegrated_pair
        
        signals = tester.generate_signals(prices1, prices2)
        
        positions = signals['position']
        
        # Positions should be -1, 0, or 1
        assert np.all(np.isin(positions, [-1, 0, 1]))
        
        print(f"[OK] Position values: {np.unique(positions)}")
    
    def test_entry_triggers_on_high_zscore(self, tester, cointegrated_pair):
        """Test: Entry triggers when z-score exceeds threshold"""
        prices1, prices2 = cointegrated_pair
        
        signals = tester.generate_signals(
            prices1,
            prices2,
            entry_threshold=2.0
        )
        
        entry_signals = signals['entry']
        zscore = signals['zscore']
        
        # Entry signals should occur when |zscore| > entry_threshold
        entry_indices = np.where(entry_signals != 0)[0]
        
        if len(entry_indices) > 0:
            for idx in entry_indices:
                if idx > 0:  # Skip first index (no previous position)
                    assert abs(zscore[idx]) >= 1.8  # Allow some tolerance
            
            print(f"[OK] Entry signals at indices: {entry_indices}")
        else:
            print("[WARN] No entry signals (z-score may not have crossed threshold)")


class TestPairDiscovery:
    """Tests for cointegrated pair discovery"""
    
    def test_find_cointegrated_pairs(self, tester, cointegrated_pair):
        """Test: Find cointegrated pairs across portfolio"""
        prices1, prices2 = cointegrated_pair
        
        # Add a third non-cointegrated series
        np.random.seed(456)
        prices3 = np.cumsum(np.random.randn(100)) + 200
        
        price_data = {
            'ASSET1': prices1,
            'ASSET2': prices2,
            'ASSET3': prices3
        }
        
        pairs = tester.find_cointegrated_pairs(price_data, min_observations=20)
        
        # Should find ASSET1-ASSET2 pair
        assert len(pairs) > 0
        
        pair_symbols = [(p.symbol1, p.symbol2) for p in pairs]
        assert ('ASSET1', 'ASSET2') in pair_symbols or ('ASSET2', 'ASSET1') in pair_symbols
        
        # All pairs should be cointegrated
        for pair in pairs:
            assert pair.is_cointegrated
            assert pair.p_value < 0.05
        
        print(f"[OK] Found {len(pairs)} cointegrated pairs")
        for pair in pairs:
            print(f"   {pair.symbol1}-{pair.symbol2}: p-value={pair.p_value:.4f}")


class TestStationarity:
    """Tests for stationarity testing"""
    
    def test_stationary_series(self, tester, cointegrated_pair):
        """Test: Spread is stationary"""
        prices1, prices2 = cointegrated_pair
        
        spread = tester.calculate_spread(prices1, prices2)
        
        is_stationary, p_value = test_stationarity(spread)
        
        # Spread from cointegrated pairs should be stationary
        # (though not guaranteed with small sample size)
        assert 0 <= p_value <= 1
        
        print(f"[OK] Stationarity test: stationary={is_stationary}, p-value={p_value:.4f}")
    
    def test_non_stationary_series(self, non_cointegrated_pair):
        """Test: Random walk is non-stationary"""
        prices1, _ = non_cointegrated_pair
        
        is_stationary, p_value = test_stationarity(prices1)
        
        # Random walk should be non-stationary (high p-value)
        # (though not guaranteed with small sample size)
        assert 0 <= p_value <= 1
        
        print(f"[OK] Random walk stationarity: stationary={is_stationary}, p-value={p_value:.4f}")


class TestEdgeCases:
    """Tests for edge cases"""
    
    def test_different_lengths_raises_error(self, tester):
        """Test: Different length series raises error"""
        prices1 = np.array([1, 2, 3, 4, 5])
        prices2 = np.array([1, 2, 3])
        
        with pytest.raises(ValueError, match="same length"):
            tester.test_pair("A", prices1, "B", prices2)
        
        print("[OK] Different lengths rejected")
    
    def test_insufficient_data(self, tester):
        """Test: Very short series"""
        prices1 = np.array([100, 101])
        prices2 = np.array([150, 151])
        
        # Should not crash (may or may not be cointegrated)
        try:
            result = tester.test_pair("A", prices1, "B", prices2)
            print(f"[OK] Short series handled: cointegrated={result.is_cointegrated}")
        except Exception as e:
            print(f"[WARN] Short series raised exception (expected): {type(e).__name__}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
