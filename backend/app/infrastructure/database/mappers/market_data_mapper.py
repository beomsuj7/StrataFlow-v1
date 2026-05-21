"""
Market Data Mapper -- ``Candle`` entity ↔ ``MarketDataModel`` ORM.
"""

from __future__ import annotations

import uuid as _uuid

from app.domain.entities.market_data import Candle
from shared.database.models.market import MarketDataModel


def candle_entity_to_model(entity: Candle) -> MarketDataModel:
    """Convert a domain *Candle* to an ORM model instance."""
    return MarketDataModel(
        symbol=entity.symbol,
        timestamp=entity.timestamp,
        timeframe=entity.timeframe,
        open=float(entity.open),
        high=float(entity.high),
        low=float(entity.low),
        close=float(entity.close),
        volume=entity.volume,
        vwap=float(entity.vwap) if entity.vwap else None,
        trades=entity.trades_count,
    )


def candle_model_to_entity(model: MarketDataModel) -> Candle:
    """Convert an ORM *MarketDataModel* back to a domain entity."""
    from decimal import Decimal

    return Candle(
        id=_uuid.uuid4(),
        symbol=model.symbol,
        timestamp=model.timestamp,
        timeframe=model.timeframe or "1d",
        open=Decimal(str(model.open)),
        high=Decimal(str(model.high)),
        low=Decimal(str(model.low)),
        close=Decimal(str(model.close)),
        volume=model.volume or 0,
        trades_count=model.trades,
        vwap=Decimal(str(model.vwap)) if model.vwap else None,
    )
