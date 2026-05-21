"""
Stock Mapper -- ``Stock`` entity ↔ ``StockModel`` ORM.
"""

from __future__ import annotations

import uuid as _uuid

from app.domain.entities.stock import Stock
from shared.database.models.stock import StockModel

from .enum_mappers import (
    stock_type_to_db,
    stock_type_from_db,
    market_status_to_db,
    market_status_from_db,
)


def stock_entity_to_model(entity: Stock) -> StockModel:
    """Convert a domain *Stock* to an ORM model instance (un-flushed)."""
    return StockModel(
        uuid=str(entity.id),
        symbol=entity.symbol,
        name=entity.name,
        stock_type=stock_type_to_db(entity.stock_type),
        market=entity.market,
        currency=entity.currency,
        current_price=entity.current_price,
        open_price=entity.open_price,
        high_price=entity.high_price,
        low_price=entity.low_price,
        close_price=entity.close_price,
        previous_close=entity.previous_close,
        volume=entity.volume,
        average_volume=entity.average_volume,
        market_cap=entity.market_cap,
        shares_outstanding=entity.shares_outstanding,
        lot_size=entity.lot_size,
        tick_size=entity.tick_size,
        is_tradable=entity.is_tradable,
        market_status=market_status_to_db(entity.market_status),
        is_halted=entity.is_halted,
        halt_reason=entity.halt_reason,
        last_trade_time=entity.last_trade_time,
        last_updated=entity.last_updated,
    )


def stock_model_to_entity(model: StockModel) -> Stock:
    """Convert an ORM *StockModel* back to a domain entity."""
    return Stock(
        id=_uuid.UUID(model.uuid) if model.uuid else _uuid.uuid4(),
        symbol=model.symbol,
        name=model.name,
        stock_type=stock_type_from_db(model.stock_type),
        market=model.market,
        currency=model.currency or "KRW",
        current_price=model.current_price,
        open_price=model.open_price,
        high_price=model.high_price,
        low_price=model.low_price,
        close_price=model.close_price,
        previous_close=model.previous_close,
        volume=model.volume,
        average_volume=model.average_volume,
        market_cap=model.market_cap,
        shares_outstanding=model.shares_outstanding,
        lot_size=model.lot_size or 1,
        tick_size=model.tick_size,
        is_tradable=model.is_tradable if model.is_tradable is not None else True,
        market_status=market_status_from_db(model.market_status),
        is_halted=model.is_halted or False,
        halt_reason=model.halt_reason,
        last_trade_time=model.last_trade_time,
        last_updated=model.last_updated,
    )
