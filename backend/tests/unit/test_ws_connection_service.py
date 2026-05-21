"""
Unit tests for ``backend.app.application.services.ws_connection_service``

Tests SubscriptionRegistry: add_symbols, remove_symbols, set_task, get_task,
remove_client, count, get_symbols, is_subscribed.
"""
from __future__ import annotations

import asyncio

import pytest

from app.application.services.ws_connection_service import SubscriptionRegistry


# ------------------------------------------------------------------
# SubscriptionRegistry
# ------------------------------------------------------------------
class TestSubscriptionRegistry:
    def _make_registry(self) -> SubscriptionRegistry:
        return SubscriptionRegistry()

    # -- empty state -------------------------------------------
    def test_fresh_registry_count_zero(self):
        reg = self._make_registry()
        assert reg.count == 0

    def test_fresh_get_symbols_empty(self):
        reg = self._make_registry()
        assert reg.get_symbols("no_client") == set()

    def test_fresh_has_client_false(self):
        reg = self._make_registry()
        assert not reg.has_client("x")

    def test_fresh_is_subscribed_false(self):
        reg = self._make_registry()
        assert not reg.is_subscribed("x", "005930")

    # -- add_symbols -------------------------------------------
    @pytest.mark.asyncio
    async def test_add_symbols_creates_entry(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["005930", "000660"])
        assert reg.count == 1
        assert reg.get_symbols("ws1") == {"005930", "000660"}

    @pytest.mark.asyncio
    async def test_add_symbols_idempotent(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["005930"])
        await reg.add_symbols("ws1", ["005930", "000660"])
        assert reg.get_symbols("ws1") == {"005930", "000660"}

    @pytest.mark.asyncio
    async def test_add_symbols_multiple_clients(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["A"])
        await reg.add_symbols("ws2", ["B"])
        assert reg.count == 2

    # -- has_client / is_subscribed ----------------------------
    @pytest.mark.asyncio
    async def test_has_client_after_add(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["X"])
        assert reg.has_client("ws1")

    @pytest.mark.asyncio
    async def test_is_subscribed_true(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["005930"])
        assert reg.is_subscribed("ws1", "005930")

    @pytest.mark.asyncio
    async def test_is_subscribed_false_wrong_symbol(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["005930"])
        assert not reg.is_subscribed("ws1", "000660")

    # -- remove_symbols ----------------------------------------
    @pytest.mark.asyncio
    async def test_remove_symbols(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["A", "B", "C"])
        await reg.remove_symbols("ws1", ["B"])
        assert reg.get_symbols("ws1") == {"A", "C"}

    @pytest.mark.asyncio
    async def test_remove_symbols_nonexistent_client(self):
        reg = self._make_registry()
        # Should not raise
        await reg.remove_symbols("ghost", ["X"])

    @pytest.mark.asyncio
    async def test_remove_symbols_nonexistent_symbol(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["A"])
        await reg.remove_symbols("ws1", ["Z"])  # Z not present
        assert reg.get_symbols("ws1") == {"A"}

    # -- set_task / get_task -----------------------------------
    @pytest.mark.asyncio
    async def test_set_and_get_task(self):
        reg = self._make_registry()
        dummy = asyncio.Future()
        await reg.set_task("ws1", dummy)
        assert await reg.get_task("ws1") is dummy

    @pytest.mark.asyncio
    async def test_get_task_no_client(self):
        reg = self._make_registry()
        assert await reg.get_task("ghost") is None

    # -- remove_client -----------------------------------------
    @pytest.mark.asyncio
    async def test_remove_client_returns_task(self):
        reg = self._make_registry()
        dummy = asyncio.Future()
        await reg.add_symbols("ws1", ["A"])
        await reg.set_task("ws1", dummy)
        task = await reg.remove_client("ws1")
        assert task is dummy
        assert reg.count == 0
        assert not reg.has_client("ws1")

    @pytest.mark.asyncio
    async def test_remove_client_no_task(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["A"])
        task = await reg.remove_client("ws1")
        assert task is None

    @pytest.mark.asyncio
    async def test_remove_client_nonexistent(self):
        reg = self._make_registry()
        result = await reg.remove_client("ghost")
        assert result is None

    # -- get_symbols returns copy ------------------------------
    @pytest.mark.asyncio
    async def test_get_symbols_returns_copy(self):
        reg = self._make_registry()
        await reg.add_symbols("ws1", ["A", "B"])
        syms = reg.get_symbols("ws1")
        syms.add("Z")
        assert "Z" not in reg.get_symbols("ws1")
