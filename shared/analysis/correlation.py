"""
Correlation Matrix Calculator
==============================

Real-time correlation matrix calculation for portfolio holdings

Features:
- Pearson correlation coefficient calculation
- Sliding window (rolling correlation)
- N×N matrix for portfolio symbols
- Efficient NumPy-based computation
- Heatmap-ready output format

Usage:
    from shared.analysis.correlation import CorrelationCalculator
    
    calculator = CorrelationCalculator(window=20)
    
    # Add price data
    for date, prices in price_history.items():
        calculator.add_prices(date, prices)
    
    # Get correlation matrix
    matrix = calculator.get_correlation_matrix()
    print(matrix)
    
    # Get correlation for specific pair
    corr = calculator.get_pair_correlation("005930", "000660")
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from collections import defaultdict, deque
from shared.core.logger import get_logger

logger = get_logger(__name__)


class CorrelationCalculator:
    """Calculate correlation matrix for portfolio symbols"""
    
    def __init__(self, window: int = 20, min_periods: int = 5):
        """
        Initialize correlation calculator
        
        Args:
            window: Rolling window size (days)
            min_periods: Minimum periods required for correlation
        """
        self.window = window
        self.min_periods = min_periods
        
        # Store price history: {symbol: deque[(timestamp, price)]}
        self.price_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=window))
        
        # Cached correlation matrix
        self._cache: Optional[pd.DataFrame] = None
        self._cache_timestamp: Optional[datetime] = None
        self._cache_valid = False
    
    def add_prices(self, timestamp: datetime, prices: Dict[str, float]) -> None:
        """
        Add price data for multiple symbols
        
        Args:
            timestamp: Timestamp for prices
            prices: {symbol: price} dict
        """
        for symbol, price in prices.items():
            self.price_history[symbol].append((timestamp, price))
        
        # Invalidate cache
        self._cache_valid = False
    
    def add_price(self, symbol: str, timestamp: datetime, price: float) -> None:
        """
        Add single price data point
        
        Args:
            symbol: Stock symbol
            timestamp: Timestamp
            price: Price value
        """
        self.price_history[symbol].append((timestamp, price))
        self._cache_valid = False
    
    def get_symbols(self) -> List[str]:
        """Get list of symbols with price data"""
        return sorted(self.price_history.keys())
    
    def get_returns(self, symbol: str) -> Optional[np.ndarray]:
        """
        Calculate returns for a symbol
        
        Args:
            symbol: Stock symbol
        
        Returns:
            Array of returns or None if insufficient data
        """
        if symbol not in self.price_history:
            return None
        
        prices = [price for _, price in self.price_history[symbol]]
        
        if len(prices) < 2:
            return None
        
        # Calculate log returns
        prices_array = np.array(prices, dtype=float)
        if np.any(prices_array <= 0):
            logger.warning(f"Non-positive prices found for {symbol}, skipping log returns")
            return None
        returns = np.diff(np.log(prices_array))
        
        return returns
    
    def get_correlation_matrix(self, use_cache: bool = True) -> Optional[pd.DataFrame]:
        """
        Calculate correlation matrix for all symbols
        
        Args:
            use_cache: Use cached result if available
        
        Returns:
            DataFrame with correlation matrix or None if insufficient data
        """
        if use_cache and self._cache_valid and self._cache is not None:
            return self._cache
        
        symbols = self.get_symbols()
        
        if len(symbols) < 2:
            return None
        
        # Build returns matrix
        returns_dict = {}
        
        for symbol in symbols:
            returns = self.get_returns(symbol)
            
            if returns is not None and len(returns) >= self.min_periods:
                returns_dict[symbol] = returns
        
        if len(returns_dict) < 2:
            return None
        
        # Find common length (minimum across all returns)
        min_length = min(len(r) for r in returns_dict.values())
        
        # Trim to common length (use most recent)
        trimmed_returns = {
            symbol: returns[-min_length:] 
            for symbol, returns in returns_dict.items()
        }
        
        # Create DataFrame
        df_returns = pd.DataFrame(trimmed_returns)
        
        # Calculate correlation
        corr_matrix = df_returns.corr(method='pearson')
        
        # Cache result
        self._cache = corr_matrix
        self._cache_timestamp = datetime.now()
        self._cache_valid = True
        
        return corr_matrix
    
    def get_pair_correlation(self, symbol1: str, symbol2: str) -> Optional[float]:
        """
        Get correlation coefficient for a pair of symbols
        
        Args:
            symbol1: First symbol
            symbol2: Second symbol
        
        Returns:
            Correlation coefficient or None if insufficient data
        """
        matrix = self.get_correlation_matrix()
        
        if matrix is None:
            return None
        
        if symbol1 not in matrix.index or symbol2 not in matrix.columns:
            return None
        
        return matrix.loc[symbol1, symbol2]
    
    def get_high_correlations(self, threshold: float = 0.7) -> List[Tuple[str, str, float]]:
        """
        Find pairs with high positive correlation
        
        Args:
            threshold: Minimum correlation (0 to 1)
        
        Returns:
            List of (symbol1, symbol2, correlation) tuples
        """
        matrix = self.get_correlation_matrix()
        
        if matrix is None:
            return []
        
        high_corrs = []
        symbols = matrix.index.tolist()
        
        for i, symbol1 in enumerate(symbols):
            for j, symbol2 in enumerate(symbols):
                if i < j:  # Avoid duplicates (only upper triangle)
                    corr = matrix.loc[symbol1, symbol2]
                    
                    if corr >= threshold:
                        high_corrs.append((symbol1, symbol2, corr))
        
        # Sort by correlation descending
        high_corrs.sort(key=lambda x: x[2], reverse=True)
        
        return high_corrs
    
    def get_low_correlations(self, threshold: float = -0.7) -> List[Tuple[str, str, float]]:
        """
        Find pairs with high negative correlation
        
        Args:
            threshold: Maximum correlation (-1 to 0)
        
        Returns:
            List of (symbol1, symbol2, correlation) tuples
        """
        matrix = self.get_correlation_matrix()
        
        if matrix is None:
            return []
        
        low_corrs = []
        symbols = matrix.index.tolist()
        
        for i, symbol1 in enumerate(symbols):
            for j, symbol2 in enumerate(symbols):
                if i < j:
                    corr = matrix.loc[symbol1, symbol2]
                    
                    if corr <= threshold:
                        low_corrs.append((symbol1, symbol2, corr))
        
        # Sort by correlation ascending
        low_corrs.sort(key=lambda x: x[2])
        
        return low_corrs
    
    def get_diversification_score(self) -> Optional[float]:
        """
        Calculate portfolio diversification score
        
        Lower average correlation = better diversification
        
        Returns:
            Average absolute correlation (0 to 1) or None
        """
        matrix = self.get_correlation_matrix()
        
        if matrix is None:
            return None
        
        # Get upper triangle (exclude diagonal)
        n = len(matrix)
        
        if n < 2:
            return None
        
        correlations = []
        
        for i in range(n):
            for j in range(i + 1, n):
                correlations.append(abs(matrix.iloc[i, j]))
        
        return np.mean(correlations)
    
    def to_dict(self) -> Optional[Dict]:
        """
        Export correlation matrix as dict
        
        Returns:
            Dict with matrix data or None
        """
        matrix = self.get_correlation_matrix()
        
        if matrix is None:
            return None
        
        return {
            'symbols': matrix.index.tolist(),
            'correlations': matrix.values.tolist(),
            'timestamp': self._cache_timestamp.isoformat() if self._cache_timestamp else None,
            'window': self.window,
            'diversification_score': self.get_diversification_score()
        }
    
    def to_heatmap_data(self) -> Optional[Dict]:
        """
        Export data in format ready for heatmap visualization
        
        Returns:
            Dict with x, y, z data or None
        """
        matrix = self.get_correlation_matrix()
        
        if matrix is None:
            return None
        
        symbols = matrix.index.tolist()
        
        # Flatten matrix for heatmap
        x = []
        y = []
        z = []
        
        for i, symbol1 in enumerate(symbols):
            for j, symbol2 in enumerate(symbols):
                x.append(symbol1)
                y.append(symbol2)
                z.append(matrix.iloc[i, j])
        
        return {
            'x': x,
            'y': y,
            'z': z,
            'symbols': symbols
        }
    
    def clear_history(self) -> None:
        """Clear all price history"""
        self.price_history.clear()
        self._cache = None
        self._cache_timestamp = None
        self._cache_valid = False
    
    def remove_symbol(self, symbol: str) -> None:
        """
        Remove a symbol from tracking
        
        Args:
            symbol: Symbol to remove
        """
        if symbol in self.price_history:
            del self.price_history[symbol]
            self._cache_valid = False


def calculate_correlation_matrix(
    price_data: Dict[str, List[float]], 
    method: str = 'pearson'
) -> Optional[pd.DataFrame]:
    """
    Quick correlation matrix calculation from price lists
    
    Args:
        price_data: {symbol: [prices]} dict
        method: 'pearson' or 'spearman'
    
    Returns:
        Correlation DataFrame or None
    """
    if len(price_data) < 2:
        return None
    
    # Calculate returns
    returns_dict = {}
    
    for symbol, prices in price_data.items():
        if len(prices) < 2:
            continue
        
        prices_array = np.array(prices, dtype=float)
        if np.any(prices_array <= 0):
            continue
        returns = np.diff(np.log(prices_array))
        returns_dict[symbol] = returns
    
    if len(returns_dict) < 2:
        return None
    
    # Find common length
    min_length = min(len(r) for r in returns_dict.values())
    
    # Trim to common length
    trimmed_returns = {
        symbol: returns[-min_length:]
        for symbol, returns in returns_dict.items()
    }
    
    # Create DataFrame and calculate correlation
    df = pd.DataFrame(trimmed_returns)
    
    return df.corr(method=method)


def rolling_correlation(
    prices1: List[float],
    prices2: List[float],
    window: int = 20
) -> List[float]:
    """
    Calculate rolling correlation between two price series
    
    Args:
        prices1: First price series
        prices2: Second price series
        window: Rolling window size
    
    Returns:
        List of rolling correlation values
    """
    if len(prices1) != len(prices2):
        raise ValueError("Price series must have same length")
    
    if len(prices1) < window + 1:
        return []
    
    # Convert to returns
    arr1 = np.array(prices1, dtype=float)
    arr2 = np.array(prices2, dtype=float)
    if np.any(arr1 <= 0) or np.any(arr2 <= 0):
        return []
    returns1 = np.diff(np.log(arr1))
    returns2 = np.diff(np.log(arr2))
    
    # Calculate rolling correlation
    df = pd.DataFrame({'r1': returns1, 'r2': returns2})
    rolling_corr = df['r1'].rolling(window=window).corr(df['r2'])
    
    return rolling_corr.dropna().tolist()
