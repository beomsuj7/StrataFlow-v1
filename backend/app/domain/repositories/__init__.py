"""
Domain Repository Interfaces

Abstract repository interfaces for persistence operations.
Domain layer - defines contracts without implementation details.
"""
from .account_repository import IAccountRepository
from .admin_user_repository import IAdminUserRepository
from .auth_user_repository import IAuthUserRepository
from .order_repository import IOrderRepository
from .position_repository import IPositionRepository
from .stock_repository import IStockRepository
from .strategy_query_repository import IStrategyQueryRepository
from .strategy_repository import IStrategyRepository
from .note_repository import INoteRepository
from .portfolio_repository import IPortfolioRepository
from .price_alert_repository import IPriceAlertRepository
from .report_repository import IReportRepository
from .export_repository import IExportRepository
from .stock_query_repository import IStockQueryRepository
from .user_profile_repository import IUserProfileRepository
from .watchlist_repository import IWatchlistRepository
from .market_analysis_repository import IMarketAnalysisRepository
from .market_overview_repository import IMarketOverviewRepository

__all__ = [
    "IAuthUserRepository",
    "IExportRepository",
    "IAccountRepository",
    "IAdminUserRepository",
    "IMarketAnalysisRepository",
    "IMarketOverviewRepository",
    "IOrderRepository",
    "IPositionRepository",
    "INoteRepository",
    "IPortfolioRepository",
    "IPriceAlertRepository",
    "IReportRepository",
    "IStockQueryRepository",
    "IUserProfileRepository",
    "IStockRepository",
    "IStrategyQueryRepository",
    "IStrategyRepository",
    "IWatchlistRepository",
]
