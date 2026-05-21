"""
Paper Trade Repository
======================

Repository for paper trading operations using the shared trading models.

Maps paper trading domain entities to unified AccountModel, OrderModel,
PositionModel, OrderFillModel, and BalanceSnapshotModel ??eliminating the
need for separate paper_* tables.

Mapping:
- PaperTradingAccount ??AccountModel (is_real_account=False)
- PaperOrder ??OrderModel (uuid = order_id)
- PaperPosition ??PositionModel (uuid = position_id)
- PaperTrade ??OrderFillModel (external_fill_id = trade_id)
- PaperBalanceSnapshot ??BalanceSnapshotModel
"""
from typing import List, Optional, Dict
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc
from sqlalchemy.exc import IntegrityError

from shared.database.models.trading import (
    AccountModel,
    OrderModel,
    OrderFillModel,
    PositionModel,
    BalanceSnapshotModel,
)
from shared.core.timezone import KST
from tradingbot.app.paper_trading.engine import (
    PaperTradingAccount,
    PaperOrder,
    PaperPosition,
    PaperTrade,
    PaperBalanceSnapshot,
    PaperOrderSide,
    PaperOrderType,
    PaperOrderStatus,
)
from shared.core.logger import get_logger

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """(docstring)"""
    return datetime.now(KST)


def _to_decimal(v) -> Decimal:
    """Safely convert a value to Decimal."""
    if v is None:
        return Decimal("0")
    if isinstance(v, Decimal):
        return v
    return Decimal(str(v))


