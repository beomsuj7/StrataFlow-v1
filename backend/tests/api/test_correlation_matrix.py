"""
Correlation Matrix API Tests
=============================

Tests for real-time correlation matrix calculation

Test Coverage:
- Basic correlation matrix calculation
- Pearson coefficient accuracy
- Rolling window updates
- High/low correlation pair detection
- Diversification score calculation
- Heatmap data export
- Cache management

Usage:
    pytest backend/tests/test_correlation_matrix.py -v
"""
import pytest
import numpy as np
from datetime import datetime, timedelta

from shared.analysis.correlation import (
    CorrelationCalculator,
    calculate_correlation_matrix,
    rolling_correlation
)


@pytest.fixture
def calculator():
    """Create correlation calculator"""
    return CorrelationCalculator(window=20, min_periods=5)


@pytest.fixture
def sample_prices():
    """Generate sample price data"""
    np.random.seed(42)
    
    dates = [datetime.now() - timedelta(days=i) for i in range(30, 0, -1)]
    
    # Highly correlated pair (positive)
    base = np.random.randn(30).cumsum() + 100
    symbol1 = base + np.random.randn(30) * 0.5
    symbol2 = base + np.random.randn(30) * 0.5
    
    # Negatively correlated (offset high enough to keep all prices > 0)
    symbol3 = -base + np.random.randn(30) * 0.5 + 250
    
    # Uncorrelated
    symbol4 = np.random.randn(30).cumsum() + 100
    
    return {
        'dates': dates,
        '005930': symbol1.tolist(),  # Samsung
        '000660': symbol2.tolist(),  # SK Hynix (correlated with Samsung)
        '035420': symbol3.tolist(),  # NAVER (negatively correlated)
        '051910': symbol4.tolist()   # LG Chem (uncorrelated)
    }


class TestCorrelationCalculation:
    """Tests for correlation matrix calculation"""
    
    def test_add_prices(self, calculator, sample_prices):
        """Test: Add price data to calculator"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {
                '005930': sample_prices['005930'][i],
                '000660': sample_prices['000660'][i],
                '035420': sample_prices['035420'][i],
                '051910': sample_prices['051910'][i]
            }
            calculator.add_prices(date, prices)
        
        symbols = calculator.get_symbols()
        
        assert len(symbols) == 4
        assert '005930' in symbols
        assert '000660' in symbols
        
        print(f"[OK] Added {len(dates)} dates for {len(symbols)} symbols")
    
    def test_returns_calculation(self, calculator, sample_prices):
        """Test: Returns are calculated correctly"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            calculator.add_price('005930', date, sample_prices['005930'][i])
        
        returns = calculator.get_returns('005930')
        
        assert returns is not None
        # The calculator uses a rolling window (default=20), so deque stores at
        # most 20 prices -> 19 returns when more than 20 prices are added
        expected_returns = min(len(dates), calculator.window) - 1
        assert len(returns) == expected_returns
        
        # Returns should be small percentages
        assert np.all(np.abs(returns) < 1)  # Log returns typically < 100%
        
        print(f"[OK] Returns calculated: {len(returns)} values")
    
    def test_correlation_matrix_shape(self, calculator, sample_prices):
        """Test: Correlation matrix has correct shape"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {symbol: sample_prices[symbol][i] for symbol in ['005930', '000660', '035420']}
            calculator.add_prices(date, prices)
        
        matrix = calculator.get_correlation_matrix()
        
        assert matrix is not None
        assert matrix.shape == (3, 3)  # 3 symbols -> 3x3 matrix
        
        # Diagonal should be 1.0 (self-correlation)
        assert np.allclose(np.diag(matrix.values), 1.0)
        
        # Matrix should be symmetric
        assert np.allclose(matrix.values, matrix.T.values)
        
        print(f"[OK] Correlation matrix: {matrix.shape}")
    
    def test_positive_correlation(self, calculator, sample_prices):
        """Test: Highly correlated pairs have positive correlation"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {'005930': sample_prices['005930'][i], '000660': sample_prices['000660'][i]}
            calculator.add_prices(date, prices)
        
        corr = calculator.get_pair_correlation('005930', '000660')
        
        assert corr is not None
        assert corr > 0.7  # Should be highly correlated (both follow base series)
        
        print(f"[OK] Positive correlation: {corr:.3f}")
    
    def test_negative_correlation(self, calculator, sample_prices):
        """Test: Negatively correlated pairs have negative correlation"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {'005930': sample_prices['005930'][i], '035420': sample_prices['035420'][i]}
            calculator.add_prices(date, prices)
        
        corr = calculator.get_pair_correlation('005930', '035420')
        
        assert corr is not None
        assert corr < -0.7  # Should be highly negatively correlated
        
        print(f"[OK] Negative correlation: {corr:.3f}")


class TestCorrelationDetection:
    """Tests for high/low correlation detection"""
    
    def test_high_correlations(self, calculator, sample_prices):
        """Test: Detect high positive correlations"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {symbol: sample_prices[symbol][i] for symbol in ['005930', '000660', '035420', '051910']}
            calculator.add_prices(date, prices)
        
        high_corrs = calculator.get_high_correlations(threshold=0.7)
        
        assert len(high_corrs) > 0
        
        # Should find 005930-000660 pair
        pairs = [(s1, s2) for s1, s2, _ in high_corrs]
        assert ('005930', '000660') in pairs or ('000660', '005930') in pairs
        
        # All correlations should be >= threshold
        for _, _, corr in high_corrs:
            assert corr >= 0.7
        
        print(f"[OK] High correlations found: {len(high_corrs)}")
        for s1, s2, corr in high_corrs:
            print(f"   {s1} - {s2}: {corr:.3f}")
    
    def test_low_correlations(self, calculator, sample_prices):
        """Test: Detect high negative correlations"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {symbol: sample_prices[symbol][i] for symbol in ['005930', '000660', '035420']}
            calculator.add_prices(date, prices)
        
        low_corrs = calculator.get_low_correlations(threshold=-0.7)
        
        assert len(low_corrs) > 0
        
        # All correlations should be <= threshold
        for _, _, corr in low_corrs:
            assert corr <= -0.7
        
        print(f"[OK] Low correlations found: {len(low_corrs)}")
        for s1, s2, corr in low_corrs:
            print(f"   {s1} - {s2}: {corr:.3f}")


class TestDiversification:
    """Tests for portfolio diversification metrics"""
    
    def test_diversification_score(self, calculator, sample_prices):
        """Test: Calculate diversification score"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {symbol: sample_prices[symbol][i] for symbol in ['005930', '000660', '035420', '051910']}
            calculator.add_prices(date, prices)
        
        score = calculator.get_diversification_score()
        
        assert score is not None
        assert 0 <= score <= 1
        
        print(f"[OK] Diversification score: {score:.3f}")
        
        # Lower score = better diversification
        if score < 0.3:
            print("   -> Well diversified")
        elif score < 0.7:
            print("   -> Moderately diversified")
        else:
            print("   -> Poorly diversified")


