"""
Hype Score Calculator
======================

Calculates "Hype Score" for stocks based on multi-factor analysis:
1. Sentiment Intensity (from news/social media)
2. News Volume (mention frequency)
3. Technical Indicators (price momentum, volume surge)

Hype Score Range: 0.0 - 100.0
- 0-20: Low hype (neutral/negative sentiment, low volume)
- 20-40: Moderate hype
- 40-60: High hype (building momentum)
- 60-80: Very high hype (strong positive sentiment)
- 80-100: Extreme hype (parabolic moves, potential FOMO)

Use Cases:
- Opportunity discovery (stocks with rising hype)
- Risk management (avoid over-hyped stocks near peak)
- Sentiment-driven trading strategies
"""
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import math

from shared.core.logger import get_logger
from shared.analysis.hype_types import (
    HypeLevel,
    SentimentMetrics,
    TechnicalMetrics,
    HypeScore,
)

logger = get_logger(__name__)


class HypeScoreCalculator:
    """
    Calculate hype score using weighted multi-factor model
    
    Weights:
    - Sentiment: 40% (positive/negative ratio, avg score)
    - Volume: 30% (news mention frequency, volume change)
    - Technical: 30% (price momentum, volume surge, RSI)
    """
    
    # Component weights (must sum to 1.0)
    WEIGHT_SENTIMENT = 0.40
    WEIGHT_VOLUME = 0.30
    WEIGHT_TECHNICAL = 0.30
    
    # Normalization parameters
    MAX_NEWS_VOLUME_24H = 100  # Max expected news count per day
    MAX_VOLUME_SURGE_RATIO = 5.0  # 5x average volume
    
    @classmethod
    def calculate_sentiment_score(
        cls,
        sentiment_metrics: SentimentMetrics
    ) -> float:
        """
        Calculate sentiment component (0-100)
        
        Formula:
        - Positive ratio: 40%
        - Average sentiment score: 40%
        - News volume boost: 20%
        
        Args:
            sentiment_metrics: Sentiment data
            
        Returns:
            Sentiment score (0-100)
        """
        total_mentions = (
            sentiment_metrics.positive_count +
            sentiment_metrics.negative_count +
            sentiment_metrics.neutral_count
        )
        
        if total_mentions == 0:
            return 0.0
        
        # 1. Positive ratio (0-100)
        positive_ratio = sentiment_metrics.positive_count / total_mentions
        positive_ratio_score = positive_ratio * 100
        
        # 2. Average sentiment score (-1.0 to 1.0 -> 0-100)
        avg_score_normalized = (sentiment_metrics.avg_sentiment_score + 1.0) / 2.0 * 100
        
        # 3. News volume boost (more mentions = higher confidence)
        volume_boost = min(
            sentiment_metrics.news_volume_24h / cls.MAX_NEWS_VOLUME_24H * 100,
            100
        )
        
        # Weighted combination
        sentiment_score = (
            positive_ratio_score * 0.40 +
            avg_score_normalized * 0.40 +
            volume_boost * 0.20
        )
        
        return min(sentiment_score, 100.0)
    
    @classmethod
    def calculate_volume_score(
        cls,
        sentiment_metrics: SentimentMetrics
    ) -> float:
        """
        Calculate news volume component (0-100)
        
        Formula:
        - Absolute volume: 50%
        - Volume change rate: 50%
        
        Args:
            sentiment_metrics: Sentiment data with volume info
            
        Returns:
            Volume score (0-100)
        """
        # 1. Absolute volume (normalized to 0-100)
        absolute_volume_score = min(
            sentiment_metrics.news_volume_24h / cls.MAX_NEWS_VOLUME_24H * 100,
            100
        )
        
        # 2. Volume change rate (% change -> 0-100)
        # -50% change = 0, 0% = 50, +100% = 100
        change_score = min(
            max(0, 50 + sentiment_metrics.news_volume_change_pct / 2),
            100
        )
        
        volume_score = (
            absolute_volume_score * 0.50 +
            change_score * 0.50
        )
        
        return min(volume_score, 100.0)
    
    @classmethod
    def calculate_technical_score(
        cls,
        technical_metrics: TechnicalMetrics
    ) -> float:
        """
        Calculate technical component (0-100)
        
        Formula:
        - Price momentum (1d + 7d): 40%
        - Volume surge: 30%
        - RSI divergence (50-70 optimal): 30%
        
        Args:
            technical_metrics: Technical indicator data
            
        Returns:
            Technical score (0-100)
        """
        # 1. Price momentum (-20% to +20% -> 0-100)
        price_1d_score = min(max(0, 50 + technical_metrics.price_change_pct_1d * 2.5), 100)
        price_7d_score = min(max(0, 50 + technical_metrics.price_change_pct_7d * 2.5), 100)
        momentum_score = (price_1d_score * 0.6 + price_7d_score * 0.4)
        
        # 2. Volume surge (0-5x -> 0-100)
        volume_surge_score = min(
            technical_metrics.volume_surge_ratio / cls.MAX_VOLUME_SURGE_RATIO * 100,
            100
        )
        
        # 3. RSI divergence (optimal: 50-70, extreme: >80 or <20)
        # RSI 50-70 = high score (bullish but not overbought)
        # RSI >80 = penalty (overbought, potential reversal)
        # RSI <30 = low score (oversold, not hyped)
        rsi = technical_metrics.rsi
        if rsi >= 50 and rsi <= 70:
            rsi_score = 100 - abs(60 - rsi) * 5  # Peak at RSI=60
        elif rsi > 70:
            rsi_score = max(0, 100 - (rsi - 70) * 3)  # Penalty for overbought
        else:
            rsi_score = rsi / 50 * 50  # Linear scaling below 50
        
        technical_score = (
            momentum_score * 0.40 +
            volume_surge_score * 0.30 +
            rsi_score * 0.30
        )
        
        return min(technical_score, 100.0)
    
    @classmethod
    def calculate(
        cls,
        symbol: str,
        sentiment_metrics: SentimentMetrics,
        technical_metrics: TechnicalMetrics
    ) -> HypeScore:
        """
        Calculate total hype score
        
        Args:
            symbol: Stock symbol
            sentiment_metrics: Sentiment data
            technical_metrics: Technical data
            
        Returns:
            HypeScore object with breakdown
        """
        # Calculate component scores
        sentiment_score = cls.calculate_sentiment_score(sentiment_metrics)
        volume_score = cls.calculate_volume_score(sentiment_metrics)
        technical_score = cls.calculate_technical_score(technical_metrics)
        
        # Weighted total
        total_score = (
            sentiment_score * cls.WEIGHT_SENTIMENT +
            volume_score * cls.WEIGHT_VOLUME +
            technical_score * cls.WEIGHT_TECHNICAL
        )
        
        # Clamp to 0-100
        total_score = min(max(total_score, 0.0), 100.0)
        
        # Classify hype level
        if total_score >= 80:
            hype_level = HypeLevel.EXTREME
        elif total_score >= 60:
            hype_level = HypeLevel.HIGH
        elif total_score >= 40:
            hype_level = HypeLevel.MODERATE
        elif total_score >= 20:
            hype_level = HypeLevel.LOW
        else:
            hype_level = HypeLevel.NONE
        
        logger.debug(
            f"Hype score calculated for {symbol}",
            symbol=symbol,
            total=round(total_score, 2),
            sentiment=round(sentiment_score, 2),
            volume=round(volume_score, 2),
            technical=round(technical_score, 2),
            level=hype_level.value
        )
        
        return HypeScore(
            symbol=symbol,
            total_score=total_score,
            hype_level=hype_level,
            sentiment_score=sentiment_score,
            volume_score=volume_score,
            technical_score=technical_score,
            sentiment_metrics=sentiment_metrics,
            technical_metrics=technical_metrics
        )
    
    @classmethod
    def calculate_batch(
        cls,
        metrics_list: List[Tuple[str, SentimentMetrics, TechnicalMetrics]]
    ) -> List[HypeScore]:
        """
        Calculate hype scores for multiple stocks
        
        Args:
            metrics_list: List of (symbol, sentiment, technical) tuples
            
        Returns:
            List of HypeScore objects, sorted by total_score (descending)
        """
        scores = []
        
        for symbol, sentiment, technical in metrics_list:
            try:
                score = cls.calculate(symbol, sentiment, technical)
                scores.append(score)
            except Exception as e:
                logger.error(f"Failed to calculate hype score for {symbol}: {e}")
        
        # Sort by total score (descending)
        scores.sort(key=lambda x: x.total_score, reverse=True)
        
        return scores
