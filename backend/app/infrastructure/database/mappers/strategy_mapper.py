"""
Strategy Mapper -- ``Strategy`` entity ↔ ``StrategyModel`` ORM.

Handles complex JSON serialisation for parameters / symbols / tags and
flattening of the nested ``StrategyPerformance`` value object into flat
model columns.
"""

from __future__ import annotations

import json
import uuid as _uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.domain.entities.strategy import (
    Strategy,
    StrategyParameter,
    StrategyPerformance,
)
from shared.database.models.strategy import StrategyModel

from .enum_mappers import (
    strategy_type_to_db,
    strategy_type_from_db,
    strategy_status_to_db,
    strategy_status_from_db,
)


# -- helpers ---------------------------------------------------------------

def _params_to_json(params: List[StrategyParameter]) -> str:
    """Serialise ``StrategyParameter`` list -> JSON string."""
    return json.dumps(
        [
            {
                "name": p.name,
                "value": p.value,
                "data_type": p.data_type,
                "description": p.description,
                "min_value": p.min_value,
                "max_value": p.max_value,
            }
            for p in params
        ],
        default=str,
    )


def _params_from_json(raw: Any) -> List[StrategyParameter]:
    """Deserialise JSON (str or list) -> ``StrategyParameter`` list."""
    if raw is None:
        return []
    data: list = json.loads(raw) if isinstance(raw, str) else raw
    return [
        StrategyParameter(
            name=d["name"],
            value=d.get("value"),
            data_type=d.get("data_type", "string"),
            description=d.get("description"),
            min_value=d.get("min_value"),
            max_value=d.get("max_value"),
        )
        for d in data
    ]


def _symbols_to_json(symbols: Optional[List[str]]) -> Optional[str]:
    if not symbols:
        return None
    return json.dumps(symbols)


def _symbols_from_json(raw: Any) -> List[str]:
    if raw is None:
        return []
    return json.loads(raw) if isinstance(raw, str) else raw


def _perf_from_model(model: StrategyModel) -> StrategyPerformance:
    """Unflatten performance columns -> ``StrategyPerformance`` VO."""
    return StrategyPerformance(
        total_trades=model.total_trades or 0,
        winning_trades=model.winning_trades or 0,
        losing_trades=model.losing_trades or 0,
        total_pnl=Decimal(str(model.total_pnl or 0)),
        win_rate=Decimal(str(model.win_rate or 0)),
        average_win=Decimal("0"),  # Not stored on model
        average_loss=Decimal("0"),
        profit_factor=Decimal("0"),
        sharpe_ratio=Decimal(str(model.sharpe_ratio or 0)) if model.sharpe_ratio else None,
        max_drawdown=Decimal(str(model.max_drawdown or 0)),
        last_calculated=model.last_run_at or datetime.min,
    )


# -- public API ------------------------------------------------------------

def strategy_entity_to_model(
    entity: Strategy,
    *,
    account_db_id: Optional[int] = None,
) -> StrategyModel:
    """Convert a domain *Strategy* to an ORM model instance."""
    perf = entity.performance
    return StrategyModel(
        uuid=str(entity.id),
        name=entity.name,
        description=entity.description,
        strategy_type=strategy_type_to_db(entity.strategy_type),
        account_id=account_db_id,
        status=strategy_status_to_db(entity.status),
        is_enabled=entity.is_enabled,
        is_paper_trading=not getattr(entity, "is_real", True),
        parameters=_params_to_json(entity.parameters),
        symbols=_symbols_to_json(entity.target_symbols),
        total_pnl=float(perf.total_pnl) if perf else 0.0,
        total_return_pct=0.0,
        win_rate=float(perf.win_rate) if perf else 0.0,
        sharpe_ratio=float(perf.sharpe_ratio) if perf and perf.sharpe_ratio else None,
        max_drawdown=float(perf.max_drawdown) if perf else 0.0,
        total_trades=perf.total_trades if perf else 0,
        winning_trades=perf.winning_trades if perf else 0,
        losing_trades=perf.losing_trades if perf else 0,
        last_run_at=entity.last_executed,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
    )


def strategy_model_to_entity(model: StrategyModel) -> Strategy:
    """Convert an ORM *StrategyModel* back to a domain entity."""
    return Strategy(
        id=_uuid.UUID(model.uuid) if model.uuid else _uuid.uuid4(),
        name=model.name,
        strategy_type=strategy_type_from_db(model.strategy_type),
        description=model.description,
        version="1.0.0",
        parameters=_params_from_json(model.parameters),
        target_symbols=_symbols_from_json(model.symbols),
        max_position_size=None,
        max_daily_loss=None,
        max_drawdown_limit=Decimal(str(model.max_drawdown or 0)),
        position_sizing_method="fixed",
        status=strategy_status_from_db(model.status),
        is_enabled=model.is_enabled if model.is_enabled is not None else False,
        is_backtest_validated=False,
        performance=_perf_from_model(model),
        created_at=model.created_at,
        updated_at=model.updated_at,
        activated_at=None,
        last_executed=model.last_run_at,
        created_by=None,
        tags=[],
    )
