"""
Note Repository -- SQLAlchemy 구현

Infrastructure 계층: INoteRepository 인터페이스의 DB 구현체.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy import and_, desc, asc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.exceptions import DatabaseError
from shared.core.logger import get_logger
from shared.database.models.note import UserNote, NoteType as ModelNoteType
from app.domain.entities.note import Note, NoteType
from app.domain.repositories.note_repository import (
    INoteRepository,
    NoteFilter,
    NoteSummary,
    PaginatedNotes,
)

logger = get_logger(__name__)


class NoteRepository(INoteRepository):
    """INoteRepository의 SQLAlchemy 구현체.

    Args:
        session: 비동기 SQLAlchemy 세션.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # CREATE
    # ------------------------------------------------------------------

    async def create(self, note: Note) -> Note:
        """새 노트를 DB에 생성한다."""
        try:
            model = UserNote(
                user_id=note.user_id,
                title=note.title,
                content=note.content,
                note_type=note.note_type.value,
                symbol=note.symbol,
                order_id=note.order_id,
                trade_id=note.trade_id,
                tags=",".join(note.tags) if note.tags else None,
                is_pinned=note.is_pinned,
                is_archived=note.is_archived,
            )
            self._session.add(model)
            await self._session.commit()
            await self._session.refresh(model)

            logger.info(
                "노트 생성 완료",
                note_id=model.note_id,
                note_type=model.note_type,
            )
            return self._to_entity(model)

        except Exception as e:
            await self._session.rollback()
            logger.error("노트 생성 실패", error=str(e))
            raise DatabaseError(f"노트 생성 실패: {e}") from e

    # ------------------------------------------------------------------
    # READ
    # ------------------------------------------------------------------

    async def get_by_id(self, note_id: int, user_id: int) -> Optional[Note]:
        """ID와 사용자로 노트를 조회한다."""
        result = await self._session.execute(
            select(UserNote).where(
                and_(
                    UserNote.note_id == note_id,
                    UserNote.user_id == user_id,
                )
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_notes(self, user_id: int, filters: NoteFilter) -> PaginatedNotes:
        """사용자의 노트 목록을 필터링/페이징하여 조회한다."""
        query = select(UserNote).where(UserNote.user_id == user_id)

        # 필터 적용
        if filters.note_type:
            query = query.where(UserNote.note_type == filters.note_type)
        if filters.symbol:
            query = query.where(UserNote.symbol == filters.symbol.upper())
        if filters.is_pinned is not None:
            query = query.where(UserNote.is_pinned == filters.is_pinned)  # noqa: E712
        if filters.is_archived is not None:
            query = query.where(UserNote.is_archived == filters.is_archived)  # noqa: E712
        if filters.search:
            search_term = f"%{filters.search}%"
            query = query.where(
                or_(
                    UserNote.title.ilike(search_term),
                    UserNote.content.ilike(search_term),
                )
            )
        if filters.tags:
            tag_conditions = [UserNote.tags.ilike(f"%{tag}%") for tag in filters.tags]
            query = query.where(or_(*tag_conditions))

        # 전체 카운트
        count_query = select(func.count()).select_from(query.subquery())
        total_result = await self._session.execute(count_query)
        total = total_result.scalar() or 0

        # 정렬
        sort_column = getattr(UserNote, filters.sort_by, UserNote.created_at)
        order_func = desc if filters.sort_order == "desc" else asc
        query = query.order_by(order_func(sort_column))

        # 페이징
        offset = (filters.page - 1) * filters.page_size
        query = query.offset(offset).limit(filters.page_size)

        result = await self._session.execute(query)
        models = result.scalars().all()

        return PaginatedNotes(
            notes=[self._to_entity(m) for m in models],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
        )

    async def get_summary(self, user_id: int) -> NoteSummary:
        """사용자의 노트 요약 통계를 조회한다."""
        base = UserNote.user_id == user_id

        result = await self._session.execute(
            select(
                func.count(UserNote.note_id).label("total"),
                func.count(UserNote.note_id)
                .filter(UserNote.is_pinned == True)  # noqa: E712
                .label("pinned"),
                func.count(UserNote.note_id)
                .filter(UserNote.is_archived == True)  # noqa: E712
                .label("archived"),
            ).where(base)
        )
        row = result.first()

        # 유형별 카운트
        type_result = await self._session.execute(
            select(
                UserNote.note_type,
                func.count(UserNote.note_id).label("cnt"),
            )
            .where(base)
            .group_by(UserNote.note_type)
        )
        type_counts = {r.note_type: r.cnt for r in type_result.all()}

        return NoteSummary(
            total_count=row.total if row else 0,
            pinned_count=row.pinned if row else 0,
            archived_count=row.archived if row else 0,
            type_counts=type_counts,
        )

    # ------------------------------------------------------------------
    # UPDATE
    # ------------------------------------------------------------------

    async def update(self, note: Note) -> Note:
        """기존 노트를 갱신한다."""
        try:
            result = await self._session.execute(
                select(UserNote).where(
                    and_(
                        UserNote.note_id == note.note_id,
                        UserNote.user_id == note.user_id,
                    )
                )
            )
            model = result.scalar_one_or_none()
            if not model:
                raise DatabaseError(f"노트를 찾을 수 없습니다: {note.note_id}")

            model.title = note.title
            model.content = note.content
            model.note_type = note.note_type.value
            model.symbol = note.symbol
            model.tags = ",".join(note.tags) if note.tags else None
            model.is_pinned = note.is_pinned
            model.is_archived = note.is_archived

            await self._session.commit()
            await self._session.refresh(model)
            return self._to_entity(model)

        except DatabaseError:
            raise
        except Exception as e:
            await self._session.rollback()
            logger.error("노트 갱신 실패", error=str(e))
            raise DatabaseError(f"노트 갱신 실패: {e}") from e

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------

    async def delete(self, note_id: int, user_id: int) -> bool:
        """노트를 영구 삭제한다."""
        try:
            result = await self._session.execute(
                select(UserNote).where(
                    and_(
                        UserNote.note_id == note_id,
                        UserNote.user_id == user_id,
                    )
                )
            )
            model = result.scalar_one_or_none()
            if not model:
                return False

            await self._session.delete(model)
            await self._session.commit()

            logger.info("노트 삭제 완료", note_id=note_id, user_id=user_id)
            return True

        except Exception as e:
            await self._session.rollback()
            logger.error("노트 삭제 실패", error=str(e))
            raise DatabaseError(f"노트 삭제 실패: {e}") from e

    # ------------------------------------------------------------------
    # COUNT
    # ------------------------------------------------------------------

    async def count_by_user(self, user_id: int) -> int:
        """사용자의 전체 노트 수를 반환한다."""
        result = await self._session.execute(
            select(func.count(UserNote.note_id)).where(
                UserNote.user_id == user_id
            )
        )
        return result.scalar() or 0

    # ------------------------------------------------------------------
    # MAPPERS
    # ------------------------------------------------------------------

    @staticmethod
    def _to_entity(model: UserNote) -> Note:
        """ORM 모델을 도메인 엔티티로 변환한다."""
        tags_str = model.tags
        tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []

        return Note(
            note_id=model.note_id,
            user_id=model.user_id,
            title=model.title,
            content=model.content,
            note_type=NoteType(model.note_type) if model.note_type else NoteType.OTHER,
            symbol=model.symbol,
            order_id=model.order_id,
            trade_id=model.trade_id,
            tags=tags,
            is_pinned=model.is_pinned or False,
            is_archived=model.is_archived or False,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
