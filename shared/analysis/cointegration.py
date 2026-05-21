"""
Cointegration Test Module
==========================

Pair trading cointegration testing with Engle-Granger test

Features:
- Engle-Granger cointegration test
- Cointegrated pair detection across portfolio
- Spread calculation for pair trading
- Z-score based trading signals
- Half-life calculation for mean reversion

Usage:
    from shared.analysis.cointegration import CointegrationTester
    
    tester = CointegrationTester(significance_level=0.05)
    
    # Test pair
    result = tester.test_pair(prices1, prices2)
    
    if result.is_cointegrated:
        print(f"Cointegrated! p-value: {result.p_value}")
        
        # Generate signals
        signals = tester.generate_signals(prices1, prices2)
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Optional,Tuple
from dataclasses import dataclass
from scipy import stats

# Lazy imports for statsmodels (incompatible with pandas 3.0 at module level)
_coint = None
_adfuller = None
_OLS = None


def _ensure_statsmodels():
    """Lazy-load statsmodels to avoid pandas 3.0 deprecate_kwarg crash."""
    global _coint, _adfuller, _OLS
    if _coint is None:
        try:
            from statsmodels.tsa.stattools import coint, adfuller
            from statsmodels.regression.linear_model import OLS
            _coint = coint
            _adfuller = adfuller
            _OLS = OLS
        except (ImportError, TypeError) as e:
            raise ImportError(
                f"statsmodels is not compatible with pandas {pd.__version__}. "
                f"Cointegration analysis unavailable: {e}"
            )


@dataclass
class CointegrationResult:
    """Result of cointegration test"""
    symbol1: str
    symbol2: str
    is_cointegrated: bool
    p_value: float
    test_statistic: float
    critical_values: Dict[str, float]
    hedge_ratio: float
    spread_mean: float
    spread_std: float
    half_life: Optional[float] = None


class CointegrationTester:
    """Test cointegration for pair trading"""
    
    def __init__(self, significance_level: float = 0.05):
        """
        Initialize cointegration tester
        
        Args:
            significance_level: P-value threshold (default 0.05 for 95% confidence)
        """
        self.significance_level = significance_level
    
    def test_pair(
        self,
        symbol1: str,
        prices1: np.ndarray,
        symbol2: str,
        prices2: np.ndarray
    ) -> CointegrationResult:
        """
        Test cointegration between two price series
        
        Args:
            symbol1: First symbol
            prices1: First price series
            symbol2: Second symbol
            prices2: Second price series
        
        Returns:
            CointegrationResult with test details
        """
        if len(prices1) != len(prices2):
            raise ValueError("Price series must have same length")
        
        _ensure_statsmodels()
        # Engle-Granger test
        # Returns: (test_statistic, p_value, critical_values)
        score, p_value, crit_values = _coint(prices1, prices2)
        
        is_cointegrated = p_value < self.significance_level
        
        # Calculate hedge ratio (beta from regression)
        hedge_ratio = self._calculate_hedge_ratio(prices1, prices2)
        
        # Calculate spread
        spread = prices1 - hedge_ratio * prices2
        spread_mean = np.mean(spread)
        spread_std = np.std(spread)
        
        # Calculate half-life (mean reversion speed)
        half_life = self._calculate_half_life(spread)
        
        return CointegrationResult(
            symbol1=symbol1,
            symbol2=symbol2,
            is_cointegrated=is_cointegrated,
            p_value=p_value,
            test_statistic=score,
            critical_values={
                '1%': crit_values[0],
                '5%': crit_values[1],
                '10%': crit_values[2]
            },
            hedge_ratio=hedge_ratio,
            spread_mean=spread_mean,
            spread_std=spread_std,
            half_life=half_life
        )
    
    def find_cointegrated_pairs(
        self,
        price_data: Dict[str, np.ndarray],
        min_observations: int = 20
    ) -> List[CointegrationResult]:
        """
        Find all cointegrated pairs in a portfolio
        
        Args:
            price_data: {symbol: prices_array}
            min_observations: Minimum data points required
        
        Returns:
            List of cointegrated pairs
        """
        symbols = list(price_data.keys())
        
        # Filter symbols with sufficient data
        valid_symbols = [
            s for s in symbols
            if len(price_data[s]) >= min_observations
        ]
        
        cointegrated_pairs = []
        
        # Test all pairs
        for i, symbol1 in enumerate(valid_symbols):
            for j, symbol2 in enumerate(valid_symbols):
                if i < j:  # Avoid duplicates
                    try:
                        result = self.test_pair(
                            symbol1, price_data[symbol1],
                            symbol2, price_data[symbol2]
                        )
                        
                        if result.is_cointegrated:
                            cointegrated_pairs.append(result)
                    
                    except Exception as e:
                        # Skip pairs that fail (e.g., perfect correlation)
                        continue
        
        # Sort by p-value (most significant first)
        cointegrated_pairs.sort(key=lambda r: r.p_value)
        
        return cointegrated_pairs
    
    def calculate_spread(
        self,
        prices1: np.ndarray,
        prices2: np.ndarray,
        hedge_ratio: Optional[float] = None
    ) -> np.ndarray:
        """
        Calculate spread for pair trading
        
        Args:
            prices1: First price series
            prices2: Second price series
            hedge_ratio: Hedge ratio (auto-calculated if None)
        
        Returns:
            Spread array
        """
        if hedge_ratio is None:
            hedge_ratio = self._calculate_hedge_ratio(prices1, prices2)
        
        return prices1 - hedge_ratio * prices2
    
    def calculate_zscore(
        self,
        spread: np.ndarray,
        window: Optional[int] = None
    ) -> np.ndarray:
        """
        Calculate z-score of spread
        
        Args:
            spread: Spread series
            window: Rolling window (None = use full history)
        
        Returns:
            Z-score array
        """
        if window is None:
            # Use full history
            mean = np.mean(spread)
            std = np.std(spread)
            zscore = (spread - mean) / std
        
        else:
            # Rolling z-score
            df = pd.Series(spread)
            rolling_mean = df.rolling(window=window).mean()
            rolling_std = df.rolling(window=window).std()
            zscore = (df - rolling_mean) / rolling_std
            zscore = zscore.values
        
        return zscore
    
    def generate_signals(
        self,
        prices1: np.ndarray,
        prices2: np.ndarray,
        hedge_ratio: Optional[float] = None,
        entry_threshold: float = 2.0,
        exit_threshold: float = 0.5,
        stop_loss_threshold: float = 3.0
    ) -> Dict[str, np.ndarray]:
        """
        Generate pair trading signals from z-score
        
        Args:
            prices1: First price series
            prices2: Second price series
            hedge_ratio: Hedge ratio (auto-calculated if None)
            entry_threshold: Z-score for entry (default ±2)
            exit_threshold: Z-score for exit (default ±0.5)
            stop_loss_threshold: Z-score for stop loss (default ±3)
        
        Returns:
            Dict with 'spread', 'zscore', 'position', 'entry', 'exit', 'stop_loss'
        """
        # Calculate spread
        spread = self.calculate_spread(prices1, prices2, hedge_ratio)
        
        # Calculate z-score
        zscore = self.calculate_zscore(spread)
        
        # Generate positions
        # Position: +1 (long spread = long asset1, short asset2)
        #          -1 (short spread = short asset1, long asset2)
        #           0 (no position)
        
        position = np.zeros(len(zscore))
        entry_signals = np.zeros(len(zscore))
        exit_signals = np.zeros(len(zscore))
        stop_loss_signals = np.zeros(len(zscore))
        
        current_position = 0
        
        for i in range(1, len(zscore)):
            z = zscore[i]
            
            # Stop loss check
            if current_position != 0:
                if abs(z) > stop_loss_threshold:
                    stop_loss_signals[i] = 1
                    current_position = 0
                    position[i] = 0
                    continue
            
            # Entry signals
            if current_position == 0:
                if z < -entry_threshold:
                    # Spread is below mean -> long spread (buy undervalued, sell overvalued)
                    current_position = 1
                    entry_signals[i] = 1
                
                elif z > entry_threshold:
                    # Spread is above mean -> short spread
                    current_position = -1
                    entry_signals[i] = -1
            
            # Exit signals
            elif current_position == 1:
                if z > -exit_threshold:
                    # Spread reverted to mean
                    exit_signals[i] = 1
                    current_position = 0
            
            elif current_position == -1:
                if z < exit_threshold:
                    exit_signals[i] = -1
                    current_position = 0
            
            position[i] = current_position
        
        return {
            'spread': spread,
            'zscore': zscore,
            'position': position,
            'entry': entry_signals,
            'exit': exit_signals,
            'stop_loss': stop_loss_signals
        }
    
    def _calculate_hedge_ratio(
        self,
        prices1: np.ndarray,
        prices2: np.ndarray
    ) -> float:
        """
        Calculate hedge ratio using OLS regression
        
        prices1 = alpha + beta * prices2 + error
        
        Hedge ratio = beta
        """
        # OLS: Y = X * beta
        _ensure_statsmodels()
        model = _OLS(prices1, prices2)
        results = model.fit()
        
        return results.params[0]
    
    def _calculate_half_life(self, spread: np.ndarray) -> Optional[float]:
        """
        Calculate half-life of mean reversion
        
        Half-life = -ln(2) / lambda
        
        where lambda is from AR(1): spread[t] = lambda * spread[t-1] + epsilon
        """
        try:
            spread_lag = spread[:-1]
            spread_diff = np.diff(spread)
            
            # OLS: diff = lambda * lag + epsilon
            _ensure_statsmodels()
            model = _OLS(spread_diff, spread_lag)
            results = model.fit()
            
            lambda_coef = results.params[0]
            
            if lambda_coef >= 0:
                # Not mean-reverting
                return None
            
            half_life = -np.log(2) / lambda_coef
            
            # Sanity check (half-life should be positive and reasonable)
            if half_life <= 0 or half_life > len(spread):
                return None
            
            return half_life
        
        except Exception:
            return None


def quick_cointegration_test(
    prices1: np.ndarray,
    prices2: np.ndarray,
    significance: float = 0.05
) -> Tuple[bool, float]:
    """
    Quick cointegration test
    
    Args:
        prices1: First price series
        prices2: Second price series
        significance: Significance level
    
    Returns:
        (is_cointegrated, p_value)
    """
    _ensure_statsmodels()
    score, p_value, _ = _coint(prices1, prices2)
    
    return p_value < significance, p_value


def calculate_optimal_hedge_ratio(
    prices1: np.ndarray,
    prices2: np.ndarray
) -> float:
    """
    Calculate optimal hedge ratio for pair trading
    
    Args:
        prices1: First price series
        prices2: Second price series
    
    Returns:
        Hedge ratio (beta from regression)
    """
    _ensure_statsmodels()
    model = _OLS(prices1, prices2)
    results = model.fit()
    
    return results.params[0]


def test_stationarity(series: np.ndarray, significance: float = 0.05) -> Tuple[bool, float]:
    """
    Test if a series is stationary using Augmented Dickey-Fuller test
    
    Args:
        series: Time series data
        significance: Significance level
    
    Returns:
        (is_stationary, p_value)
    """
    _ensure_statsmodels()
    result = _adfuller(series, autolag='AIC')
    
    adf_statistic = result[0]
    p_value = result[1]
    
    # If p_value < significance, reject null (series has unit root)
    # -> series is stationary
    is_stationary = p_value < significance
    
    return is_stationary, p_value
