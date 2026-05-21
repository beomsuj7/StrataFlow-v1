"""
Hype Score / Sentiment shared data types

Canonical location for HypeLevel, HypeScore, SentimentMetrics, TechnicalMetrics.
Used by both backend (opportunity_ranker) and crawler (hype_score_calculator).
Extracted per step 2-7 to break cross-service imports.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class HypeLevel(str, Enum):
    """Hype level classification"""
    NONE = "none"        # 0-20
    LOW = "low"          # 20-40
    MODERATE = "moderate" # 40-60
    HIGH = "high"        # 60-80
    EXTREME = "extreme"  # 80-100


@dataclass
class SentimentMetrics:
    """Sentiment metrics for a stock"""
    symbol: str
    positive_count: int
    negative_count: int
    neutral_count: int
    avg_sentiment_score: float          # -1.0 to 1.0
    news_volume_24h: int
    news_volume_change_pct: float       # % change from yesterday


@dataclass
class TechnicalMetrics:
    """Technical indicators for a stock"""
    symbol: str
    price_change_pct_1d: float
    price_change_pct_7d: float
    volume_surge_ratio: float           # Today volume / 20-day avg volume
    rsi: float                          # 0-100
    momentum_score: float               # Combined price + volume momentum


@dataclass
class HypeScore:
    """Complete hype score with breakdown"""
    symbol: str
    total_score: float                  # 0-100
    hype_level: HypeLevel

    # Component scores (0-100 each)
    sentiment_score: float
    volume_score: float
    technical_score: float

    # Raw metrics
    sentiment_metrics: Optional[SentimentMetrics] = None
    technical_metrics: Optional[TechnicalMetrics] = None

    # Metadata
    calculated_at: datetime = None

    def __post_init__(self):
        if self.calculated_at is None:
            self.calculated_at = datetime.now()
