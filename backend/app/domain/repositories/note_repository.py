"""
Note Repository Interface

노트 저장소의 추상 인터페이스.
도메인 계층에서 인프라스트럭처에 대한 의존성 역전(DIP)을 보장한다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict, List, Optional

from app.domain.entities.note import Note


# ============================================================================
# QUERY PARAMETERS
# ============================================================================

@dataclass(frozen=True)
class NoteFilter:
    """노트 목록 조회 필터.

    Attributes:
        note_type: 노트 유형 필터.
        symbol: 종목 코드 필터.
        search: 제목/내용 유사 검색어.
        is_pinned: 고정 여부 필터.
        is_archived: 아카이브 여부 필터.
        tags: 태그 필터 (OR 조건).
        page: 페이지 번호 (1-based).
        page_size: 페이지 크기.
        sort_by: 정렬 기준 ('created_at', 'updated_at', 'title').
        sort_order: 정렬 방향 ('asc', 'desc').
    """

    note_type: Optional[str] = None
    symbol: Optional[str] = None
    search: Optional[str] = None
    is_pinned: Optional[bool] = None
    is_archived: Optional[bool] = None
    tags: Optional[List[str]] = None
    page: int = 1
    page_size: int = 20
    sort_by: str = "created_at"
    sort_order: str = "desc"


@dataclass(frozen=True)
class NoteSummary:
    """노트 요약 통계.

    Attributes:
        total_count: 전체 노트 수.
        pinned_count: 고정 노트 수.
        archived_count: 아카이브 노트 수.
        type_counts: 유형별 노트 수.
    """

    total_count: int
    pinned_count: int
    archived_count: int
    type_counts: Dict[str, int]


@dataclass(frozen=True)
class PaginatedNotes:
    """페이징된 노트 목록 결과.

    Attributes:
        notes: 노트 목록.
        total: 전체 개수.
        page: 현재 페이지 번호.
        page_size: 페이지 크기.
    """

    notes: List[Note]
    total: int
    page: int
    page_size: int


# ============================================================================
# REPOSITORY INTERFACE
# ============================================================================

class INoteRepository(ABC):
    """노트 저장소 인터페이스.

    모든 구현체는 이 인터페이스를 따른다.
    """

    @abstractmethod
    async def create(self, note: Note) -> Note:
        """노트를 생성한다.

        Args:
            note: 생성할 노트 엔티티.

        Returns:
            생성된 노트 (note_id 포함).
        """
        ...

    @abstractmethod
    async def get_by_id(self, note_id: int, user_id: int) -> Optional[Note]:
        """사용자의 노트를 ID로 조회한다.

        Args:
            note_id: 노트 ID.
            user_id: 사용자 ID.

        Returns:
            노트 엔티티 또는 None.
        """
        ...

    @abstractmethod
    async def list_notes(self, user_id: int, filters: NoteFilter) -> PaginatedNotes:
        """사용자의 노트 목록을 필터링/페이징하여 조회한다.

        Args:
            user_id: 사용자 ID.
            filters: 검색 필터.

        Returns:
            페이징된 노트 목록.
        """
        ...

    @abstractmethod
    async def get_summary(self, user_id: int) -> NoteSummary:
        """사용자의 노트 요약 통계를 조회한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            노트 요약.
        """
        ...

    @abstractmethod
    async def update(self, note: Note) -> Note:
        """노트를 업데이트한다.

        Args:
            note: 수정된 노트 엔티티.

        Returns:
            업데이트된 노트.
        """
        ...

    @abstractmethod
    async def delete(self, note_id: int, user_id: int) -> bool:
        """노트를 삭제한다.

        Args:
            note_id: 삭제할 노트 ID.
            user_id: 사용자 ID.

        Returns:
            삭제 성공 여부.
        """
        ...

    @abstractmethod
    async def count_by_user(self, user_id: int) -> int:
        """사용자의 전체 노트 수를 반환한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            노트 수.
        """
        ...
