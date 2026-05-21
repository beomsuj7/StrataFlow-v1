"""
Dependency Injection Container
Central location for dependency management with proper typing and error handling
"""
from functools import lru_cache
from typing import AsyncGenerator, Optional

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, AsyncEngine

from shared.core.config import settings
from shared.core.logger import get_logger
from shared.database.session import get_session, get_engine
from app.infrastructure.cache.cache import RedisCache
from app.infrastructure.cache.idempotency import IdempotencyManager
from shared.clients.kis import KISAuthManager, KISAPIClient
from shared.clients.ls.client import LSAPIClient
from shared.clients.crawler import CrawlerAPIClient
from app.application.use_cases import PlaceOrderUseCase, FetchMarketDataUseCase
from app.application.services.ai_service import AIService
from shared.core.timezone import KST

logger = get_logger(__name__)

# Runtime LLM model override (set via API, defaults to settings.llm_model)
_current_llm_model: str | None = None


def set_current_llm_model(model: str) -> None:
    """Change the current LLM model at runtime and clear cached providers."""
    global _current_llm_model
    _current_llm_model = model
    get_llm_provider.cache_clear()


def get_current_llm_model() -> str:
    """Return the currently active LLM model name."""
    return _current_llm_model or settings.llm_model


# =====================================
# Database Dependencies
# =====================================

