"""
Advanced Trading Indicators & Machine Learning Signals
=======================================================

Production-grade indicators for sophisticated trading strategies:
- MACD (Moving Average Convergence Divergence) with histogram
- Bollinger Bands with dynamic standard deviations
- Fibonacci Retracement & Extension levels
- Order Flow Analysis (Volume Profile, Cumulative Delta)
- ML-based Signal Generation using ensemble methods
"""
import numpy as np
import pandas as pd
from typing import Tuple, Dict, List, Optional
from dataclasses import dataclass
from scipy import stats
import warnings

from shared.core.logger import get_logger

warnings.filterwarnings('ignore')

logger = get_logger(__name__)

try:
    from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
    from sklearn.preprocessing import StandardScaler
    ML_AVAILABLE = True
except ImportError:
    ML_AVAILABLE = False
    logger.warning("scikit-learn not available. ML features will be disabled.")


@dataclass
class MACDResult:
    """MACD indicator results"""
    macd_line: np.ndarray
    signal_line: np.ndarray
    histogram: np.ndarray
    bullish_crossover: np.ndarray  # Boolean array
    bearish_crossover: np.ndarray


@dataclass
class BollingerBands:
    """Bollinger Bands results"""
    upper: np.ndarray
    middle: np.ndarray  # SMA
    lower: np.ndarray
    width: np.ndarray  # Band width percentage
    percent_b: np.ndarray  # Price position within bands (formerly %b)


@dataclass
class FibonacciLevels:
    """Fibonacci retracement and extension levels"""
    swing_high: float
    swing_low: float
    retracement_236: float
    retracement_382: float
    retracement_500: float
    retracement_618: float
    retracement_786: float
    extension_1272: float
    extension_1618: float
    extension_2618: float


@dataclass
class OrderFlowMetrics:
    """Advanced order flow analysis"""
    volume_profile: Dict[float, float]  # Price -> Volume
    cumulative_delta: np.ndarray  # Cumulative buy/sell pressure
    vwap_std_1: float  # VWAP + 1 std dev
    vwap_std_2: float  # VWAP + 2 std dev
    vwap_std_3: float  # VWAP + 3 std dev
    poc: float  # Point of Control (highest volume price)


