"""
Position Mapper -- ``Position`` entity ↔ ``PositionModel`` ORM.
"""

from __future__ import annotations

import uuid as _uuid

from app.domain.entities.position import Position
from shared.database.models.trading import PositionModel


def position_entity_to_model(
    entity: Position,
    *,
    account_db_id: int,
) -> PositionModel:
    """Convert a domain *Position* to an ORM model instance (un-flushed)."""
    return PositionModel(
        uuid=str(entity.id),
        account_id=account_db_id,
        symbol=entity.symbol,
        quantity=entity.quantity,
        average_price=entity.average_price,
        current_price=entity.current_price,
        last_updated=entity.last_updated,
        opened_at=entity.opened_at,
        closed_at=entity.closed_at,
        strategy_name=entity.strategy_name,
        notes=entity.notes,
    )


def position_model_to_entity(
    model: PositionModel,
    *,
    account_uuid: str,
) -> Position:
    """Convert an ORM *PositionModel* back to a domain entity."""
    return Position(
        id=_uuid.UUID(model.uuid) if model.uuid else _uuid.uuid4(),
        account_id=_uuid.UUID(account_uuid),
        symbol=model.symbol,
        quantity=model.quantity,
        average_price=model.average_price,
        current_price=model.current_price,
        last_updated=model.last_updated,
        opened_at=model.opened_at,
        closed_at=model.closed_at,
        strategy_name=model.strategy_name,
        notes=model.notes,
    )
