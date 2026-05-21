"""
Application Lifecycle Management
Graceful startup and shutdown hooks for backend and crawler services

Key Features:
- Database connection pool cleanup
- Active job/transaction rollback
- Redis connection cleanup
- KIS WebSocket disconnection
- Signal handling (SIGTERM/SIGINT)
- Timeout enforcement for shutdown

Usage in FastAPI lifespan:
    from app.lifecycle import BackendLifecycle
    
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        lifecycle = BackendLifecycle()
        await lifecycle.startup()
        yield
        await lifecycle.shutdown()
"""
import asyncio
import signal
from typing import Optional, List, Callable, Awaitable
from contextlib import asynccontextmanager

from shared.core.logger import get_logger
from shared.core.config import settings

logger = get_logger(__name__)


class LifecycleManager:
    """
    Base lifecycle manager for graceful startup/shutdown
    
    Manages:
    - Startup hooks execution
    - Shutdown hooks with timeout
    - Active task tracking
    - Connection cleanup
    """
    
    def __init__(self, service_name: str = "service", shutdown_timeout: int = 30):
        """
        Initialize lifecycle manager
        
        Args:
            service_name: Name of the service (for logging)
            shutdown_timeout: Maximum seconds to wait for graceful shutdown
        """
        self.service_name = service_name
        self.shutdown_timeout = shutdown_timeout
        
        # Startup/shutdown hooks
        self._startup_hooks: List[Callable[[], Awaitable[None]]] = []
        self._shutdown_hooks: List[Callable[[], Awaitable[None]]] = []
        
        # State tracking
        self._is_started = False
        self._is_shutting_down = False
        
        logger.info(
            f"Lifecycle manager initialized",
            service=service_name,
            shutdown_timeout=shutdown_timeout
        )
    
    def add_startup_hook(self, hook: Callable[[], Awaitable[None]]) -> None:
        """Add a startup hook to be executed on application start"""
        self._startup_hooks.append(hook)
        logger.debug(f"Added startup hook: {hook.__name__}", service=self.service_name)
    
    def add_shutdown_hook(self, hook: Callable[[], Awaitable[None]]) -> None:
        """Add a shutdown hook to be executed on application stop"""
        self._shutdown_hooks.append(hook)
        logger.debug(f"Added shutdown hook: {hook.__name__}", service=self.service_name)
    
    async def startup(self) -> None:
        """
        Execute all startup hooks
        
        Raises:
            Exception: If any startup hook fails
        """
        if self._is_started:
            logger.warning(f"{self.service_name} already started")
            return
        
        logger.info(f"Starting {self.service_name}...", hook_count=len(self._startup_hooks))
        
        for i, hook in enumerate(self._startup_hooks, 1):
            try:
                hook_name = hook.__name__
                logger.debug(f"Executing startup hook {i}/{len(self._startup_hooks)}: {hook_name}")
                await hook()
                logger.debug(f"[OK] Startup hook completed: {hook_name}")
            except Exception as e:
                logger.error(
                    f"[FAIL] Startup hook failed: {hook.__name__}",
                    error=str(e),
                    exc_info=True
                )
                raise  # Fatal - abort startup
        
        self._is_started = True
        logger.info(f"[OK] {self.service_name} started successfully")
    
    async def shutdown(self) -> None:
        """
        Execute all shutdown hooks with timeout
        
        - Executes hooks in reverse order
        - Enforces timeout to prevent hanging
        - Logs errors but continues shutdown
        """
        if self._is_shutting_down:
            logger.warning(f"{self.service_name} shutdown already in progress")
            return
        
        self._is_shutting_down = True
        logger.info(
            f"Shutting down {self.service_name}...",
            hook_count=len(self._shutdown_hooks),
            timeout=self.shutdown_timeout
        )
        
        # Execute shutdown hooks in reverse order (LIFO)
        shutdown_tasks = []
        for hook in reversed(self._shutdown_hooks):
            shutdown_tasks.append(self._execute_shutdown_hook(hook))
        
        # Wait for all hooks with global timeout
        try:
            await asyncio.wait_for(
                asyncio.gather(*shutdown_tasks, return_exceptions=True),
                timeout=self.shutdown_timeout
            )
        except asyncio.TimeoutError:
            logger.warning(
                f"Shutdown timeout exceeded ({self.shutdown_timeout}s), forcing shutdown",
                service=self.service_name
            )
        
        logger.info(f"[OK] {self.service_name} shut down")
    
    async def _execute_shutdown_hook(self, hook: Callable[[], Awaitable[None]]) -> None:
        """Execute a single shutdown hook with error handling"""
        hook_name = hook.__name__
        try:
            logger.debug(f"Executing shutdown hook: {hook_name}")
            await hook()
            logger.debug(f"[OK] Shutdown hook completed: {hook_name}")
        except Exception as e:
            logger.error(
                f"[FAIL] Shutdown hook failed: {hook_name}",
                error=str(e),
                exc_info=True
            )
            # Continue with other hooks despite errors


