"""
Database Models Package

Re-exports all models from organized modules for backward compatibility.
Existing imports like `from shared.database.models import OrderModel` continue to work.
"""

# Base
from .base import Base

# Enums
from .enums import (
    OrderTypeDB,
    OrderSideDB,
    OrderStatusDB,
    StrategyStatusDB,
    StrategyTypeDB,
    MarketStatusDB,
    StockTypeDB,
    CorporateActionTypeDB,
)

# Trading models
from .trading import (
    AccountModel,
    OrderModel,
    OrderFillModel,
    PositionModel,
    BalanceHistoryModel,
    BalanceSnapshotModel,
)

# Stock models
from .stock import (
    StockModel,
    CorporateActionModel,
    StockFinancialsModel,
)

# Strategy models
from .strategy import StrategyModel

# Account/User models
from .account import UserModel

# Market data models
from .market import (
    MarketDataModel,
    YieldCurveModel,
)

# Analytics models
from .analytics import (
    NewsSentimentModel,
    TradeExplanationModel,
    EarningsSummaryModel,
)

# News models
from .news import (
    NewsArticleModel,
    NewsSymbolModel,
)

# Journal models
from .journal import TradingJournalModel

# Note models
from .note import UserNote

# Watchlist models
from .watchlist import Watchlist

# Price Alert models
from .price_alert import PriceAlertModel

# Symbol Mapping
from .symbol_mapping import SymbolMapping

# Recommendation models
from .recommendation import StockRecommendationModel, PipelineRunLogModel

# News Embedding models
from .news_embedding import NewsEmbeddingModel

__all__ = [
    # Base
    "Base",
    # Enums
    "OrderTypeDB",
    "OrderSideDB",
    "OrderStatusDB",
    "StrategyStatusDB",
    "StrategyTypeDB",
    "MarketStatusDB",
    "StockTypeDB",
    "CorporateActionTypeDB",
    # Trading models
    "AccountModel",
    "OrderModel",
    "OrderFillModel",
    "PositionModel",
    "BalanceHistoryModel",
    "BalanceSnapshotModel",
    # Stock models
    "StockModel",
    "CorporateActionModel",
    "StockFinancialsModel",
    # Strategy models
    "StrategyModel",
    # Account/User models
    "UserModel",
    # Market data models
    "MarketDataModel",
    "YieldCurveModel",
    # Analytics models
    "NewsSentimentModel",
    "TradeExplanationModel",
    "EarningsSummaryModel",
    # News models
    "NewsArticleModel",
    "NewsSymbolModel",
    # Journal models
    "TradingJournalModel",
    # Note models
    "UserNote",
    # Watchlist models
    "Watchlist",
    # Price Alert models
    "PriceAlertModel",
    # Symbol Mapping
    "SymbolMapping",
    # Recommendation models
    "StockRecommendationModel",
    "PipelineRunLogModel",
    # News Embedding models
    "NewsEmbeddingModel",
]
