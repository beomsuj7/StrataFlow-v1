"""
Synchronous Database Connection Helper

This module provides a simple synchronous database connection for legacy code
or scripts that cannot easily be converted to async (e.g., crawler with mixed patterns).

IMPORTANT: For new code, prefer using async session from shared.database.session
This is a compatibility layer for transitioning legacy code.
"""
from shared.core.logger import get_logger
import time
from typing import Optional
from contextlib import contextmanager

import psycopg2
import psycopg2.extensions

from shared.core.config import settings

logger = get_logger(__name__)


class SyncDatabaseManager:
    """
    Synchronous PostgreSQL connection manager with retry logic
    
    Use this ONLY for:
    - Legacy code migration
    - Mixed sync/async patterns (temporary)
    - Standalone scripts that cannot use async
    
    For new code, use shared.database.session (async)
    """
    
    def __init__(
        self,
        host: Optional[str] = None,
        max_retries: int = 3,
        retry_delay: int = 5
    ):
        self.host = host
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._connection: Optional[psycopg2.extensions.connection] = None
    
    def connect(self) -> psycopg2.extensions.connection:
        """Connect to PostgreSQL with retry logic"""
        for attempt in range(1, self.max_retries + 1):
            try:
                # Build connection string
                if self.host:
                    url = (
                        f"postgresql://{settings.database_user}:{settings.database_password}"
                        f"@{self.host}:{settings.database_port}/{settings.database_name}"
                    )
                else:
                    # Use sync version of database URL (remove asyncpg:// if present)
                    url = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
                
                self._connection = psycopg2.connect(url)
                logger.debug(f"Connected to PostgreSQL (attempt {attempt}/{self.max_retries})")
                return self._connection
            except Exception as e:
                logger.error(
                    f"Failed to connect to PostgreSQL (attempt {attempt}/{self.max_retries}): {e}"
                )
                if attempt < self.max_retries:
                    logger.info(f"Retrying in {self.retry_delay} seconds...")
                    time.sleep(self.retry_delay)
                else:
                    logger.error("Max connection retries reached. Giving up.")
                    raise
    
    def get_connection(self) -> psycopg2.extensions.connection:
        """Get existing connection or create new one"""
        if self._connection is None or self._connection.closed:
            return self.connect()
        return self._connection
    
    def close(self):
        """Close database connection"""
        if self._connection and not self._connection.closed:
            self._connection.close()
            logger.debug("Closed PostgreSQL connection")
            self._connection = None
    
    def __enter__(self):
        """Context manager entry"""
        return self.connect()
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.close()


@contextmanager
def get_sync_connection():
    """
    Get a synchronous database connection as a context manager
    
    Usage:
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM table")
            results = cursor.fetchall()
    
    Yields:
        psycopg2 connection
    """
    manager = SyncDatabaseManager()
    conn = manager.connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        manager.close()


# Backward compatibility alias
DatabaseConnectionManager = SyncDatabaseManager


# ---------------------------------------------------------------------------
# Sync SQLAlchemy ORM session support
# ---------------------------------------------------------------------------
# Used by components that need ORM model persistence from synchronous code
# (e.g., TradingJournal._persist_to_db writes TradingJournalModel).
# ---------------------------------------------------------------------------

from sqlalchemy import create_engine as _sa_create_engine
from sqlalchemy.orm import sessionmaker as _sa_sessionmaker, Session as _SASession

_sync_sa_engine = None
_sync_sa_sessionmaker = None


def get_sync_sqlalchemy_sessionmaker() -> "_sa_sessionmaker[_SASession]":
    """Return a reusable sync *sessionmaker* bound to the project DB.

    The engine URL is derived from ``settings.database_url`` by stripping
    the ``asyncpg`` driver prefix so that plain ``psycopg2`` can be used.

    Returns:
        ``sessionmaker`` instance -- call it (``factory()``) to obtain a
        ``Session``.
    """
    global _sync_sa_engine, _sync_sa_sessionmaker

    if _sync_sa_sessionmaker is None:
        url = settings.database_url.replace(
            "postgresql+asyncpg://", "postgresql://"
        )
        _sync_sa_engine = _sa_create_engine(
            url,
            pool_size=2,
            max_overflow=3,
            pool_pre_ping=True,
            pool_recycle=1800,
        )
        _sync_sa_sessionmaker = _sa_sessionmaker(
            bind=_sync_sa_engine,
            expire_on_commit=False,
        )

    return _sync_sa_sessionmaker