class AdvancedIndicators:
    """
    Collection of advanced technical indicators
    """
    
    @staticmethod
    def calculate_macd(
        prices: np.ndarray,
        fast_period: int = 12,
        slow_period: int = 26,
        signal_period: int = 9
    ) -> MACDResult:
        """
        Calculate MACD (Moving Average Convergence Divergence)
        
        MACD is a trend-following momentum indicator that shows the relationship
        between two moving averages of a security's price.
        
        Args:
            prices: Price array (typically close prices)
            fast_period: Fast EMA period (default 12)
            slow_period: Slow EMA period (default 26)
            signal_period: Signal line EMA period (default 9)
            
        Returns:
            MACDResult with MACD line, signal line, histogram, and crossovers
        """
        # Calculate EMAs
        ema_fast = pd.Series(prices).ewm(span=fast_period, adjust=False).mean().values
        ema_slow = pd.Series(prices).ewm(span=slow_period, adjust=False).mean().values
        
        # MACD line = Fast EMA - Slow EMA
        macd_line = ema_fast - ema_slow
        
        # Signal line = EMA of MACD line
        signal_line = pd.Series(macd_line).ewm(span=signal_period, adjust=False).mean().values
        
        # Histogram = MACD - Signal
        histogram = macd_line - signal_line
        
        # Detect crossovers
        bullish_crossover = np.zeros(len(prices), dtype=bool)
        bearish_crossover = np.zeros(len(prices), dtype=bool)
        
        for i in range(1, len(prices)):
            # Bullish: MACD crosses above signal
            if macd_line[i] > signal_line[i] and macd_line[i-1] <= signal_line[i-1]:
                bullish_crossover[i] = True
            # Bearish: MACD crosses below signal
            elif macd_line[i] < signal_line[i] and macd_line[i-1] >= signal_line[i-1]:
                bearish_crossover[i] = True
        
        return MACDResult(
            macd_line=macd_line,
            signal_line=signal_line,
            histogram=histogram,
            bullish_crossover=bullish_crossover,
            bearish_crossover=bearish_crossover
        )
    
    @staticmethod
    def calculate_bollinger_bands(
        prices: np.ndarray,
        period: int = 20,
        std_dev: float = 2.0
    ) -> BollingerBands:
        """
        Calculate Bollinger Bands
        
        Bollinger Bands measure volatility and provide relative price levels.
        They consist of a middle band (SMA) and two outer bands at standard
        deviations from the middle.
        
        Args:
            prices: Price array
            period: Moving average period (default 20)
            std_dev: Number of standard deviations (default 2.0)
            
        Returns:
            BollingerBands with upper, middle, lower bands and metrics
        """
        # Calculate SMA (middle band)
        middle = pd.Series(prices).rolling(window=period).mean().values
        
        # Calculate standard deviation
        std = pd.Series(prices).rolling(window=period).std().values
        
        # Calculate bands
        upper = middle + (std * std_dev)
        lower = middle - (std * std_dev)
        
        # Band width (volatility measure) -- suppress NaN warnings for zero-price edge cases
        with np.errstate(invalid="ignore", divide="ignore"):
            width = np.where(middle != 0, ((upper - lower) / middle) * 100, 0.0)
        
        # %b - Position within bands (0 = lower, 0.5 = middle, 1 = upper)
        percent_b = np.zeros_like(prices)
        band_width_arr = upper - lower
        with np.errstate(invalid="ignore"):
            valid = band_width_arr != 0
            percent_b[valid] = (prices[valid] - lower[valid]) / band_width_arr[valid]
        
        return BollingerBands(
            upper=upper,
            middle=middle,
            lower=lower,
            width=width,
            percent_b=percent_b
        )
    
    @staticmethod
    def calculate_fibonacci_levels(
        prices: np.ndarray,
        lookback: int = 50
    ) -> FibonacciLevels:
        """
        Calculate Fibonacci retracement and extension levels
        
        Fibonacci levels are potential support/resistance levels based on
        the golden ratio and are widely used in technical analysis.
        
        Args:
            prices: Price array
            lookback: Period to identify swing high/low (default 50)
            
        Returns:
            FibonacciLevels with retracement and extension levels
        """
        # Find swing high and low in lookback period
        recent_prices = prices[-lookback:]
        swing_high = np.max(recent_prices)
        swing_low = np.min(recent_prices)
        
        range_hl = swing_high - swing_low
        
        # Retracement levels (from high to low)
        retracement_236 = swing_high - (range_hl * 0.236)
        retracement_382 = swing_high - (range_hl * 0.382)
        retracement_500 = swing_high - (range_hl * 0.500)
        retracement_618 = swing_high - (range_hl * 0.618)
        retracement_786 = swing_high - (range_hl * 0.786)
        
        # Extension levels (beyond the range)
        extension_1272 = swing_high + (range_hl * 0.272)
        extension_1618 = swing_high + (range_hl * 0.618)
        extension_2618 = swing_high + (range_hl * 1.618)
        
        return FibonacciLevels(
            swing_high=swing_high,
            swing_low=swing_low,
            retracement_236=retracement_236,
            retracement_382=retracement_382,
            retracement_500=retracement_500,
            retracement_618=retracement_618,
            retracement_786=retracement_786,
            extension_1272=extension_1272,
            extension_1618=extension_1618,
            extension_2618=extension_2618
        )
    
    @staticmethod
    def calculate_order_flow(
        prices: np.ndarray,
        volumes: np.ndarray,
        vwap: np.ndarray,
        bins: int = 50
    ) -> OrderFlowMetrics:
        """
        Advanced order flow analysis
        
        Analyzes volume distribution across price levels and cumulative
        buying/selling pressure to identify institutional activity.
        
        Args:
            prices: Price array
            volumes: Volume array
            vwap: VWAP array
            bins: Number of price bins for volume profile
            
        Returns:
            OrderFlowMetrics with volume profile and flow analysis
        """
        # Volume Profile - distribution of volume across price levels
        price_min = np.min(prices)
        price_max = np.max(prices)
        price_bins = np.linspace(price_min, price_max, bins + 1)
        
        volume_profile = {}
        for i in range(len(price_bins) - 1):
            bin_mask = (prices >= price_bins[i]) & (prices < price_bins[i + 1])
            total_vol = np.sum(volumes[bin_mask])
            mid_price = (price_bins[i] + price_bins[i + 1]) / 2
            volume_profile[mid_price] = total_vol
        
        # Point of Control (POC) - price level with highest volume
        poc = max(volume_profile, key=volume_profile.get) if volume_profile else vwap[-1]
        
        # Cumulative Delta (buy/sell pressure)
        # Simplification: volume on up-moves is buying, down-moves is selling
        cumulative_delta = np.zeros_like(prices)
        for i in range(1, len(prices)):
            price_change = prices[i] - prices[i-1]
            if price_change > 0:
                delta = volumes[i]
            elif price_change < 0:
                delta = -volumes[i]
            else:
                delta = 0
            cumulative_delta[i] = cumulative_delta[i-1] + delta
        
        # VWAP standard deviation bands
        # Calculate variance of price from VWAP weighted by volume
        price_variance = np.average((prices - vwap)**2, weights=volumes)
        vwap_std = np.sqrt(price_variance)
        
        current_vwap = vwap[-1]
        vwap_std_1 = current_vwap + vwap_std
        vwap_std_2 = current_vwap + (vwap_std * 2)
        vwap_std_3 = current_vwap + (vwap_std * 3)
        
        return OrderFlowMetrics(
            volume_profile=volume_profile,
            cumulative_delta=cumulative_delta,
            vwap_std_1=vwap_std_1,
            vwap_std_2=vwap_std_2,
            vwap_std_3=vwap_std_3,
            poc=poc
        )


