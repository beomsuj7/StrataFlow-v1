"""
Symbol Mapping Repository

Provides lookup and upsert operations for the ``symbol_mappings`` table,
including DART corp_code caching to avoid redundant DART API calls.
"""
from typing import List, Optional

from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.models import SymbolMapping
from shared.core.logger import get_logger

logger = get_logger(__name__)


class SymbolMappingRepository:
    """Repository for symbol mapping CRUD operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------

    async def get_by_standard_code(self, standard_code: str) -> Optional[SymbolMapping]:
        """Return a mapping by its 6-digit standard code (primary key)."""
        result = await self.session.execute(
            select(SymbolMapping).where(SymbolMapping.standard_code == standard_code)
        )
        return result.scalar_one_or_none()

    async def get_dart_corp_code(self, standard_code: str) -> Optional[str]:
        """Return cached DART corp_code for a stock, or ``None``."""
        result = await self.session.execute(
            select(SymbolMapping.dart_corp_code).where(
                SymbolMapping.standard_code == standard_code
            )
        )
        row = result.scalar_one_or_none()
        return row if row else None

    async def search(
        self,
        query: str,
        *,
        active_only: bool = True,
        limit: int = 20,
    ) -> List[SymbolMapping]:
        """Search symbol mappings by name, code, or ISIN (partial match)."""
        like_q = f"%{query}%"
        stmt = select(SymbolMapping).where(
            or_(
                SymbolMapping.standard_code.ilike(like_q),
                SymbolMapping.ticker_name.ilike(like_q),
                SymbolMapping.short_code.ilike(like_q),
                SymbolMapping.isin_code.ilike(like_q),
            )
        )
        if active_only:
            stmt = stmt.where(SymbolMapping.is_active.is_(True))
        stmt = stmt.limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------

    async def upsert_dart_corp_code(
        self, standard_code: str, dart_corp_code: str
    ) -> bool:
        """Cache a DART corp_code for a given stock.

        If the mapping row exists, update ``dart_corp_code``.
        Returns True on success, False when the standard_code doesn't exist.
        """
        mapping = await self.get_by_standard_code(standard_code)
        if mapping is None:
            logger.debug(
                "No symbol_mapping found for %s -- cannot cache dart_corp_code",
                standard_code,
            )
            return False

        mapping.dart_corp_code = dart_corp_code
        await self.session.commit()
        logger.debug(
            "Cached DART corp_code %s for %s", dart_corp_code, standard_code
        )
        return True
