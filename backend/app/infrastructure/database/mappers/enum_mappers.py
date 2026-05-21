"""
Enum Mappers -- Centralised Domain ↔ DB enum conversion.

Every domain enum has a corresponding ``*DB`` SQLAlchemy-friendly enum
stored in :mod:`shared.database.models.enums`.  This module provides
bidirectional converters so that mapping logic is never duplicated
across repositories.
"""

from __future__ import annotations

from app.domain.entities.order import OrderSide, OrderType, OrderStatus
from app.domain.entities.stock import StockType, MarketStatus
from app.domain.entities.strategy import StrategyType, StrategyStatus

from shared.database.models.enums import (
    OrderSideDB,
    OrderTypeDB,
    OrderStatusDB,
    StockTypeDB,
    MarketStatusDB,
    StrategyTypeDB,
    StrategyStatusDB,
)

# -- OrderSide --------------------------------------------------------
_SIDE_TO_DB = {
    OrderSide.BUY: OrderSideDB.BUY,
    OrderSide.SELL: OrderSideDB.SELL,
}
_DB_TO_SIDE = {v: k for k, v in _SIDE_TO_DB.items()}


def order_side_to_db(side: OrderSide) -> OrderSideDB:
    return _SIDE_TO_DB[side]


def order_side_from_db(db_side: OrderSideDB) -> OrderSide:
    return _DB_TO_SIDE[db_side]


# -- OrderType --------------------------------------------------------
_OTYPE_TO_DB = {
    OrderType.MARKET: OrderTypeDB.MARKET,
    OrderType.LIMIT: OrderTypeDB.LIMIT,
    OrderType.STOP: OrderTypeDB.STOP,
    OrderType.STOP_LIMIT: OrderTypeDB.STOP_LIMIT,
}
_DB_TO_OTYPE = {v: k for k, v in _OTYPE_TO_DB.items()}


def order_type_to_db(otype: OrderType) -> OrderTypeDB:
    return _OTYPE_TO_DB.get(otype, OrderTypeDB.MARKET)


def order_type_from_db(db_otype: OrderTypeDB) -> OrderType:
    return _DB_TO_OTYPE.get(db_otype, OrderType.MARKET)


# -- OrderStatus ------------------------------------------------------
# Domain PENDING ↔ DB CREATED  (known mismatch -- aliased here)
_STATUS_TO_DB = {
    OrderStatus.PENDING: OrderStatusDB.CREATED,
    OrderStatus.SUBMITTED: OrderStatusDB.SUBMITTED,
    OrderStatus.ACCEPTED: OrderStatusDB.ACCEPTED,
    OrderStatus.FILLED: OrderStatusDB.FILLED,
    OrderStatus.PARTIALLY_FILLED: OrderStatusDB.PARTIALLY_FILLED,
    OrderStatus.CANCELLED: OrderStatusDB.CANCELLED,
    OrderStatus.REJECTED: OrderStatusDB.REJECTED,
    OrderStatus.EXPIRED: OrderStatusDB.EXPIRED,
}
_DB_TO_STATUS = {v: k for k, v in _STATUS_TO_DB.items()}


def order_status_to_db(status: OrderStatus) -> OrderStatusDB:
    return _STATUS_TO_DB.get(status, OrderStatusDB.CREATED)


def order_status_from_db(db_status: OrderStatusDB) -> OrderStatus:
    return _DB_TO_STATUS.get(db_status, OrderStatus.PENDING)


# -- StockType --------------------------------------------------------
_STYPE_TO_DB = {
    StockType.COMMON: StockTypeDB.COMMON,
    StockType.PREFERRED: StockTypeDB.PREFERRED,
    StockType.ETF: StockTypeDB.ETF,
    StockType.INDEX: StockTypeDB.INDEX,
}
_DB_TO_STYPE = {v: k for k, v in _STYPE_TO_DB.items()}


def stock_type_to_db(stype: StockType) -> StockTypeDB:
    return _STYPE_TO_DB.get(stype, StockTypeDB.COMMON)


def stock_type_from_db(db_stype: StockTypeDB) -> StockType:
    return _DB_TO_STYPE.get(db_stype, StockType.COMMON)


# -- MarketStatus -----------------------------------------------------
_MSTATUS_TO_DB = {
    MarketStatus.OPEN: MarketStatusDB.OPEN,
    MarketStatus.CLOSED: MarketStatusDB.CLOSED,
    MarketStatus.PRE_MARKET: MarketStatusDB.PRE_MARKET,
    MarketStatus.AFTER_HOURS: MarketStatusDB.AFTER_HOURS,
    MarketStatus.HALTED: MarketStatusDB.HALTED,
}
_DB_TO_MSTATUS = {v: k for k, v in _MSTATUS_TO_DB.items()}


def market_status_to_db(ms: MarketStatus) -> MarketStatusDB:
    return _MSTATUS_TO_DB.get(ms, MarketStatusDB.CLOSED)


def market_status_from_db(db_ms: MarketStatusDB) -> MarketStatus:
    return _DB_TO_MSTATUS.get(db_ms, MarketStatus.CLOSED)


# -- StrategyType -----------------------------------------------------
_STRTYPE_TO_DB = {
    StrategyType.MOMENTUM: StrategyTypeDB.MOMENTUM,
    StrategyType.MEAN_REVERSION: StrategyTypeDB.MEAN_REVERSION,
    StrategyType.BREAKOUT: StrategyTypeDB.BREAKOUT,
    StrategyType.ARBITRAGE: StrategyTypeDB.ARBITRAGE,
    StrategyType.PAIRS_TRADING: StrategyTypeDB.PAIRS_TRADING,
    StrategyType.NEWS_BASED: StrategyTypeDB.NEWS_BASED,
    StrategyType.AI_DRIVEN: StrategyTypeDB.AI_DRIVEN,
    StrategyType.META_STRATEGY: StrategyTypeDB.META_STRATEGY,
    StrategyType.CUSTOM: StrategyTypeDB.CUSTOM,
}
_DB_TO_STRTYPE = {v: k for k, v in _STRTYPE_TO_DB.items()}


def strategy_type_to_db(st: StrategyType) -> StrategyTypeDB:
    return _STRTYPE_TO_DB.get(st, StrategyTypeDB.MOMENTUM)


def strategy_type_from_db(db_st: StrategyTypeDB) -> StrategyType:
    return _DB_TO_STRTYPE.get(db_st, StrategyType.MOMENTUM)


# -- StrategyStatus ---------------------------------------------------
_STRSTATUS_TO_DB = {
    StrategyStatus.DRAFT: StrategyStatusDB.DRAFT,
    StrategyStatus.ACTIVE: StrategyStatusDB.ACTIVE,
    StrategyStatus.PAUSED: StrategyStatusDB.PAUSED,
    StrategyStatus.STOPPED: StrategyStatusDB.STOPPED,
    StrategyStatus.ARCHIVED: StrategyStatusDB.ARCHIVED,
}
_DB_TO_STRSTATUS = {v: k for k, v in _STRSTATUS_TO_DB.items()}


def strategy_status_to_db(ss: StrategyStatus) -> StrategyStatusDB:
    return _STRSTATUS_TO_DB.get(ss, StrategyStatusDB.DRAFT)


def strategy_status_from_db(db_ss: StrategyStatusDB) -> StrategyStatus:
    return _DB_TO_STRSTATUS.get(db_ss, StrategyStatus.DRAFT)