class MLSignalGenerator:
    """
    Machine Learning-based signal generation
    
    Uses ensemble methods (Random Forest + Gradient Boosting) to generate
    buy/sell/hold signals based on multiple indicators.
    """
    
    def __init__(self):
        if not ML_AVAILABLE:
            raise ImportError("scikit-learn is required for ML signal generation")
        
        self.rf_model = RandomForestClassifier(
            n_estimators=100,
            max_depth=10,
            min_samples_split=20,
            random_state=42,
            n_jobs=-1
        )
        
        self.gb_model = GradientBoostingClassifier(
            n_estimators=100,
            max_depth=5,
            learning_rate=0.1,
            random_state=42
        )
        
        self.scaler = StandardScaler()
        self.is_trained = False
    
    def prepare_features(
        self,
        prices: np.ndarray,
        volumes: np.ndarray,
        rsi: np.ndarray,
        macd: MACDResult,
        bb: BollingerBands,
        adx: np.ndarray
    ) -> pd.DataFrame:
        """
        Prepare feature matrix for ML models
        
        Combines multiple indicators into a feature set for prediction.
        
        Args:
            prices: Close prices
            volumes: Trading volumes
            rsi: RSI indicator
            macd: MACD indicator results
            bb: Bollinger Bands results
            adx: ADX trend strength
            
        Returns:
            DataFrame with engineered features
        """
        df = pd.DataFrame({
            'price': prices,
            'volume': volumes,
            'rsi': rsi,
            'macd': macd.macd_line,
            'macd_signal': macd.signal_line,
            'macd_histogram': macd.histogram,
            'bb_upper': bb.upper,
            'bb_middle': bb.middle,
            'bb_lower': bb.lower,
            'bb_width': bb.width,
            'bb_percent': bb.percent_b,
            'adx': adx,
        })
        
        # Engineer additional features
        df['price_change'] = df['price'].pct_change()
        df['volume_change'] = df['volume'].pct_change()
        df['rsi_momentum'] = df['rsi'].diff()
        df['macd_momentum'] = df['macd_histogram'].diff()
        
        # Price position relative to Bollinger Bands
        df['bb_squeeze'] = (df['bb_width'] < df['bb_width'].rolling(20).mean()) * 1
        
        # Volatility metrics
        df['volatility'] = df['price'].rolling(10).std()
        
        # Trend metrics
        df['sma_20'] = df['price'].rolling(20).mean()
        df['price_vs_sma'] = (df['price'] - df['sma_20']) / df['sma_20']
        
        # Fill NaN values
        df = df.bfill().fillna(0)
        
        return df
    
    def train(
        self,
        features: pd.DataFrame,
        labels: np.ndarray
    ):
        """
        Train ensemble models
        
        Args:
            features: Feature DataFrame from prepare_features()
            labels: Target labels (0=sell, 1=hold, 2=buy)
        """
        # Normalize features
        X_scaled = self.scaler.fit_transform(features)
        
        # Train both models
        self.rf_model.fit(X_scaled, labels)
        self.gb_model.fit(X_scaled, labels)
        
        self.is_trained = True
        logger.info("ML models trained successfully")
    
    def predict_signal(
        self,
        features: pd.DataFrame
    ) -> Tuple[str, float]:
        """
        Generate trading signal using ensemble prediction
        
        Args:
            features: Feature DataFrame
            
        Returns:
            Tuple of (signal, confidence)
            signal: 'BUY', 'SELL', or 'HOLD'
            confidence: 0.0 to 1.0
        """
        if not self.is_trained:
            return 'HOLD', 0.0
        
        # Normalize features
        X_scaled = self.scaler.transform(features)
        
        # Get predictions from both models
        rf_proba = self.rf_model.predict_proba(X_scaled[-1:])
        gb_proba = self.gb_model.predict_proba(X_scaled[-1:])
        
        # Ensemble: average probabilities
        ensemble_proba = (rf_proba + gb_proba) / 2
        
        # Get prediction and confidence
        prediction = np.argmax(ensemble_proba)
        confidence = np.max(ensemble_proba)
        
        signal_map = {0: 'SELL', 1: 'HOLD', 2: 'BUY'}
        signal = signal_map[prediction]
        
        return signal, float(confidence)
    
    def get_feature_importance(self) -> Dict[str, float]:
        """
        Get feature importance scores from Random Forest
        
        Returns:
            Dictionary of feature names and their importance scores
        """
        if not self.is_trained:
            return {}
        
        # Get feature names from last training
        importance = self.rf_model.feature_importances_
        
        return dict(enumerate(importance))


# Helper function to integrate all indicators
def calculate_all_indicators(
    prices: np.ndarray,
    volumes: np.ndarray,
    vwap: np.ndarray
) -> Dict[str, any]:
    """
    Calculate all advanced indicators at once
    
    Convenience function to compute all indicators in one call.
    
    Args:
        prices: Close prices
        volumes: Trading volumes
        vwap: VWAP values
        
    Returns:
        Dictionary containing all indicator results
    """
    indicators = AdvancedIndicators()
    
    return {
        'macd': indicators.calculate_macd(prices),
        'bollinger': indicators.calculate_bollinger_bands(prices),
        'fibonacci': indicators.calculate_fibonacci_levels(prices),
        'order_flow': indicators.calculate_order_flow(prices, volumes, vwap)
    }
