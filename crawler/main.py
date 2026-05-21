#!/usr/bin/env python3
"""
Data Crawler Entry Point - FastAPI Service
============================================

Crawler 서비스의 진입점 (IMPORTANT_PROJECT_GOAL.md 구조 준수)

Provides:
- REST API for news data access
- Background crawler scheduler (future)

Usage:
    python crawler/main.py
    or
    uvicorn crawler.main:app --host 0.0.0.0 --port 8002
"""
import asyncio
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, status, Request
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from shared.core.config import settings
from shared.core.logger import get_logger, setup_logging
from shared.core.timezone import KST

# Setup logging with automatic error file logging
setup_logging(
    log_level=settings.log_level,
    log_format=settings.log_format,
    log_file=settings.log_file,
    environment=settings.environment,
    service_name="crawler",
    error_log_dir="/app/logs",
)

from crawler.app.api.news import router as news_router

logger = get_logger(__name__)


# =====================================
# Lifespan Management
# =====================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage application lifecycle with graceful shutdown
    
    Startup:
    - Initialize crawler scheduler
    - Verify external service connectivity
    - Start background tasks
    
    Shutdown (Graceful):
    - Stop scheduler (no new tasks)
    - Wait for running tasks to complete (max 30s)
    - Close all connections
    - Flush logs
    """
    # Startup
    logger.info("🚀 Crawler API service starting up...")
    
    # Initialize crawler scheduler
    from crawler.app.scheduler import CrawlerScheduler, TaskPriority
    from crawler.app.collectors.news_aggregator import NewsAggregator
    
    app.state.scheduler = CrawlerScheduler()
    
    # Create NewsAggregator callback
    async def run_news_aggregation():
        """Callback to run news aggregation"""
        try:
            async with NewsAggregator() as aggregator:
                stats = await aggregator.run_aggregation()
                logger.info("News aggregation completed", **stats)
        except Exception as e:
            logger.error(f"News aggregation failed: {e}", exc_info=True)
    
    # Add market-wide news aggregator (HIGH PRIORITY)
    # Adaptive: 1min (high activity) to 10min (low activity)
    app.state.scheduler.add_task(
        task_id="market_news_aggregator",
        task_type="news",
        interval_seconds=180,  # Initial: 3 minutes
        callback=run_news_aggregation,
        priority=TaskPriority.HIGH,
        adaptive_enabled=True,
        min_interval=60,  # 1 minute during high volatility
        max_interval=600,  # 10 minutes during quiet periods
        market_hours_only=False  # Run 24/7 (breaking news can occur anytime)
    )
    logger.info("Added market-wide news aggregator with adaptive scheduling")
    
    # Add DART disclosure + financial statement crawler
    # Fetches all tradable stock disclosures and financial reports from DART API
    from crawler.app.collectors.dart import DartCrawler
    from shared.database.sync_session import get_sync_connection

    async def run_dart_crawl():
        """Callback: crawl DART for all tradable stocks."""
        try:
            # Get all tradable symbols from DB
            with get_sync_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT symbol FROM stocks WHERE stock_type != 'INDEX' AND is_tradable = true AND symbol ~ '^[0-9]{6}$'"
                )
                stock_codes = [row[0] for row in cursor.fetchall()]

            if not stock_codes:
                logger.warning("No tradable stocks for DART crawl")
                return

            async with DartCrawler() as crawler:
                result = await crawler.crawl(stock_codes=stock_codes)
                logger.info(
                    "DART crawl: %d reports fetched, %d stored for %d stocks",
                    result.get("report_count", 0),
                    result.get("stored_count", 0),
                    result.get("stock_count", 0),
                )
        except Exception as e:
            logger.error("DART crawl failed: %s", e, exc_info=True)

    app.state.scheduler.add_task(
        task_id="dart_crawler",
        task_type="financial",
        interval_seconds=3600,  # Every hour
        callback=run_dart_crawl,
        priority=TaskPriority.NORMAL,
    )

    # --- Stock Price Sync ---
    # Updates the `stocks` DB table with live KIS API prices so backend
    # endpoints (/stocks/{symbol}/quote, gainers/losers, etc.) return fresh data.
    from crawler.app.collectors.stock_price_sync import sync_stock_prices

    async def run_stock_price_sync():
        """Async wrapper for stock price sync (now uses PriceProvider fallback)."""
        try:
            updated, errors = await sync_stock_prices()
            logger.info(
                "Stock price sync done: %d updated, %d errors",
                updated, errors,
            )
        except Exception as e:
            logger.error("Stock price sync failed: %s", e, exc_info=True)

    app.state.scheduler.add_task(
        task_id="stock_price_sync",
        task_type="financial",
        interval_seconds=60,  # Every minute during market hours
        callback=run_stock_price_sync,
        priority=TaskPriority.HIGH,
        adaptive_enabled=False,
        market_hours_only=False,  # Update closing prices even after hours
    )
    logger.info("Added stock price sync task (1-minute interval)")

    # --- Index Price Sync (KOSPI / KOSDAQ) ---
    # KOSPI (KS11) and KOSDAQ (KQ11) are INDEX type in the DB and excluded
    # from the regular stock price sync. This dedicated task keeps them
    # up to date via yfinance (primary) + Naver Finance (fallback).
    from crawler.app.collectors.stock_price_sync import sync_index_prices

    async def run_index_price_sync():
        """Async wrapper for KOSPI/KOSDAQ index price sync."""
        try:
            updated, errors = await sync_index_prices()
            logger.info(
                "Index price sync done: %d updated, %d errors",
                updated, errors,
            )
        except Exception as e:
            logger.error("Index price sync failed: %s", e, exc_info=True)

    app.state.scheduler.add_task(
        task_id="index_price_sync",
        task_type="financial",
        interval_seconds=120,  # Every 2 minutes
        callback=run_index_price_sync,
        priority=TaskPriority.HIGH,
        adaptive_enabled=False,
        market_hours_only=False,  # Always run -- show latest close even after hours
    )
    logger.info("Added index price sync task (KOSPI/KOSDAQ, 2-minute interval)")

    # --- OHLCV Daily Candle Sync ---
    # Populates the `market_data` table with daily OHLCV candles so that
    # backend technical-indicator endpoints (SMA-5/20/60) and 52-week
    # high/low can compute from real data instead of returning NULL.
    from crawler.app.collectors.ohlcv_sync import sync_ohlcv_candles

    async def run_ohlcv_sync():
        """Async wrapper for sync KIS OHLCV candle updater."""
        import asyncio
        try:
            upserted, errors = await asyncio.to_thread(sync_ohlcv_candles)
            logger.info(
                "OHLCV candle sync done: %d upserted, %d errors",
                upserted, errors,
            )
        except Exception as e:
            logger.error("OHLCV candle sync failed: %s", e, exc_info=True)

    app.state.scheduler.add_task(
        task_id="ohlcv_candle_sync",
        task_type="financial",
        interval_seconds=3600,  # Every hour (mainly seeds on startup + refreshes daily)
        callback=run_ohlcv_sync,
        priority=TaskPriority.NORMAL,
        adaptive_enabled=False,
        market_hours_only=False,  # Run anytime to seed historical data on startup
    )
    logger.info("Added OHLCV candle sync task (hourly, runs anytime)")

    # --- KIS Balance Snapshot ---
    # Records KIS account balance to balance_history table periodically,
    # providing data for the dashboard equity curve chart (자산 추이).
    from crawler.app.collectors.balance_snapshot import record_balance_snapshot

    async def run_balance_snapshot():
        """Record KIS account balance snapshot."""
        try:
            ok = await record_balance_snapshot()
            if not ok:
                logger.warning("Balance snapshot skipped (no data or auth failure)")
        except Exception as e:
            logger.error("Balance snapshot failed: %s", e, exc_info=True)

    app.state.scheduler.add_task(
        task_id="balance_snapshot",
        task_type="financial",
        interval_seconds=21600,  # Every 6 hours
        callback=run_balance_snapshot,
        priority=TaskPriority.LOW,
        adaptive_enabled=False,
        market_hours_only=False,
    )
    logger.info("Added KIS balance snapshot task (6-hour interval)")

    # --- KIS Market Ranking / Investor / Program Data Sync ---
    # Periodically fetches ranking, investor trend, program trading data
    # from KIS OpenAPI so dashboard/market/AI services have fresh data.
    from crawler.app.collectors.kis_market_data_sync import KISMarketDataCollector

    _kis_market_cache: Dict[str, Any] = {}

    async def run_kis_ranking_sync():
        """Collect KIS ranking data and cache in Redis for backend consumption."""
        try:
            rankings = await KISMarketDataCollector.collect_all_rankings()
            count = sum(len(v) for v in rankings.values() if isinstance(v, list))
            _kis_market_cache["rankings"] = rankings
            # Store in Redis for cross-service access
            try:
                from shared.core.redis_client import get_redis
                import orjson
                redis = await get_redis()
                await redis.set(
                    "kis:market:rankings",
                    orjson.dumps(rankings),
                    ex=300,  # 5min TTL
                )
            except Exception:
                pass  # Redis unavailable — in-memory cache still works
            logger.info("KIS ranking sync done: %d total records", count)
        except Exception as e:
            logger.error("KIS ranking sync failed: %s", e, exc_info=True)

    async def run_kis_investor_sync():
        """Collect KIS investor/program trading data and cache in Redis."""
        try:
            investor_data = await KISMarketDataCollector.collect_investor_data()
            count = sum(len(v) for v in investor_data.values() if isinstance(v, list))
            _kis_market_cache["investor"] = investor_data
            try:
                from shared.core.redis_client import get_redis
                import orjson
                redis = await get_redis()
                await redis.set(
                    "kis:market:investor",
                    orjson.dumps(investor_data),
                    ex=300,
                )
            except Exception:
                pass
            logger.info("KIS investor sync done: %d total records", count)
        except Exception as e:
            logger.error("KIS investor sync failed: %s", e, exc_info=True)

    async def run_kis_market_info_sync():
        """Collect KIS index prices and market info, cache in Redis."""
        try:
            market_info = await KISMarketDataCollector.collect_market_info()
            _kis_market_cache["market_info"] = market_info
            try:
                from shared.core.redis_client import get_redis
                import orjson
                redis = await get_redis()
                await redis.set(
                    "kis:market:info",
                    orjson.dumps(market_info),
                    ex=120,  # 2min TTL (index refreshes fast)
                )
            except Exception:
                pass
            logger.info(
                "KIS market info sync done: KOSPI=%s, KOSDAQ=%s",
                "ok" if market_info.get("kospi") else "fail",
                "ok" if market_info.get("kosdaq") else "fail",
            )
        except Exception as e:
            logger.error("KIS market info sync failed: %s", e, exc_info=True)

    app.state.scheduler.add_task(
        task_id="kis_ranking_sync",
        task_type="financial",
        interval_seconds=180,  # Every 3 minutes
        callback=run_kis_ranking_sync,
        priority=TaskPriority.HIGH,
        adaptive_enabled=True,
        min_interval=60,
        max_interval=600,
        market_hours_only=True,
    )
    logger.info("Added KIS ranking sync task (3min, market hours)")

    app.state.scheduler.add_task(
        task_id="kis_investor_sync",
        task_type="financial",
        interval_seconds=300,  # Every 5 minutes
        callback=run_kis_investor_sync,
        priority=TaskPriority.NORMAL,
        adaptive_enabled=True,
        min_interval=120,
        max_interval=900,
        market_hours_only=True,
    )
    logger.info("Added KIS investor/program sync task (5min, market hours)")

    app.state.scheduler.add_task(
        task_id="kis_market_info_sync",
        task_type="financial",
        interval_seconds=120,  # Every 2 minutes
        callback=run_kis_market_info_sync,
        priority=TaskPriority.HIGH,
        adaptive_enabled=False,
        market_hours_only=False,  # Index data useful even after hours
    )
    logger.info("Added KIS market info sync task (2min)")

    # Start scheduler
    await app.state.scheduler.start()
    logger.info("Crawler scheduler initialized with default tasks")

    # --- Stock Recommendation Pipeline (cron task, must be added AFTER start) ---
    # 2-stage pipeline: KR-FinBert-SC -> LLM deep analysis -> Top 30 저장
    # 장 마감 후 16:00 KST 실행 (평일), + 수동 트리거 지원
    from crawler.app.pipeline.recommendation_pipeline import (
        run_recommendation_pipeline,
    )

    async def run_recommendation_task():
        """Callback for daily recommendation pipeline."""
        try:
            result = await run_recommendation_pipeline()
            logger.info(
                "Recommendation pipeline completed: %d recommendations (status=%s)",
                result.get("recommendations", 0),
                result.get("status", "unknown"),
            )
        except Exception as e:
            logger.error("Recommendation pipeline failed: %s", e, exc_info=True)

    # Cron: weekdays 18:10 KST (시간외 단일가 매매 종료 18:00 이후)
    app.state.scheduler.add_cron_task(
        task_id="stock_recommendation_pipeline",
        task_type="financial",
        cron_expr="10 18 * * MON-FRI",
        callback=run_recommendation_task,
        priority=TaskPriority.HIGH,
    )
    logger.info("Added stock recommendation pipeline (daily 18:10 KST, weekdays, after extended hours close)")

    # --- Elasticsearch Incremental Sync (calls backend /admin/es-sync) ---
    # Syncs news articles + sentiment data from PostgreSQL -> Elasticsearch
    # every 5 minutes via the backend DataExporter service.
    import httpx as _httpx

    _BACKEND_ES_SYNC_URL = f"http://{getattr(settings, 'backend_host', 'backend')}:{getattr(settings, 'backend_port', 8000)}/api/v1/admin/es-sync"

    async def run_es_sync_task():
        """Call backend ES sync endpoint to export news & sentiment to Elasticsearch."""
        try:
            _headers = {}
            _svc_token = getattr(settings, "internal_service_token", None)
            if _svc_token:
                _headers["X-Internal-Service"] = _svc_token
            async with _httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(_BACKEND_ES_SYNC_URL, headers=_headers)
                resp.raise_for_status()
                data = resp.json()
                logger.info(
                    "ES sync completed: %s (news=%s, sentiment=%s)",
                    data.get("message", "ok"),
                    data.get("news", {}),
                    data.get("sentiment", {}),
                )
        except Exception as e:
            logger.error("ES sync task failed: %s", e, exc_info=True)

    app.state.scheduler.add_task(
        task_id="elasticsearch_sync",
        task_type="indexing",
        interval_seconds=300,  # Every 5 minutes
        callback=run_es_sync_task,
        priority=TaskPriority.LOW,
        adaptive_enabled=False,
        market_hours_only=False,
    )
    logger.info("Added Elasticsearch sync task (every 5 min)")

    # --- News Vectorizer (RAG Embeddings) ---
    # Generates embeddings for un-vectorized news articles.
    # Only active when OPENAI_API_KEY is set or sentence-transformers is available.
    _openai_key = getattr(settings, "openai_api_key", None) or os.environ.get("OPENAI_API_KEY")
    _use_local_embeddings = not _openai_key
    _vectorizer_auth_failed_until: Optional[datetime] = None

    async def run_vectorizer_task():
        import httpx
        nonlocal _vectorizer_auth_failed_until
        """Generate embeddings for recent news articles lacking vectors."""

        # Skip if auth failed recently (suppress for 1 hour after 401)
        if _vectorizer_auth_failed_until is not None:
            now = datetime.now(KST)
            if now < _vectorizer_auth_failed_until:
                logger.debug(
                    "Vectorizer suppressed until %s due to previous auth failure",
                    _vectorizer_auth_failed_until.strftime("%H:%M"),
                )
                return
            # Cooldown expired — retry
            _vectorizer_auth_failed_until = None
            logger.info("Vectorizer auth cooldown expired — retrying")

        from shared.database.session import get_session as _get_session
        try:
            async with _get_session() as session:
                # Find articles without embeddings (last 7 days, limit 50 per batch)
                from sqlalchemy import text as _text
                result = await session.execute(_text("""
                    SELECT na.id, na.symbol, na.title, na.summary, na.published_at
                    FROM news_articles na
                    LEFT JOIN news_embeddings ne ON ne.news_id = na.id
                    WHERE ne.id IS NULL
                      AND na.created_at >= NOW() - INTERVAL '7 days'
                      AND na.title IS NOT NULL
                    ORDER BY na.created_at DESC
                    LIMIT 50
                """))
                rows = result.fetchall()

                if not rows:
                    logger.debug("No articles to vectorize")
                    return

                from crawler.app.collectors.news_vectorizer import NewsVectorizer
                vectorizer = NewsVectorizer(
                    session=session,
                    model="paraphrase-multilingual-mpnet-base-v2" if _use_local_embeddings else "text-embedding-3-small",
                    api_key=_openai_key,
                    use_local=_use_local_embeddings,
                )

                count = 0
                auth_failed = False
                for row in rows:
                    row_dict = dict(row._mapping)
                    try:
                        await vectorizer.embed_news_article(
                            news_id=row_dict["id"],
                            symbol=row_dict.get("symbol") or "",
                            title=row_dict["title"],
                            summary=row_dict.get("summary"),
                            published_at=row_dict.get("published_at"),
                        )
                        count += 1
                    except httpx.HTTPStatusError as e:
                        if e.response.status_code == 401:
                            logger.error(
                                "OpenAI API key is invalid or expired (401). "
                                "Suppressing vectorizer for 1 hour. "
                                "Check OPENAI_API_KEY environment variable."
                            )
                            auth_failed = True
                            _vectorizer_auth_failed_until = datetime.now(KST) + timedelta(hours=1)
                            break
                        logger.warning("Failed to embed article %d: %s", row_dict["id"], e)
                        continue
                    except Exception as e:
                        logger.warning("Failed to embed article %d: %s", row_dict["id"], e)
                        continue

                if auth_failed:
                    logger.warning("Vectorizer skipped remaining %d articles due to auth failure", len(rows) - count)
                else:
                    logger.info("Vectorized %d / %d articles", count, len(rows))

        except ImportError as e:
            logger.warning("Vectorizer skipped — missing dependency: %s", e)
        except Exception as e:
            logger.error("Vectorizer task failed: %s", e, exc_info=True)

    # Only register if embedding capability is available
    _vectorizer_available = False
    if _openai_key:
        _vectorizer_available = True
    else:
        try:
            import sentence_transformers  # noqa: F401
            _vectorizer_available = True
        except ImportError:
            pass

    if _vectorizer_available:
        app.state.scheduler.add_task(
            task_id="news_vectorizer",
            task_type="embedding",
            interval_seconds=900,  # Every 15 minutes
            callback=run_vectorizer_task,
            priority=TaskPriority.LOW,
            adaptive_enabled=False,
            market_hours_only=False,
        )
        logger.info("Added news vectorizer task (every 15 min, %s mode)",
                    "local" if _use_local_embeddings else "OpenAI API")
    else:
        logger.info("News vectorizer DISABLED — no OPENAI_API_KEY or sentence-transformers")

    # --- TimescaleDB Compression Maintenance ---
    # Repairs chunks that fail columnstore recompression policy.
    async def run_compression_maintenance():
        """Decompress and recompress chunks that failed columnstore conversion."""
        try:
            from shared.database.session import get_session as _get_session
            from shared.database.compression import create_compression_manager

            async with _get_session() as session:
                mgr = create_compression_manager(session)
                repaired = await mgr.repair_failed_chunks("market_data")
                if repaired > 0:
                    logger.info("Compression maintenance: repaired %d market_data chunks", repaired)
        except Exception as e:
            logger.warning("Compression maintenance failed: %s", e)

    app.state.scheduler.add_task(
        task_id="compression_maintenance",
        task_type="maintenance",
        interval_seconds=86400,  # Once per day
        callback=run_compression_maintenance,
        priority=TaskPriority.LOW,
        adaptive_enabled=False,
        market_hours_only=False,
    )
    logger.info("Added compression maintenance task (daily)")
    
    logger.info("[OK] Crawler API service ready", timestamp=datetime.now().isoformat())
    
    try:
        yield
    finally:
        # Graceful Shutdown
        logger.warning("🛑 Crawler API service shutting down gracefully...")
        
        shutdown_timeout = 30.0  # Maximum seconds to wait for tasks
        
        # Step 1: Stop scheduler (prevents new tasks)
        if hasattr(app.state, 'scheduler'):
            try:
                logger.info("Step 1/3: Stopping crawler scheduler (no new tasks)")
                scheduler = app.state.scheduler
                
                # Get running tasks count before stopping
                running_tasks = sum(
                    1 for task in scheduler.tasks.values() if task.is_running
                )
                
                if running_tasks > 0:
                    logger.info(
                        f"Step 2/3: Waiting for {running_tasks} running task(s) to complete",
                        timeout_seconds=shutdown_timeout
                    )
                else:
                    logger.info("Step 2/3: No running tasks")
                
                # Stop scheduler with timeout
                await asyncio.wait_for(
                    scheduler.stop(),
                    timeout=shutdown_timeout
                )
                
                logger.info("[OK] Crawler scheduler stopped successfully")
                
            except asyncio.TimeoutError:
                logger.error(
                    f"⏱️  Scheduler shutdown timeout after {shutdown_timeout}s",
                    remaining_tasks=running_tasks
                )
                # Force stop remaining tasks
                try:
                    await scheduler.force_stop()
                    logger.warning("[OK] Forcefully stopped remaining tasks")
                except Exception as force_error:
                    logger.error(
                        "Failed to force stop tasks",
                        error=str(force_error)
                    )
            except Exception as e:
                logger.error("Failed to stop crawler scheduler", error=str(e))
        
        # Step 3: Close connections
        logger.info("Step 3/3: Closing connections and cleanup")
        
        # Close database connections if any
        # if hasattr(app.state, 'db_pool'):
        #     await app.state.db_pool.close()
        
        # Close Redis connections if any
        # if hasattr(app.state, 'redis'):
        #     await app.state.redis.close()
        
        logger.info("[OK] Crawler API service stopped successfully")


# Create FastAPI application
app = FastAPI(
    title="Crawler API Service",
    description="News and financial data crawler API for trading platform",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(news_router)


@app.get("/")
async def root():
    """Root endpoint - Service information"""
    return {
        "service": "crawler-api",
        "version": "2.0.0",
        "status": "operational",
        "docs": "/docs",
        "timestamp": datetime.now().isoformat()
    }


@app.get("/health")
async def health_check(request: Request):
    """
    Health check endpoint
    
    Returns service health status including scheduler status
    """
    scheduler_status = None
    if hasattr(request.app.state, 'scheduler'):
        scheduler_status = request.app.state.scheduler.get_status()
    
    return {
        "status": "healthy",
        "service": "crawler-api",
        "timestamp": datetime.now().isoformat(),
        "scheduler": scheduler_status
    }


@app.get("/scheduler/status")
async def scheduler_status(request: Request):
    """
    Get detailed scheduler status
    
    Returns:
        Scheduler status including all tasks
    """
    if not hasattr(request.app.state, 'scheduler'):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Scheduler not initialized"
        )
    
    return request.app.state.scheduler.get_status()


@app.post("/scheduler/tasks/{task_id}/trigger")
async def trigger_task(task_id: str, request: Request):
    """
    Manually trigger a crawler task
    
    Args:
        task_id: Task identifier to trigger
        
    Returns:
        Task execution status
    """
    if not hasattr(request.app.state, 'scheduler'):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Scheduler not initialized"
        )
    
    scheduler = request.app.state.scheduler
    
    if task_id not in scheduler.tasks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task not found: {task_id}"
        )
    
    task = scheduler.tasks[task_id]
    
    if task.is_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Task already running: {task_id}"
        )
    
    # Trigger task by setting next_run to now
    task.next_run = datetime.now()
    
    return {
        "task_id": task_id,
        "status": "triggered",
        "message": "Task will execute on next scheduler check",
        "timestamp": datetime.now().isoformat()
    }


@app.post("/pipeline/recommendations/run")
async def run_recommendation_pipeline_now():
    """
    수동으로 종목 추천 파이프라인을 즉시 실행합니다.

    Returns:
        파이프라인 실행 결과 (추천종목 수, 통계 등)
    """
    from crawler.app.pipeline.recommendation_pipeline import (
        run_recommendation_pipeline,
    )

    result = await run_recommendation_pipeline()
    return result


@app.get("/pipeline/recommendations/latest")
async def get_latest_recommendations():
    """
    가장 최근 실행된 파이프라인 결과를 조회합니다.

    Returns:
        Top 30 추천 종목 목록
    """
    from shared.database.sync_session import get_sync_connection
    import json as _json

    with get_sync_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT run_date, rank, symbol, name,
                   total_score, dart_score, llm_strength, volume_ratio,
                   summary, keywords, catalyst_strength,
                   market_cap, current_price, price_change_pct,
                   positive_prob, passed_risk_filter,
                   ensemble_total, ensemble_action, ensemble_confidence,
                   ensemble_ml_score, ensemble_ts_score, ensemble_anomaly_score,
                   ensemble_risk_flags
            FROM stock_recommendations
            WHERE run_date = (
                SELECT MAX(run_date) FROM stock_recommendations
            )
            ORDER BY rank ASC
            """
        )
        rows = cursor.fetchall()

    if not rows:
        return {"run_date": None, "recommendations": []}

    recs = []
    for row in rows:
        ensemble_total = float(row[16]) if row[16] is not None else None
        original_total = float(row[4]) if row[4] else 0
        # Use ensemble_total (0-100 scale) if available, otherwise scale original (0-1) to 0-100
        display_total = ensemble_total if ensemble_total is not None else round(original_total * 100, 1)
        recs.append({
            "run_date": str(row[0]),
            "rank": row[1],
            "symbol": row[2],
            "name": row[3],
            "total_score": display_total,
            "dart_score": float(row[5]) if row[5] else 0,
            "llm_strength": float(row[6]) if row[6] else 0,
            "volume_ratio": float(row[7]) if row[7] else 0,
            "summary": row[8],
            "keywords": row[9] if isinstance(row[9], list) else (_json.loads(row[9]) if row[9] else []),
            "catalyst_strength": row[10],
            "market_cap": float(row[11]) if row[11] else 0,
            "current_price": float(row[12]) if row[12] else 0,
            "price_change_pct": float(row[13]) if row[13] else 0,
            "positive_prob": float(row[14]) if row[14] else 0,
            "passed_risk_filter": row[15],
            "ensemble_action": row[17],
            "ensemble_confidence": float(row[18]) if row[18] is not None else None,
            "ensemble_ml_score": float(row[19]) if row[19] is not None else None,
            "ensemble_ts_score": float(row[20]) if row[20] is not None else None,
            "ensemble_anomaly_score": float(row[21]) if row[21] is not None else None,
            "ensemble_risk_flags": row[22],
        })

    return {
        "run_date": recs[0]["run_date"] if recs else None,
        "count": len(recs),
        "recommendations": recs,
    }


