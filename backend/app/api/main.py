"""
FastAPI Application Entry Point
Main application with middleware, routers, and lifecycle management
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime, timezone
from sqlalchemy import text

from shared.core.config import settings
from shared.core.logger import get_logger
from app.lifecycle import BackendLifecycle
from app.core.errors import register_error_handlers
from app.core.json import ORJSONResponse
from app.api.routers import trading, market_data, ai, auth, websocket, stocks, market, strategies, account, system, circuit_breaker, admin, calculator, export, reports, portfolio, bot, users, watchlist, price_alerts, notes, search, dashboard, kis, ls, prediction, alerts, log_search
from app.api.routers import kis_domestic_extra, kis_bond_full, kis_futures_full, kis_overseas_full, kis_elw_full, kis_etf_full
from app.api.schemas import HealthCheckResponse
from app.infrastructure.middleware import (
    RateLimitMiddleware,
    RequestResponseLoggingMiddleware,
    CompressionMiddleware,
    AdminAuthMiddleware,
    ElasticAPMMiddleware,
)

logger = get_logger(__name__)

# API Version Prefix Constant
API_V1_PREFIX = "/api/v1"


# =====================================
# Lifespan Management
# =====================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application lifecycle with centralized lifecycle manager
    
    Startup:
    - Initialize database connections
    - Initialize Redis Pub/Sub
    - Start KIS WebSocket Bridge
    - Initialize dependency injection container
    
    Shutdown:
    - Stop KIS WebSocket Bridge (active connections)
    - Close Redis Pub/Sub (graceful disconnect)
    - Rollback incomplete database transactions
    - Close database connection pool
    - Cleanup dependencies
    
    See: app.lifecycle.BackendLifecycle for implementation details
    """
    # Use centralized lifecycle manager
    lifecycle = BackendLifecycle()
    
    # Startup
    logger.info("Starting application...")
    try:
        await lifecycle.startup()
        logger.info("Application started successfully")
        yield
    finally:
        # Shutdown
        logger.info("Shutting down application...")
        await lifecycle.shutdown()
        logger.info("Application shut down successfully")


# =====================================
# FastAPI Application
# =====================================

app = FastAPI(
    title="KIS Trading Platform API",
    description="High-Frequency Trading Platform with Clean Architecture",
    version="3.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
    default_response_class=ORJSONResponse  # 10x faster JSON serialization
)


# =====================================
# Middleware Configuration
# =====================================
# NOTE: In FastAPI/Starlette, middleware is executed in REVERSE order of addition.
#       Last added = outermost = first to execute.
#       CORS MUST be outermost so that ALL responses (including 429, 403, etc.)
#       include proper CORS headers to avoid browser CORS errors.

# Admin authentication (innermost -- only affects admin endpoints)
app.add_middleware(AdminAuthMiddleware)

# Elastic APM distributed tracing (opt-in via ELASTIC_APM_ENABLED=true)
import os
if os.getenv("ELASTIC_APM_ENABLED", "false").lower() == "true":
    app.add_middleware(ElasticAPMMiddleware)
    logger.info("Elastic APM middleware enabled")

# N+1 Query Detection (Development Only)
if settings.environment == "development":
    from app.infrastructure.database.profiler import QueryProfilerMiddleware
    
    app.add_middleware(
        QueryProfilerMiddleware,
        threshold=10  # Warn if > 10 queries per request
    )
    logger.info("QueryProfiler middleware enabled (development mode)")

# Request/Response Logging with Elasticsearch integration
app.add_middleware(RequestResponseLoggingMiddleware, enable_body_logging=True)

# Advanced Rate Limiting (User ID & API Key based)
app.add_middleware(RateLimitMiddleware)

# Advanced Compression (Brotli + Gzip) for large responses
app.add_middleware(
    CompressionMiddleware,
    minimum_size=1000,  # Compress responses > 1KB
    gzip_level=6,  # Balanced compression
    brotli_quality=4,  # Fast Brotli compression
    brotli_enabled=True
)

# CORS Middleware -- MUST be added LAST so it wraps all other middleware.
# This ensures CORS headers are present on ALL responses (including error responses
# from rate limiter, admin auth, etc.) preventing browser CORS errors.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Accept",
        "X-Request-ID",
        "X-Idempotency-Key",
    ],
)


# =====================================
# Error Handlers (Centralized)
# =====================================

# Register all error handlers from app.core.errors
register_error_handlers(app)


# =====================================
# Health Check Endpoint
# =====================================

