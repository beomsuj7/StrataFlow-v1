"""
WatchlistService Application Service Unit Tests

22 tests covering:
  - Default watchlist (get, add symbol, remove symbol)
  - Multi-watchlist CRUD (list_all, create, delete)
  - Symbol management in specific lists
  - Error cases (not found, validation, overflow)
"""
from typing import Dict, List, Optional
from unittest.mock import AsyncMock

import pytest

from shared.core.exceptions import RecordNotFoundError, ValidationError
from app.domain.entities.watchlist import (
    DEFAULT_LIST_ID,
    DEFAULT_SYMBOLS,
    MAX_WATCHLISTS_PER_USER,
    WatchlistGroup,
    WatchlistSymbol,
)
from app.domain.repositories.watchlist_repository import IWatchlistRepository
from app.application.services.watchlist_service import WatchlistService


# ============================================================================
# MOCK REPOSITORY
# ============================================================================


class MockWatchlistRepository:
    """IWatchlistRepository의 인메모리 테스트 구현."""

    def __init__(self) -> None:
        # user_id -> list_id -> WatchlistGroup
        self._store: Dict[int, Dict[str, WatchlistGroup]] = {}

    async def get_default(self, user_id: int) -> Optional[WatchlistGroup]:
        user_data = self._store.get(user_id, {})
        return user_data.get(DEFAULT_LIST_ID)

    async def save(self, group: WatchlistGroup) -> WatchlistGroup:
        if group.user_id not in self._store:
            self._store[group.user_id] = {}
        self._store[group.user_id][group.list_id] = group
        return group

    async def get_by_id(
        self, user_id: int, list_id: str
    ) -> Optional[WatchlistGroup]:
        user_data = self._store.get(user_id, {})
        return user_data.get(list_id)

    async def list_by_user(self, user_id: int) -> List[WatchlistGroup]:
        user_data = self._store.get(user_id, {})
        return list(user_data.values())

    async def delete(self, user_id: int, list_id: str) -> bool:
        user_data = self._store.get(user_id, {})
        if list_id in user_data:
            del user_data[list_id]
            return True
        return False

    async def count_by_user(self, user_id: int) -> int:
        return len(self._store.get(user_id, {}))


# ============================================================================
# FIXTURES
# ============================================================================


@pytest.fixture
def mock_repo() -> MockWatchlistRepository:
    return MockWatchlistRepository()


@pytest.fixture
def service(mock_repo: MockWatchlistRepository) -> WatchlistService:
    return WatchlistService(repository=mock_repo)


@pytest.fixture
def user_id() -> int:
    return 42


# ============================================================================
# DEFAULT WATCHLIST
# ============================================================================


class TestGetDefaultWatchlist:
    """기본 관심목록 조회 테스트."""

    async def test_creates_default_if_missing(self, service, user_id):
        group = await service.get_default_watchlist(user_id)
        assert group.list_id == DEFAULT_LIST_ID
        assert group.user_id == user_id
        assert group.is_default is True
        assert group.count == len(DEFAULT_SYMBOLS)

    async def test_returns_existing(self, service, user_id):
        # Create first
        await service.get_default_watchlist(user_id)
        # Add a symbol
        await service.add_symbol(user_id, "NEWONE")
        # Fetch again
        group = await service.get_default_watchlist(user_id)
        assert group.has_symbol("NEWONE")


class TestAddSymbol:
    """기본 관심목록 종목 추가 테스트."""

    async def test_add_success(self, service, user_id):
        group, added = await service.add_symbol(user_id, "AAPL")
        assert group.has_symbol("AAPL")
        assert added is True

    async def test_add_duplicate_no_error(self, service, user_id):
        await service.add_symbol(user_id, "AAPL")
        group, added = await service.add_symbol(user_id, "AAPL")
        # Should still have just one
        codes = group.get_symbol_codes()
        assert codes.count("AAPL") == 1
        assert added is False

    async def test_add_normalizes_uppercase(self, service, user_id):
        group, added = await service.add_symbol(user_id, "aapl")
        assert group.has_symbol("AAPL")
        assert added is True


