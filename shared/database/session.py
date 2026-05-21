"""
Async Database Session Management
Connection pooling and session factory for SQLAlchemy with improved error handling
"""
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    AsyncSession,
    AsyncEngine,
    async_sessionmaker
)
from sqlalchemy.pool import NullPool
from sqlalchemy.exc import SQLAlchemyError, InterfaceError as SAInterfaceError
from sqlalchemy import event, text
from sqlalchemy.orm import Session

from shared.core.config import settings
from shared.core.exceptions import TradingPlatformError
from shared.core.logger import get_logger

logger = get_logger(__name__)


# Global engine instance
_engine: Optional[AsyncEngine] = None
_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def create_engine() -> AsyncEngine:
    """
    Create async SQLAlchemy engine with optimal settings.
    
    Features:
    - Connection pooling with pre-ping for stale connection detection
    - Automatic connection recycling every hour
    - Configurable pool size and overflow from settings
    
    Returns:
        AsyncEngine instance configured for production use
    """
    # Mask password in logs for security
    safe_url = settings.database_async_url.split("@")[1] if "@" in settings.database_async_url else "***"
    
    logger.info(
        "Creating database engine",
        database_url=safe_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout
    )
    
    try:
        engine = create_async_engine(
            settings.database_async_url,
            echo=settings.database_echo,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            pool_timeout=settings.database_pool_timeout,
            pool_pre_ping=True,  # Verify connections before using (detect stale connections)
            pool_recycle=300,  # Recycle connections every 5 min to prevent stale connections
        )
        
        logger.info("Database engine created successfully")
        return engine
        
    except Exception as e:
        logger.error(
            "Failed to create database engine",
            error=str(e),
            database_url=safe_url,
            exc_info=True
        )
        raise


def get_engine() -> AsyncEngine:
    """
    Get or create engine singleton
    
    Returns:
        AsyncEngine instance
    """
    global _engine
    
    if _engine is None:
        _engine = create_engine()
    
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """
    Get or create session factory
    
    Returns:
        Session factory
    """
    global _session_factory
    
    if _session_factory is None:
        engine = get_engine()
        _session_factory = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
            autocommit=False,
        )
    
    return _session_factory


async def _safe_rollback(session: AsyncSession) -> None:
    """Attempt rollback, suppressing errors if the underlying connection is already closed."""
    try:
        await session.rollback()
    except (SAInterfaceError, OSError, Exception) as exc:
        # asyncpg.InterfaceError (wrapped by SQLAlchemy as InterfaceError)
        # means the TCP connection was lost -- rollback is impossible and
        # unnecessary because PostgreSQL auto-rolls-back on disconnect.
        logger.debug("Rollback skipped (connection lost): %s", exc)


async def _safe_close(session: AsyncSession) -> None:
    """Close the session, ignoring errors from an already-closed connection."""
    try:
        await session.close()
    except (SAInterfaceError, OSError, Exception) as exc:
        logger.debug("Session close skipped (connection lost): %s", exc)


