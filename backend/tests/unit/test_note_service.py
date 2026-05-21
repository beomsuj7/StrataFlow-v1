"""
Note Service Unit Tests

NoteService의 유스케이스 오케스트레이션을 검증한다.
인메모리 리포지토리를 사용해 외부 의존성 없이 테스트.
"""
import pytest
from typing import Dict, List, Optional

from shared.core.exceptions import RecordNotFoundError, ValidationError
from app.domain.entities.note import MAX_NOTES_PER_USER, Note, NoteType
from app.domain.repositories.note_repository import (
    INoteRepository,
    NoteFilter,
    NoteSummary,
    PaginatedNotes,
)
from app.application.services.note_service import NoteService


# ============================================================================
# IN-MEMORY REPOSITORY
# ============================================================================

class InMemoryNoteRepository:
    """테스트용 인메모리 노트 저장소."""

    def __init__(self) -> None:
        self._store: Dict[int, Note] = {}
        self._next_id = 1

    async def create(self, note: Note) -> Note:
        note.note_id = self._next_id
        self._next_id += 1
        self._store[note.note_id] = note
        return note

    async def get_by_id(self, note_id: int, user_id: int) -> Optional[Note]:
        note = self._store.get(note_id)
        if note and note.user_id == user_id:
            return note
        return None

    async def list_notes(self, user_id: int, filters: NoteFilter) -> PaginatedNotes:
        notes = [n for n in self._store.values() if n.user_id == user_id]

        # Apply filters
        if filters.note_type:
            notes = [n for n in notes if n.note_type.value == filters.note_type]
        if filters.symbol:
            notes = [n for n in notes if n.symbol == filters.symbol.upper()]
        if filters.is_pinned is not None:
            notes = [n for n in notes if n.is_pinned == filters.is_pinned]
        if filters.is_archived is not None:
            notes = [n for n in notes if n.is_archived == filters.is_archived]
        if filters.search:
            q = filters.search.lower()
            notes = [
                n for n in notes
                if q in n.title.lower() or q in n.content.lower()
            ]

        total = len(notes)

        # Sort
        reverse = filters.sort_order == "desc"
        notes.sort(key=lambda n: getattr(n, filters.sort_by), reverse=reverse)

        # Paginate
        start = (filters.page - 1) * filters.page_size
        end = start + filters.page_size
        page_notes = notes[start:end]

        return PaginatedNotes(
            notes=page_notes,
            total=total,
            page=filters.page,
            page_size=filters.page_size,
        )

    async def get_summary(self, user_id: int) -> NoteSummary:
        notes = [n for n in self._store.values() if n.user_id == user_id]
        type_counts: Dict[str, int] = {}
        pinned = 0
        archived = 0
        for n in notes:
            t = n.note_type.value
            type_counts[t] = type_counts.get(t, 0) + 1
            if n.is_pinned:
                pinned += 1
            if n.is_archived:
                archived += 1
        return NoteSummary(
            total_count=len(notes),
            pinned_count=pinned,
            archived_count=archived,
            type_counts=type_counts,
        )

    async def update(self, note: Note) -> Note:
        self._store[note.note_id] = note
        return note

    async def delete(self, note_id: int, user_id: int) -> bool:
        note = self._store.get(note_id)
        if note and note.user_id == user_id:
            del self._store[note_id]
            return True
        return False

    async def count_by_user(self, user_id: int) -> int:
        return sum(1 for n in self._store.values() if n.user_id == user_id)


# ============================================================================
# FIXTURES
# ============================================================================

@pytest.fixture
def repo():
    return InMemoryNoteRepository()


@pytest.fixture
def service(repo):
    return NoteService(repo)


USER_ID = 100


# ============================================================================
# CREATE TESTS
# ============================================================================