class TestDataExport:
    """Tests for data export formats"""
    
    def test_to_dict(self, calculator, sample_prices):
        """Test: Export matrix as dict"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {symbol: sample_prices[symbol][i] for symbol in ['005930', '000660', '035420']}
            calculator.add_prices(date, prices)
        
        data = calculator.to_dict()
        
        assert data is not None
        assert 'symbols' in data
        assert 'correlations' in data
        assert 'timestamp' in data
        assert 'window' in data
        assert 'diversification_score' in data
        
        assert len(data['symbols']) == 3
        assert len(data['correlations']) == 3  # 3x3 matrix
        assert data['window'] == 20
        
        print(f"[OK] Exported dict: {list(data.keys())}")
    
    def test_to_heatmap_data(self, calculator, sample_prices):
        """Test: Export data for heatmap visualization"""
        dates = sample_prices['dates']
        
        for i, date in enumerate(dates):
            prices = {'005930': sample_prices['005930'][i], '000660': sample_prices['000660'][i]}
            calculator.add_prices(date, prices)
        
        heatmap = calculator.to_heatmap_data()
        
        assert heatmap is not None
        assert 'x' in heatmap
        assert 'y' in heatmap
        assert 'z' in heatmap
        assert 'symbols' in heatmap
        
        # For 2 symbols, should have 4 data points (2x2 matrix)
        assert len(heatmap['x']) == 4
        assert len(heatmap['y']) == 4
        assert len(heatmap['z']) == 4
        
        print(f"[OK] Heatmap data: {len(heatmap['x'])} points")


class TestHelperFunctions:
    """Tests for standalone helper functions"""
    
    def test_calculate_correlation_matrix(self, sample_prices):
        """Test: Quick correlation calculation"""
        price_data = {
            '005930': sample_prices['005930'],
            '000660': sample_prices['000660'],
            '035420': sample_prices['035420']
        }
        
        matrix = calculate_correlation_matrix(price_data)
        
        assert matrix is not None
        assert matrix.shape == (3, 3)
        
        # Check positive correlation
        corr_005930_000660 = matrix.loc['005930', '000660']
        assert corr_005930_000660 > 0.5
        
        print(f"[OK] Quick correlation matrix calculated")
    
    def test_rolling_correlation(self, sample_prices):
        """Test: Rolling correlation calculation"""
        prices1 = sample_prices['005930']
        prices2 = sample_prices['000660']
        
        rolling_corr = rolling_correlation(prices1, prices2, window=10)
        
        assert len(rolling_corr) > 0
        assert all(-1 <= corr <= 1 for corr in rolling_corr)
        
        print(f"[OK] Rolling correlation: {len(rolling_corr)} values")


class TestCacheManagement:
    """Tests for cache behavior"""
    
    def test_cache_invalidation(self, calculator, sample_prices):
        """Test: Cache invalidates on new data"""
        dates = sample_prices['dates'][:10]
        
        for i, date in enumerate(dates):
            prices = {'005930': sample_prices['005930'][i]}
            calculator.add_prices(date, prices)
        
        # First call - cache miss
        matrix1 = calculator.get_correlation_matrix(use_cache=False)
        
        # Second call - cache hit (should be same object)
        matrix2 = calculator.get_correlation_matrix(use_cache=True)
        
        # Add new data - cache should invalidate
        calculator.add_price('005930', dates[-1] + timedelta(days=1), 100.0)
        
        # Cache should be invalid now
        assert not calculator._cache_valid
        
        print("[OK] Cache invalidation working")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