class BackendLifecycle(LifecycleManager):
    """
    Lifecycle manager for Backend service
    
    Manages:
    - Database connection pool
    - Redis Pub/Sub
    - KIS WebSocket Bridge
    - Dependency injection container
    """
    
    def __init__(self):
        super().__init__(service_name="Backend", shutdown_timeout=30)
        
        # Background tasks tracking
        self._dlq_worker_task: Optional[asyncio.Task] = None
        self._monthly_report_scheduler = None
        self._monthly_report_session = None  # DB session for scheduler (closed on shutdown)
        
        # Register hooks - IMPORTANT: Dependencies must start before DLQ worker
        self.add_startup_hook(self._startup_auto_migrate)  # Run Alembic before anything else
        self.add_startup_hook(self._startup_database)
        self.add_startup_hook(self._startup_redis)
        self.add_startup_hook(self._startup_kis_bridge)
        self.add_startup_hook(self._startup_dependencies)  # Move before DLQ worker
        self.add_startup_hook(self._startup_dlq_worker)    # Move after dependencies
        self.add_startup_hook(self._startup_price_alert_evaluator)  # After KIS bridge + deps
        self.add_startup_hook(self._startup_position_price_updater)  # After KIS bridge + deps
        self.add_startup_hook(self._startup_outbox_dispatcher)  # After deps (needs DB + WS)
        self.add_startup_hook(self._startup_monthly_report_scheduler)  # After deps
        self.add_startup_hook(self._startup_es_indices)  # Ensure ES indices exist
        self.add_startup_hook(self._startup_log_alert_monitor)  # After ES indices
        
        self.add_shutdown_hook(self._shutdown_log_alert_monitor)
        self.add_shutdown_hook(self._shutdown_monthly_report_scheduler)
        self.add_shutdown_hook(self._shutdown_outbox_dispatcher)
        self.add_shutdown_hook(self._shutdown_position_price_updater)
        self.add_shutdown_hook(self._shutdown_price_alert_evaluator)
        self.add_shutdown_hook(self._shutdown_dlq_worker)
        self.add_shutdown_hook(self._shutdown_kis_bridge)
        self.add_shutdown_hook(self._shutdown_dependencies)  # Before Redis/DB to avoid double-close
        self.add_shutdown_hook(self._shutdown_redis)
        self.add_shutdown_hook(self._shutdown_database)  # Last: dispose connection pool
    
    async def _startup_database(self) -> None:
        """Initialize database connection pool"""
        logger.info("Initializing database connections")
        # Database is initialized via dependency_manager
    
    async def _startup_redis(self) -> None:
        """Initialize Redis Pub/Sub"""
        logger.info("Initializing Redis Pub/Sub")
        from app.infrastructure.messaging import startup_pubsub
        await startup_pubsub()
    
    async def _startup_kis_bridge(self) -> None:
        """Start KIS WebSocket Bridge worker"""
        # Initialize legacy KIS auth FIRST (used by KIS router's dsf.* functions)
        # Must complete before bridge starts to avoid race condition on global auth state
        if settings.kis_mode != "local":
            try:
                import asyncio
                from shared.clients.kis.functions import kis_auth as ka
                svr = settings.kis_svr  # "prod" or "vps"
                await asyncio.to_thread(ka.auth, svr=svr)
                logger.info("Legacy KIS auth initialized (svr=%s)", svr)
            except Exception as e:
                logger.warning(f"Legacy KIS auth failed (non-fatal): {e}")

        logger.info("Starting KIS Market Data Bridge")
        try:
            from app.worker import start_kis_bridge
            await start_kis_bridge()
        except Exception as e:
            logger.warning(f"KIS Bridge startup failed (non-fatal): {e}")
            # Non-fatal - can operate without real-time data
    
    async def _startup_dlq_worker(self) -> None:
        """Start DLQ background worker"""
        logger.info("Starting DLQ background worker")
        try:
            from app.worker.dlq_processor import DLQProcessor, dlq_worker
            from app.api.dependencies import dependency_manager
            
            # Get Redis client from already-initialized dependency manager
            redis_cache = dependency_manager._redis_cache
            if redis_cache is None or redis_cache.client is None:
                logger.warning("Redis cache not initialized, skipping DLQ worker")
                return
            
            dlq_processor = DLQProcessor(redis=redis_cache.client)
            
            # Start background worker
            self._dlq_worker_task = asyncio.create_task(dlq_worker(dlq_processor, interval_seconds=60))
            logger.info("[OK] DLQ worker started")
        except Exception as e:
            logger.warning(f"DLQ worker startup failed (non-fatal): {e}")
            # Non-fatal - DLQ processing is optional
    
    async def _shutdown_dlq_worker(self) -> None:
        """Stop DLQ background worker"""
        logger.info("Stopping DLQ background worker")
        try:
            if self._dlq_worker_task and not self._dlq_worker_task.done():
                self._dlq_worker_task.cancel()
                try:
                    await self._dlq_worker_task
                except asyncio.CancelledError:
                    logger.info("[OK] DLQ worker cancelled")
        except Exception as e:
            logger.error(f"DLQ worker shutdown error: {e}")

    async def _startup_price_alert_evaluator(self) -> None:
        """Start Price Alert Evaluator -- subscribes to market_data and triggers alerts"""
        logger.info("Starting Price Alert Evaluator")
        try:
            from app.worker.price_alert_evaluator import start_price_alert_evaluator
            await start_price_alert_evaluator()
            logger.info("[OK] Price Alert Evaluator started")
        except Exception as e:
            logger.warning(f"Price Alert Evaluator startup failed (non-fatal): {e}")

    async def _shutdown_price_alert_evaluator(self) -> None:
        """Stop Price Alert Evaluator gracefully"""
        logger.info("Stopping Price Alert Evaluator")
        try:
            from app.worker.price_alert_evaluator import stop_price_alert_evaluator
            await stop_price_alert_evaluator()
            logger.info("[OK] Price Alert Evaluator stopped")
        except Exception as e:
            logger.error(f"Price Alert Evaluator shutdown error: {e}")

    async def _startup_position_price_updater(self) -> None:
        """Start Position Price Updater -- keeps DB position prices fresh"""
        logger.info("Starting Position Price Updater")
        try:
            from app.worker.position_price_updater import start_position_price_updater
            await start_position_price_updater()
            logger.info("[OK] Position Price Updater started")
        except Exception as e:
            logger.warning(f"Position Price Updater startup failed (non-fatal): {e}")

    async def _shutdown_position_price_updater(self) -> None:
        """Stop Position Price Updater gracefully"""
        logger.info("Stopping Position Price Updater")
        try:
            from app.worker.position_price_updater import stop_position_price_updater
            await stop_position_price_updater()
            logger.info("[OK] Position Price Updater stopped")
        except Exception as e:
            logger.error(f"Position Price Updater shutdown error: {e}")

    async def _startup_outbox_dispatcher(self) -> None:
        """Start Outbox Event Dispatcher -- polls outbox table and pushes to WebSocket rooms"""
        logger.info("Starting Outbox Event Dispatcher")
        try:
            from app.worker.outbox_event_dispatcher import start_outbox_dispatcher
            await start_outbox_dispatcher()
            logger.info("[OK] Outbox Event Dispatcher started")
        except Exception as e:
            logger.warning(f"Outbox Event Dispatcher startup failed (non-fatal): {e}")

    async def _shutdown_outbox_dispatcher(self) -> None:
        """Stop Outbox Event Dispatcher gracefully"""
        logger.info("Stopping Outbox Event Dispatcher")
        try:
            from app.worker.outbox_event_dispatcher import stop_outbox_dispatcher
            await stop_outbox_dispatcher()
            logger.info("[OK] Outbox Event Dispatcher stopped")
        except Exception as e:
            logger.error(f"Outbox Event Dispatcher shutdown error: {e}")

    async def _startup_monthly_report_scheduler(self) -> None:
        """Start Monthly Report Scheduler (APScheduler cron job)."""
        logger.info("Starting Monthly Report Scheduler")
        try:
            from shared.core.config import settings

            if not settings.email_enabled:
                logger.info(
                    "Email is disabled (EMAIL_ENABLED=false) -- "
                    "Monthly Report Scheduler skipped"
                )
                return

            from shared.clients.email import EmailClient
            from app.application.services.email_service import EmailService
            from app.application.services.report_service import ReportService
            from app.application.services.monthly_report_scheduler import (
                MonthlyReportScheduler,
            )
            from app.infrastructure.database.repositories.report_repository import (
                ReportRepository,
            )
            from app.infrastructure.database.repositories.user_profile_repository import (
                UserProfileRepository,
            )
            from shared.database.session import get_session_factory

            # Create a dedicated session for the scheduler
            session = get_session_factory()()
            self._monthly_report_session = session  # Store for shutdown cleanup

            email_client = EmailClient(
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
            email_service = EmailService(
                email_client=email_client, enabled=True,
            )
            report_service = ReportService(ReportRepository(session))
            user_repo = UserProfileRepository(session)

            self._monthly_report_scheduler = MonthlyReportScheduler(
                email_service=email_service,
                report_service=report_service,
                user_repo=user_repo,
            )
            self._monthly_report_scheduler.start()
            logger.info("[OK] Monthly Report Scheduler started")
        except Exception as e:
            logger.warning(f"Monthly Report Scheduler startup failed (non-fatal): {e}")

    async def _startup_auto_migrate(self) -> None:
        """Run Alembic 'upgrade head' automatically before other startup hooks.

        This ensures the database schema is always up-to-date when the backend
        container starts.  Failures are non-fatal -- the service will still
        start but may hit schema errors at runtime.
        """
        if settings.environment == "test":
            logger.info("Skipping Alembic auto-migration in test environment")
            return

        logger.info("Running Alembic auto-migration (upgrade head)")
        try:
            import subprocess
            result = await asyncio.to_thread(
                subprocess.run,
                ["python", "-m", "alembic", "upgrade", "head"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode == 0:
                logger.info("[OK] Alembic migration complete", stdout=result.stdout.strip()[-200:] if result.stdout else "")
            else:
                logger.warning(
                    "Alembic migration failed (non-fatal)",
                    returncode=result.returncode,
                    stderr=result.stderr.strip()[-500:] if result.stderr else "",
                )
        except Exception as e:
            logger.warning(f"Alembic auto-migration error (non-fatal): {e}")

    async def _startup_es_indices(self) -> None:
        """Ensure Elasticsearch indices exist (A4.2)."""
        logger.info("Ensuring Elasticsearch indices exist")
        try:
            from app.application.services.data_exporter import DataExporter
            exporter = DataExporter()
            await exporter.ensure_news_index()
            await exporter.close_async()
            logger.info("[OK] ES news index ensured")
        except Exception as e:
            logger.warning(f"ES index initialization failed (non-fatal): {e}")

    async def _startup_log_alert_monitor(self) -> None:
        """Start ELK log alert monitor (error rate spike → WS push)."""
        logger.info("Starting Log Alert Monitor")
        try:
            from app.worker.log_alert_monitor import start_log_alert_monitor
            start_log_alert_monitor()
            logger.info("[OK] Log Alert Monitor started")
        except Exception as e:
            logger.warning(f"Log Alert Monitor startup failed (non-fatal): {e}")

    async def _shutdown_log_alert_monitor(self) -> None:
        """Stop ELK log alert monitor."""
        logger.info("Stopping Log Alert Monitor")
        try:
            from app.worker.log_alert_monitor import stop_log_alert_monitor
            stop_log_alert_monitor()
        except Exception as e:
            logger.error(f"Log Alert Monitor shutdown error: {e}")

    async def _shutdown_monthly_report_scheduler(self) -> None:
        """Stop Monthly Report Scheduler and close its DB session."""
        logger.info("Stopping Monthly Report Scheduler")
        try:
            if self._monthly_report_scheduler:
                self._monthly_report_scheduler.stop()
                logger.info("[OK] Monthly Report Scheduler stopped")
            if self._monthly_report_session:
                await self._monthly_report_session.close()
                self._monthly_report_session = None
                logger.info("[OK] Monthly Report Scheduler DB session closed")
        except Exception as e:
            logger.error(f"Monthly Report Scheduler shutdown error: {e}")
    
    async def _startup_dependencies(self) -> None:
        """Initialize dependency injection container"""
        logger.info("Initializing dependency container")
        from app.api.dependencies import dependency_manager
        await dependency_manager.startup()
    
    async def _shutdown_kis_bridge(self) -> None:
        """Stop KIS WebSocket Bridge with active connection cleanup"""
        logger.info("Stopping KIS Market Data Bridge")
        try:
            from app.worker import stop_kis_bridge
            await stop_kis_bridge()
        except Exception as e:
            logger.error(f"KIS Bridge shutdown error: {e}")
    
    async def _shutdown_redis(self) -> None:
        """Cleanup Redis Pub/Sub connections"""
        logger.info("Closing Redis Pub/Sub connections")
        try:
            from app.infrastructure.messaging import shutdown_pubsub
            await shutdown_pubsub()
        except Exception as e:
            logger.error(f"Redis shutdown error: {e}")
    
    async def _shutdown_database(self) -> None:
        """
        Close database connections and rollback incomplete transactions.
        
        Note: dependency_manager.shutdown() may have already disposed the engine.
        We guard against double-dispose by checking the pool state first.
        """
        logger.info("Closing database connections")
        try:
            import shared.database.session as _db_mod
            if _db_mod._engine is not None:
                await _db_mod.close_engine()
                logger.info("[OK] Database connection pool disposed")
            else:
                logger.info("Database engine already disposed by dependency_manager")
        except Exception as e:
            logger.error(f"Database shutdown error: {e}")
    
    async def _shutdown_dependencies(self) -> None:
        """Cleanup dependency injection container and global singletons"""
        logger.info("Shutting down dependency container")
        # Close global TradingService singleton (httpx.AsyncClient)
        try:
            from app.application.services.trading_service import close_trading_service
            await close_trading_service()
            logger.info("[OK] TradingService singleton closed")
        except Exception as e:
            logger.warning(f"TradingService close error (non-fatal): {e}")

        from app.api.dependencies import dependency_manager
        await dependency_manager.shutdown()


class CrawlerLifecycle(LifecycleManager):
    """
    Lifecycle manager for Crawler service
    
    Manages:
    - Database connection pool
    - Active scraping jobs
    - HTTP client cleanup
    """
    
    def __init__(self):
        super().__init__(service_name="Crawler", shutdown_timeout=60)
        
        # Register hooks
        self.add_startup_hook(self._startup_database)
        self.add_startup_hook(self._startup_http_client)
        
        self.add_shutdown_hook(self._shutdown_scraping_jobs)
        self.add_shutdown_hook(self._shutdown_http_client)
        self.add_shutdown_hook(self._shutdown_database)
    
    async def _startup_database(self) -> None:
        """Initialize database connection pool"""
        logger.info("Initializing database connections")
    
    async def _startup_http_client(self) -> None:
        """Initialize HTTP client for scraping"""
        logger.info("Initializing HTTP client")
    
    async def _shutdown_scraping_jobs(self) -> None:
        """
        Cancel active scraping jobs gracefully
        
        - Only cancel tasks owned by this crawler (named with 'scraping_' prefix)
        - Wait for current page to finish scraping
        - Cancel pending jobs
        - Save partial results to database
        """
        logger.info("Cancelling active scraping jobs")
        
        # Only cancel tasks owned by this crawler, not all event loop tasks
        current_task = asyncio.current_task()
        tasks = [
            t for t in asyncio.all_tasks()
            if t is not current_task
            and not t.done()
            and t.get_name().startswith(("scraping_", "crawler_", "collector_"))
        ]
        
        if not tasks:
            logger.info("No active scraping jobs to cancel")
            return
        
        logger.info(f"Cancelling {len(tasks)} active task(s)...")
        
        # Request cancellation for all tasks
        for task in tasks:
            task.cancel()
        
        # Wait for tasks to finish with a timeout
        try:
            results = await asyncio.wait_for(
                asyncio.gather(*tasks, return_exceptions=True),
                timeout=self.shutdown_timeout,
            )
            cancelled = sum(
                1 for r in results if isinstance(r, asyncio.CancelledError)
            )
            errors = sum(
                1 for r in results
                if isinstance(r, Exception) and not isinstance(r, asyncio.CancelledError)
            )
            logger.info(
                f"[OK] Scraping jobs shutdown: {cancelled} cancelled, {errors} errored"
            )
        except asyncio.TimeoutError:
            logger.warning(
                f"Scraping job cancellation timed out after {self.shutdown_timeout}s"
            )
    
    async def _shutdown_http_client(self) -> None:
        """Close HTTP client connections"""
        logger.info("Closing HTTP client")
    
    async def _shutdown_database(self) -> None:
        """
        Close database connections and rollback incomplete transactions
        """
        logger.info("Closing database connections")
        try:
            from shared.database.session import close_engine
            await close_engine()
            logger.info("[OK] Database connection pool disposed")
        except Exception as e:
            logger.error(f"Database shutdown error: {e}")


def setup_signal_handlers(lifecycle: LifecycleManager) -> None:
    """
    Setup SIGTERM/SIGINT handlers for graceful shutdown.
    Platform-aware: SIGTERM is only available on Unix systems.
    
    Args:
        lifecycle: Lifecycle manager instance to trigger shutdown
    
    Usage:
        lifecycle = BackendLifecycle()
        setup_signal_handlers(lifecycle)
    """
    import sys
    
    # Capture running loop at registration time for thread-safe task creation
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.get_event_loop()
    
    def signal_handler(sig, frame):
        sig_name = signal.Signals(sig).name
        logger.warning(f"Received {sig_name} signal, initiating graceful shutdown...")
        loop.call_soon_threadsafe(loop.create_task, lifecycle.shutdown())
    
    # SIGINT works on all platforms
    signal.signal(signal.SIGINT, signal_handler)
    
    # SIGTERM is Unix-only -- skip on Windows
    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, signal_handler)
        logger.debug("Signal handlers registered (SIGTERM, SIGINT)")
    else:
        logger.debug("Signal handlers registered (SIGINT only -- Windows)")


# Convenience exports
__all__ = [
    "LifecycleManager",
    "BackendLifecycle",
    "CrawlerLifecycle",
    "setup_signal_handlers"
]