class TestCreateNote:
    """NoteService.create_note() 테스트."""

    async def test_create_basic_note(self, service):
        note = await service.create_note(
            user_id=USER_ID,
            title="Test Note",
            content="Some content",
        )
        assert note.note_id == 1
        assert note.user_id == USER_ID
        assert note.title == "Test Note"
        assert note.note_type == NoteType.OTHER

    async def test_create_note_with_all_fields(self, service):
        note = await service.create_note(
            user_id=USER_ID,
            title="Full Note",
            content="Content here",
            note_type="stock",
            symbol="005930",
            order_id="ORD-001",
            trade_id="TRD-001",
            tags=["tech", "analysis"],
        )
        assert note.symbol == "005930"
        assert note.note_type == NoteType.STOCK
        assert note.tags == ["tech", "analysis"]

    async def test_create_note_symbol_uppercased(self, service):
        note = await service.create_note(
            user_id=USER_ID,
            title="Test",
            content="Content",
            symbol="  abc  ",
        )
        assert note.symbol == "ABC"

    async def test_create_note_limit_exceeded(self, service, repo):
        # Pre-fill 500 notes
        for i in range(MAX_NOTES_PER_USER):
            await repo.create(Note(
                note_id=None,
                user_id=USER_ID,
                title=f"Note {i}",
                content="Content",
            ))

        with pytest.raises(ValidationError, match="500"):
            await service.create_note(
                user_id=USER_ID,
                title="One more",
                content="Too many",
            )

    async def test_create_note_invalid_type(self, service):
        with pytest.raises(ValidationError, match="유효하지 않은 노트 유형"):
            await service.create_note(
                user_id=USER_ID,
                title="Test",
                content="Content",
                note_type="bad_type",
            )

    async def test_create_note_empty_title_raises(self, service):
        with pytest.raises(ValidationError):
            await service.create_note(
                user_id=USER_ID,
                title="",
                content="Content",
            )


# ============================================================================
# GET TESTS
# ============================================================================

class TestGetNote:
    """NoteService.get_note() 테스트."""

    async def test_get_existing_note(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="Find me", content="Content"
        )
        found = await service.get_note(created.note_id, USER_ID)
        assert found.note_id == created.note_id
        assert found.title == "Find me"

    async def test_get_nonexistent_note_raises(self, service):
        with pytest.raises(RecordNotFoundError):
            await service.get_note(999, USER_ID)

    async def test_get_other_users_note_raises(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="Private", content="Content"
        )
        with pytest.raises(RecordNotFoundError):
            await service.get_note(created.note_id, USER_ID + 1)


# ============================================================================
# LIST TESTS
# ============================================================================

class TestListNotes:
    """NoteService.list_notes() 테스트."""

    async def test_list_empty(self, service):
        result = await service.list_notes(USER_ID)
        assert result.total == 0
        assert result.notes == []

    async def test_list_with_notes(self, service):
        await service.create_note(user_id=USER_ID, title="A", content="C1")
        await service.create_note(user_id=USER_ID, title="B", content="C2")
        result = await service.list_notes(USER_ID)
        assert result.total == 2
        assert len(result.notes) == 2

    async def test_list_does_not_return_other_users(self, service):
        await service.create_note(user_id=USER_ID, title="Mine", content="C")
        await service.create_note(user_id=USER_ID + 1, title="Theirs", content="C")
        result = await service.list_notes(USER_ID)
        assert result.total == 1

    async def test_list_filter_by_type(self, service):
        await service.create_note(user_id=USER_ID, title="S", content="C", note_type="stock")
        await service.create_note(user_id=USER_ID, title="R", content="C", note_type="research")
        result = await service.list_notes(USER_ID, note_type="stock")
        assert result.total == 1
        assert result.notes[0].note_type == NoteType.STOCK


# ============================================================================
# SUMMARY TESTS
# ============================================================================