class TestRemoveSymbol:
    """기본 관심목록 종목 제거 테스트."""

    async def test_remove_success(self, service, user_id):
        await service.add_symbol(user_id, "AAPL")
        group = await service.remove_symbol(user_id, "AAPL")
        assert not group.has_symbol("AAPL")

    async def test_remove_not_found_raises(self, service, user_id):
        await service.get_default_watchlist(user_id)
        with pytest.raises(RecordNotFoundError):
            await service.remove_symbol(user_id, "NOTHERE")

    async def test_remove_from_default_symbols(self, service, user_id):
        group = await service.get_default_watchlist(user_id)
        first = DEFAULT_SYMBOLS[0]
        group = await service.remove_symbol(user_id, first)
        assert not group.has_symbol(first)


# ============================================================================
# MULTI-WATCHLIST CRUD
# ============================================================================


class TestGetAllLists:
    """전체 관심목록 조회 테스트."""

    async def test_auto_creates_default(self, service, user_id):
        groups = await service.get_all_lists(user_id)
        assert len(groups) >= 1
        assert any(g.is_default for g in groups)

    async def test_includes_custom_lists(self, service, user_id):
        await service.get_default_watchlist(user_id)
        await service.create_list(user_id, "Custom")
        groups = await service.get_all_lists(user_id)
        assert len(groups) == 2


class TestCreateList:
    """관심목록 그룹 생성 테스트."""

    async def test_create_success(self, service, user_id):
        group = await service.create_list(
            user_id, "Tech", description="Tech stocks", color="#3B82F6"
        )
        assert group.name == "Tech"
        assert group.description == "Tech stocks"
        assert group.color == "#3B82F6"
        assert group.count == 0

    async def test_create_assigns_uuid(self, service, user_id):
        group = await service.create_list(user_id, "New")
        assert group.list_id is not None
        assert len(group.list_id) == 8

    async def test_create_overflow_raises(self, service, user_id, mock_repo):
        # Fill up to max
        for i in range(MAX_WATCHLISTS_PER_USER):
            g = WatchlistGroup(
                list_id=f"list{i}", user_id=user_id, name=f"List {i}"
            )
            await mock_repo.save(g)

        with pytest.raises(ValidationError):
            await service.create_list(user_id, "Overflow")

    async def test_create_invalid_color_raises(self, service, user_id):
        with pytest.raises(ValidationError):
            await service.create_list(user_id, "Bad", color="notacolor")


class TestDeleteList:
    """관심목록 그룹 삭제 테스트."""

    async def test_delete_success(self, service, user_id):
        group = await service.create_list(user_id, "Temporary")
        await service.delete_list(user_id, group.list_id)

        groups = await service.get_all_lists(user_id)
        assert not any(g.list_id == group.list_id for g in groups)

    async def test_delete_default_raises(self, service, user_id):
        with pytest.raises(ValidationError, match="기본"):
            await service.delete_list(user_id, DEFAULT_LIST_ID)

    async def test_delete_not_found_raises(self, service, user_id):
        with pytest.raises(RecordNotFoundError):
            await service.delete_list(user_id, "nonexistent")


# ============================================================================
# SYMBOL MANAGEMENT IN SPECIFIC LISTS
# ============================================================================


class TestListSymbolManagement:
    """특정 그룹 종목 관리 테스트."""

    async def test_add_to_list(self, service, user_id):
        group = await service.create_list(user_id, "Custom")
        updated, added = await service.add_symbol_to_list(
            user_id, group.list_id, "005930"
        )
        assert updated.has_symbol("005930")
        assert updated.count == 1
        assert added is True

    async def test_add_to_nonexistent_list_raises(self, service, user_id):
        with pytest.raises(RecordNotFoundError):
            await service.add_symbol_to_list(user_id, "nope", "005930")

    async def test_remove_from_list(self, service, user_id):
        group = await service.create_list(user_id, "Custom")
        await service.add_symbol_to_list(user_id, group.list_id, "005930")
        updated = await service.remove_symbol_from_list(
            user_id, group.list_id, "005930"
        )
        assert not updated.has_symbol("005930")

    async def test_remove_nonexistent_symbol_raises(self, service, user_id):
        group = await service.create_list(user_id, "Custom")
        with pytest.raises(RecordNotFoundError):
            await service.remove_symbol_from_list(
                user_id, group.list_id, "NOPE"
            )
