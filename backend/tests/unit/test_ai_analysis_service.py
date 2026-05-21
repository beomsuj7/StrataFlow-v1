"""
Unit tests for ``backend.app.application.services.ai_analysis_service``

Tests SentimentHistoryStore: record, list_all, query, total, maxlen eviction.
"""
from __future__ import annotations

import pytest

from app.application.services.ai_analysis_service import SentimentHistoryStore
from app.domain.entities.ai_analysis import SentimentSnapshot


# ------------------------------------------------------------------
# SentimentHistoryStore
# ------------------------------------------------------------------
class TestSentimentHistoryStore:
    def _make_store(self, max_size: int = 100) -> SentimentHistoryStore:
        return SentimentHistoryStore(max_size=max_size)

    # -- record / total -----------------------------------------
    def test_record_increments_total(self):
        store = self._make_store()
        store.record("BULLISH", 60, source="test")
        assert store.total == 1

    def test_record_returns_snapshot(self):
        store = self._make_store()
        snap = store.record("BEARISH", 30, source="test")
        assert isinstance(snap, SentimentSnapshot)
        assert snap.sentiment == "BEARISH"
        assert snap.score == 30

    def test_record_multiple(self):
        store = self._make_store()
        for i in range(5):
            store.record("NEUTRAL", 50 + i, source="test")
        assert store.total == 5

    # -- list_all ----------------------------------------------
    def test_list_all_returns_all(self):
        store = self._make_store()
        store.record("BULLISH", 70, source="test")
        store.record("BEARISH", 40, source="test")
        assert len(store.list_all()) == 2

    def test_list_all_preserves_insertion_order(self):
        store = self._make_store()
        s1 = store.record("BULLISH", 70, source="test")
        s2 = store.record("BEARISH", 40, source="test")
        all_items = store.list_all()
        assert all_items[0].sentiment == "BULLISH"
        assert all_items[1].sentiment == "BEARISH"

    # -- maxlen eviction --------------------------------------
    def test_maxlen_eviction(self):
        store = self._make_store(max_size=3)
        scores = []
        for i in range(5):
            snap = store.record("BULLISH", 50 + i, source="test")
            scores.append(snap.score)
        assert store.total == 3
        remaining_scores = [s.score for s in store.list_all()]
        assert 50 not in remaining_scores  # first evicted
        assert 51 not in remaining_scores  # second evicted
        assert 52 in remaining_scores

    # -- query with cutoff ------------------------------------
    def test_query_cutoff(self):
        store = self._make_store()
        # record three snapshots -- timestamps are auto-generated (UTC now)
        # We can't control timestamps easily, so we test that query returns
        # results with a cutoff far in the past (everything passes)
        store.record("BULLISH", 70, source="test")
        store.record("NEUTRAL", 50, source="test")
        store.record("BEARISH", 30, source="test")
        result = store.query(cutoff_iso="2000-01-01T00:00:00")
        assert len(result) == 3

    def test_query_cutoff_future_returns_nothing(self):
        store = self._make_store()
        store.record("BULLISH", 70, source="test")
        result = store.query(cutoff_iso="2099-01-01T00:00:00")
        assert len(result) == 0

    def test_query_most_recent_first(self):
        store = self._make_store()
        s1 = store.record("BULLISH", 70, source="test")
        s2 = store.record("BEARISH", 40, source="test")
        result = store.query(cutoff_iso="2000-01-01T00:00:00")
        # Most recent (s2) should appear first in the query result
        assert result[0].sentiment == "BEARISH"

    def test_query_limit(self):
        store = self._make_store()
        for i in range(10):
            store.record("NEUTRAL", 50, source="test")
        result = store.query(cutoff_iso="2000-01-01T00:00:00", limit=3)
        assert len(result) == 3

    def test_query_empty_store(self):
        store = self._make_store()
        result = store.query(cutoff_iso="2000-01-01T00:00:00")
        assert result == []

    # -- empty store ------------------------------------------
    def test_fresh_store_total_zero(self):
        store = self._make_store()
        assert store.total == 0

    def test_fresh_store_list_all_empty(self):
        store = self._make_store()
        assert store.list_all() == []

    # -- record with details ----------------------------------
    def test_record_with_details(self):
        store = self._make_store()
        snap = store.record("BULLISH", 80, source="test", details={"key": "val"})
        assert snap.details == {"key": "val"}

    def test_record_without_details_defaults_empty_dict(self):
        store = self._make_store()
        snap = store.record("NEUTRAL", 50, source="test")
        assert snap.details == {}