class TestGetSummary:
    """NoteService.get_summary() 테스트."""

    async def test_empty_summary(self, service):
        summary = await service.get_summary(USER_ID)
        assert summary.total_count == 0
        assert summary.pinned_count == 0
        assert summary.archived_count == 0
        assert summary.type_counts == {}

    async def test_summary_counts(self, service, repo):
        # Create notes with various states
        n1 = await service.create_note(user_id=USER_ID, title="N1", content="C", note_type="stock")
        n2 = await service.create_note(user_id=USER_ID, title="N2", content="C", note_type="stock")
        n3 = await service.create_note(user_id=USER_ID, title="N3", content="C", note_type="research")

        # Pin one
        await service.toggle_pin(n1.note_id, USER_ID)
        # Archive one
        await service.update_note(n3.note_id, USER_ID, is_archived=True)

        summary = await service.get_summary(USER_ID)
        assert summary.total_count == 3
        assert summary.pinned_count == 1
        assert summary.archived_count == 1
        assert summary.type_counts["stock"] == 2
        assert summary.type_counts["research"] == 1


# ============================================================================
# UPDATE TESTS
# ============================================================================

class TestUpdateNote:
    """NoteService.update_note() 테스트."""

    async def test_update_title(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="Old", content="Content"
        )
        updated = await service.update_note(
            created.note_id, USER_ID, title="New"
        )
        assert updated.title == "New"

    async def test_update_content(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="T", content="Old"
        )
        updated = await service.update_note(
            created.note_id, USER_ID, content="New content"
        )
        assert updated.content == "New content"

    async def test_update_nonexistent_raises(self, service):
        with pytest.raises(RecordNotFoundError):
            await service.update_note(999, USER_ID, title="X")

    async def test_update_invalid_type_raises(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="T", content="C"
        )
        with pytest.raises(ValidationError, match="유효하지 않은 노트 유형"):
            await service.update_note(
                created.note_id, USER_ID, note_type="bad"
            )

    async def test_update_archive_unpins(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="T", content="C"
        )
        await service.toggle_pin(created.note_id, USER_ID)
        updated = await service.update_note(
            created.note_id, USER_ID, is_archived=True
        )
        assert updated.is_archived is True
        assert updated.is_pinned is False


# ============================================================================
# DELETE TESTS
# ============================================================================

class TestDeleteNote:
    """NoteService.delete_note() 테스트."""

    async def test_delete_existing(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="Del", content="C"
        )
        result = await service.delete_note(created.note_id, USER_ID)
        assert result is True

        with pytest.raises(RecordNotFoundError):
            await service.get_note(created.note_id, USER_ID)

    async def test_delete_nonexistent_raises(self, service):
        with pytest.raises(RecordNotFoundError):
            await service.delete_note(999, USER_ID)

    async def test_delete_other_users_note_raises(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="T", content="C"
        )
        with pytest.raises(RecordNotFoundError):
            await service.delete_note(created.note_id, USER_ID + 1)


# ============================================================================
# TOGGLE PIN TESTS
# ============================================================================

class TestTogglePin:
    """NoteService.toggle_pin() 테스트."""

    async def test_pin_note(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="Pin me", content="C"
        )
        pinned = await service.toggle_pin(created.note_id, USER_ID)
        assert pinned.is_pinned is True

    async def test_unpin_note(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="Unpin me", content="C"
        )
        await service.toggle_pin(created.note_id, USER_ID)
        unpinned = await service.toggle_pin(created.note_id, USER_ID)
        assert unpinned.is_pinned is False

    async def test_pin_nonexistent_raises(self, service):
        with pytest.raises(RecordNotFoundError):
            await service.toggle_pin(999, USER_ID)

    async def test_pin_archived_note_raises(self, service):
        created = await service.create_note(
            user_id=USER_ID, title="Archived", content="C"
        )
        await service.update_note(created.note_id, USER_ID, is_archived=True)
        with pytest.raises(ValidationError, match="아카이브.*고정"):
            await service.toggle_pin(created.note_id, USER_ID)
