"""
Account Mapper -- ``Account`` entity ↔ ``AccountModel`` ORM.
"""

from __future__ import annotations

import uuid as _uuid
from typing import Optional

from app.domain.entities.account import Account
from shared.database.models.trading import AccountModel


def account_entity_to_model(
    entity: Account,
    *,
    user_id: Optional[int] = None,
) -> AccountModel:
    """Convert a domain *Account* to an ORM model instance (un-flushed)."""
    return AccountModel(
        uuid=str(entity.id),
        user_id=user_id,
        account_number=entity.account_number,
        account_name=entity.account_name,
        account_type=entity.account_type,
        broker=entity.broker,
        initial_balance=entity.initial_balance,
        cash_balance=entity.cash_balance,
        available_cash=entity.available_cash,
        is_active=entity.is_active,
        is_real_account=entity.is_real_account,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
    )


def account_model_to_entity(model: AccountModel) -> Account:
    """Convert an ORM *AccountModel* back to a domain entity."""
    return Account(
        id=_uuid.UUID(model.uuid) if model.uuid else _uuid.uuid4(),
        account_number=model.account_number,
        user_id=getattr(model, "user_id", None),
        account_name=model.account_name,
        account_type=model.account_type or "STOCK",
        broker=model.broker or "KIS",
        initial_balance=model.initial_balance,
        cash_balance=model.cash_balance,
        available_cash=model.available_cash,
        is_active=model.is_active,
        is_real_account=model.is_real_account,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )
