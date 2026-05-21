"""
Trading Journal Repository

CRUD operations for TradingJournalModel entries.
Used by the backend ``/trading/journal`` router for structured trade
journal management.
"""
from datetime import datetime, timezone
from typing import List, Optional
import uuid

from sqlalchemy import select, and_, desc
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models import TradingJournalModel
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class TradingJournalRepository:
    """Repository for trade journal CRUD operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_entry(
        self,
        *,
        symbol: str,
        side: str,
        quantity: int,
        price: float,
        strategy: str,
        notes: Optional[str] = None,
        trigger_condition: Optional[str] = None,
        trigger_indicator_values: Optional[dict] = None,
        market_conditions: Optional[dict] = None,
    ) -> TradingJournalModel:
        """
        Create a new journal entry.

        Returns the persisted ``TradingJournalModel`` with its generated ID.
        """
        entry = TradingJournalModel(
            entry_id=uuid.uuid4().hex,
            timestamp=_now_kst(),
            symbol=symbol,
            side=side.upper(),
            quantity=quantity,
            price=price,
            strategy=strategy,
            status="PENDING",
            notes=notes,
            trigger_condition=trigger_condition,
            trigger_indicator_values=trigger_indicator_values,
            market_conditions=market_conditions,
        )
        self.session.add(entry)
        await self.session.commit()
        await self.session.refresh(entry)
        logger.info("Created journal entry %s for %s", entry.entry_id, symbol)
        return entry

    async def get_entries(
        self,
        *,
        symbol: Optional[str] = None,
        strategy: Optional[str] = None,
        limit: int = 50,
    ) -> List[TradingJournalModel]:
        """
        List journal entries, newest first.

        Optionally filter by ``symbol`` and/or ``strategy``.
        """
        conditions = []
        if symbol:
            conditions.append(TradingJournalModel.symbol == symbol)
        if strategy:
            conditions.append(TradingJournalModel.strategy == strategy)

        stmt = (
            select(TradingJournalModel)
            .where(and_(*conditions) if conditions else True)
            .order_by(desc(TradingJournalModel.timestamp))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_entry_by_id(self, entry_id: str) -> Optional[TradingJournalModel]:
        """Fetch a single entry by its unique ``entry_id``."""
        stmt = select(TradingJournalModel).where(
            TradingJournalModel.entry_id == entry_id
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def update_entry(
        self,
        entry_id: str,
        *,
        notes: Optional[str] = None,
        realized_pnl: Optional[float] = None,
        pnl_percentage: Optional[float] = None,
        status: Optional[str] = None,
        executed_price: Optional[float] = None,
        commission: Optional[float] = None,
        tax: Optional[float] = None,
    ) -> Optional[TradingJournalModel]:
        """
        Partially update a journal entry.

        Only non-``None`` fields are written. Returns the updated model
        or ``None`` if ``entry_id`` was not found.
        """
        entry = await self.get_entry_by_id(entry_id)
        if not entry:
            return None

        if notes is not None:
            entry.notes = notes
        if realized_pnl is not None:
            entry.realized_pnl = realized_pnl
        if pnl_percentage is not None:
            entry.pnl_percentage = pnl_percentage
        if status is not None:
            entry.status = status
        if executed_price is not None:
            entry.executed_price = executed_price
        if commission is not None:
            entry.commission = commission
        if tax is not None:
            entry.tax = tax

        entry.updated_at = _now_kst()
        await self.session.commit()
        await self.session.refresh(entry)
        logger.info("Updated journal entry %s", entry_id)
        return entry

    async def delete_entry(self, entry_id: str) -> bool:
        """Delete a journal entry. Returns True if deleted."""
        entry = await self.get_entry_by_id(entry_id)
        if not entry:
            return False
        await self.session.delete(entry)
        await self.session.commit()
        logger.info("Deleted journal entry %s", entry_id)
        return True