@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Get database session (context manager) with automatic transaction management.
    
    Features:
    - Automatic commit on success
    - Automatic rollback on exception
    - Proper cleanup in all cases
    
    Usage:
        async with get_session() as session:
            result = await session.execute(query)
            # Auto-commits if successful, rolls back on exception
    
    Yields:
        AsyncSession instance
    """
    factory = get_session_factory()
    session = factory()
    
    try:
        yield session
        await session.commit()
        logger.debug("Database session committed successfully")
    except SQLAlchemyError as e:
        logger.error("Database error, rolling back transaction", error=str(e))
        await _safe_rollback(session)
        raise
    except TradingPlatformError as e:
        # Domain/business errors (NotFoundError, ValidationError, etc.)
        # These are expected application errors, not infrastructure failures.
        logger.debug("Domain error in session, rolling back", error=str(e))
        await _safe_rollback(session)
        raise
    except Exception as e:
        logger.warning("Non-DB error in session, rolling back", error=str(e))
        await _safe_rollback(session)
        raise
    finally:
        await _safe_close(session)
        logger.debug("Database session closed")


@asynccontextmanager
async def get_session_with_isolation(
    isolation_level: str = "READ COMMITTED"
) -> AsyncGenerator[AsyncSession, None]:
    """
    Get database session with specific isolation level.
    
    Isolation Levels (PostgreSQL):
    - READ UNCOMMITTED: Allows dirty reads (rarely used)
    - READ COMMITTED: Default, prevents dirty reads
    - REPEATABLE READ: Prevents dirty reads and non-repeatable reads
    - SERIALIZABLE: Strongest isolation, prevents all anomalies (recommended for financial transactions)
    
    Use Cases:
    - Order Processing: SERIALIZABLE (prevent race conditions, ensure ACID compliance)
    - Balance Updates: REPEATABLE READ (consistent reads during transaction)
    - Read-Only Queries: READ COMMITTED (default, good performance)
    
    Args:
        isolation_level: One of: "READ UNCOMMITTED", "READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"
    
    Usage:
        async with get_session_with_isolation("SERIALIZABLE") as session:
            # Critical financial transaction with strongest isolation
            await session.execute(order_insert)
            await session.execute(balance_update)
    
    Yields:
        AsyncSession with specified isolation level
    """
    factory = get_session_factory()
    session = factory()
    
    try:
        # Validate isolation level against allowlist to prevent SQL injection
        VALID_ISOLATION_LEVELS = {
            "READ UNCOMMITTED", "READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE",
        }
        if isolation_level not in VALID_ISOLATION_LEVELS:
            raise ValueError(
                f"Invalid isolation level: {isolation_level}. "
                f"Must be one of: {', '.join(sorted(VALID_ISOLATION_LEVELS))}"
            )
        # Set isolation level for this transaction
        await session.execute(text(f"SET TRANSACTION ISOLATION LEVEL {isolation_level}"))
        logger.debug(f"Transaction isolation level set to {isolation_level}")
        
        yield session
        await session.commit()
        logger.debug(f"Session with {isolation_level} isolation committed successfully")
    except SQLAlchemyError as e:
        logger.error(
            f"Database error in {isolation_level} transaction, rolling back",
            error=str(e),
            isolation_level=isolation_level
        )
        await _safe_rollback(session)
        raise
    except TradingPlatformError as e:
        logger.debug(
            f"Domain error in {isolation_level} session, rolling back",
            error=str(e),
            isolation_level=isolation_level
        )
        await _safe_rollback(session)
        raise
    except Exception as e:
        logger.warning(
            f"Non-DB error in {isolation_level} session, rolling back",
            error=str(e),
            isolation_level=isolation_level
        )
        await _safe_rollback(session)
        raise
    finally:
        await _safe_close(session)
        logger.debug(f"Session with {isolation_level} isolation closed")


@asynccontextmanager
async def get_order_processing_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Get database session optimized for order processing with SERIALIZABLE isolation.
    
    This session uses the strongest isolation level to prevent:
    - Dirty reads: Reading uncommitted data
    - Non-repeatable reads: Different results on repeated reads
    - Phantom reads: New rows appearing in repeated range queries
    - Write skew: Concurrent transactions creating inconsistent state
    - Race conditions: Concurrent order modifications
    
    Critical for:
    - Order placement and execution
    - Balance deductions and updates
    - Position modifications
    - Trade recording
    - Idempotency key checks
    
    Performance Note:
    - SERIALIZABLE may cause more transaction retries on high contention
    - Implement exponential backoff retry logic in application code
    - Consider database-level advisory locks for extreme cases
    
    Usage:
        async with get_order_processing_session() as session:
            # Place order with full ACID guarantees
            order = OrderModel(...)
            session.add(order)
            await session.flush()  # Check constraints before commit
    
    Yields:
        AsyncSession with SERIALIZABLE isolation
    """
    async with get_session_with_isolation("SERIALIZABLE") as session:
        yield session


async def get_session_dependency() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency for database session
    
    Usage:
        @app.get("/")
        async def endpoint(session: AsyncSession = Depends(get_session_dependency)):
            ...
    """
    async with get_session() as session:
        yield session


async def close_engine() -> None:
    """
    Close database engine and cleanup connections.
    
    Ensures proper cleanup during application shutdown.
    Safe to call multiple times (idempotent).
    """
    global _engine, _session_factory
    
    if _engine is not None:
        logger.info("Closing database engine and disposing connections")
        try:
            await _engine.dispose()
            logger.info("Database engine closed successfully")
        except Exception as e:
            logger.error("Error while closing database engine", error=str(e))
        finally:
            _engine = None
            _session_factory = None
    else:
        logger.debug("Database engine already closed or not initialized")


# Transaction management helpers

@asynccontextmanager
async def transaction():
    """
    Execute operations in a transaction
    
    Usage:
        async with transaction() as session:
            # All operations here are in a transaction
            await session.execute(insert_query)
            await session.execute(update_query)
            # Commits on success, rolls back on exception
    """
    async with get_session() as session:
        async with session.begin():
            yield session


async def execute_in_transaction(func, *args, **kwargs):
    """
    Execute function in a transaction
    
    Args:
        func: Async function to execute
        *args: Positional arguments
        **kwargs: Keyword arguments
    
    Returns:
        Function result
    """
    async with transaction() as session:
        return await func(session, *args, **kwargs)


# Aliases for backward compatibility
engine = get_engine  # Lazy engine getter
SessionLocal = get_session_factory  # Session factory alias
get_db = get_session_dependency  # FastAPI dependency alias
get_async_session = get_session  # Context manager alias
