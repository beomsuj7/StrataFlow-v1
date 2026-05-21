"""
ES Indexing Pipeline Integration Tests (A7.4)

Validates the full news -> Elasticsearch indexing pipeline:
1. DataExporter connects and creates indices
2. News articles are bulk-indexed to ES
3. Sentiment data is appended via partial update
4. Backend admin/es-sync endpoint triggers the pipeline
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime, timezone


# =============================================
# DataExporter Unit-level Verification
# =============================================


class TestDataExporterConnect:
    """DataExporter ES 연결 테스트"""

    @pytest.mark.asyncio
    async def test_connect_elasticsearch_calls_manager(self):
        """connect_elasticsearch가 ElasticsearchConnectionManager.connect_async()를 호출"""
        with patch(
            "app.application.services.data_exporter.ElasticsearchConnectionManager"
        ) as MockManager:
            mock_instance = MagicMock()
            mock_instance.connect_async = AsyncMock(return_value=MagicMock())
            MockManager.return_value = mock_instance

            from backend.app.application.services.data_exporter import DataExporter

            exporter = DataExporter()
            await exporter.connect_elasticsearch()

            mock_instance.connect_async.assert_awaited_once()
            assert exporter.es_client is not None


class TestDataExporterNewsExport:
    """뉴스 ES 인덱싱 테스트"""

    @pytest.mark.asyncio
    async def test_export_news_returns_counts(self):
        """export_news_to_es가 exported/failed 카운트 반환"""
        with patch(
            "app.application.services.data_exporter.ElasticsearchConnectionManager"
        ) as MockManager, patch(
            "app.application.services.data_exporter.get_session"
        ) as mock_session_ctx:
            # Mock ES
            mock_es = AsyncMock()
            mock_es.indices.exists = AsyncMock(return_value=True)
            mock_mgr = MagicMock()
            mock_mgr.connect_async = AsyncMock(return_value=mock_es)
            MockManager.return_value = mock_mgr

            # Mock DB session -- no rows
            mock_session = AsyncMock()
            mock_result = MagicMock()
            mock_result.fetchall.return_value = []
            mock_session.execute = AsyncMock(return_value=mock_result)
            mock_cm = AsyncMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
            mock_cm.__aexit__ = AsyncMock(return_value=False)
            mock_session_ctx.return_value = mock_cm

            from backend.app.application.services.data_exporter import DataExporter

            exporter = DataExporter()
            await exporter.connect_elasticsearch()
            result = await exporter.export_news_to_es()

            assert result["exported"] == 0
            assert result["failed"] == 0


class TestDataExporterSentimentExport:
    """감성 데이터 ES partial update 테스트"""

    @pytest.mark.asyncio
    async def test_export_sentiment_no_data(self):
        """데이터 없을 때 updated=0"""
        with patch(
            "app.application.services.data_exporter.ElasticsearchConnectionManager"
        ) as MockManager, patch(
            "app.application.services.data_exporter.get_session"
        ) as mock_session_ctx:
            mock_es = AsyncMock()
            mock_mgr = MagicMock()
            mock_mgr.connect_async = AsyncMock(return_value=mock_es)
            MockManager.return_value = mock_mgr

            mock_session = AsyncMock()
            mock_result = MagicMock()
            mock_result.fetchall.return_value = []
            mock_session.execute = AsyncMock(return_value=mock_result)
            mock_cm = AsyncMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_session)
            mock_cm.__aexit__ = AsyncMock(return_value=False)
            mock_session_ctx.return_value = mock_cm

            from backend.app.application.services.data_exporter import DataExporter

            exporter = DataExporter()
            await exporter.connect_elasticsearch()
            result = await exporter.export_sentiment_to_es()

            assert result["updated"] == 0
            assert result["failed"] == 0


# =============================================
# Admin ES-Sync Endpoint Test
# =============================================


class TestAdminESSyncEndpoint:
    """POST /admin/es-sync 엔드포인트 테스트"""

    @pytest.mark.asyncio
    async def test_es_sync_endpoint_returns_success(self):
        """ES sync 엔드포인트가 성공 응답 반환"""
        with patch(
            "app.application.services.data_exporter.DataExporter"
        ) as MockExporter:
            mock_exporter = AsyncMock()
            mock_exporter.connect_elasticsearch = AsyncMock()
            mock_exporter.export_news_to_es = AsyncMock(
                return_value={"exported": 5, "failed": 0}
            )
            mock_exporter.export_sentiment_to_es = AsyncMock(
                return_value={"updated": 3, "failed": 0}
            )
            mock_exporter.close = MagicMock()
            MockExporter.return_value = mock_exporter

            from backend.app.api.routers.admin import trigger_es_sync

            response = await trigger_es_sync()

            assert response.success is True
            assert response.news["exported"] == 5
            assert response.sentiment["updated"] == 3
            assert "News: 5" in response.message

    @pytest.mark.asyncio
    async def test_es_sync_endpoint_handles_error(self):
        """ES 연결 실패 시 success=False 반환"""
        with patch(
            "app.application.services.data_exporter.DataExporter"
        ) as MockExporter:
            mock_exporter = AsyncMock()
            mock_exporter.connect_elasticsearch = AsyncMock(
                side_effect=ConnectionError("ES unreachable")
            )
            mock_exporter.close = MagicMock()
            MockExporter.return_value = mock_exporter

            from backend.app.api.routers.admin import trigger_es_sync

            response = await trigger_es_sync()

            assert response.success is False
            assert "error" in response.message.lower() or "ES" in response.message
