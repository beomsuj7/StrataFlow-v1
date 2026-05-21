"""
Domain ↔ Database Mapper Layer
================================

Provides bidirectional conversion between domain entities and SQLAlchemy
ORM models.  Using a dedicated mapper layer instead of inline conversion
in repositories:

- Centralises field-name, enum, and type mismatches in one place
- Keeps repositories focused on query/persistence logic
- Makes mismatches explicit and testable

Usage::

    from app.infrastructure.database.mappers import (
        account_entity_to_model,
        account_model_to_entity,
    )
"""

# Enum converters
from .enum_mappers import (
    order_side_to_db,
    order_side_from_db,
    order_type_to_db,
    order_type_from_db,
    order_status_to_db,
    order_status_from_db,
    stock_type_to_db,
    stock_type_from_db,
    market_status_to_db,
    market_status_from_db,
    strategy_type_to_db,
    strategy_type_from_db,
    strategy_status_to_db,
    strategy_status_from_db,
)

# Entity ↔ Model mappers
from .account_mapper import account_entity_to_model, account_model_to_entity
from .order_mapper import order_entity_to_model, order_model_to_entity
from .position_mapper import position_entity_to_model, position_model_to_entity
from .stock_mapper import stock_entity_to_model, stock_model_to_entity
from .strategy_mapper import strategy_entity_to_model, strategy_model_to_entity
from .market_data_mapper import candle_entity_to_model, candle_model_to_entity

__all__ = [
    # Enum converters
    "order_side_to_db",
    "order_side_from_db",
    "order_type_to_db",
    "order_type_from_db",
    "order_status_to_db",
    "order_status_from_db",
    "stock_type_to_db",
    "stock_type_from_db",
    "market_status_to_db",
    "market_status_from_db",
    "strategy_type_to_db",
    "strategy_type_from_db",
    "strategy_status_to_db",
    "strategy_status_from_db",
    # Account
    "account_entity_to_model",
    "account_model_to_entity",
    # Order
    "order_entity_to_model",
    "order_model_to_entity",
    # Position
    "position_entity_to_model",
    "position_model_to_entity",
    # Stock
    "stock_entity_to_model",
    "stock_model_to_entity",
    # Strategy
    "strategy_entity_to_model",
    "strategy_model_to_entity",
    # Market Data
    "candle_entity_to_model",
    "candle_model_to_entity",
]
