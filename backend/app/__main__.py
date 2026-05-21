"""
Main entry point for running the application as a module.

This allows running the application with:
    python -m app
    python -m backend.app

Instead of:
    python main.py
"""
from app.api.main import app
from shared.core.config import settings
from shared.core.logger import get_logger

logger = get_logger(__name__)


def main():
    """Run the FastAPI application."""
    import uvicorn
    
    logger.info("[START] Starting KIS Trading Platform API Server")
    logger.info(f"[HOST] Host: {settings.api_host}")
    logger.info(f"[PORT] Port: {settings.api_port}")
    logger.info(f"[RELOAD] Reload: {settings.api_reload}")
    logger.info(f"[DOCS] Docs: http://{settings.api_host}:{settings.api_port}/docs")
    
    uvicorn.run(
        "app.api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.api_reload,
        log_level=settings.log_level.lower(),
        access_log=False,
    )


if __name__ == "__main__":
    main()
