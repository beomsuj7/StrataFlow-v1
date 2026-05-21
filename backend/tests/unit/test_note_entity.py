"""
Note Entity Unit Tests

도메인 엔티티의 비즈니스 불변식(invariants)과 메서드를 검증한다.
외부 의존성 없이 순수 단위 테스트로 작성.
"""
import pytest
from datetime import datetime, timezone

from app.domain.entities.note import (
    MAX_NOTES_PER_USER,
    MAX_TAG_LENGTH,
    MAX_TAGS,
    MAX_TITLE_LENGTH,
    Note,
    NoteType,
)


# ============================================================================
# FIXTURES
# ============================================================================

def _make_note(**overrides) -> Note:
    """테스트용 Note 엔티티를 생성한다."""
    defaults = {
        "note_id": 1,
        "user_id": 100,
        "title": "Samsung Analysis",
        "content": "Strong support at 75K",
        "note_type": NoteType.STOCK,
        "symbol": "005930",
        "order_id": None,
        "trade_id": None,
        "tags": ["tech", "analysis"],
        "is_pinned": False,
        "is_archived": False,
    }
    defaults.update(overrides)
    return Note(**defaults)


# ============================================================================
# CONSTRUCTION TESTS
# ============================================================================

class TestNoteConstruction:
    """Note 생성 테스트."""

    def test_create_basic_note(self):
        note = _make_note()
        assert note.note_id == 1
        assert note.user_id == 100
        assert note.title == "Samsung Analysis"
        assert note.content == "Strong support at 75K"
        assert note.note_type == NoteType.STOCK
        assert note.symbol == "005930"
        assert note.tags == ["tech", "analysis"]
        assert note.is_pinned is False
        assert note.is_archived is False

    def test_create_note_without_optional_fields(self):
        note = Note(
            note_id=None,
            user_id=1,
            title="Quick note",
            content="Some content",
        )
        assert note.note_id is None
        assert note.symbol is None
        assert note.order_id is None
        assert note.trade_id is None
        assert note.tags == []
        assert note.note_type == NoteType.OTHER

    def test_create_note_with_all_note_types(self):
        for nt in NoteType:
            note = _make_note(note_type=nt)
            assert note.note_type == nt

    def test_note_type_values(self):
        expected = ["stock", "chart", "order", "trade", "idea", "research", "alert", "other"]
        assert [t.value for t in NoteType] == expected

    def test_note_repr(self):
        note = _make_note()
        r = repr(note)
        assert "Note(" in r
        assert "id=1" in r
        assert "user=100" in r
        assert "type=stock" in r


# ============================================================================
# VALIDATION TESTS
# ============================================================================

class TestNoteValidation:
    """Note.validate() 테스트."""

    def test_valid_note_passes(self):
        note = _make_note()
        note.validate()  # should not raise

    def test_empty_title_raises(self):
        note = _make_note(title="")
        with pytest.raises(ValueError, match="제목.*비어"):
            note.validate()

    def test_whitespace_only_title_raises(self):
        note = _make_note(title="   ")
        with pytest.raises(ValueError, match="제목.*비어"):
            note.validate()

    def test_title_too_long_raises(self):
        note = _make_note(title="A" * (MAX_TITLE_LENGTH + 1))
        with pytest.raises(ValueError, match="200자"):
            note.validate()

    def test_title_at_max_length_passes(self):
        note = _make_note(title="A" * MAX_TITLE_LENGTH)
        note.validate()

    def test_empty_content_raises(self):
        note = _make_note(content="")
        with pytest.raises(ValueError, match="내용.*비어"):
            note.validate()

    def test_whitespace_only_content_raises(self):
        note = _make_note(content="  \n  ")
        with pytest.raises(ValueError, match="내용.*비어"):
            note.validate()

    def test_invalid_note_type_string_gets_converted(self):
        note = _make_note(note_type="stock")
        note.validate()
        assert note.note_type == NoteType.STOCK

    def test_invalid_note_type_raises(self):
        note = _make_note(note_type="invalid")
        with pytest.raises(ValueError, match="유효하지 않은 노트 유형"):
            note.validate()

    def test_too_many_tags_raises(self):
        note = _make_note(tags=["tag"] * (MAX_TAGS + 1))
        with pytest.raises(ValueError, match=f"{MAX_TAGS}개"):
            note.validate()

    def test_max_tags_passes(self):
        note = _make_note(tags=["tag"] * MAX_TAGS)
        note.validate()

    def test_tag_too_long_raises(self):
        note = _make_note(tags=["x" * (MAX_TAG_LENGTH + 1)])
        with pytest.raises(ValueError, match=f"{MAX_TAG_LENGTH}자"):
            note.validate()


# ============================================================================
# UPDATE TESTS
# ============================================================================

