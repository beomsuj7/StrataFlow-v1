"""Analysis package for quantitative calculations and stock screening."""
from .correlation import (
    CorrelationCalculator,
    calculate_correlation_matrix,
    rolling_correlation,
)
from .screening_types import ScreeningConfig, ScreeningScore
from .stock_screener import StockScreener
from .llm_stock_recommender import (
    LLMStockRecommender,
    LLMRecommendation,
    LLMScreeningResult,
    MarketAnalysis,
)

# Lazy imports for optional-dependency modules
def __getattr__(name):
    _cointegration_names = {
        'CointegrationTester',
        'CointegrationResult',
        'quick_cointegration_test',
        'calculate_optimal_hedge_ratio',
        'test_stationarity',
    }
    if name in _cointegration_names:
        from .cointegration import (
            CointegrationTester,
            CointegrationResult,
            quick_cointegration_test,
            calculate_optimal_hedge_ratio,
            test_stationarity,
        )
        return locals()[name]

    _ml_predictor_names = {
        'StockDirectionPredictor',
        'PredictionResult',
        'PredictionSignal',
        'ModelMetrics',
        'engineer_features',
        'create_labels',
    }
    if name in _ml_predictor_names:
        from .ml_stock_predictor import (
            StockDirectionPredictor,
            PredictionResult,
            PredictionSignal,
            ModelMetrics,
            engineer_features,
            create_labels,
        )
        return locals()[name]

    _anomaly_names = {
        'NewsAnomalyDetector',
        'AnomalyAlert',
        'AnomalyType',
        'EventSentiment',
        'NewsRecord',
    }
    if name in _anomaly_names:
        from .news_anomaly_detector import (
            NewsAnomalyDetector,
            AnomalyAlert,
            AnomalyType,
            EventSentiment,
            NewsRecord,
        )
        return locals()[name]

    _timeseries_names = {
        'TimeSeriesPredictor',
        'ForecastResult',
        'TrendDirection',
        'ProphetForecaster',
        'ARIMAForecaster',
    }
    if name in _timeseries_names:
        from .time_series_predictor import (
            TimeSeriesPredictor,
            ForecastResult,
            TrendDirection,
            ProphetForecaster,
            ARIMAForecaster,
        )
        return locals()[name]

    _ensemble_names = {
        'EnsembleScoringEngine',
        'EnsembleScore',
        'ScoringWeights',
        'ActionRecommendation',
    }
    if name in _ensemble_names:
        from .ensemble_scoring import (
            EnsembleScoringEngine,
            EnsembleScore,
            ScoringWeights,
            ActionRecommendation,
        )
        return locals()[name]

    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

__all__ = [
    # Correlation
    'CorrelationCalculator',
    'calculate_correlation_matrix',
    'rolling_correlation',
    # Cointegration
    'CointegrationTester',
    'CointegrationResult',
    'quick_cointegration_test',
    'calculate_optimal_hedge_ratio',
    'test_stationarity',
    # Screening
    'ScreeningConfig',
    'ScreeningScore',
    'StockScreener',
    # LLM Recommender
    'LLMStockRecommender',
    'LLMRecommendation',
    'LLMScreeningResult',
    'MarketAnalysis',
    # ML Stock Predictor (LightGBM/GB ensemble)
    'StockDirectionPredictor',
    'PredictionResult',
    'PredictionSignal',
    'ModelMetrics',
    'engineer_features',
    'create_labels',
    # News Anomaly Detector
    'NewsAnomalyDetector',
    'AnomalyAlert',
    'AnomalyType',
    'EventSentiment',
    'NewsRecord',
    # Time Series Predictor (Prophet/ARIMA)
    'TimeSeriesPredictor',
    'ForecastResult',
    'TrendDirection',
    'ProphetForecaster',
    'ARIMAForecaster',
    # Ensemble Scoring
    'EnsembleScoringEngine',
    'EnsembleScore',
    'ScoringWeights',
    'ActionRecommendation',
]