class PaperTradeRepository:
    """
    Repository for paper trading data persistence using shared trading models.
    
    String-based paper IDs are stored in the shared models' natural-key fields:
      account_id  ?? AccountModel.account_number
      order_id    ?? OrderModel.uuid
      position_id ?? PositionModel.uuid
      trade_id    ?? OrderFillModel.external_fill_id
    """
    
    def __init__(self, session: AsyncSession):
        self.session = session
        # Cache: paper string ID ??DB integer PK
        self._account_pk: Dict[str, int] = {}
        self._order_pk: Dict[str, int] = {}
    
    # ==================== Internal ID Resolution ====================
    
    async def _resolve_account_pk(self, account_id: str) -> Optional[int]:
        """(docstring)"""
        if account_id in self._account_pk:
            return self._account_pk[account_id]
        stmt = select(AccountModel.id).where(
            AccountModel.account_number == account_id
        )
        result = await self.session.execute(stmt)
        pk = result.scalar_one_or_none()
        if pk is not None:
            self._account_pk[account_id] = pk
        return pk
    
    async def _resolve_order_pk(self, order_id: str) -> Optional[int]:
        """(docstring)"""
        if order_id in self._order_pk:
            return self._order_pk[order_id]
        stmt = select(OrderModel.id).where(OrderModel.uuid == order_id)
        result = await self.session.execute(stmt)
        pk = result.scalar_one_or_none()
        if pk is not None:
            self._order_pk[order_id] = pk
        return pk
    
    # ==================== Account Operations ====================
    
    async def get_account(self, account_id: str) -> Optional[PaperTradingAccount]:
        try:
            stmt = select(AccountModel).where(
                and_(
                    AccountModel.account_number == account_id,
                    AccountModel.is_real_account.is_(False),
                )
            )
            result = await self.session.execute(stmt)
            model = result.scalar_one_or_none()
            if not model:
                return None
            self._account_pk[account_id] = model.id
            return self._account_to_entity(model)
        except Exception as e:
            logger.error("Failed to get account %s: %s", account_id, e)
            raise
    
    async def save_account(self, account: PaperTradingAccount) -> PaperTradingAccount:
        try:
            stmt = select(AccountModel).where(
                AccountModel.account_number == account.account_id
            )
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing:
                existing.cash_balance = _to_decimal(account.current_balance)
                existing.available_cash = _to_decimal(account.buying_power)
                existing.total_equity = _to_decimal(account.total_equity)
                existing.realized_pnl = _to_decimal(account.realized_pnl)
                existing.unrealized_pnl = _to_decimal(account.unrealized_pnl)
                existing.updated_at = _now_kst()
                self._account_pk[account.account_id] = existing.id
            else:
                model = AccountModel(
                    uuid=account.account_id,
                    user_id=1,  # admin user
                    account_number=account.account_id,
                    account_name=f"Paper Trading ({account.account_id})",
                    account_type="STOCK",
                    broker="PAPER",
                    initial_balance=_to_decimal(account.initial_balance),
                    cash_balance=_to_decimal(account.current_balance),
                    available_cash=_to_decimal(account.buying_power),
                    total_equity=_to_decimal(account.total_equity),
                    realized_pnl=_to_decimal(account.realized_pnl),
                    unrealized_pnl=_to_decimal(account.unrealized_pnl),
                    is_active=True,
                    is_real_account=False,
                    created_at=account.created_at,
                    updated_at=account.updated_at,
                )
                self.session.add(model)
                await self.session.flush()
                self._account_pk[account.account_id] = model.id
            
            await self.session.commit()
            logger.info("Saved paper account: %s", account.account_id)
            return account
        except IntegrityError:
            await self.session.rollback()
            logger.error("Account save integrity error: %s", account.account_id)
            raise
        except Exception:
            await self.session.rollback()
            raise
    
    async def delete_account(self, account_id: str) -> bool:
        try:
            stmt = select(AccountModel).where(
                AccountModel.account_number == account_id
            )
            result = await self.session.execute(stmt)
            model = result.scalar_one_or_none()
            if not model:
                return False
            await self.session.delete(model)
            await self.session.commit()
            self._account_pk.pop(account_id, None)
            return True
        except Exception:
            await self.session.rollback()
            logger.error("Failed to delete account: %s", account_id)
            raise
    
    # ==================== Order Operations ====================
    
    async def save_order(self, order: PaperOrder) -> PaperOrder:
        try:
            account_pk = await self._resolve_account_pk(order.account_id)
            if account_pk is None:
                raise ValueError(f"Account {order.account_id} not found in DB")
            
            stmt = select(OrderModel).where(OrderModel.uuid == order.order_id)
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing:
                existing.filled_quantity = order.filled_quantity
                existing.average_fill_price = _to_decimal(order.avg_fill_price) if order.avg_fill_price else None
                existing.commission = _to_decimal(order.commission)
                existing.tax = _to_decimal(order.tax)
                existing.status = order.status.value
                existing.updated_at = order.updated_at
                existing.filled_at = order.filled_at
                self._order_pk[order.order_id] = existing.id
            else:
                model = OrderModel(
                    uuid=order.order_id,
                    account_id=account_pk,
                    symbol=order.symbol,
                    order_type=order.order_type.value,
                    order_side=order.side.value,
                    quantity=order.quantity,
                    filled_quantity=order.filled_quantity,
                    price=_to_decimal(order.price) if order.price else None,
                    stop_price=_to_decimal(order.stop_price) if order.stop_price else None,
                    average_fill_price=_to_decimal(order.avg_fill_price) if order.avg_fill_price else None,
                    commission=_to_decimal(order.commission),
                    tax=_to_decimal(order.tax),
                    status=order.status.value,
                    created_at=order.created_at,
                    updated_at=order.updated_at,
                    filled_at=order.filled_at,
                )
                self.session.add(model)
                await self.session.flush()
                self._order_pk[order.order_id] = model.id
            
            await self.session.commit()
            logger.debug("Saved order: %s", order.order_id)
            return order
        except Exception:
            await self.session.rollback()
            logger.error("Failed to save order: %s", order.order_id)
            raise
    
    async def get_order(self, order_id: str) -> Optional[PaperOrder]:
        try:
            stmt = select(OrderModel).where(OrderModel.uuid == order_id)
            result = await self.session.execute(stmt)
            model = result.scalar_one_or_none()
            if not model:
                return None
            return self._order_to_entity(model)
        except Exception:
            logger.error("Failed to get order: %s", order_id)
            raise
    
    async def list_orders(
        self,
        account_id: str,
        status: Optional[str] = None,
        symbol: Optional[str] = None,
        limit: int = 100,
    ) -> List[PaperOrder]:
        try:
            account_pk = await self._resolve_account_pk(account_id)
            if account_pk is None:
                return []
            
            stmt = select(OrderModel).where(OrderModel.account_id == account_pk)
            if status:
                stmt = stmt.where(OrderModel.status == status)
            if symbol:
                stmt = stmt.where(OrderModel.symbol == symbol)
            stmt = stmt.order_by(desc(OrderModel.created_at)).limit(limit)
            
            result = await self.session.execute(stmt)
            return [self._order_to_entity(m) for m in result.scalars().all()]
        except Exception:
            logger.error("Failed to list orders for account: %s", account_id)
            raise
    
    # ==================== Position Operations ====================
    
    async def save_position(self, position: PaperPosition) -> PaperPosition:
        try:
            account_pk = await self._resolve_account_pk(position.account_id)
            if account_pk is None:
                raise ValueError(f"Account {position.account_id} not found in DB")
            
            # Look up by account + symbol (not UUID) to avoid duplicates across sessions
            stmt = select(PositionModel).where(
                and_(
                    PositionModel.account_id == account_pk,
                    PositionModel.symbol == position.symbol,
                    PositionModel.closed_at.is_(None),
                )
            )
            result = await self.session.execute(stmt)
            existing = result.scalar_one_or_none()
            
            if existing:
                existing.quantity = position.quantity
                existing.average_price = _to_decimal(position.avg_entry_price)
                existing.current_price = _to_decimal(position.current_price)
                existing.unrealized_pnl = _to_decimal(position.unrealized_pnl)
                existing.realized_pnl = _to_decimal(position.realized_pnl)
                existing.total_commission = _to_decimal(position.total_commission)
                existing.total_tax = _to_decimal(position.total_tax)
                existing.last_updated = _now_kst()
                existing.closed_at = position.closed_at
            else:
                model = PositionModel(
                    uuid=position.position_id,
                    account_id=account_pk,
                    symbol=position.symbol,
                    quantity=position.quantity,
                    average_price=_to_decimal(position.avg_entry_price),
                    current_price=_to_decimal(position.current_price),
                    unrealized_pnl=_to_decimal(position.unrealized_pnl),
                    realized_pnl=_to_decimal(position.realized_pnl),
                    total_commission=_to_decimal(position.total_commission),
                    total_tax=_to_decimal(position.total_tax),
                    opened_at=position.opened_at,
                    closed_at=position.closed_at,
                )
                self.session.add(model)
            
            await self.session.commit()
            logger.debug("Saved position: %s", position.symbol)
            return position
        except Exception:
            await self.session.rollback()
            logger.error("Failed to save position: %s", position.position_id)
            raise
    
    async def get_position(self, account_id: str, symbol: str) -> Optional[PaperPosition]:
        try:
            account_pk = await self._resolve_account_pk(account_id)
            if account_pk is None:
                return None
            
            stmt = select(PositionModel).where(
                and_(
                    PositionModel.account_id == account_pk,
                    PositionModel.symbol == symbol,
                    PositionModel.closed_at.is_(None),
                )
            )
            result = await self.session.execute(stmt)
            model = result.scalar_one_or_none()
            if not model:
                return None
            return self._position_to_entity(model, account_id)
        except Exception:
            logger.error("Failed to get position %s for %s", symbol, account_id)
            raise
    
    async def get_positions(
        self, account_id: str, include_closed: bool = False
    ) -> List[PaperPosition]:
        try:
            account_pk = await self._resolve_account_pk(account_id)
            if account_pk is None:
                return []
            
            stmt = select(PositionModel).where(
                PositionModel.account_id == account_pk
            )
            if not include_closed:
                stmt = stmt.where(PositionModel.closed_at.is_(None))
            
            result = await self.session.execute(stmt)
            return [
                self._position_to_entity(m, account_id)
                for m in result.scalars().all()
            ]
        except Exception:
            logger.error("Failed to get positions for %s", account_id)
            raise
    
    # ==================== Trade Operations ====================
    
    async def save_trade(self, trade: PaperTrade) -> PaperTrade:
        try:
            order_pk = await self._resolve_order_pk(trade.order_id)
            if order_pk is None:
                raise ValueError(f"Order {trade.order_id} not found in DB")
            
            model = OrderFillModel(
                order_id=order_pk,
                fill_quantity=trade.quantity,
                fill_price=_to_decimal(trade.price),
                commission=_to_decimal(trade.commission),
                tax=_to_decimal(trade.tax),
                external_fill_id=trade.trade_id,
                filled_at=trade.timestamp,
            )
            self.session.add(model)
            await self.session.commit()
            logger.debug("Saved trade: %s", trade.trade_id)
            return trade
        except Exception:
            await self.session.rollback()
            logger.error("Failed to save trade: %s", trade.trade_id)
            raise
    
    async def get_trades(
        self,
        account_id: str,
        symbol: Optional[str] = None,
        limit: int = 100,
    ) -> List[PaperTrade]:
        try:
            account_pk = await self._resolve_account_pk(account_id)
            if account_pk is None:
                return []
            
            # Join OrderFillModel ??OrderModel to get symbol/side/account
            stmt = (
                select(OrderFillModel, OrderModel)
                .join(OrderModel, OrderFillModel.order_id == OrderModel.id)
                .where(OrderModel.account_id == account_pk)
            )
            if symbol:
                stmt = stmt.where(OrderModel.symbol == symbol)
            stmt = stmt.order_by(desc(OrderFillModel.filled_at)).limit(limit)
            
            result = await self.session.execute(stmt)
            rows = result.all()
            
            return [
                self._fill_to_trade_entity(fill, order, account_id)
                for fill, order in rows
            ]
        except Exception:
            logger.error("Failed to get trades for %s", account_id)
            raise
    
    # ==================== Balance Snapshot Operations ====================
    
    async def save_snapshot(self, snapshot: PaperBalanceSnapshot) -> PaperBalanceSnapshot:
        try:
            account_pk = await self._resolve_account_pk(snapshot.account_id)
            if account_pk is None:
                raise ValueError(f"Account {snapshot.account_id} not found in DB")
            
            model = BalanceSnapshotModel(
                account_id=account_pk,
                balance=_to_decimal(snapshot.balance),
                equity=_to_decimal(snapshot.equity),
                positions_value=_to_decimal(snapshot.positions_value),
                realized_pnl=_to_decimal(snapshot.realized_pnl),
                unrealized_pnl=_to_decimal(snapshot.unrealized_pnl),
                timestamp=snapshot.timestamp,
            )
            self.session.add(model)
            await self.session.commit()
            logger.debug("Saved snapshot for account: %s", snapshot.account_id)
            return snapshot
        except Exception:
            await self.session.rollback()
            logger.error("Failed to save snapshot for %s", snapshot.account_id)
            raise
    
    async def get_snapshots(
        self, account_id: str, limit: int = 100
    ) -> List[PaperBalanceSnapshot]:
        try:
            account_pk = await self._resolve_account_pk(account_id)
            if account_pk is None:
                return []
            
            stmt = (
                select(BalanceSnapshotModel)
                .where(BalanceSnapshotModel.account_id == account_pk)
                .order_by(desc(BalanceSnapshotModel.timestamp))
                .limit(limit)
            )
            result = await self.session.execute(stmt)
            return [
                self._snapshot_to_entity(m, account_id)
                for m in result.scalars().all()
            ]
        except Exception:
            logger.error("Failed to get snapshots for %s", account_id)
            raise
    
    # ==================== Entity Conversion Methods ====================
    
    def _account_to_entity(self, model: AccountModel) -> PaperTradingAccount:
        return PaperTradingAccount(
            account_id=model.account_number,
            initial_balance=model.initial_balance,
            current_balance=model.cash_balance,
            buying_power=model.available_cash,
            total_equity=model.total_equity,
            realized_pnl=model.realized_pnl,
            unrealized_pnl=model.unrealized_pnl,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
    
    def _order_to_entity(self, model: OrderModel) -> PaperOrder:
        return PaperOrder(
            order_id=model.uuid,
            account_id=model.account.account_number if model.account else str(model.account_id),
            symbol=model.symbol,
            side=PaperOrderSide(model.order_side),
            order_type=PaperOrderType(model.order_type),
            quantity=model.quantity,
            price=model.price,
            stop_price=model.stop_price,
            filled_quantity=model.filled_quantity,
            remaining_quantity=model.quantity - model.filled_quantity,
            status=PaperOrderStatus(model.status),
            avg_fill_price=model.average_fill_price,
            commission=model.commission or Decimal("0"),
            tax=model.tax or Decimal("0"),
            created_at=model.created_at,
            updated_at=model.updated_at,
            filled_at=model.filled_at,
        )
    
    def _position_to_entity(
        self, model: PositionModel, account_id: str
    ) -> PaperPosition:
        return PaperPosition(
            position_id=model.uuid,
            account_id=account_id,
            symbol=model.symbol,
            quantity=model.quantity,
            avg_entry_price=model.average_price,
            current_price=model.current_price or Decimal("0"),
            unrealized_pnl=model.unrealized_pnl or Decimal("0"),
            realized_pnl=model.realized_pnl or Decimal("0"),
            total_commission=model.total_commission or Decimal("0"),
            total_tax=model.total_tax or Decimal("0"),
            opened_at=model.opened_at,
            updated_at=model.last_updated,
            closed_at=model.closed_at,
        )
    
    def _fill_to_trade_entity(
        self,
        fill: OrderFillModel,
        order: OrderModel,
        account_id: str,
    ) -> PaperTrade:
        return PaperTrade(
            trade_id=fill.external_fill_id or f"fill_{fill.id}",
            order_id=order.uuid,
            account_id=account_id,
            symbol=order.symbol,
            side=PaperOrderSide(order.order_side),
            quantity=fill.fill_quantity,
            price=fill.fill_price,
            commission=fill.commission or Decimal("0"),
            tax=fill.tax or Decimal("0"),
            timestamp=fill.filled_at,
        )
    
    def _snapshot_to_entity(
        self, model: BalanceSnapshotModel, account_id: str
    ) -> PaperBalanceSnapshot:
        return PaperBalanceSnapshot(
            snapshot_id=f"snap_{model.id}",
            account_id=account_id,
            balance=model.balance,
            equity=model.equity,
            positions_value=model.positions_value,
            realized_pnl=model.realized_pnl,
            unrealized_pnl=model.unrealized_pnl,
            timestamp=model.timestamp,
        )
