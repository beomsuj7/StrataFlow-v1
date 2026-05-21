"""
Note Domain Entity

트레이딩 저널/리서치 노트를 표현하는 순수 도메인 엔티티.
외부 의존성 없이 비즈니스 불변식(invariants)을 보장한다.

Business Rules:
  - 제목은 1~200자
  - 내용은 비어 있을 수 없음
  - note_type은 NoteType enum 값만 허용
  - 사용자당 최대 MAX_NOTES_PER_USER개
  - 태그는 최대 MAX_TAGS개, 각 태그 50자 이하
  - 아카이브된 노트는 pin 불가
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# ============================================================================
# CONSTANTS
# ============================================================================

MAX_NOTES_PER_USER = 500
MAX_TAGS = 20
MAX_TAG_LENGTH = 50
MAX_TITLE_LENGTH = 200


# ============================================================================
# ENUMS
# ============================================================================

class NoteType(str, Enum):
    """노트 유형."""

    STOCK = "stock"
    CHART = "chart"
    ORDER = "order"
    TRADE = "trade"
    IDEA = "idea"
    RESEARCH = "research"
    ALERT = "alert"
    OTHER = "other"


# ============================================================================
# AGGREGATE ROOT
# ============================================================================

@dataclass
class Note:
    """트레이딩 저널/리서치 노트 도메인 엔티티.

    Attributes:
        note_id: 고유 식별자 (DB 자동 생성).
        user_id: 소유 사용자 ID.
        title: 노트 제목 (1~200자).
        content: 노트 내용.
        note_type: 노트 유형 (NoteType enum).
        symbol: 관련 종목 코드 (선택).
        order_id: 관련 주문 ID (선택).
        trade_id: 관련 거래 ID (선택).
        tags: 태그 목록.
        is_pinned: 고정 여부.
        is_archived: 아카이브 여부.
        created_at: 생성 시각.
        updated_at: 최종 수정 시각.
    """

    note_id: Optional[int]
    user_id: int
    title: str
    content: str
    note_type: NoteType = NoteType.OTHER
    symbol: Optional[str] = None
    order_id: Optional[str] = None
    trade_id: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    is_pinned: bool = False
    is_archived: bool = False
    created_at: datetime = field(default_factory=_now_kst)
    updated_at: datetime = field(default_factory=_now_kst)

    # ------------------------------------------------------------------
    # VALIDATION
    # ------------------------------------------------------------------

    def validate(self) -> None:
        """불변식을 검증하고 위반 시 ValueError를 발생시킨다."""
        if not self.title or not self.title.strip():
            raise ValueError("노트 제목은 비어 있을 수 없습니다")
        if len(self.title) > MAX_TITLE_LENGTH:
            raise ValueError(f"노트 제목은 {MAX_TITLE_LENGTH}자를 초과할 수 없습니다")
        if not self.content or not self.content.strip():
            raise ValueError("노트 내용은 비어 있을 수 없습니다")
        if not isinstance(self.note_type, NoteType):
            try:
                self.note_type = NoteType(self.note_type)
            except ValueError:
                raise ValueError(
                    f"유효하지 않은 노트 유형: {self.note_type}. "
                    f"허용값: {[t.value for t in NoteType]}"
                )
        if len(self.tags) > MAX_TAGS:
            raise ValueError(f"태그는 최대 {MAX_TAGS}개까지 허용됩니다")
        for tag in self.tags:
            if len(tag) > MAX_TAG_LENGTH:
                raise ValueError(f"태그 '{tag}'는 {MAX_TAG_LENGTH}자를 초과합니다")

    # ------------------------------------------------------------------
    # BUSINESS LOGIC
    # ------------------------------------------------------------------

    def update_content(
        self,
        title: Optional[str] = None,
        content: Optional[str] = None,
        note_type: Optional[str] = None,
        symbol: Optional[str] = None,
        tags: Optional[List[str]] = None,
        is_archived: Optional[bool] = None,
    ) -> None:
        """노트 내용을 업데이트한다.

        Args:
            title: 새 제목 (None이면 유지).
            content: 새 내용.
            note_type: 새 유형.
            symbol: 새 종목 코드.
            tags: 새 태그 목록.
            is_archived: 새 아카이브 상태.

        Raises:
            ValueError: 유효성 검증 실패 시.
        """
        if title is not None:
            if not title.strip():
                raise ValueError("노트 제목은 비어 있을 수 없습니다")
            if len(title) > MAX_TITLE_LENGTH:
                raise ValueError(f"노트 제목은 {MAX_TITLE_LENGTH}자를 초과할 수 없습니다")
            self.title = title

        if content is not None:
            if not content.strip():
                raise ValueError("노트 내용은 비어 있을 수 없습니다")
            self.content = content

        if note_type is not None:
            try:
                self.note_type = NoteType(note_type)
            except ValueError:
                raise ValueError(f"유효하지 않은 노트 유형: {note_type}")

        if symbol is not None:
            self.symbol = symbol.strip().upper() if symbol else None

        if tags is not None:
            if len(tags) > MAX_TAGS:
                raise ValueError(f"태그는 최대 {MAX_TAGS}개까지 허용됩니다")
            for tag in tags:
                if len(tag) > MAX_TAG_LENGTH:
                    raise ValueError(f"태그 '{tag}'는 {MAX_TAG_LENGTH}자를 초과합니다")
            self.tags = tags

        if is_archived is not None:
            self.is_archived = is_archived
            if is_archived and self.is_pinned:
                self.is_pinned = False

        self._touch()

    def toggle_pin(self) -> bool:
        """고정 상태를 토글한다.

        Returns:
            새로운 is_pinned 값.

        Raises:
            ValueError: 아카이브된 노트 pin 시도 시.
        """
        if self.is_archived:
            raise ValueError("아카이브된 노트는 고정할 수 없습니다")
        self.is_pinned = not self.is_pinned
        self._touch()
        return self.is_pinned

    def archive(self) -> None:
        """노트를 아카이브하고, pin이 있으면 해제한다."""
        self.is_archived = True
        self.is_pinned = False
        self._touch()

    def unarchive(self) -> None:
        """아카이브를 해제한다."""
        self.is_archived = False
        self._touch()

    # ------------------------------------------------------------------
    # INTERNALS
    # ------------------------------------------------------------------

    def _touch(self) -> None:
        """updated_at 타임스탬프를 갱신한다."""
        self.updated_at = _now_kst()

    def __repr__(self) -> str:
        return (
            f"Note(id={self.note_id}, user={self.user_id}, "
            f"type={self.note_type.value}, title={self.title!r})"
        )
