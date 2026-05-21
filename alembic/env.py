"""
Alembic Environment Configuration
==================================

Configures Alembic to use the project's shared database models and connection
settings. Supports both online (direct DB) and offline (SQL script) migrations.

The database URL is loaded from shared.core.config.settings to ensure
consistency with the application's database connection.
"""
import asyncio
from logging.config import fileConfig

from sqlalchemy import pool, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context

# Import all models so Alembic can detect schema changes
from shared.database.models.base import Base
from shared.database.models import (  # noqa: F401 -- ensure models are registered
    UserModel,
    AccountModel,
    OrderModel,
    OrderFillModel,
    PositionModel,
    BalanceHistoryModel,
    BalanceSnapshotModel,
    StrategyModel,
    StockModel,
    CorporateActionModel,
    StockFinancialsModel,
    MarketDataModel,
    YieldCurveModel,
    NewsSentimentModel,
    TradeExplanationModel,
    EarningsSummaryModel,
    TradingJournalModel,
    NewsArticleModel,
    NewsSymbolModel,
    PriceAlertModel,
    StockRecommendationModel,
    PipelineRunLogModel,
)
from shared.database.models.watchlist import Watchlist
from shared.database.models.note import UserNote
from shared.database.models.symbol_mapping import SymbolMapping
from shared.core.config import settings

# Alembic Config object -- provides access to .ini values
config = context.config

# Set up Python logging from alembic.ini [loggers] section
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# MetaData for 'autogenerate' support -- all models inherit from Base
target_metadata = Base.metadata


def get_database_url() -> str:
    """
    Build the database URL from environment-based settings.
    Uses the async driver (asyncpg) for online migrations.
    """
    return settings.database_async_url


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.

    Generates SQL statements without connecting to the database.
    Useful for reviewing migrations before applying them.

    Usage: alembic upgrade head --sql
    """
    url = get_database_url().replace("+asyncpg", "")  # Use sync driver for SQL output
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Execute migrations with an established connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        include_schemas=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """
    Run migrations in 'online' mode using an async engine.

    Creates an async engine from alembic.ini config (overriding sqlalchemy.url
    with our environment-based URL) and executes migrations.
    """
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_database_url()

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode (connects to real database)."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
