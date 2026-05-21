"""
Watchlist Application Service

관심목록 CRUD를 조율하는 Application Layer 서비스.
도메인 엔티티의 비즈니스 로직과 저장소를 오케스트레이션한다.

기존 라우터의 484줄 Fat Controller에 포함되었던 비즈니스 로직을 추출하여
단일 책임 원칙을 준수한다.
"""
from __future__ import annotations

import uuid
from typing import Dict, List, Optional

from shared.core.exceptions import RecordNotFoundError, ValidationError
from shared.core.logger import get_logger
from app.domain.entities.watchlist import (
    DEFAULT_LIST_ID,
    MAX_WATCHLISTS_PER_USER,
    WatchlistGroup,
)
from app.domain.repositories.watchlist_repository import IWatchlistRepository

logger = get_logger(__name__)


class WatchlistService:
    """관심목록 Application Service.

    Attributes:
        _repository: 관심목록 저장소 인터페이스 (DI 주입).
    """

    def __init__(self, repository: IWatchlistRepository) -> None:
        self._repository = repository

    # ------------------------------------------------------------------
    # DEFAULT WATCHLIST (프론트엔드에서 주로 사용)
    # ------------------------------------------------------------------

    async def get_default_watchlist(self, user_id: int) -> WatchlistGroup:
        """사용자의 기본 관심목록을 조회한다.

        없으면 기본 종목으로 자동 생성한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            기본 WatchlistGroup.
        """
        group = await self._repository.get_default(user_id)
        if group is None:
            group = WatchlistGroup.create_default(user_id)
            group = await self._repository.save(group)
            logger.info(
                "Default watchlist created for user %d with %d symbols",
                user_id,
                group.count,
            )
        return group

    async def add_symbol(self, user_id: int, symbol: str) -> tuple[WatchlistGroup, bool]:
        """기본 관심목록에 종목을 추가한다.

        Args:
            user_id: 사용자 ID.
            symbol: 종목 코드.

        Returns:
            (갱신된 WatchlistGroup, 신규 추가 여부).
            이미 존재하는 심볼이면 False.

        Raises:
            ValidationError: 종목 수 초과 시.
        """
        group = await self.get_default_watchlist(user_id)

        try:
            added = group.add_symbol(symbol)
        except ValueError as e:
            raise ValidationError(str(e)) from e

        if added:
            await self._repository.save(group)
            logger.info("User %d added %s to default watchlist", user_id, symbol)

        return group, added

    async def remove_symbol(self, user_id: int, symbol: str) -> WatchlistGroup:
        """기본 관심목록에서 종목을 제거한다.

        Args:
            user_id: 사용자 ID.
            symbol: 종목 코드.

        Returns:
            갱신된 WatchlistGroup.

        Raises:
            RecordNotFoundError: 종목이 관심목록에 없을 때.
        """
        group = await self.get_default_watchlist(user_id)
        removed = group.remove_symbol(symbol)

        if not removed:
            raise RecordNotFoundError(
                "WatchlistSymbol", symbol.strip().upper()
            )

        await self._repository.save(group)
        logger.info("User %d removed %s from default watchlist", user_id, symbol)
        return group

    # ------------------------------------------------------------------
    # MULTI-WATCHLIST CRUD
    # ------------------------------------------------------------------

    async def get_all_lists(self, user_id: int) -> List[WatchlistGroup]:
        """사용자의 모든 관심목록 그룹을 조회한다.

        없으면 기본 관심목록을 자동 생성하여 반환한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            WatchlistGroup 목록.
        """
        groups = await self._repository.list_by_user(user_id)
        if not groups:
            default = WatchlistGroup.create_default(user_id)
            await self._repository.save(default)
            return [default]
        return groups

    async def create_list(
        self,
        user_id: int,
        name: str,
        description: Optional[str] = None,
        color: Optional[str] = None,
        icon: Optional[str] = None,
    ) -> WatchlistGroup:
        """새 관심목록 그룹을 생성한다.

        Args:
            user_id: 사용자 ID.
            name: 그룹 이름.
            description: 설명.
            color: 색상 (#RRGGBB).
            icon: 아이콘.

        Returns:
            생성된 WatchlistGroup.

        Raises:
            ValidationError: 그룹 수 초과 또는 유효성 실패 시.
        """
        count = await self._repository.count_by_user(user_id)
        if count >= MAX_WATCHLISTS_PER_USER:
            raise ValidationError(
                f"관심목록은 최대 {MAX_WATCHLISTS_PER_USER}개까지 생성할 수 있습니다"
            )

        group = WatchlistGroup(
            list_id=str(uuid.uuid4())[:8],
            user_id=user_id,
            name=name,
            description=description,
            color=color or "#6B7280",
            icon=icon,
        )

        try:
            group.validate()
        except ValueError as e:
            raise ValidationError(str(e)) from e

        group = await self._repository.save(group)
        logger.info("User %d created watchlist group: %s", user_id, name)
        return group

    async def delete_list(self, user_id: int, list_id: str) -> None:
        """관심목록 그룹을 삭제한다.

        Args:
            user_id: 사용자 ID.
            list_id: 관심목록 식별자.

        Raises:
            ValidationError: 기본 관심목록 삭제 시도 시.
            RecordNotFoundError: 관심목록을 찾을 수 없을 때.
        """
        if list_id == DEFAULT_LIST_ID:
            raise ValidationError("기본 관심목록은 삭제할 수 없습니다")

        deleted = await self._repository.delete(user_id, list_id)
        if not deleted:
            raise RecordNotFoundError("WatchlistGroup", list_id)

        logger.info("User %d deleted watchlist group: %s", user_id, list_id)

    async def add_symbol_to_list(
        self, user_id: int, list_id: str, symbol: str
    ) -> tuple[WatchlistGroup, bool]:
        """특정 관심목록 그룹에 종목을 추가한다.

        Args:
            user_id: 사용자 ID.
            list_id: 관심목록 식별자.
            symbol: 종목 코드.

        Returns:
            (갱신된 WatchlistGroup, 신규 추가 여부).

        Raises:
            RecordNotFoundError: 관심목록을 찾을 수 없을 때.
            ValidationError: 종목 수 초과 시.
        """
        group = await self._repository.get_by_id(user_id, list_id)
        if group is None:
            raise RecordNotFoundError("WatchlistGroup", list_id)

        try:
            added = group.add_symbol(symbol)
        except ValueError as e:
            raise ValidationError(str(e)) from e

        if added:
            await self._repository.save(group)
            logger.info(
                "User %d added %s to watchlist %s",
                user_id,
                symbol,
                list_id,
            )

        return group, added

    async def remove_symbol_from_list(
        self, user_id: int, list_id: str, symbol: str
    ) -> WatchlistGroup:
        """특정 관심목록 그룹에서 종목을 제거한다.

        Args:
            user_id: 사용자 ID.
            list_id: 관심목록 식별자.
            symbol: 종목 코드.

        Returns:
            갱신된 WatchlistGroup.

        Raises:
            RecordNotFoundError: 관심목록 또는 종목을 찾을 수 없을 때.
        """
        group = await self._repository.get_by_id(user_id, list_id)
        if group is None:
            raise RecordNotFoundError("WatchlistGroup", list_id)

        removed = group.remove_symbol(symbol)
        if not removed:
            raise RecordNotFoundError("WatchlistSymbol", symbol.strip().upper())

        await self._repository.save(group)
        logger.info(
            "User %d removed %s from watchlist %s",
            user_id,
            symbol,
            list_id,
        )
        return group

    # ------------------------------------------------------------------
    # KIS Interest Stock Sync
    # ------------------------------------------------------------------

    async def sync_from_kis_interest(self, user_id: int) -> WatchlistGroup:
        """Import the user's KIS '관심종목' list into the default watchlist.

        Uses KIS ``intstock_stocklist_by_group`` function. Symbols already in
        the default watchlist are skipped (no duplicates).
        """
        import asyncio
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            env = ka.getTREnv()
            df1, df2 = await asyncio.to_thread(
                dsf.intstock_stocklist_by_group,
                type="1",
                user_id=env.my_htsid,
                inter_grp_code="001",
                fid_etc_cls_code="4",
            )
            ka.smart_sleep()

            df = df1
            if df is None or (hasattr(df, "empty") and df.empty):
                logger.info("No KIS interest stocks to import for user %d", user_id)
                return await self.get_default_watchlist(user_id)

            records = df.to_dict(orient="records") if hasattr(df, "to_dict") else []
            added_count = 0
            for rec in records:
                symbol = str(rec.get("pdno", rec.get("mksc_shrn_iscd", ""))).strip()
                if not symbol:
                    continue
                try:
                    _, was_new = await self.add_symbol(user_id, symbol)
                    if was_new:
                        added_count += 1
                except Exception:
                    pass  # duplicate or non-existent symbol

            logger.info(
                "KIS interest stock sync: %d new symbols added for user %d",
                added_count, user_id,
            )
        except Exception as exc:
            logger.warning("KIS interest stock sync failed for user %d: %s", user_id, exc)

        return await self.get_default_watchlist(user_id)
