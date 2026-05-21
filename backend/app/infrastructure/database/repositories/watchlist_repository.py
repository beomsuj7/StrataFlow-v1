"""
Watchlist SQL Repository -- SQLAlchemy 구현

Infrastructure 계층: IWatchlistRepository 인터페이스의 PostgreSQL 구현체.
Redis 캐시가 유실되더라도 데이터 영속성을 보장한다.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import and_, delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.exceptions import DatabaseError
from shared.core.logger import get_logger
from shared.database.models.watchlist import Watchlist, watchlist_items
from app.domain.entities.watchlist import (
    DEFAULT_COLOR,
    DEFAULT_LIST_ID,
    WatchlistGroup,
    WatchlistSymbol,
)
from shared.core.timezone import KST
from app.domain.repositories.watchlist_repository import IWatchlistRepository

logger = get_logger(__name__)


class WatchlistSqlRepository(IWatchlistRepository):
    """IWatchlistRepository의 SQLAlchemy 구현체.

    Args:
        session: 비동기 SQLAlchemy 세션.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # GET DEFAULT
    # ------------------------------------------------------------------

    async def get_default(self, user_id: int) -> Optional[WatchlistGroup]:
        result = await self._session.execute(
            select(Watchlist).where(
                and_(Watchlist.user_id == user_id, Watchlist.is_default.is_(True))
            )
        )
        model = result.scalars().first()
        if model is None:
            return None
        symbols = await self._get_symbols(model.watchlist_id)
        return self._to_entity(model, symbols)

    # ------------------------------------------------------------------
    # SAVE
    # ------------------------------------------------------------------

    async def save(self, group: WatchlistGroup) -> WatchlistGroup:
        try:
            if group.list_id == DEFAULT_LIST_ID:
                return await self._save_default(group)
            return await self._save_custom(group)
        except Exception as e:
            await self._session.rollback()
            logger.error("관심목록 저장 실패", error=str(e))
            raise DatabaseError(f"관심목록 저장 실패: {e}") from e

    async def _save_default(self, group: WatchlistGroup) -> WatchlistGroup:
        result = await self._session.execute(
            select(Watchlist).where(
                and_(Watchlist.user_id == group.user_id, Watchlist.is_default.is_(True))
            )
        )
        model = result.scalars().first()

        if model is None:
            model = Watchlist(
                user_id=group.user_id,
                name=group.name,
                description=group.description,
                color=group.color or DEFAULT_COLOR,
                icon=group.icon,
                is_default=True,
            )
            self._session.add(model)
            await self._session.flush()
        else:
            model.name = group.name
            model.description = group.description
            model.color = group.color or DEFAULT_COLOR
            model.icon = group.icon
            model.updated_at = datetime.now(KST)

        await self._sync_symbols(model.watchlist_id, group)
        await self._session.commit()
        await self._session.refresh(model)

        symbols = await self._get_symbols(model.watchlist_id)
        return self._to_entity(model, symbols)

    async def _save_custom(self, group: WatchlistGroup) -> WatchlistGroup:
        # Try to find existing by matching list_id stored in description field hack
        # or by exact name match for this user
        existing = await self._find_custom_model(group.user_id, group.list_id)

        if existing is None:
            existing = Watchlist(
                user_id=group.user_id,
                name=group.name,
                description=group.list_id,  # store list_id in description temporarily
                color=group.color or DEFAULT_COLOR,
                icon=group.icon,
                is_default=False,
            )
            self._session.add(existing)
            await self._session.flush()
        else:
            existing.name = group.name
            existing.color = group.color or DEFAULT_COLOR
            existing.icon = group.icon
            existing.updated_at = datetime.now(KST)

        await self._sync_symbols(existing.watchlist_id, group)
        await self._session.commit()
        await self._session.refresh(existing)

        symbols = await self._get_symbols(existing.watchlist_id)
        return self._to_entity(existing, symbols, list_id_override=group.list_id)

    # ------------------------------------------------------------------
    # GET BY ID
    # ------------------------------------------------------------------

    async def get_by_id(
        self, user_id: int, list_id: str
    ) -> Optional[WatchlistGroup]:
        if list_id == DEFAULT_LIST_ID:
            return await self.get_default(user_id)

        model = await self._find_custom_model(user_id, list_id)
        if model is None:
            return None
        symbols = await self._get_symbols(model.watchlist_id)
        return self._to_entity(model, symbols, list_id_override=list_id)

    # ------------------------------------------------------------------
    # LIST BY USER
    # ------------------------------------------------------------------

    async def list_by_user(self, user_id: int) -> List[WatchlistGroup]:
        result = await self._session.execute(
            select(Watchlist)
            .where(Watchlist.user_id == user_id)
            .order_by(Watchlist.is_default.desc(), Watchlist.sort_order, Watchlist.created_at)
        )
        models = result.scalars().all()

        groups: List[WatchlistGroup] = []
        for m in models:
            symbols = await self._get_symbols(m.watchlist_id)
            lid = DEFAULT_LIST_ID if m.is_default else (m.description or str(m.watchlist_id))
            groups.append(self._to_entity(m, symbols, list_id_override=lid))
        return groups

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------

    async def delete(self, user_id: int, list_id: str) -> bool:
        if list_id == DEFAULT_LIST_ID:
            return False

        model = await self._find_custom_model(user_id, list_id)
        if model is None:
            return False

        try:
            await self._session.execute(
                delete(watchlist_items).where(
                    watchlist_items.c.watchlist_id == model.watchlist_id
                )
            )
            await self._session.delete(model)
            await self._session.commit()
            return True
        except Exception as e:
            await self._session.rollback()
            logger.error("관심목록 삭제 실패", error=str(e))
            raise DatabaseError(f"관심목록 삭제 실패: {e}") from e

    # ------------------------------------------------------------------
    # COUNT
    # ------------------------------------------------------------------

    async def count_by_user(self, user_id: int) -> int:
        result = await self._session.execute(
            select(func.count()).select_from(Watchlist).where(
                Watchlist.user_id == user_id
            )
        )
        return result.scalar_one()

    # ------------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------------

    async def _get_symbols(self, watchlist_id: int) -> List[WatchlistSymbol]:
        result = await self._session.execute(
            select(
                watchlist_items.c.symbol,
                watchlist_items.c.added_at,
                watchlist_items.c.sort_order,
            )
            .where(watchlist_items.c.watchlist_id == watchlist_id)
            .order_by(watchlist_items.c.sort_order, watchlist_items.c.added_at)
        )
        return [
            WatchlistSymbol(
                symbol=row.symbol,
                added_at=row.added_at or datetime.now(KST),
                sort_order=row.sort_order or 0,
            )
            for row in result.all()
        ]

    async def _sync_symbols(
        self, watchlist_id: int, group: WatchlistGroup
    ) -> None:
        """DB의 watchlist_items를 WatchlistGroup의 symbols와 동기화한다."""
        # Delete existing
        await self._session.execute(
            delete(watchlist_items).where(
                watchlist_items.c.watchlist_id == watchlist_id
            )
        )
        # Insert new
        for ws in group.symbols:
            await self._session.execute(
                insert(watchlist_items).values(
                    watchlist_id=watchlist_id,
                    symbol=ws.symbol,
                    added_at=ws.added_at,
                    sort_order=ws.sort_order,
                )
            )

    async def _find_custom_model(
        self, user_id: int, list_id: str
    ) -> Optional[Watchlist]:
        """list_id를 description 필드에서 찾아 커스텀 관심목록을 조회한다."""
        result = await self._session.execute(
            select(Watchlist).where(
                and_(
                    Watchlist.user_id == user_id,
                    Watchlist.is_default.is_(False),
                    Watchlist.description == list_id,
                )
            )
        )
        return result.scalars().first()

    @staticmethod
    def _to_entity(
        model: Watchlist,
        symbols: List[WatchlistSymbol],
        list_id_override: Optional[str] = None,
    ) -> WatchlistGroup:
        return WatchlistGroup(
            list_id=list_id_override or (DEFAULT_LIST_ID if model.is_default else str(model.watchlist_id)),
            user_id=model.user_id,
            name=model.name,
            description=model.description,
            color=model.color or DEFAULT_COLOR,
            icon=model.icon,
            symbols=symbols,
            is_default=model.is_default,
            created_at=model.created_at or datetime.now(KST),
            updated_at=model.updated_at or datetime.now(KST),
        )