async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Get database session for dependency injection
    
    Usage in FastAPI:
        @app.get("/endpoint")
        async def endpoint(session: AsyncSession = Depends(get_db_session)):
            ...
    """
    async with get_session() as session:
        yield session


# =====================================
# External Service Dependencies
# =====================================

@lru_cache()
def get_redis_cache() -> RedisCache:
    """Get Redis cache instance (singleton)"""
    return RedisCache()


@lru_cache()
def get_idempotency_manager() -> IdempotencyManager:
    """Get idempotency manager instance (singleton)"""
    redis_cache = get_redis_cache()
    return IdempotencyManager(redis_cache)


@lru_cache()
def get_kis_auth_manager() -> KISAuthManager:
    """Get KIS auth manager instance (singleton)"""
    return KISAuthManager()


@lru_cache()
def get_kis_client() -> KISAPIClient:
    """Get KIS API client instance (singleton)"""
    return KISAPIClient()


@lru_cache()
def get_ls_client() -> LSAPIClient:
    """Get LS Securities API client instance (singleton)"""
    return LSAPIClient()


@lru_cache()
def get_crawler_client() -> CrawlerAPIClient:
    """Get Crawler API client instance (singleton)"""
    return CrawlerAPIClient(base_url=settings.crawler_api_url)


async def cleanup_cached_singletons() -> None:
    """
    Close and cleanup all lru_cache singleton instances on shutdown.
    Must be called during app lifecycle shutdown to prevent connection leaks.
    """
    # Close clients that have async close methods
    for cached_fn in [get_redis_cache, get_kis_client, get_ls_client, get_crawler_client]:
        try:
            instance = cached_fn()
            if hasattr(instance, 'close'):
                await instance.close()
            elif hasattr(instance, 'aclose'):
                await instance.aclose()
        except Exception as e:
            logger.warning(f"Error closing {cached_fn.__name__}: {e}")
    
    # Clear all caches
    get_redis_cache.cache_clear()
    get_idempotency_manager.cache_clear()
    get_kis_auth_manager.cache_clear()
    get_kis_client.cache_clear()
    get_crawler_client.cache_clear()
    logger.info("[OK] All cached singletons cleaned up")


# =====================================
# Use Case Dependencies
# =====================================

def get_place_order_use_case(
    session: AsyncSession = None  # Will be injected by FastAPI Depends
) -> PlaceOrderUseCase:
    """
    Get PlaceOrderUseCase instance
    
    Note: Session should be provided via Depends(get_db_session)
    """
    kis_client = get_kis_client()
    return PlaceOrderUseCase(
        session=session,
        kis_client=kis_client
    )


def get_fetch_market_data_use_case() -> FetchMarketDataUseCase:
    """Get FetchMarketDataUseCase instance"""
    kis_client = get_kis_client()
    cache = get_redis_cache()
    return FetchMarketDataUseCase(
        kis_client=kis_client,
        cache=cache
    )


# =====================================
# Price Alert Service Dependencies
# =====================================

async def get_price_alert_service(
    session: AsyncSession = Depends(get_db_session),
):
    """PriceAlertService 인스턴스를 생성한다.

    Session은 FastAPI Depends(get_db_session)을 통해 자동 주입된다.

    Usage:
        @router.get("/alerts")
        async def list_alerts(
            service: PriceAlertService = Depends(get_price_alert_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.price_alert_repository import (
        PriceAlertRepository,
    )
    from app.application.services.price_alert_service import PriceAlertService

    repo = PriceAlertRepository(session)
    yield PriceAlertService(repo)


# =====================================
# Watchlist Service Dependencies
# =====================================

async def get_watchlist_service(
    redis: RedisCache = Depends(get_redis_cache),
    session: AsyncSession = Depends(get_db_session),
):
    """WatchlistService 인스턴스를 생성한다.

    Write-Through 패턴: DB에 영속, Redis에 캐시.
    Redis만 사용하던 이전 방식에서 DB + Redis 병행으로 업그레이드.

    Usage:
        @router.get("/watchlist")
        async def get_watchlist(
            service: WatchlistService = Depends(get_watchlist_service),
        ):
            ...
    """
    from app.infrastructure.cache.watchlist_repository import (
        WatchlistRedisRepository,
    )
    from app.infrastructure.database.repositories.watchlist_repository import (
        WatchlistSqlRepository,
    )
    from app.infrastructure.database.repositories.watchlist_write_through import (
        WatchlistWriteThroughRepository,
    )
    from app.application.services.watchlist_service import WatchlistService

    cache_repo = WatchlistRedisRepository(redis)
    sql_repo = WatchlistSqlRepository(session)
    repo = WatchlistWriteThroughRepository(sql_repo=sql_repo, cache_repo=cache_repo)
    yield WatchlistService(repo)


# =====================================
# Note Service Dependencies
# =====================================

async def get_note_service(
    session: AsyncSession = Depends(get_db_session),
):
    """NoteService 인스턴스를 생성한다.

    Session은 FastAPI Depends(get_db_session)을 통해 자동 주입된다.

    Usage:
        @router.get("/notes")
        async def list_notes(
            service: NoteService = Depends(get_note_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.note_repository import (
        NoteRepository,
    )
    from app.application.services.note_service import NoteService

    repo = NoteRepository(session)
    yield NoteService(repo)


# =====================================
# Portfolio Service Dependencies
# =====================================

async def get_portfolio_service(
    session: AsyncSession = Depends(get_db_session),
):
    """PortfolioService 인스턴스를 생성한다.

    Usage:
        @router.get("/portfolio")
        async def get_portfolio(
            service: PortfolioService = Depends(get_portfolio_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.portfolio_repository import (
        PortfolioRepository,
    )
    from app.application.services.portfolio_service import PortfolioService

    repo = PortfolioRepository(session)
    yield PortfolioService(repo)


# =====================================
# User Profile Service Dependencies
# =====================================

async def get_user_profile_service(
    session: AsyncSession = Depends(get_db_session),
):
    """UserProfileService 인스턴스를 생성한다.

    Usage:
        @router.get("/users/profile")
        async def get_profile(
            service: UserProfileService = Depends(get_user_profile_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.user_profile_repository import (
        UserProfileRepository,
    )
    from app.application.services.user_profile_service import UserProfileService

    repo = UserProfileRepository(session)
    yield UserProfileService(repo)


# =====================================
# Report Service Dependencies
# =====================================

async def get_report_service(
    session: AsyncSession = Depends(get_db_session),
):
    """ReportService 인스턴스를 생성한다.

    Usage:
        @router.get("/reports/pnl")
        async def get_pnl(
            service: ReportService = Depends(get_report_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.report_repository import (
        ReportRepository,
    )
    from app.application.services.report_service import ReportService

    repo = ReportRepository(session)
    yield ReportService(repo)


# =====================================
# Email Service Dependencies
# =====================================

async def get_email_service():
    """EmailService 인스턴스를 생성한다.

    ``settings.email_enabled``가 ``False``이면 서비스는 no-op 동작한다.

    Usage:
        @router.post("/email/send")
        async def send_email(
            service: EmailService = Depends(get_email_service),
        ):
            ...
    """
    from shared.core.config import settings
    from shared.clients.email import EmailClient
    from app.application.services.email_service import EmailService

    client = EmailClient(
        host=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_username,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
        from_address=settings.email_from_address,
        from_name=settings.email_from_name,
        timeout=settings.email_timeout_seconds,
        max_retries=settings.email_max_retries,
    )
    yield EmailService(email_client=client, enabled=settings.email_enabled)


# =====================================
# Stock Service Dependencies
# =====================================

async def get_stock_service(
    session: AsyncSession = Depends(get_db_session),
):
    """StockService 인스턴스를 생성한다.

    PriceProvider(KIS->LS->Naver 3단계 펫백)를 주입하여
    DB에 가격이 없는 경우 실시간으로 보완한다.

    Usage:
        @router.get("/stocks/summary")
        async def get_summaries(
            service: StockService = Depends(get_stock_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.stock_query_repository import (
        StockQueryRepository,
    )
    from app.application.services.stock_service import StockService
    from shared.clients.price_provider import PriceProvider

    repo = StockQueryRepository(session)
    price_provider = PriceProvider(max_staleness_sec=300.0)
    yield StockService(repo, price_provider=price_provider)


# =====================================
# Admin Service Dependencies
# =====================================

async def get_admin_service(
    session: AsyncSession = Depends(get_db_session),
):
    """AdminService 인스턴스를 생성한다.

    Usage:
        @router.get("/admin/health")
        async def admin_health(
            service: AdminService = Depends(get_admin_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.admin_user_repository import (
        AdminUserRepository,
    )
    from app.application.services.admin_service import AdminService

    repo = AdminUserRepository(session)
    yield AdminService(repo)


# =====================================
# Strategy Service Dependencies
# =====================================

async def get_strategy_service(
    session: AsyncSession = Depends(get_db_session),
    cache: RedisCache = Depends(get_redis_cache),
):
    """StrategyService 인스턴스를 생성한다.

    Usage:
        @router.post("/strategies")
        async def create(
            service: StrategyService = Depends(get_strategy_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.strategy_repository import (
        StrategyRepository,
    )
    from app.infrastructure.database.repositories.strategy_query_repository import (
        StrategyQueryRepository,
    )
    from app.application.services.backtest import BacktestService
    from app.application.services.strategy_service import StrategyService

    repo = StrategyRepository(session)
    query_repo = StrategyQueryRepository(session)
    backtest_service = BacktestService(session)
    yield StrategyService(repo, query_repo, backtest_service, cache)


# =====================================
# Export Service Dependencies
# =====================================

async def get_export_service(
    session: AsyncSession = Depends(get_db_session),
):
    """ExportService 인스턴스를 생성한다.

    Usage:
        @router.get("/export/orders")
        async def export_orders(
            service: ExportService = Depends(get_export_service),
        ):
            ...
    """
    from app.infrastructure.database.repositories.export_repository import (
        ExportRepository,
    )
    from app.application.services.export_service import ExportService

    repo = ExportRepository(session)
    yield ExportService(repo)


# =====================================
# Account Management Service Dependencies
# =====================================

async def get_account_management_service(
    session: AsyncSession = Depends(get_db_session),
):
    """AccountManagementService 인스턴스를 생성한다."""
    from app.infrastructure.database.repositories.account_repository import (
        AccountRepository,
    )
    from app.infrastructure.database.repositories.position_repository import (
        PositionRepository,
    )
    from app.application.services.account_management_service import (
        AccountManagementService,
    )
    from sqlalchemy import select as sa_select
    from shared.database.models import StockModel

    async def resolve_stock_names(symbols: list[str]) -> dict[str, str]:
        """Batch resolve symbol codes -> stock names via stocks table."""
        result = await session.execute(
            sa_select(StockModel.symbol, StockModel.name).where(
                StockModel.symbol.in_(symbols)
            )
        )
        return {r.symbol: r.name for r in result.fetchall()}

    account_repo = AccountRepository(session)
    position_repo = PositionRepository(session)
    yield AccountManagementService(account_repo, position_repo, resolve_stock_names)


# =====================================
# Auth Service Dependencies
# =====================================

async def get_auth_service(
    session: AsyncSession = Depends(get_db_session),
    redis=Depends(get_redis_cache),
):
    """AuthService 인스턴스를 생성한다.

    Security functions (password hashing, token management) are injected
    from ``jwt_auth`` so the service stays testable.
    """
    from app.infrastructure.database.repositories.auth_user_repository import (
        AuthUserRepository,
    )
    from app.application.services.auth_service import AuthService
    from app.infrastructure.security.jwt_auth import (
        verify_password,
        get_password_hash,
        create_token_pair,
        create_access_token,
        create_reset_token,
        create_verification_token,
        decode_token,
        ACCESS_TOKEN_EXPIRE_MINUTES,
        REFRESH_TOKEN_EXPIRE_DAYS,
    )
    from shared.clients.email import EmailClient
    from app.application.services.email_service import EmailService
    from shared.core.config import settings as _settings

    repo = AuthUserRepository(session)
    cache_client = redis.client  # raw aioredis for setex/exists

    # Build email service for password-reset emails
    email_client = EmailClient(
        host=_settings.smtp_host,
        port=_settings.smtp_port,
        username=_settings.smtp_username,
        password=_settings.smtp_password,
        use_tls=_settings.smtp_use_tls,
        from_address=_settings.email_from_address,
        from_name=_settings.email_from_name,
        timeout=getattr(_settings, "email_timeout_seconds", 10),
        max_retries=getattr(_settings, "email_max_retries", 2),
    )
    email_service = EmailService(
        email_client=email_client,
        enabled=_settings.email_enabled,
    )

    frontend_url = getattr(_settings, "frontend_url", "")

    yield AuthService(
        repo=repo,
        cache=cache_client,
        verify_password_fn=verify_password,
        hash_password_fn=get_password_hash,
        create_token_pair_fn=create_token_pair,
        create_access_token_fn=create_access_token,
        decode_token_fn=decode_token,
        access_token_ttl=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_token_ttl=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60,
        email_service=email_service,
        create_reset_token_fn=create_reset_token,
        create_verification_token_fn=create_verification_token,
        frontend_url=frontend_url,
    )

# =====================================
# Market Analysis Service Dependencies
# =====================================

async def get_market_analysis_service(
    session: AsyncSession = Depends(get_db_session),
):
    """MarketAnalysisService 인스턴스를 생성한다.

    Injects:
      - MarketAnalysisRepository (SQLAlchemy)
      - calculate_correlation_matrix (shared.analysis)
      - CointegrationTester class (shared.analysis)
    """
    from app.infrastructure.database.repositories.market_analysis_repository import (
        MarketAnalysisRepository,
    )
    from app.application.services.market_analysis_service import MarketAnalysisService
    from shared.analysis.correlation import calculate_correlation_matrix
    from shared.analysis.cointegration import CointegrationTester

    repo = MarketAnalysisRepository(session)
    yield MarketAnalysisService(
        repo=repo,
        correlation_calculator=calculate_correlation_matrix,
        cointegration_tester_factory=CointegrationTester,
    )


# =====================================
# Market Overview Service Dependencies
# =====================================

async def get_market_overview_service(
    session: AsyncSession = Depends(get_db_session),
):
    """MarketOverviewService 인스턴스를 생성한다.

    Session은 FastAPI Depends(get_db_session)을 통해 자동 주입된다.
    """
    from app.infrastructure.database.repositories.market_overview_repository import (
        MarketOverviewRepository,
    )
    from app.application.services.market_overview_service import MarketOverviewService

    repo = MarketOverviewRepository(session)
    yield MarketOverviewService(repo)


async def get_order_repository(
    session: AsyncSession = Depends(get_db_session),
):
    """OrderRepository 인스턴스를 생성한다."""
    from app.infrastructure.database.repositories import OrderRepository

    yield OrderRepository(session)


async def get_order_management_service(
    session: AsyncSession = Depends(get_db_session),
):
    """OrderManagementService 인스턴스를 생성한다."""
    from app.infrastructure.database.repositories import OrderRepository, AccountRepository
    from app.application.services.order_management_service import OrderManagementService

    order_repo = OrderRepository(session)
    account_repo = AccountRepository(session)

    # Broker cancel function - wraps KISAPIClient if available
    broker_cancel_fn = None
    try:
        kis = get_kis_client()
        broker_cancel_fn = kis.cancel_order
    except Exception:
        logger.debug("KIS client unavailable -- broker cancel disabled")

    yield OrderManagementService(order_repo, account_repo, broker_cancel_fn)


async def get_create_order_service(
    session: AsyncSession = Depends(get_db_session),
):
    """CreateOrderService 인스턴스를 생성한다.

    모든 인프라 의존성(시장 시간, 서킷 브레이커, 계좌 조회, 시세 조회,
    PlaceOrderUseCase, WebSocket 브로드캐스트)을 callable / 인스턴스로 주입.
    """
    from app.infrastructure.database.repositories import AccountRepository
    from app.application.services.create_order_service import CreateOrderService
    from app.application.services.market_hours import get_market_hours_service
    from shared.core.resilience.circuit_breaker import get_circuit_breaker
    from app.domain.entities.trading_order import CircuitBreakerCheck
    from app.api.ws_handlers import WebSocketBroadcaster

    # 1. Market hours callable
    mhs = get_market_hours_service()

    def market_hours_check():
        is_allowed, phase, reason = mhs.is_trading_allowed(
            allow_pre_market=False, allow_after_hours=False,
        )
        return is_allowed, phase.value, reason

    # 2. Circuit-breaker callable
    def circuit_breakers():
        results = []
        for name in ("kis_api", "trading_service"):
            cb = get_circuit_breaker(name)
            results.append(CircuitBreakerCheck(
                service_name=name,
                is_open=cb.is_open,
                failure_count=cb.failure_count,
                state=cb.state.value,
            ))
        return results

    # 3. Account repo
    account_repo = AccountRepository(session)

    # 4. Market price fetch
    async def fetch_market_price(symbol: str):
        from app.application.services.trading_service import get_trading_service
        ts = await get_trading_service()
        await ts.connect()
        return await ts.get_market_price_decimal(symbol)

    # 5. PlaceOrderUseCase
    use_case = get_place_order_use_case(session=session)

    # 6. WebSocket broadcast (best-effort)
    async def broadcast(data: dict):
        broadcaster = WebSocketBroadcaster()
        await broadcaster.broadcast_order_update(order_data=data)

    # 7. OrderRepository -- persists Order to DB
    from app.infrastructure.database.repositories import OrderRepository
    order_repo = OrderRepository(session)

    # 8. TransactionalOutbox -- atomic outbox event writes
    from app.infrastructure.database.outbox import TransactionalOutbox
    from shared.core.redis_client import RedisClient

    outbox = None
    try:
        redis_cache = get_redis_cache()
        if redis_cache.client:
            outbox = TransactionalOutbox(RedisClient(redis_cache.client))
    except Exception:
        logger.debug("Redis unavailable -- outbox disabled, order still saved", exc_info=True)

    yield CreateOrderService(
        market_hours_check_fn=market_hours_check,
        circuit_breakers_fn=circuit_breakers,
        account_repo=account_repo,
        fetch_market_price_fn=fetch_market_price,
        place_order_use_case=use_case,
        broadcast_fn=broadcast,
        order_repo=order_repo,
        outbox=outbox,
        session=session,
    )


async def get_validate_order_use_case():
    """ValidateOrderUseCase 인스턴스를 생성한다.

    TradingService(브로커 연결.잔고.포지션.시세)를 callable로 주입하여
    라우터에서 비즈니스 오케스트레이션 로직을 분리한다.
    """
    from app.application.services.trading_service import get_trading_service
    from app.application.services.validate_order_use_case import ValidateOrderUseCase

    trading_service = await get_trading_service()

    async def connect_broker():
        await trading_service.connect()

    async def fetch_balance():
        return await trading_service.get_account_balance_for_validation()

    async def fetch_positions():
        return await trading_service.get_positions_for_validation()

    async def fetch_market_price(symbol: str):
        return await trading_service.get_market_price_decimal(symbol)

    yield ValidateOrderUseCase(
        connect_broker_fn=connect_broker,
        fetch_balance_fn=fetch_balance,
        fetch_positions_fn=fetch_positions,
        fetch_market_price_fn=fetch_market_price,
    )


async def get_rebalancing_service(
    session: AsyncSession = Depends(get_db_session),
):
    """RebalancingService 팩토리를 생성한다.

    라우터에서 직접 인스턴스화하던 것을 DI로 분리.
    user_id 는 라우터가 get_current_user 로 얻어 전달한다.

    Yields:
        Callable[[user_id], RebalancingService]
    """
    from app.application.services.rebalancing import RebalancingService

    def build(user_id) -> RebalancingService:
        return RebalancingService(session, user_id=user_id)

    yield build


async def get_multi_timeframe_service(
    session: AsyncSession = Depends(get_db_session),
):
    """MultiTimeframeService 인스턴스를 생성한다."""
    from app.application.services.multi_timeframe import MultiTimeframeService

    yield MultiTimeframeService(session)


async def get_institutional_flow_service():
    """InstitutionalFlowService 인스턴스를 생성한다."""
    from app.application.services.institutional_flow_service import InstitutionalFlowService

    yield InstitutionalFlowService()


async def get_health_check_service(
    db_session: AsyncSession = Depends(get_db_session),
    redis_cache: RedisCache = Depends(get_redis_cache),
):
    """HealthCheckService 인스턴스를 생성한다."""
    from app.application.services.health_check import HealthCheckService

    yield HealthCheckService(db_session=db_session, redis_cache=redis_cache)


# =====================================
# AI Service Dependencies
# ==================

@lru_cache()
def get_llm_provider(model_override: str | None = None):
    """
    Get LLM provider instance (singleton per model).
    
    Configures OpenAI, Claude, or Gemini based on settings.
    Validates API keys at runtime.
    """
    from shared.clients.llm import OpenAIAdapter, ClaudeAdapter, GeminiAdapter, OpenRouterAdapter
    
    provider = settings.llm_provider.lower()
    model = model_override or _current_llm_model or settings.llm_model
    
    if provider == "openrouter":
        if not settings.openrouter_api_key:
            raise ValueError(
                "OPENROUTER_API_KEY not configured. "
                "Please set OPENROUTER_API_KEY in your .env file. "
                "See .env.example for details."
            )
        return OpenRouterAdapter(
            api_key=settings.openrouter_api_key,
            models=settings.openrouter_models,
            default_max_tokens=settings.llm_max_tokens,
            default_temperature=settings.llm_temperature,
        )
    elif provider == "openai":
        if not settings.openai_api_key:
            raise ValueError(
                "OPENAI_API_KEY not configured. "
                "Please set OPENAI_API_KEY in your .env file. "
                "See .env.example for details."
            )
        return OpenAIAdapter(
            api_key=settings.openai_api_key,
            model=model,
            default_max_tokens=settings.llm_max_tokens,
            default_temperature=settings.llm_temperature
        )
    elif provider == "claude":
        if not settings.claude_api_key:
            raise ValueError(
                "CLAUDE_API_KEY not configured. "
                "Please set CLAUDE_API_KEY in your .env file. "
                "See .env.example for details."
            )
        return ClaudeAdapter(
            api_key=settings.claude_api_key,
            model=model,
            default_max_tokens=settings.llm_max_tokens,
            default_temperature=settings.llm_temperature
        )
    elif provider == "gemini":
        if not settings.gemini_api_key:
            raise ValueError(
                "GEMINI_API_KEY not configured. "
                "Please set GEMINI_API_KEY in your .env file. "
                "See .env.example for details."
            )
        return GeminiAdapter(
            api_key=settings.gemini_api_key,
            model=model,
            default_max_tokens=settings.llm_max_tokens,
            default_temperature=settings.llm_temperature
        )
    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")


def get_ai_service() -> AIService:
    """
    Get AIService instance with crawler API client integration.
    
    Implements microservices architecture per IMPORTANT_PROJECT_GOAL.md:
    - Backend communicates with crawler via REST API
    - No direct database access to crawler's data
    """
    llm_provider = get_llm_provider()
    crawler_client = get_crawler_client()
    redis_cache = get_redis_cache()
    
    return AIService(
        llm_provider=llm_provider,
        crawler_client=crawler_client,
        redis_cache=redis_cache
    )


async def get_daily_briefing_generator(
    session: AsyncSession = Depends(get_db_session),
):
    """Get DailyBriefingGenerator instance with LLM provider."""
    from app.features.llm.briefing import DailyBriefingGenerator

    try:
        llm_provider = get_llm_provider()
    except ValueError:
        llm_provider = None
    return DailyBriefingGenerator(session=session, llm_adapter=llm_provider)


# =====================================
# Account Sync Dependencies (Cycle 17)
# =====================================

async def get_account_sync_service(
    session: AsyncSession = Depends(get_db_session),
):
    """
    Build :class:`AccountSyncService` with full DI.

    * ``IAccountRepository`` / ``IPositionRepository`` via infrastructure repos
    * Balance / positions fetched via callables backed by KIS API
    """
    import asyncio
    from decimal import Decimal
    from app.domain.entities.account_sync_data import ExternalPosition
    from app.application.services.account_sync import AccountSyncService
    from app.infrastructure.database.repositories.account_repository import AccountRepository
    from app.infrastructure.database.repositories.position_repository import PositionRepository
    from shared.clients.kis.functions.domestic_stock_functions import (
        inquire_balance,
    )

    account_repo = AccountRepository(session)
    position_repo = PositionRepository(session)

    env_dv = settings.kis_env_dv or "demo"

    async def fetch_balance() -> Decimal:
        _df1, df2 = await asyncio.to_thread(
            inquire_balance,
            env_dv=env_dv,
            cano=settings.kis_cano,
            acnt_prdt_cd=settings.kis_account_product_code,
            afhr_flpr_yn="N",
            inqr_dvsn="02",
            unpr_dvsn="01",
            fund_sttl_icld_yn="N",
            fncg_amt_auto_rdpt_yn="N",
            prcs_dvsn="01",
        )
        if df2.empty:
            from shared.core.exceptions import TradingPlatformError
            raise TradingPlatformError("KIS API returned empty balance data", "KIS_API_ERROR")
        cash_str = str(df2.iloc[0].get("dnca_tot_amt", "0"))
        return Decimal(cash_str)

    async def fetch_positions() -> list[ExternalPosition]:
        df1, _df2 = await asyncio.to_thread(
            inquire_balance,
            env_dv=env_dv,
            cano=settings.kis_cano,
            acnt_prdt_cd=settings.kis_account_product_code,
            afhr_flpr_yn="N",
            inqr_dvsn="02",
            unpr_dvsn="01",
            fund_sttl_icld_yn="N",
            fncg_amt_auto_rdpt_yn="N",
            prcs_dvsn="01",
            FK100="",
            NK100="",
        )
        if df1.empty:
            return []
        positions: list[ExternalPosition] = []
        for _, row in df1.iterrows():
            symbol = row.get("pdno", "")
            quantity = int(row.get("hldg_qty", 0))
            avg_price = float(row.get("pchs_avg_pric", 0))
            current_price = float(row.get("prpr", 0))
            if quantity > 0:
                positions.append(
                    ExternalPosition(
                        symbol=symbol,
                        quantity=quantity,
                        average_price=Decimal(str(avg_price)),
                        current_price=Decimal(str(current_price)),
                    )
                )
        return positions

    return AccountSyncService(
        account_repo=account_repo,
        position_repo=position_repo,
        fetch_balance_fn=fetch_balance,
        fetch_positions_fn=fetch_positions,
    )


# =====================================
# System Monitoring Dependencies (Cycle 18)
# =====================================

# Singleton alert store -- survives across requests
_global_alert_store: Optional["AlertStore"] = None


def _get_alert_store():
    """Get or create the global AlertStore singleton."""
    global _global_alert_store
    if _global_alert_store is None:
        from app.application.services.system_monitoring_service import AlertStore
        _global_alert_store = AlertStore()
    return _global_alert_store


def get_system_monitoring_service(
    db_session: AsyncSession = Depends(get_db_session),
    redis_cache: RedisCache = Depends(get_redis_cache),
):
    """
    Build :class:`SystemMonitoringService` with callable DI.

    - psutil wrapped in lambdas (cpu, memory, disk)
    - Filesystem log reading via closure
    - DB pool / Redis / TCP stats via closures
    """
    import os
    import psutil
    from pathlib import Path
    from app.domain.entities.system_monitoring import (
        ConnectionPoolStats,
        RedisConnectionStats,
        TcpStats,
    )
    from app.application.services.system_monitoring_service import (
        SystemMonitoringService,
    )

    def cpu_percent_fn() -> float:
        return psutil.cpu_percent(interval=0.1)

    def memory_info_fn():
        mem = psutil.virtual_memory()
        return (mem.percent, float(mem.available))

    def disk_info_fn():
        disk = psutil.disk_usage("/")
        return (disk.percent, float(disk.free))

    def read_log_lines_fn(tail: int = 500):
        log_dir = Path("logs")
        log_files = []
        if log_dir.exists():
            log_files.extend(sorted(log_dir.glob("app*.log"), key=os.path.getmtime, reverse=True))
            log_files.extend(sorted(log_dir.glob("backend*.log"), key=os.path.getmtime, reverse=True))
        if not log_files:
            current_dir = Path(".")
            log_files.extend(sorted(current_dir.glob("*.log"), key=os.path.getmtime, reverse=True))
        if not log_files:
            return (None, [])
        log_file = log_files[0]
        # Tail-only read: seek from end to avoid loading entire file into memory
        import collections
        lines: list[str] = []
        try:
            with open(log_file, "rb") as f:
                f.seek(0, 2)  # seek to end
                size = f.tell()
                # Read last 512KB at most
                read_size = min(size, 512 * 1024)
                f.seek(size - read_size)
                raw = f.read(read_size)
                lines = raw.decode("utf-8", errors="ignore").splitlines(keepends=True)
                lines = lines[-tail:]  # keep only last N lines
        except Exception:
            lines = []
        return (str(log_file.name), lines)

    async def db_pool_stats_fn() -> ConnectionPoolStats:
        try:
            pool = db_session.bind.pool if hasattr(db_session, "bind") and db_session.bind else None
            if pool is not None:
                return ConnectionPoolStats(
                    status="connected",
                    pool_size=pool.size(),
                    checked_in=pool.checkedin(),
                    checked_out=pool.checkedout(),
                    overflow=pool.overflow(),
                )
            return ConnectionPoolStats(status="connected", note="Pool stats unavailable")
        except Exception as e:
            return ConnectionPoolStats(status="error", error=str(e))

    async def redis_stats_fn() -> RedisConnectionStats:
        try:
            if redis_cache and hasattr(redis_cache, "client") and redis_cache.client:
                info = await redis_cache.client.info("clients")
                return RedisConnectionStats(
                    status="connected",
                    connected_clients=info.get("connected_clients", 0),
                    blocked_clients=info.get("blocked_clients", 0),
                )
            return RedisConnectionStats(status="not_configured")
        except Exception as e:
            return RedisConnectionStats(status="error", error=str(e))

    def tcp_stats_fn() -> TcpStats:
        try:
            net = psutil.net_connections(kind="tcp")
            return TcpStats(
                tcp_established=sum(1 for c in net if c.status == "ESTABLISHED"),
                tcp_listen=sum(1 for c in net if c.status == "LISTEN"),
            )
        except Exception:
            return TcpStats(note="Unable to query system connections")

    return SystemMonitoringService(
        cpu_percent_fn=cpu_percent_fn,
        memory_info_fn=memory_info_fn,
        disk_info_fn=disk_info_fn,
        read_log_lines_fn=read_log_lines_fn,
        db_pool_stats_fn=db_pool_stats_fn,
        redis_stats_fn=redis_stats_fn,
        tcp_stats_fn=tcp_stats_fn,
        alert_store=_get_alert_store(),
    )


# =====================================
# Bot Control Service
# =====================================

def get_bot_control_service(
    redis_cache: RedisCache = Depends(get_redis_cache),
):
    """
    Build :class:`BotControlService` with callable DI.

    - Redis cache access wrapped in async closures
    - HTTP proxy calls wrapped in async closures (httpx)
    - Bot service URL read from settings once at factory time
    """
    from app.application.services.bot_control_service import BotControlService
    from app.domain.entities.bot_control import REDIS_MODE_KEY

    import os
    bot_url = os.environ.get("BOT_SERVICE_URL", getattr(settings, "bot_service_url", "http://trading-bot:8001"))

    async def get_cache_fn(key: str):
        return await redis_cache.get(key)

    async def set_cache_fn(key: str, value: str):
        await redis_cache.set(key, value, ttl=None)

    async def http_post_fn(url: str, body=None):
        try:
            import httpx
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(url, json=body)
                if response.status_code == 200:
                    return response.json()
                logger.warning(f"Bot service returned status {response.status_code} for POST {url}")
                return None
        except ImportError:
            logger.warning("httpx not installed, cannot proxy to bot service")
            return None
        except Exception as exc:
            logger.warning(f"Failed to reach bot service: {exc}")
            return None

    async def http_get_fn(url: str):
        try:
            import httpx
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(url)
                if response.status_code == 200:
                    return response.json()
            return None
        except ImportError:
            return None
        except Exception:
            return None

    return BotControlService(
        get_cache_fn=get_cache_fn,
        set_cache_fn=set_cache_fn,
        http_post_fn=http_post_fn,
        http_get_fn=http_get_fn,
        bot_service_url=bot_url,
        mode_key=REDIS_MODE_KEY,
    )


# =====================================
# AI Analysis (Sentiment History Store)
# =====================================

_global_sentiment_store: Optional["SentimentHistoryStore"] = None


def _get_sentiment_store():
    """Singleton accessor for the sentiment history store."""
    global _global_sentiment_store
    if _global_sentiment_store is None:
        from app.application.services.ai_analysis_service import (
            SentimentHistoryStore,
        )
        _global_sentiment_store = SentimentHistoryStore()
    return _global_sentiment_store


def get_sentiment_store():
    """FastAPI dependency that returns the sentiment history store."""
    return _get_sentiment_store()


# =====================================
# WebSocket Connection (Subscription Registry)
# =====================================

_global_subscription_registry: Optional["SubscriptionRegistry"] = None


def _get_subscription_registry():
    """Singleton accessor for the WebSocket subscription registry."""
    global _global_subscription_registry
    if _global_subscription_registry is None:
        from app.application.services.ws_connection_service import (
            SubscriptionRegistry,
        )
        _global_subscription_registry = SubscriptionRegistry()
    return _global_subscription_registry


def get_subscription_registry():
    """FastAPI dependency that returns the subscription registry."""
    return _get_subscription_registry()


# =====================================
# Macro Data Service
# =====================================

async def get_macro_data_service(
    db_session: AsyncSession = Depends(get_db_session),
):
    """FastAPI dependency that creates a MacroDataService per request."""
    from sqlalchemy import select, desc
    from shared.database.models import MarketDataModel
    from app.application.services.macro_data_service import MacroDataService

    async def _get_latest_price(symbol: str):
        try:
            # Try stocks table first (fast: small table, indexed by symbol)
            from shared.database.models import StockModel
            result = await db_session.execute(
                select(StockModel.current_price)
                .where(StockModel.symbol == symbol)
                .limit(1)
            )
            row = result.scalar_one_or_none()
            if row is not None:
                return float(row)

            # Fallback: query market_data (OHLCV candles) -- can be slow
            result2 = await db_session.execute(
                select(MarketDataModel.close)
                .where(MarketDataModel.symbol == symbol)
                .order_by(desc(MarketDataModel.timestamp))
                .limit(1)
            )
            row2 = result2.scalar_one_or_none()
            return float(row2) if row2 is not None else None
        except Exception:
            return None

    return MacroDataService(get_latest_price_fn=_get_latest_price)


# =====================================
# Volatility Analysis
# =====================================

async def get_volatility_analysis_service(
    db_session: AsyncSession = Depends(get_db_session),
):
    """FastAPI dependency that creates a VolatilityAnalysisService per request."""
    from sqlalchemy import select, and_, desc
    from datetime import datetime, timezone, timedelta
    from shared.database.models import MarketDataModel, StockModel
    from app.application.services.volatility_analysis_service import (
        VolatilityAnalysisService,
    )
    from app.domain.entities.volatility_analysis import DATE_BUFFER_DAYS

    async def _check_stock_exists(symbol: str) -> bool:
        try:
            stmt = select(StockModel.id).where(StockModel.symbol == symbol).limit(1)
            result = await db_session.execute(stmt)
            return result.scalar_one_or_none() is not None
        except Exception:
            return False

    async def _fetch_prices(symbol: str, period_days: int):
        end_date = datetime.now(KST).replace(tzinfo=None)
        start_date = end_date - timedelta(days=period_days + DATE_BUFFER_DAYS)
        stmt = (
            select(MarketDataModel.close)
            .where(
                and_(
                    MarketDataModel.symbol == symbol,
                    MarketDataModel.timeframe == "1d",
                    MarketDataModel.timestamp >= start_date,
                    MarketDataModel.timestamp <= end_date,
                )
            )
            .order_by(MarketDataModel.timestamp)
        )
        result = await db_session.execute(stmt)
        return [float(row[0]) for row in result.all()]

    async def _fetch_tradable_symbols(limit: int):
        stmt = (
            select(StockModel.symbol)
            .where(
                and_(
                    StockModel.is_tradable == True,
                    StockModel.current_price.isnot(None),
                )
            )
            .limit(limit)
        )
        result = await db_session.execute(stmt)
        return [row[0] for row in result.all()]

    return VolatilityAnalysisService(
        fetch_prices_fn=_fetch_prices,
        check_stock_exists_fn=_check_stock_exists,
        fetch_tradable_symbols_fn=_fetch_tradable_symbols,
    )


# =====================================
# Sector Rotation
# =====================================

async def get_sector_rotation_service(
    db_session: AsyncSession = Depends(get_db_session),
):
    """FastAPI dependency that creates a SectorRotationService per request."""
    from sqlalchemy import select, and_
    from decimal import Decimal
    from shared.database.models import StockModel
    from app.application.services.sector_rotation_service import (
        SectorRotationService,
    )

    async def _fetch_tradable_stocks():
        stmt = select(StockModel).where(
            and_(
                StockModel.is_tradable == True,
                StockModel.current_price.isnot(None),
                StockModel.previous_close.isnot(None),
                StockModel.previous_close > 0,
            )
        )
        result = await db_session.execute(stmt)
        stocks = result.scalars().all()
        return [
            {
                "symbol": s.symbol,
                "name": s.name,
                "current_price": float(s.current_price),
                "previous_close": float(s.previous_close),
                "volume": s.volume or 0,
                "market_cap": s.market_cap if s.market_cap is not None else Decimal("0"),
            }
            for s in stocks
        ]

    return SectorRotationService(fetch_tradable_stocks_fn=_fetch_tradable_stocks)


# =====================================
# Yield Curve Analysis
# =====================================

async def get_yield_curve_analysis_service(
    db_session: AsyncSession = Depends(get_db_session),
):
    """FastAPI dependency that creates a YieldCurveAnalysisService per request."""
    from sqlalchemy import desc, func, select, and_
    from shared.database.models import YieldCurveModel
    from app.application.services.yield_curve_analysis_service import (
        YieldCurveAnalysisService,
    )
    from app.domain.entities.yield_curve_analysis import format_date

    async def _fetch_latest_date():
        stmt = select(func.max(YieldCurveModel.date))
        result = await db_session.execute(stmt)
        return result.scalar_one_or_none()

    async def _fetch_curve_data(as_of_date):
        stmt = (
            select(YieldCurveModel)
            .where(YieldCurveModel.date == as_of_date)
            .order_by(desc(YieldCurveModel.date))
        )
        result = await db_session.execute(stmt)
        row = result.scalars().first()
        if row is None:
            return None
        return {
            "date": row.date,
            "1M": row.tenor_1m,
            "3M": row.tenor_3m,
            "6M": row.tenor_6m,
            "1Y": row.tenor_1y,
            "2Y": row.tenor_2y,
            "3Y": row.tenor_3y,
            "5Y": row.tenor_5y,
            "10Y": row.tenor_10y,
            "20Y": row.tenor_20y,
            "30Y": row.tenor_30y,
        }

    async def _fetch_prev_curve_data(as_of_date):
        """Fetch the most recent row strictly before *as_of_date*."""
        stmt = (
            select(YieldCurveModel)
            .where(YieldCurveModel.date < as_of_date)
            .order_by(desc(YieldCurveModel.date))
            .limit(1)
        )
        result = await db_session.execute(stmt)
        row = result.scalars().first()
        if row is None:
            return None
        return {
            "1M": row.tenor_1m,
            "3M": row.tenor_3m,
            "6M": row.tenor_6m,
            "1Y": row.tenor_1y,
            "2Y": row.tenor_2y,
            "3Y": row.tenor_3y,
            "5Y": row.tenor_5y,
            "10Y": row.tenor_10y,
            "20Y": row.tenor_20y,
            "30Y": row.tenor_30y,
        }

    async def _fetch_historical_data(start_date, end_date):
        stmt = (
            select(YieldCurveModel)
            .where(
                and_(
                    YieldCurveModel.date >= start_date,
                    YieldCurveModel.date <= end_date,
                )
            )
            .order_by(YieldCurveModel.date)
        )
        result = await db_session.execute(stmt)
        rows = result.scalars().all()
        return [
            {
                "tenor_10y": r.tenor_10y,
                "tenor_2y": r.tenor_2y,
                "date": format_date(r.date),
            }
            for r in rows
        ]

    return YieldCurveAnalysisService(
        fetch_latest_date_fn=_fetch_latest_date,
        fetch_curve_data_fn=_fetch_curve_data,
        fetch_prev_curve_data_fn=_fetch_prev_curve_data,
        fetch_historical_data_fn=_fetch_historical_data,
    )


# =====================================
# Circuit Breaker Management
# =====================================

_global_circuit_breaker_event_log: Optional["CircuitBreakerEventLog"] = None


def _get_circuit_breaker_event_log():
    """Lazy singleton for the circuit breaker event log."""
    global _global_circuit_breaker_event_log
    if _global_circuit_breaker_event_log is None:
        from app.application.services.circuit_breaker_mgmt_service import (
            CircuitBreakerEventLog,
        )
        _global_circuit_breaker_event_log = CircuitBreakerEventLog()
    return _global_circuit_breaker_event_log


def get_circuit_breaker_event_log():
    """FastAPI dependency that returns the event log singleton."""
    return _get_circuit_breaker_event_log()


def get_circuit_breaker_mgmt_service():
    """FastAPI dependency that creates a CircuitBreakerMgmtService."""
    from shared.core.resilience.circuit_breaker import (
        get_circuit_breaker,
        get_all_circuit_breaker_stats,
        reset_all_circuit_breakers,
    )
    from app.application.services.circuit_breaker_mgmt_service import (
        CircuitBreakerMgmtService,
    )
    return CircuitBreakerMgmtService(
        get_breaker_fn=get_circuit_breaker,
        get_all_stats_fn=get_all_circuit_breaker_stats,
        reset_all_fn=reset_all_circuit_breakers,
        event_log=_get_circuit_breaker_event_log(),
    )


# =====================================
# Lifespan Management
# =====================================

class DependencyManager:
    """
    Manages lifecycle of dependencies with proper resource management.
    
    Responsibilities:
    - Initialize external service connections (Redis, Database, KIS API)
    - Graceful shutdown with connection cleanup
    - Error handling and logging
    """
    
    def __init__(self) -> None:
        self._redis_cache: Optional[RedisCache] = None
        self._kis_client: Optional[KISAPIClient] = None
        self._crawler_client: Optional[CrawlerAPIClient] = None
        self._db_engine: Optional[AsyncEngine] = None
    
    async def startup(self) -> None:
        """Initialize all dependencies on startup"""
        logger.info("Initializing dependencies...")
        
        try:
            # Initialize database engine
            self._db_engine = get_engine()
            logger.info("Database engine initialized")
            
            # Initialize Redis cache
            self._redis_cache = get_redis_cache()
            await self._redis_cache.connect()
            logger.info("Redis cache connected")
            
            # Initialize KIS client (auth happens on first request)
            self._kis_client = get_kis_client()
            logger.info("KIS API client initialized")
            
            # Initialize Crawler client
            self._crawler_client = get_crawler_client()
            logger.info("Crawler API client initialized")
            
            logger.info("All dependencies initialized successfully")
        except Exception as e:
            logger.error("Failed to initialize dependencies", error=str(e), exc_info=True)
            # Attempt cleanup of partial initialization
            await self.shutdown()
            raise
    
    async def shutdown(self) -> None:
        """Clean up all dependencies on shutdown"""
        logger.info("Shutting down dependencies...")
        
        errors = []
        
        # Close Redis connections
        if self._redis_cache:
            try:
                await self._redis_cache.close()
                logger.info("Redis cache disconnected")
            except Exception as e:
                logger.error("Error disconnecting Redis", error=str(e))
                errors.append(("Redis", e))
        
        # Close Crawler client
        if self._crawler_client:
            try:
                await self._crawler_client.close()
                logger.info("Crawler client closed")
            except Exception as e:
                logger.error("Error closing Crawler client", error=str(e))
                errors.append(("Crawler", e))
        
        # Close database connections
        if self._db_engine:
            try:
                await self._db_engine.dispose()
                logger.info("Database engine disposed")
            except Exception as e:
                logger.error("Error disposing database engine", error=str(e))
                errors.append(("Database", e))
        
        if errors:
            logger.warning(
                "Shutdown completed with errors",
                error_count=len(errors),
                errors=[f"{service}: {str(err)}" for service, err in errors]
            )
        else:
            logger.info("All dependencies shut down successfully")
    
    @property
    def kis_client(self) -> Optional[KISAPIClient]:
        """Access managed KIS API client instance"""
        return self._kis_client
    
    @property
    def redis_cache(self) -> Optional[RedisCache]:
        """Access managed Redis cache instance"""
        return self._redis_cache
    
    @property
    def crawler_client(self) -> Optional[CrawlerAPIClient]:
        """Access managed Crawler API client instance"""
        return self._crawler_client
    
    @property
    def db_engine(self) -> Optional[AsyncEngine]:
        """Access managed database engine instance"""
        return self._db_engine


# Global dependency manager instance
dependency_manager = DependencyManager()