@app.get(
    "/health",
    response_model=HealthCheckResponse,
    tags=["Health"],
    summary="Health check",
    description="Lightweight health check for Docker/load balancer liveness probes. Returns basic status without creating new external connections."
)
async def health_check():
    """
    Lightweight health check -- only checks DB and Redis connectivity.
    
    Does NOT create new Elasticsearch or KIS API connections on every call.
    This prevents event loop saturation on single-worker uvicorn.
    
    For detailed health with all components, use GET /api/v1/system/detailed-health
    """
    from app.api.dependencies import get_redis_cache
    from shared.database.session import get_engine

    services: dict = {}
    overall_status = "healthy"

    # Quick Redis ping (reuses existing connection)
    try:
        redis_cache = get_redis_cache()
        if redis_cache:
            await redis_cache.get("health_ping")  # fast no-op read
            services["redis"] = "healthy"
        else:
            services["redis"] = "degraded"
    except Exception:
        services["redis"] = "unhealthy"
        overall_status = "degraded"

    # Quick DB check (raw connection from pool -- no session overhead)
    try:
        engine = get_engine()
        async with engine.connect() as conn:
            from sqlalchemy import text
            await conn.execute(text("SELECT 1"))
            services["database"] = "healthy"
    except Exception:
        services["database"] = "unhealthy"
        overall_status = "degraded"

    return HealthCheckResponse(
        status=overall_status,
        services=services,
    )


# =====================================
# Router Registration
# =====================================

# WebSocket endpoints
app.include_router(websocket.router, prefix=API_V1_PREFIX)

# Authentication (must be first for proper token endpoint)
app.include_router(auth.router, prefix=API_V1_PREFIX)
app.include_router(admin.router, prefix=API_V1_PREFIX)  # Admin control endpoints (protected)

# Business logic routers
app.include_router(system.router, prefix=API_V1_PREFIX)  # System health endpoints
app.include_router(circuit_breaker.router, prefix=API_V1_PREFIX)  # Circuit breaker management
app.include_router(stocks.router, prefix=API_V1_PREFIX)  # Stock data endpoints
app.include_router(market.router, prefix=API_V1_PREFIX)  # Market overview endpoints
app.include_router(strategies.router, prefix=API_V1_PREFIX)  # Strategy management endpoints
app.include_router(account.router, prefix=API_V1_PREFIX)  # Account management endpoints
app.include_router(calculator.router, prefix=API_V1_PREFIX)  # Tax and fee calculator endpoints
app.include_router(trading.router, prefix=API_V1_PREFIX)  # Trading operations endpoints
app.include_router(market_data.router, prefix=API_V1_PREFIX)  # Market data endpoints
app.include_router(ai.router, prefix=API_V1_PREFIX)  # AI/LLM intelligence endpoints
app.include_router(prediction.router, prefix=API_V1_PREFIX)  # AI prediction & ensemble scoring endpoints
app.include_router(export.router, prefix=API_V1_PREFIX)  # Data export endpoints
app.include_router(reports.router, prefix=API_V1_PREFIX)  # Reports (P&L, fees, export)
app.include_router(portfolio.router, prefix=API_V1_PREFIX)  # Portfolio summary endpoints
app.include_router(bot.router, prefix=API_V1_PREFIX)  # Bot control proxy endpoints
app.include_router(users.router, prefix=API_V1_PREFIX)  # User profile & preferences
app.include_router(watchlist.router, prefix=API_V1_PREFIX)  # Watchlist CRUD endpoints
app.include_router(price_alerts.router, prefix=API_V1_PREFIX)  # Price alert CRUD endpoints
app.include_router(notes.router, prefix=API_V1_PREFIX)  # Trading journal & notes CRUD
app.include_router(search.router, prefix=API_V1_PREFIX)  # ES NLP news search
app.include_router(alerts.router, prefix=API_V1_PREFIX)  # Anomaly detection alerts
app.include_router(log_search.router, prefix=API_V1_PREFIX)  # Log search (ELK)
app.include_router(dashboard.router, prefix=API_V1_PREFIX)  # Dashboard BFF aggregation
app.include_router(kis.router, prefix=API_V1_PREFIX)  # KIS OpenAPI direct data endpoints
app.include_router(kis_domestic_extra.router, prefix=API_V1_PREFIX)  # KIS domestic stock extra endpoints
app.include_router(kis_bond_full.router, prefix=API_V1_PREFIX)  # KIS bond full endpoints
app.include_router(kis_futures_full.router, prefix=API_V1_PREFIX)  # KIS futures/options full endpoints
app.include_router(kis_overseas_full.router, prefix=API_V1_PREFIX)  # KIS overseas stock & futures endpoints
app.include_router(kis_elw_full.router, prefix=API_V1_PREFIX)  # KIS ELW full endpoints
app.include_router(kis_etf_full.router, prefix=API_V1_PREFIX)  # KIS ETF/ETN full endpoints
app.include_router(ls.router, prefix=API_V1_PREFIX)  # LS Securities OpenAPI endpoints


# =====================================
# Root Endpoint
# =====================================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information"""
    return {
        "name": "KIS Trading Platform API",
        "version": "3.1.0",
        "status": "running",
        "docs": "/docs",
        "health": "/health"
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        log_level="info",
        access_log=False,
    )
