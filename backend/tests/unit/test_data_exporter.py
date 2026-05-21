"""
Unit Tests -- DataExporter Service
===================================

Tests the ``DataExporter`` class in
``backend.app.application.services.data_exporter`` by mocking all external
dependencies (Elasticsearch, database sessions).

No real database or Elasticsearch connections are needed.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

import pytest
from shared.core.timezone import KST

pytestmark = pytest.mark.unit


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def _patch_externals():
    """Patch all heavy external imports so DataExporter can be imported
    without real infrastructure."""
    with (
        patch("app.application.services.data_exporter.ElasticsearchConnectionManager") as mock_es_mgr_cls,
        patch("app.application.services.data_exporter.get_session") as mock_get_session,
        patch("app.application.services.data_exporter.settings", new=MagicMock()),
        patch("app.application.services.data_exporter.get_logger", return_value=MagicMock()),
    ):
        mock_es_mgr = MagicMock()
        mock_es_mgr_cls.return_value = mock_es_mgr
        yield {
            "es_manager_cls": mock_es_mgr_cls,
            "es_manager": mock_es_mgr,
            "get_session": mock_get_session,
        }


@pytest.fixture
def exporter(_patch_externals):
    """Return a DataExporter instance with mocked externals."""
    from app.application.services.data_exporter import DataExporter
    exp = DataExporter()
    # Expose mocks for assertions
    exp._mocks = _patch_externals
    return exp


# =============================================================================
# Helper factories
# =============================================================================

def _fake_row(**columns) -> SimpleNamespace:
    """Create a fake SQLAlchemy Row with _mapping attribute."""
    ns = SimpleNamespace(**columns)
    ns._mapping = columns
    return ns


def _make_rows(n: int = 3):
    """Generate *n* fake market_data rows."""
    return [
        _fake_row(
            symbol="005930",
            timestamp=datetime(2026, 2, 19, 10, i, 0, tzinfo=KST),
            open=70000 + i * 100,
            high=71000 + i * 100,
            low=69000 + i * 100,
            close=70500 + i * 100,
            volume=1000 * (i + 1),
        )
        for i in range(n)
    ]


# =============================================================================
# 1. Initialisation
# =============================================================================

class TestDataExporterInit:
    def test_creates_es_manager(self, _patch_externals):
        from app.application.services.data_exporter import DataExporter
        exp = DataExporter()
        _patch_externals["es_manager_cls"].assert_called_once()
        assert exp.es_client is None  # not connected yet

    @pytest.mark.asyncio
    async def test_connect_elasticsearch_delegates_to_manager(self, exporter):
        fake_client = MagicMock()
        exporter.es_manager.connect_async = AsyncMock(return_value=fake_client)

        await exporter.connect_elasticsearch()

        exporter.es_manager.connect_async.assert_called_once()
        assert exporter.es_client is fake_client


# =============================================================================
# 2. export_data
# =============================================================================

class TestExportData:
    @pytest.mark.asyncio
    async def test_export_data_queries_db_with_start_date(self, exporter, _patch_externals):
        """export_data should query the database with the given start_date."""
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_session.execute.return_value = mock_result

        # Make get_session an async context manager yielding our mock session
        ctx = AsyncMock()
        ctx.__aenter__.return_value = mock_session
        _patch_externals["get_session"].return_value = ctx

        start = datetime(2026, 1, 1, tzinfo=KST)
        await exporter.export_data(start_date=start)

        mock_session.execute.assert_called_once()
        call_args = mock_session.execute.call_args
        # session.execute(query, {"start_date": ...})
        params = call_args[0][1]
        assert params["start_date"] == start

    @pytest.mark.asyncio
    async def test_export_data_default_start_date_is_30_days_ago(self, exporter, _patch_externals):
        """When start_date is None, defaults to ~30 days ago."""
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_session.execute.return_value = mock_result

        ctx = AsyncMock()
        ctx.__aenter__.return_value = mock_session
        _patch_externals["get_session"].return_value = ctx

        before = datetime.now(KST).replace(tzinfo=None) - timedelta(days=31)
        await exporter.export_data()  # no start_date

        call_args = mock_session.execute.call_args
        params = call_args[0][1]  # second positional arg is the param dict
        assert params["start_date"] > before

    @pytest.mark.asyncio
    async def test_export_data_calls_bulk_insert_when_rows_and_client(self, exporter, _patch_externals):
        """When rows exist and es_client is set, _bulk_insert is called."""
        rows = _make_rows(2)
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = rows
        mock_session.execute.return_value = mock_result

        ctx = AsyncMock()
        ctx.__aenter__.return_value = mock_session
        _patch_externals["get_session"].return_value = ctx

        exporter.es_client = MagicMock()

        with patch.object(exporter, "_bulk_insert_to_elasticsearch") as mock_bulk:
            await exporter.export_data()
            mock_bulk.assert_called_once_with(rows)

    @pytest.mark.asyncio
    async def test_export_data_skips_bulk_when_no_client(self, exporter, _patch_externals):
        """When rows exist but es_client is None, bulk insert is not called."""
        rows = _make_rows(2)
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = rows
        mock_session.execute.return_value = mock_result

        ctx = AsyncMock()
        ctx.__aenter__.return_value = mock_session
        _patch_externals["get_session"].return_value = ctx

        exporter.es_client = None

        with patch.object(exporter, "_bulk_insert_to_elasticsearch") as mock_bulk:
            await exporter.export_data()
            mock_bulk.assert_not_called()

    @pytest.mark.asyncio
    async def test_export_data_skips_bulk_when_no_rows(self, exporter, _patch_externals):
        """When query returns empty, bulk insert is not called."""
        mock_session = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchall.return_value = []
        mock_session.execute.return_value = mock_result

        ctx = AsyncMock()
        ctx.__aenter__.return_value = mock_session
        _patch_externals["get_session"].return_value = ctx

        exporter.es_client = MagicMock()

        with patch.object(exporter, "_bulk_insert_to_elasticsearch") as mock_bulk:
            await exporter.export_data()
            mock_bulk.assert_not_called()


# =============================================================================
# 3. _bulk_insert_to_elasticsearch
# =============================================================================

class TestBulkInsert:
    @pytest.mark.asyncio
    async def test_builds_correct_actions(self, exporter):
        """Each row becomes a document with _index and _source."""
        rows = _make_rows(2)
        exporter.es_client = MagicMock(spec=["bulk"])

        with patch("elasticsearch.helpers.async_bulk", return_value=(2, [])) as mock_bulk_fn:
            await exporter._bulk_insert_to_elasticsearch(rows)

            mock_bulk_fn.assert_called_once()
            actions = mock_bulk_fn.call_args[0][1]  # second positional arg
            assert len(actions) == 2
            for action in actions:
                assert action["_index"] == "market_data"
                assert "symbol" in action["_source"]

    @pytest.mark.asyncio
    async def test_bulk_reports_success_and_failures(self, exporter):
        """bulk() return values are logged (success, failed)."""
        rows = _make_rows(3)
        exporter.es_client = MagicMock(spec=["bulk"])

        with patch("elasticsearch.helpers.async_bulk", return_value=(2, [{"error": "x"}])):
            # Should not raise
            await exporter._bulk_insert_to_elasticsearch(rows)

    @pytest.mark.asyncio
    async def test_handles_exception_gracefully(self, exporter):
        """An exception inside _bulk_insert_to_elasticsearch is caught, not raised."""
        rows = _make_rows(1)
        exporter.es_client = MagicMock(spec=["bulk"])

        with patch("elasticsearch.helpers.async_bulk", side_effect=RuntimeError("boom")):
            # Must NOT propagate
            await exporter._bulk_insert_to_elasticsearch(rows)

    @pytest.mark.asyncio
    async def test_skips_when_client_has_no_bulk(self, exporter):
        """If es_client doesn't support bulk, log a warning and return."""
        rows = _make_rows(1)
        # Client without 'bulk' attribute
        exporter.es_client = MagicMock(spec=[])

        # Should not raise
        await exporter._bulk_insert_to_elasticsearch(rows)


