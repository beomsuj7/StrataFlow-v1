"""
WatchlistGroup Domain Entity Unit Tests

26 tests covering:
  - Creation & factory methods
  - Validation (name, color, description, symbols)
  - Business logic (add/remove symbol, duplicate, overflow)
  - Update info
  - Properties and repr
"""
from datetime import datetime, timezone

import pytest

from app.domain.entities.watchlist import (
    COLOR_PATTERN,
    DEFAULT_LIST_ID,
    DEFAULT_SYMBOLS,
    MAX_SYMBOLS_PER_LIST,
    WatchlistGroup,
    WatchlistSymbol,
)


# ============================================================================
# WatchlistSymbol Value Object
# ============================================================================


class TestWatchlistSymbol:
    """WatchlistSymbol 값 객체 테스트."""

    def test_create_valid(self):
        ws = WatchlistSymbol(symbol="005930")
        assert ws.symbol == "005930"
        assert ws.sort_order == 0
        assert isinstance(ws.added_at, datetime)

    def test_normalizes_uppercase(self):
        ws = WatchlistSymbol(symbol="abc")
        assert ws.symbol == "ABC"

    def test_strips_whitespace(self):
        ws = WatchlistSymbol(symbol="  005930  ")
        assert ws.symbol == "005930"

    def test_empty_raises(self):
        with pytest.raises(ValueError, match="비어 있을 수 없습니다"):
            WatchlistSymbol(symbol="")

    def test_whitespace_only_raises(self):
        with pytest.raises(ValueError, match="비어 있을 수 없습니다"):
            WatchlistSymbol(symbol="   ")

    def test_frozen(self):
        ws = WatchlistSymbol(symbol="005930")
        with pytest.raises(AttributeError):
            ws.symbol = "000660"


# ============================================================================
# WatchlistGroup Creation
# ============================================================================


class TestWatchlistGroupCreation:
    """WatchlistGroup 생성 테스트."""

    def test_create_basic(self):
        group = WatchlistGroup(
            list_id="abc123",
            user_id=1,
            name="Tech Stocks",
        )
        assert group.list_id == "abc123"
        assert group.user_id == 1
        assert group.name == "Tech Stocks"
        assert group.count == 0
        assert group.is_default is False

    def test_create_default_factory(self):
        group = WatchlistGroup.create_default(user_id=42)
        assert group.list_id == DEFAULT_LIST_ID
        assert group.user_id == 42
        assert group.name == "My Watchlist"
        assert group.is_default is True
        assert group.count == len(DEFAULT_SYMBOLS)
        assert group.get_symbol_codes() == DEFAULT_SYMBOLS

    def test_create_with_color(self):
        group = WatchlistGroup(
            list_id="x", user_id=1, name="Red", color="#FF0000"
        )
        assert group.color == "#FF0000"


# ============================================================================
# Validation
# ============================================================================


class TestWatchlistGroupValidation:
    """WatchlistGroup 유효성 검증 테스트."""

    def test_empty_list_id_raises(self):
        group = WatchlistGroup(list_id="", user_id=1, name="Test")
        with pytest.raises(ValueError, match="list_id"):
            group.validate()

    def test_empty_name_raises(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="")
        with pytest.raises(ValueError, match="이름"):
            group.validate()

    def test_long_name_raises(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="A" * 101)
        with pytest.raises(ValueError, match="100자"):
            group.validate()

    def test_long_description_raises(self):
        group = WatchlistGroup(
            list_id="x", user_id=1, name="Test", description="D" * 501
        )
        with pytest.raises(ValueError, match="500자"):
            group.validate()

    def test_invalid_color_raises(self):
        group = WatchlistGroup(
            list_id="x", user_id=1, name="Test", color="red"
        )
        with pytest.raises(ValueError, match="색상"):
            group.validate()

    def test_valid_color_passes(self):
        group = WatchlistGroup(
            list_id="x", user_id=1, name="Test", color="#aaBB11"
        )
        group.validate()  # Should not raise

    def test_symbol_overflow_raises(self):
        symbols = [
            WatchlistSymbol(symbol=f"S{i:04d}", sort_order=i)
            for i in range(MAX_SYMBOLS_PER_LIST + 1)
        ]
        group = WatchlistGroup(
            list_id="x", user_id=1, name="Big", symbols=symbols
        )
        with pytest.raises(ValueError, match=str(MAX_SYMBOLS_PER_LIST)):
            group.validate()


# ============================================================================
# Business Logic -- Add / Remove Symbol
# ============================================================================


class TestAddRemoveSymbol:
    """종목 추가/제거 비즈니스 로직 테스트."""

    def test_add_symbol_success(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        result = group.add_symbol("005930")
        assert result is True
        assert group.count == 1
        assert group.has_symbol("005930")

    def test_add_symbol_normalizes_uppercase(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        group.add_symbol("abc")
        assert group.has_symbol("ABC")

    def test_add_duplicate_returns_false(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        group.add_symbol("005930")
        result = group.add_symbol("005930")
        assert result is False
        assert group.count == 1

    def test_add_empty_symbol_raises(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        with pytest.raises(ValueError, match="비어 있을 수 없습니다"):
            group.add_symbol("")

    def test_add_overflow_raises(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        for i in range(MAX_SYMBOLS_PER_LIST):
            group.add_symbol(f"S{i:04d}")

        with pytest.raises(ValueError, match=str(MAX_SYMBOLS_PER_LIST)):
            group.add_symbol("OVERFLOW")

    def test_remove_symbol_success(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        group.add_symbol("005930")
        result = group.remove_symbol("005930")
        assert result is True
        assert group.count == 0

    def test_remove_nonexistent_returns_false(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        result = group.remove_symbol("NOTHERE")
        assert result is False

    def test_remove_normalizes_uppercase(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        group.add_symbol("ABC")
        result = group.remove_symbol("abc")
        assert result is True
        assert group.count == 0

    def test_add_updates_timestamp(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        before = group.updated_at
        group.add_symbol("005930")
        assert group.updated_at >= before


# ============================================================================
# Update Info
# ============================================================================


class TestUpdateInfo:
    """그룹 정보 업데이트 테스트."""

    def test_update_name(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Old")
        group.update_info(name="New")
        assert group.name == "New"

    def test_update_empty_name_raises(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Old")
        with pytest.raises(ValueError, match="이름"):
            group.update_info(name="")

    def test_update_color(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        group.update_info(color="#FF0000")
        assert group.color == "#FF0000"

    def test_update_invalid_color_raises(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        with pytest.raises(ValueError, match="색상"):
            group.update_info(color="notacolor")


# ============================================================================
# Properties and Repr
# ============================================================================


class TestProperties:
    """속성 및 표현 테스트."""

    def test_get_symbol_codes_ordered(self):
        group = WatchlistGroup.create_default(user_id=1)
        codes = group.get_symbol_codes()
        assert codes == DEFAULT_SYMBOLS

    def test_has_symbol(self):
        group = WatchlistGroup.create_default(user_id=1)
        assert group.has_symbol("005930") is True
        assert group.has_symbol("NOTHERE") is False

    def test_repr(self):
        group = WatchlistGroup(list_id="x", user_id=1, name="Test")
        r = repr(group)
        assert "WatchlistGroup" in r
        assert "x" in r
        assert "Test" in r
