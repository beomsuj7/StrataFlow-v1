#!/usr/bin/env python3
"""
FastAPI Application Entry Point with Graceful Shutdown
=======================================================

Main entry point for the KIS Trading Platform API server.
Clean Architecture implementation (IMPORTANT_PROJECT_GOAL.md structure).

Features:
- SIGTERM/SIGINT graceful shutdown
- In-flight request completion
- Database connection cleanup
- Redis connection cleanup

Usage:
    # Development mode with auto-reload
    python backend/main.py
    
    # Production mode with uvicorn
    uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 4

Environment Variables:
    See shared.core.config for all configuration options
"""
import sys
import signal
import asyncio
from typing import NoReturn

try:
    from app.api.main import app
    from shared.core.config import settings
    from shared.core.logger import setup_logging, get_logger
    
    # Setup logging on module load
    setup_logging(
        log_level=settings.log_level,
        log_format=settings.log_format,
        log_file=settings.log_file,
        environment=settings.environment,
        service_name="backend",
        error_log_dir="/app/logs",
    )
    
    logger = get_logger(__name__)
    
except ImportError as e:
    import traceback
    traceback.print_exc()
    # Do NOT sys.exit() here -- it kills pytest collection.
    # Instead, raise so callers see a clear ImportError.
    raise ImportError(
        f"Failed to import required modules: {e}. "
        "Ensure all dependencies are installed: pip install -r requirements.txt"
    ) from e
except Exception as e:
    import traceback
    traceback.print_exc()
    raise RuntimeError(
        f"Unexpected initialization failure: {e}"
    ) from e


# Export for uvicorn
__all__ = ['app']


def print_banner() -> None:
    """Display server startup banner with configuration."""
    print("=" * 80)
    print("🚀 KIS Trading Platform API Server")
    print("=" * 80)
    print(f"Environment:  {settings.environment}")
    print(f"Debug Mode:   {settings.debug}")
    print(f"Host:Port:    {settings.api_host}:{settings.api_port}")
    print(f"Docs:         http://{settings.api_host}:{settings.api_port}/docs")
    print(f"ReDoc:        http://{settings.api_host}:{settings.api_port}/redoc")
    print(f"Health:       http://{settings.api_host}:{settings.api_port}/health")
    print(f"Workers:      {1 if settings.api_reload else settings.api_workers}")
    print(f"Auto-reload:  {settings.api_reload}")
    print("=" * 80)


def setup_signal_handlers() -> None:
    """
    Setup signal handlers for graceful shutdown
    
    Handles:
    - SIGTERM: Kubernetes/Docker graceful shutdown
    - SIGINT: Ctrl+C from terminal
    
    Graceful Shutdown:
    1. Stop accepting new requests
    2. Wait for in-flight requests to complete
    3. Close database connections
    4. Close Redis connections
    5. Flush logs
    6. Exit cleanly
    """
    shutdown_event = asyncio.Event()
    
    def signal_handler(sig, frame):
        sig_name = signal.Signals(sig).name
        logger.warning(
            f"[WARN]  Received {sig_name} signal - uvicorn will handle graceful shutdown",
            signal=sig_name
        )
        # uvicorn handles graceful shutdown automatically via lifespan events
        # This handler is for logging visibility
    
    # SIGTERM is not supported on Windows -- guard accordingly
    if sys.platform != "win32":
        signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    logger.debug("Signal handlers registered for graceful shutdown monitoring")


def main() -> NoReturn:
    """
    Launch uvicorn server with configured settings and graceful shutd.
    
    Uvicorn automatically handles:
    - Graceful shutdown on SIGTERM/SIGINT
    - In-flight request completion
    - FastAPI lifespan event execution (startup/shutdown)
    
    Raises:
        SystemExit: On successful shutdown or startup failure
    """
    import uvicorn
    
    try:
        print_banner()
        
        # Setup signal handlers for logging
        setup_signal_handlers()
        
        logger.info(
            "Starting API server with graceful shutdown enabled",
            host=settings.api_host,
            port=settings.api_port,
            environment=settings.environment,
            reload=settings.api_reload,
            workers=1 if settings.api_reload else settings.api_workers,
            timeout_keep_alive=5,
            timeout_graceful_shutdown=30
        )
        
        # uvicorn.run automatically:
        # - Installs signal handlers
        # - Executes FastAPI lifespan events
        # - Waits for in-flight requests (up to timeout)
        # - Closes all connections cleanly
        # 
        # Performance Optimization:
        # - loop="uvloop": 2-4x faster event loop (replaces asyncio)
        # - uvloop provides better throughput and lower latency for I/O operations
        # - Especially beneficial for high-concurrency websockets and database connections
        # Use uvloop on Linux/Docker for 2-4x event loop performance;
        # fall back to default asyncio loop on Windows.
        loop_impl = "auto"
        if sys.platform != "win32":
            try:
                import uvloop  # noqa: F401
                loop_impl = "uvloop"
            except ImportError:
                loop_impl = "auto"

        uvicorn.run(
            "backend.main:app",
            host=settings.api_host,
            port=settings.api_port,
            reload=settings.api_reload,
            workers=1 if settings.api_reload else settings.api_workers,
            log_level=settings.log_level.lower(),
            access_log=False,
            timeout_keep_alive=5,
            timeout_graceful_shutdown=30,  # 30s for in-flight requests
            loop=loop_impl,
        )
    except KeyboardInterrupt:
        logger.info("[OK] Server shutdown completed (user interrupt)")
        sys.exit(0)
    except Exception as e:
        logger.error("Server startup failed", error=str(e), exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