# =============================================================================
# 4. run_export_job
# =============================================================================

class TestRunExportJob:
    @pytest.mark.asyncio
    async def test_connects_if_not_already_connected(self, exporter):
        """If es_client is None, connect_elasticsearch is called first."""
        exporter.es_client = None

        with (
            patch.object(exporter, "connect_elasticsearch") as mock_connect,
            patch.object(exporter, "export_data", new_callable=AsyncMock) as mock_export,
            patch.object(exporter, "export_news_to_es", new_callable=AsyncMock) as mock_news,
        ):
            await exporter.run_export_job()
            mock_connect.assert_called_once()
            mock_export.assert_called_once()

    @pytest.mark.asyncio
    async def test_skips_connect_if_already_connected(self, exporter):
        """If es_client is already set, connect is not called again."""
        exporter.es_client = MagicMock()

        with (
            patch.object(exporter, "connect_elasticsearch") as mock_connect,
            patch.object(exporter, "export_data", new_callable=AsyncMock) as mock_export,
            patch.object(exporter, "export_news_to_es", new_callable=AsyncMock) as mock_news,
        ):
            await exporter.run_export_job()
            mock_connect.assert_not_called()
            mock_export.assert_called_once()

    @pytest.mark.asyncio
    async def test_handles_export_error(self, exporter):
        """Errors inside export_data are caught; run_export_job does not raise."""
        exporter.es_client = MagicMock()

        with (
            patch.object(
                exporter, "export_data", new_callable=AsyncMock, side_effect=RuntimeError("db down")
            ),
            patch.object(exporter, "export_news_to_es", new_callable=AsyncMock),
        ):
            # Must NOT raise
            await exporter.run_export_job()


# =============================================================================
# 5. close
# =============================================================================

class TestClose:
    def test_close_delegates_to_es_manager(self, exporter):
        exporter.close()
        exporter.es_manager.close.assert_called_once()