class TestNoteUpdateContent:
    """Note.update_content() 테스트."""

    def test_update_title(self):
        note = _make_note()
        old_updated = note.updated_at
        note.update_content(title="New Title")
        assert note.title == "New Title"
        assert note.updated_at >= old_updated

    def test_update_content_text(self):
        note = _make_note()
        note.update_content(content="New content text")
        assert note.content == "New content text"

    def test_update_note_type(self):
        note = _make_note(note_type=NoteType.STOCK)
        note.update_content(note_type="research")
        assert note.note_type == NoteType.RESEARCH

    def test_update_symbol_uppercased(self):
        note = _make_note()
        note.update_content(symbol="  abc123  ")
        assert note.symbol == "ABC123"

    def test_update_symbol_empty_sets_none(self):
        note = _make_note(symbol="005930")
        note.update_content(symbol="")
        assert note.symbol is None

    def test_update_tags(self):
        note = _make_note(tags=["old"])
        note.update_content(tags=["new1", "new2"])
        assert note.tags == ["new1", "new2"]

    def test_update_empty_title_raises(self):
        note = _make_note()
        with pytest.raises(ValueError, match="제목.*비어"):
            note.update_content(title="  ")

    def test_update_title_too_long_raises(self):
        note = _make_note()
        with pytest.raises(ValueError, match="200자"):
            note.update_content(title="A" * 201)

    def test_update_empty_content_raises(self):
        note = _make_note()
        with pytest.raises(ValueError, match="내용.*비어"):
            note.update_content(content="")

    def test_update_invalid_note_type_raises(self):
        note = _make_note()
        with pytest.raises(ValueError, match="유효하지 않은 노트 유형"):
            note.update_content(note_type="invalid")

    def test_update_too_many_tags_raises(self):
        note = _make_note()
        with pytest.raises(ValueError, match=f"{MAX_TAGS}개"):
            note.update_content(tags=["t"] * (MAX_TAGS + 1))

    def test_update_tag_too_long_raises(self):
        note = _make_note()
        with pytest.raises(ValueError, match=f"{MAX_TAG_LENGTH}자"):
            note.update_content(tags=["x" * (MAX_TAG_LENGTH + 1)])

    def test_archive_unpins(self):
        note = _make_note(is_pinned=True)
        note.update_content(is_archived=True)
        assert note.is_archived is True
        assert note.is_pinned is False

    def test_none_fields_are_skipped(self):
        note = _make_note()
        original_title = note.title
        original_content = note.content
        note.update_content()  # all None
        assert note.title == original_title
        assert note.content == original_content


# ============================================================================
# PIN / ARCHIVE TESTS
# ============================================================================

class TestNoteTogglePin:
    """Note.toggle_pin() 테스트."""

    def test_pin_unpinned_note(self):
        note = _make_note(is_pinned=False)
        result = note.toggle_pin()
        assert result is True
        assert note.is_pinned is True

    def test_unpin_pinned_note(self):
        note = _make_note(is_pinned=True)
        result = note.toggle_pin()
        assert result is False
        assert note.is_pinned is False

    def test_pin_archived_note_raises(self):
        note = _make_note(is_archived=True)
        with pytest.raises(ValueError, match="아카이브.*고정"):
            note.toggle_pin()

    def test_toggle_pin_updates_timestamp(self):
        note = _make_note()
        old_updated = note.updated_at
        note.toggle_pin()
        assert note.updated_at >= old_updated


class TestNoteArchive:
    """Note.archive() / unarchive() 테스트."""

    def test_archive_sets_flag(self):
        note = _make_note(is_archived=False)
        note.archive()
        assert note.is_archived is True

    def test_archive_unpins(self):
        note = _make_note(is_pinned=True, is_archived=False)
        note.archive()
        assert note.is_pinned is False
        assert note.is_archived is True

    def test_unarchive_clears_flag(self):
        note = _make_note(is_archived=True)
        note.unarchive()
        assert note.is_archived is False

    def test_archive_updates_timestamp(self):
        note = _make_note()
        old_updated = note.updated_at
        note.archive()
        assert note.updated_at >= old_updated

    def test_unarchive_updates_timestamp(self):
        note = _make_note(is_archived=True)
        old_updated = note.updated_at
        note.unarchive()
        assert note.updated_at >= old_updated


# ============================================================================
# CONSTANTS TESTS
# ============================================================================

class TestNoteConstants:
    """비즈니스 상수 테스트."""

    def test_max_notes_per_user(self):
        assert MAX_NOTES_PER_USER == 500

    def test_max_tags(self):
        assert MAX_TAGS == 20

    def test_max_tag_length(self):
        assert MAX_TAG_LENGTH == 50

    def test_max_title_length(self):
        assert MAX_TITLE_LENGTH == 200