@app.get("/pipeline/runs")
async def get_pipeline_runs():
    """파이프라인 실행 이력 조회 (최근 10건)"""
    from shared.database.sync_session import get_sync_connection

    with get_sync_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT id, run_date, started_at, finished_at, status,
                   total_news_collected, total_dart_collected,
                   passed_sentiment_filter, passed_risk_filter,
                   final_recommendations, llm_calls, llm_tokens_used,
                   error_message
            FROM pipeline_run_logs
            ORDER BY started_at DESC
            LIMIT 10
            """
        )
        rows = cursor.fetchall()

    runs = []
    for row in rows:
        runs.append({
            "id": row[0],
            "run_date": str(row[1]) if row[1] else None,
            "started_at": row[2].isoformat() if row[2] else None,
            "finished_at": row[3].isoformat() if row[3] else None,
            "status": row[4],
            "total_news": row[5],
            "total_dart": row[6],
            "passed_sentiment": row[7],
            "passed_risk": row[8],
            "final_recommendations": row[9],
            "llm_calls": row[10],
            "llm_tokens_used": row[11],
            "error_message": row[12],
        })

    return {"runs": runs}


if __name__ == "__main__":
    # Run with uvicorn
    import os
    uvicorn.run(
        "crawler.main:app",
        host="0.0.0.0",
        port=8002,
        reload=os.getenv("DEBUG", "false").lower() == "true",
        log_level="info",
        access_log=False,
    )
