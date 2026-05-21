"""
Order Mapper -- ``Order`` entity ↔ ``OrderModel`` ORM.

Field-name and enum mismatches are resolved here:
  - entity ``side`` ↔ model ``order_side``
  - entity ``broker_order_id`` ↔ model ``external_order_id``
  - entity ``rejection_reason`` ↔ model ``error_message``
  - entity ``OrderStatus.PENDING`` ↔ DB ``OrderStatusDB.CREATED``
"""

from __future__ import annotations

import uuid as _uuid
from typing import Optional

from app.domain.entities.order import Order
from shared.database.models.trading import OrderModel

from .enum_mappers import (
    order_side_to_db,
    order_side_from_db,
    order_type_to_db,
    order_type_from_db,
    order_status_to_db,
    order_status_from_db,
)


def order_entity_to_model(
    entity: Order,
    *,
    account_db_id: int,
    strategy_db_id: Optional[int] = None,
) -> OrderModel:
    """Convert a domain *Order* to an ORM model instance (un-flushed).

    ``account_db_id`` / ``strategy_db_id`` are the integer PKs that the
    database FK columns expect.  The caller (repository) must resolve
    the UUID -> int mapping before calling this function.
    """
    return OrderModel(
        uuid=str(entity.id),
        account_id=account_db_id,
        symbol=entity.symbol,
        order_type=order_type_to_db(entity.order_type),
        order_side=order_side_to_db(entity.side),
        quantity=entity.quantity,
        filled_quantity=entity.filled_quantity,
        price=entity.price,
        stop_price=entity.stop_price,
        average_fill_price=entity.average_fill_price,
        status=order_status_to_db(entity.status),
        external_order_id=entity.broker_order_id,
        order_branch=entity.order_branch,
        error_message=entity.rejection_reason,
        strategy_id=strategy_db_id,
        trade_rationale=entity.notes,
        created_at=entity.created_at,
        submitted_at=entity.submitted_at,
        filled_at=entity.filled_at,
        cancelled_at=entity.cancelled_at,
        updated_at=entity.updated_at,
    )


def order_model_to_entity(
    model: OrderModel,
    *,
    account_uuid: str,
    strategy_uuid: Optional[str] = None,
) -> Order:
    """Convert an ORM *OrderModel* back to a domain entity.

    UUID strings for related aggregates are passed in because the int
    FK stored on the model is not meaningful outside the DB layer.
    """
    return Order(
        id=_uuid.UUID(model.uuid) if model.uuid else _uuid.uuid4(),
        account_id=account_uuid,
        symbol=model.symbol,
        side=order_side_from_db(model.order_side),
        order_type=order_type_from_db(model.order_type),
        quantity=model.quantity,
        price=model.price,
        stop_price=model.stop_price,
        limit_price=None,
        status=order_status_from_db(model.status),
        filled_quantity=model.filled_quantity or 0,
        average_fill_price=model.average_fill_price,
        average_price=model.average_fill_price,
        broker_order_id=model.external_order_id,
        order_branch=model.order_branch,
        client_order_id=None,
        strategy_id=strategy_uuid,
        strategy_name=None,
        notes=model.trade_rationale,
        commission=None,
        rejection_reason=model.error_message,
        created_at=model.created_at,
        updated_at=model.updated_at,
        submitted_at=model.submitted_at,
        filled_at=model.filled_at,
        cancelled_at=model.cancelled_at,
    )
