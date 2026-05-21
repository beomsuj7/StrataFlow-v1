"""
Note Application Service

유스케이스 오케스트레이션 -- 노트의 CRUD와 비즈니스 워크플로우를 담당한다.
Router(Presentation)와 Repository(Infrastructure) 사이를 중재한다.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from shared.core.exceptions import RecordNotFoundError, ValidationError
from shared.core.logger import get_logger
from app.domain.entities.note import MAX_NOTES_PER_USER, Note, NoteType
from app.domain.repositories.note_repository import (
    INoteRepository,
    NoteFilter,
    NoteSummary,
    PaginatedNotes,
)

logger = get_logger(__name__)


class NoteService:
    """노트 Application Service.

    모든 비즈니스 워크플로우를 오케스트레이션하며,
    도메인 엔티티의 비즈니스 규칙을 활용하고
    리포지토리를 통해 영속성을 처리한다.

    Args:
        repository: INoteRepository 구현체 (DI로 주입).
    """

    def __init__(self, repository: INoteRepository) -> None:
        self._repository = repository

    # ------------------------------------------------------------------
    # CREATE
    # ------------------------------------------------------------------

    async def create_note(
        self,
        user_id: int,
        title: str,
        content: str,
        note_type: str = "other",
        symbol: Optional[str] = None,
        order_id: Optional[str] = None,
        trade_id: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> Note:
        """새 노트를 생성한다.

        Args:
            user_id: 사용자 ID.
            title: 노트 제목.
            content: 노트 내용.
            note_type: 노트 유형 (기본값: 'other').
            symbol: 관련 종목 코드 (선택).
            order_id: 관련 주문 ID (선택).
            trade_id: 관련 거래 ID (선택).
            tags: 태그 목록 (선택).

        Returns:
            생성된 Note 엔티티.

        Raises:
            ValidationError: 노트 한도 초과 또는 입력 검증 실패.
        """
        # 한도 검증
        current_count = await self._repository.count_by_user(user_id)
        if current_count >= MAX_NOTES_PER_USER:
            raise ValidationError(
                f"사용자당 최대 {MAX_NOTES_PER_USER}개의 노트만 허용됩니다"
            )

        # note_type enum 변환
        try:
            note_type_enum = NoteType(note_type)
        except ValueError:
            raise ValidationError(f"유효하지 않은 노트 유형: {note_type}")

        # 도메인 엔티티 생성
        try:
            note = Note(
                note_id=None,
                user_id=user_id,
                title=title,
                content=content,
                note_type=note_type_enum,
                symbol=symbol.strip().upper() if symbol else None,
                order_id=order_id,
                trade_id=trade_id,
                tags=tags or [],
            )
            note.validate()
        except ValueError as e:
            raise ValidationError(str(e))

        # 영속화
        created = await self._repository.create(note)
        logger.info(
            "노트 생성",
            user_id=user_id,
            note_id=created.note_id,
            note_type=created.note_type.value,
        )
        return created

    # ------------------------------------------------------------------
    # READ
    # ------------------------------------------------------------------

    async def get_note(self, note_id: int, user_id: int) -> Note:
        """특정 노트를 조회한다.

        Args:
            note_id: 노트 ID.
            user_id: 소유자 사용자 ID.

        Returns:
            Note 엔티티.

        Raises:
            RecordNotFoundError: 노트가 존재하지 않을 때.
        """
        note = await self._repository.get_by_id(note_id, user_id)
        if not note:
            raise RecordNotFoundError("Note", str(note_id))
        return note

    async def list_notes(
        self,
        user_id: int,
        *,
        note_type: Optional[str] = None,
        symbol: Optional[str] = None,
        search: Optional[str] = None,
        is_pinned: Optional[bool] = None,
        is_archived: Optional[bool] = None,
        tags: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> PaginatedNotes:
        """사용자의 노트 목록을 필터링/페이징하여 조회한다.

        Args:
            user_id: 사용자 ID.
            note_type: 유형 필터.
            symbol: 종목 코드 필터.
            search: 검색어 (제목/내용).
            is_pinned: 고정 필터.
            is_archived: 아카이브 필터.
            tags: 태그 필터.
            page: 페이지 번호.
            page_size: 페이지 크기.
            sort_by: 정렬 기준.
            sort_order: 정렬 방향.

        Returns:
            PaginatedNotes (notes, total, page, page_size).
        """
        filters = NoteFilter(
            note_type=note_type,
            symbol=symbol,
            search=search,
            is_pinned=is_pinned,
            is_archived=is_archived,
            tags=tags,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
        )
        return await self._repository.list_notes(user_id, filters)

    async def get_summary(self, user_id: int) -> NoteSummary:
        """사용자의 노트 요약 통계를 반환한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            NoteSummary (total_count, pinned_count, archived_count, type_counts).
        """
        return await self._repository.get_summary(user_id)

    # ------------------------------------------------------------------
    # UPDATE
    # ------------------------------------------------------------------

    async def update_note(
        self,
        note_id: int,
        user_id: int,
        *,
        title: Optional[str] = None,
        content: Optional[str] = None,
        note_type: Optional[str] = None,
        symbol: Optional[str] = None,
        tags: Optional[List[str]] = None,
        is_archived: Optional[bool] = None,
    ) -> Note:
        """기존 노트를 갱신한다.

        Args:
            note_id: 노트 ID.
            user_id: 소유자 사용자 ID.
            title: 새 제목 (선택).
            content: 새 내용 (선택).
            note_type: 새 유형 (선택).
            symbol: 새 종목 코드 (선택).
            tags: 새 태그 목록 (선택).
            is_archived: 아카이브 상태 (선택).

        Returns:
            갱신된 Note 엔티티.

        Raises:
            RecordNotFoundError: 노트가 존재하지 않을 때.
            ValidationError: 입력 검증 실패.
        """
        note = await self._repository.get_by_id(note_id, user_id)
        if not note:
            raise RecordNotFoundError("Note", str(note_id))

        # 도메인 엔티티의 비즈니스 메서드 사용
        try:
            note.update_content(
                title=title,
                content=content,
                note_type=note_type,
                symbol=symbol,
                tags=tags,
                is_archived=is_archived,
            )
        except ValueError as e:
            raise ValidationError(str(e))

        updated = await self._repository.update(note)
        logger.info(
            "노트 갱신",
            note_id=note_id,
            user_id=user_id,
        )
        return updated

    # ------------------------------------------------------------------
    # DELETE
    # ------------------------------------------------------------------

    async def delete_note(self, note_id: int, user_id: int) -> bool:
        """노트를 삭제한다.

        Args:
            note_id: 노트 ID.
            user_id: 사용자 ID.

        Returns:
            삭제 성공 여부.

        Raises:
            RecordNotFoundError: 노트가 존재하지 않을 때.
        """
        note = await self._repository.get_by_id(note_id, user_id)
        if not note:
            raise RecordNotFoundError("Note", str(note_id))

        deleted = await self._repository.delete(note_id, user_id)
        if deleted:
            logger.info("노트 삭제", note_id=note_id, user_id=user_id)
        return deleted

    # ------------------------------------------------------------------
    # PIN
    # ------------------------------------------------------------------

    async def toggle_pin(self, note_id: int, user_id: int) -> Note:
        """노트의 고정 상태를 토글한다.

        Args:
            note_id: 노트 ID.
            user_id: 사용자 ID.

        Returns:
            갱신된 Note 엔티티.

        Raises:
            RecordNotFoundError: 노트가 존재하지 않을 때.
            ValidationError: 아카이브된 노트 pin 시도.
        """
        note = await self._repository.get_by_id(note_id, user_id)
        if not note:
            raise RecordNotFoundError("Note", str(note_id))

        try:
            note.toggle_pin()
        except ValueError as e:
            raise ValidationError(str(e))

        updated = await self._repository.update(note)
        logger.info(
            "노트 pin 토글",
            note_id=note_id,
            is_pinned=updated.is_pinned,
        )
        return updated
