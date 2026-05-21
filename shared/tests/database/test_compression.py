"""
Tests for TimescaleDB Compression Policy Manager
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.compression import (
    CompressionConfig,
    CompressionInterval,
    CompressionPolicyManager,
    CompressionStats,
    SegmentBy,
    create_compression_manager,
    PREDEFINED_CONFIGS,
)


# ========================================
# Fixtures
# ========================================

@pytest.fixture
def mock_session():
    """Mock AsyncSession"""
    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    return session


@pytest.fixture
def compression_manager(mock_session):
    """CompressionPolicyManager 인스턴스"""
    return CompressionPolicyManager(mock_session)


@pytest.fixture
def sample_config():
    """샘플 압축 설정"""
    return CompressionConfig(
        hypertable_name="stock_prices",
        compress_after=CompressionInterval.ONE_DAY,
        segment_by=SegmentBy.SYMBOL,
        orderby_columns=["time", "symbol"]
    )


# ========================================
# CompressionInterval Tests
# ========================================

def test_compression_interval_enum():
    """CompressionInterval enum 값 확인"""
    assert CompressionInterval.ONE_DAY.value == "1 day"
    assert CompressionInterval.THREE_DAYS.value == "3 days"
    assert CompressionInterval.ONE_WEEK.value == "7 days"
    assert CompressionInterval.TWO_WEEKS.value == "14 days"
    assert CompressionInterval.ONE_MONTH.value == "30 days"


# ========================================
# SegmentBy Tests
# ========================================

def test_segment_by_enum():
    """SegmentBy enum 값 확인"""
    assert SegmentBy.NONE.value is None
    assert SegmentBy.SYMBOL.value == "symbol"
    assert SegmentBy.EXCHANGE.value == "exchange"
    assert SegmentBy.SECTOR.value == "sector"


# ========================================
# CompressionConfig Tests
# ========================================

def test_compression_config_initialization():
    """CompressionConfig 초기화"""
    config = CompressionConfig(
        hypertable_name="test_table",
        compress_after=CompressionInterval.THREE_DAYS,
        segment_by=SegmentBy.SYMBOL
    )
    
    assert config.hypertable_name == "test_table"
    assert config.compress_after == CompressionInterval.THREE_DAYS
    assert config.segment_by == SegmentBy.SYMBOL
    assert config.orderby_columns == ["time"]  # default


def test_compression_config_custom_orderby():
    """CompressionConfig 커스텀 orderby"""
    config = CompressionConfig(
        hypertable_name="tick_data",
        orderby_columns=["time", "price", "volume"]
    )
    
    assert config.orderby_columns == ["time", "price", "volume"]


def test_compression_config_empty_orderby():
    """CompressionConfig 빈 orderby는 'time'으로 자동 설정"""
    config = CompressionConfig(
        hypertable_name="test_table",
        orderby_columns=[]
    )
    
    assert config.orderby_columns == ["time"]


# ========================================
# CompressionStats Tests
# ========================================

def test_compression_stats_initialization():
    """CompressionStats 초기화"""
    stats = CompressionStats(
        hypertable_name="stock_prices",
        total_chunks=100,
        compressed_chunks=80,
        uncompressed_chunks=20,
        total_size_bytes=10000000,
        compressed_size_bytes=2000000,
        uncompressed_size_bytes=8000000,
        compression_ratio=0.25,
        disk_savings_percent=60.0
    )
    
    assert stats.hypertable_name == "stock_prices"
    assert stats.total_chunks == 100
    assert stats.compressed_chunks == 80
    assert stats.compression_ratio == 0.25
    assert stats.disk_savings_percent == 60.0


def test_compression_stats_from_query_result():
    """CompressionStats 쿼리 결과에서 생성"""
    result = {
        "total_chunks": 50,
        "compressed_chunks": 30,
        "uncompressed_chunks": 20,
        "total_size_bytes": 5000000,
        "compressed_size_bytes": 1000000,
        "uncompressed_size_bytes": 4000000,
        "last_compressed_at": datetime(2024, 1, 15, 12, 0, 0)
    }
    
    stats = CompressionStats.from_query_result("test_table", result)
    
    assert stats.hypertable_name == "test_table"
    assert stats.total_chunks == 50
    assert stats.compressed_chunks == 30
    assert stats.uncompressed_chunks == 20
    assert stats.compression_ratio == 0.25  # 1000000 / 4000000
    assert stats.disk_savings_percent == 60.0  # (4000000 - 1000000) / 5000000 * 100
    assert stats.last_compressed_at == datetime(2024, 1, 15, 12, 0, 0)


def test_compression_stats_zero_values():
    """CompressionStats 0 값 처리"""
    result = {
        "total_chunks": 0,
        "compressed_chunks": 0,
        "uncompressed_chunks": 0,
        "total_size_bytes": 0,
        "compressed_size_bytes": 0,
        "uncompressed_size_bytes": 0,
    }
    
    stats = CompressionStats.from_query_result("empty_table", result)
    
    assert stats.compression_ratio == 1.0  # division by zero 방지
    assert stats.disk_savings_percent == 0.0


def test_compression_stats_null_values():
    """CompressionStats NULL 값 처리"""
    result = {
        "total_chunks": None,
        "compressed_chunks": None,
        "uncompressed_chunks": None,
        "total_size_bytes": None,
        "compressed_size_bytes": None,
        "uncompressed_size_bytes": None,
    }
    
    stats = CompressionStats.from_query_result("null_table", result)
    
    assert stats.total_chunks == 0
    assert stats.compressed_chunks == 0
    assert stats.total_size_bytes == 0
    assert stats.compression_ratio == 1.0
    assert stats.disk_savings_percent == 0.0


# ========================================
# CompressionPolicyManager Tests
# ========================================

@pytest.mark.asyncio
async def test_compression_manager_initialization(mock_session):
    """CompressionPolicyManager 초기화"""
    manager = CompressionPolicyManager(mock_session)
    
    assert manager.session == mock_session
    assert manager._compression_jobs == {}


@pytest.mark.asyncio
async def test_enable_compression_success(compression_manager, mock_session, sample_config):
    """압축 활성화 성공"""
    # Mock hypertable 존재 확인
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(cnt=1)
    mock_session.execute.return_value = mock_result
    
    result = await compression_manager.enable_compression(sample_config)
    
    assert result is True
    assert mock_session.execute.call_count >= 1
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_enable_compression_table_not_exists(compression_manager, mock_session, sample_config):
    """압축 활성화 실패 - 테이블 없음"""
    # Mock hypertable 존재하지 않음
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(cnt=0)
    mock_session.execute.return_value = mock_result
    
    result = await compression_manager.enable_compression(sample_config)
    
    assert result is False
    assert not mock_session.commit.called


@pytest.mark.asyncio
async def test_enable_compression_exception(compression_manager, mock_session, sample_config):
    """압축 활성화 실패 - 예외 발생"""
    # Mock: hypertable exists (first execute succeeds)
    mock_ht_result = Mock()
    mock_ht_result.fetchone.return_value = Mock(cnt=1)
    
    mock_session.execute.side_effect = [mock_ht_result, Exception("Database error")]
    
    result = await compression_manager.enable_compression(sample_config)
    
    assert result is False
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_add_compression_policy_success(compression_manager, mock_session, sample_config):
    """압축 정책 추가 성공"""
    # Mock: 기존 정책 없음
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = None
    
    # Mock: 정책 추가 성공
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = Mock(job_id=1001)
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    job_id = await compression_manager.add_compression_policy(sample_config)
    
    assert job_id == 1001
    assert compression_manager._compression_jobs["stock_prices"] == 1001
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_add_compression_policy_replace_existing(compression_manager, mock_session, sample_config):
    """압축 정책 추가 - 기존 정책 교체"""
    # Mock: 기존 정책 존재
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(job_id=999)
    
    # Mock: 정책 제거 성공
    mock_result2 = Mock()
    
    # Mock: 새 정책 추가 성공
    mock_result3 = Mock()
    mock_result3.fetchone.return_value = Mock(job_id=1002)
    
    mock_session.execute.side_effect = [mock_result1, mock_result2, mock_result3]
    
    job_id = await compression_manager.add_compression_policy(sample_config)
    
    assert job_id == 1002
    assert compression_manager._compression_jobs["stock_prices"] == 1002


@pytest.mark.asyncio
async def test_add_compression_policy_no_job_id(compression_manager, mock_session, sample_config):
    """압축 정책 추가 실패 - Job ID 없음"""
    # Mock: 정책 추가 실패 (job_id 없음)
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = None
    
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = None
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    job_id = await compression_manager.add_compression_policy(sample_config)
    
    assert job_id is None


@pytest.mark.asyncio
async def test_compress_chunk_manually_success(compression_manager, mock_session):
    """청크 수동 압축 성공"""
    result = await compression_manager.compress_chunk_manually(
        "stock_prices",
        "_hyper_1_1_chunk"
    )
    
    assert result is True
    assert mock_session.execute.called
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_compress_chunk_manually_exception(compression_manager, mock_session):
    """청크 수동 압축 실패"""
    mock_session.execute.side_effect = Exception("Compression failed")
    
    result = await compression_manager.compress_chunk_manually(
        "stock_prices",
        "_hyper_1_1_chunk"
    )
    
    assert result is False
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_decompress_chunk_success(compression_manager, mock_session):
    """청크 압축 해제 성공"""
    result = await compression_manager.decompress_chunk("_hyper_1_1_chunk")
    
    assert result is True
    assert mock_session.execute.called
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_decompress_chunk_exception(compression_manager, mock_session):
    """청크 압축 해제 실패"""
    mock_session.execute.side_effect = Exception("Decompression failed")
    
    result = await compression_manager.decompress_chunk("_hyper_1_1_chunk")
    
    assert result is False
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_get_compression_stats_success(compression_manager, mock_session):
    """압축 통계 조회 성공"""
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(
        total_chunks=100,
        compressed_chunks=75,
        uncompressed_chunks=25,
        total_size_bytes=10000000,
        compressed_size_bytes=2500000,
        uncompressed_size_bytes=7500000,
        last_compressed_at=datetime(2024, 1, 20, 10, 30, 0)
    )
    mock_session.execute.return_value = mock_result
    
    stats = await compression_manager.get_compression_stats("stock_prices")
    
    assert stats is not None
    assert stats.hypertable_name == "stock_prices"
    assert stats.total_chunks == 100
    assert stats.compressed_chunks == 75
    assert stats.uncompressed_chunks == 25
    assert stats.compression_ratio == pytest.approx(0.333, rel=0.01)
    assert stats.disk_savings_percent == 50.0


@pytest.mark.asyncio
async def test_get_compression_stats_no_data(compression_manager, mock_session):
    """압축 통계 조회 - 데이터 없음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = None
    mock_session.execute.return_value = mock_result
    
    stats = await compression_manager.get_compression_stats("nonexistent_table")
    
    assert stats is None


@pytest.mark.asyncio
async def test_get_compression_stats_exception(compression_manager, mock_session):
    """압축 통계 조회 실패"""
    mock_session.execute.side_effect = Exception("Query failed")
    
    stats = await compression_manager.get_compression_stats("stock_prices")
    
    assert stats is None


@pytest.mark.asyncio
async def test_get_uncompressed_chunks_all(compression_manager, mock_session):
    """압축되지 않은 청크 목록 조회 - 전체"""
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(chunk_name="_hyper_1_1_chunk"),
        Mock(chunk_name="_hyper_1_2_chunk"),
        Mock(chunk_name="_hyper_1_3_chunk"),
    ]
    mock_session.execute.return_value = mock_result
    
    chunks = await compression_manager.get_uncompressed_chunks("stock_prices")
    
    assert len(chunks) == 3
    assert "_hyper_1_1_chunk" in chunks
    assert "_hyper_1_2_chunk" in chunks
    assert "_hyper_1_3_chunk" in chunks


@pytest.mark.asyncio
async def test_get_uncompressed_chunks_older_than(compression_manager, mock_session):
    """압축되지 않은 청크 목록 조회 - 기간 필터"""
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(chunk_name="_hyper_1_1_chunk"),
        Mock(chunk_name="_hyper_1_2_chunk"),
    ]
    mock_session.execute.return_value = mock_result
    
    chunks = await compression_manager.get_uncompressed_chunks(
        "stock_prices",
        older_than=timedelta(days=7)
    )
    
    assert len(chunks) == 2
    assert mock_session.execute.called


@pytest.mark.asyncio
async def test_get_uncompressed_chunks_empty(compression_manager, mock_session):
    """압축되지 않은 청크 목록 조회 - 빈 결과"""
    mock_result = Mock()
    mock_result.fetchall.return_value = []
    mock_session.execute.return_value = mock_result
    
    chunks = await compression_manager.get_uncompressed_chunks("stock_prices")
    
    assert len(chunks) == 0


@pytest.mark.asyncio
async def test_get_uncompressed_chunks_exception(compression_manager, mock_session):
    """압축되지 않은 청크 목록 조회 실패"""
    mock_session.execute.side_effect = Exception("Query failed")
    
    chunks = await compression_manager.get_uncompressed_chunks("stock_prices")
    
    assert len(chunks) == 0


@pytest.mark.asyncio
async def test_remove_compression_policy_success(compression_manager, mock_session):
    """압축 정책 제거 성공"""
    # Mock: 정책 존재
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(job_id=1001)
    mock_session.execute.return_value = mock_result
    
    compression_manager._compression_jobs["stock_prices"] = 1001
    
    result = await compression_manager.remove_compression_policy("stock_prices")
    
    assert result is True
    assert "stock_prices" not in compression_manager._compression_jobs
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_remove_compression_policy_not_found(compression_manager, mock_session):
    """압축 정책 제거 실패 - 정책 없음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = None
    mock_session.execute.return_value = mock_result
    
    result = await compression_manager.remove_compression_policy("nonexistent_table")
    
    assert result is False


@pytest.mark.asyncio
async def test_build_compression_settings_with_segment_by(compression_manager):
    """압축 설정 생성 - segment_by 있음"""
    config = CompressionConfig(
        hypertable_name="stock_prices",
        segment_by=SegmentBy.SYMBOL,
        orderby_columns=["time", "price"]
    )
    
    settings = compression_manager._build_compression_settings(config)
    
    assert settings["segment_by"] == "symbol"
    assert settings["orderby"] == "time DESC, price DESC"


@pytest.mark.asyncio
async def test_build_compression_settings_without_segment_by(compression_manager):
    """압축 설정 생성 - segment_by 없음"""
    config = CompressionConfig(
        hypertable_name="tick_data",
        segment_by=SegmentBy.NONE,
        orderby_columns=["time"]
    )
    
    settings = compression_manager._build_compression_settings(config)
    
    assert settings["segment_by"] == ""
    assert settings["orderby"] == "time DESC"


# ========================================
# Integration Tests
# ========================================

@pytest.mark.asyncio
async def test_full_compression_workflow(compression_manager, mock_session, sample_config):
    """전체 압축 워크플로우 통합 테스트"""
    # Step 1: 압축 활성화
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=1)
    
    # Step 2: 정책 추가
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = None  # 기존 정책 없음
    
    mock_result3 = Mock()
    mock_result3.fetchone.return_value = Mock(job_id=1001)
    
    # Step 3: 통계 조회
    mock_result4 = Mock()
    mock_result4.fetchone.return_value = Mock(
        total_chunks=50,
        compressed_chunks=30,
        uncompressed_chunks=20,
        total_size_bytes=5000000,
        compressed_size_bytes=1000000,
        uncompressed_size_bytes=4000000,
        last_compressed_at=None
    )
    
    mock_session.execute.side_effect = [
        mock_result1, mock_result1,  # enable_compression
        mock_result2, mock_result3,  # add_compression_policy
        mock_result4  # get_compression_stats
    ]
    
    # 실행
    enabled = await compression_manager.enable_compression(sample_config)
    assert enabled is True
    
    job_id = await compression_manager.add_compression_policy(sample_config)
    assert job_id == 1001
    
    stats = await compression_manager.get_compression_stats("stock_prices")
    assert stats is not None
    assert stats.compressed_chunks == 30
    assert stats.disk_savings_percent == 60.0


@pytest.mark.asyncio
async def test_manual_compression_multiple_chunks(compression_manager, mock_session):
    """여러 청크 수동 압축"""
    chunks = ["_hyper_1_1_chunk", "_hyper_1_2_chunk", "_hyper_1_3_chunk"]
    
    for chunk in chunks:
        result = await compression_manager.compress_chunk_manually("stock_prices", chunk)
        assert result is True
    
    assert mock_session.execute.call_count == 3
    assert mock_session.commit.call_count == 3


# ========================================
# Factory & Predefined Configs Tests
# ========================================

def test_create_compression_manager(mock_session):
    """팩토리 함수 테스트"""
    manager = create_compression_manager(mock_session)
    
    assert isinstance(manager, CompressionPolicyManager)
    assert manager.session == mock_session


def test_predefined_configs_existence():
    """사전 정의된 설정 존재 확인"""
    assert "stock_prices" in PREDEFINED_CONFIGS
    assert "tick_data" in PREDEFINED_CONFIGS
    assert "order_book" in PREDEFINED_CONFIGS
    assert "trades" in PREDEFINED_CONFIGS


def test_predefined_config_stock_prices():
    """stock_prices 사전 설정 검증"""
    config = PREDEFINED_CONFIGS["stock_prices"]
    
    assert config.hypertable_name == "stock_prices"
    assert config.compress_after == CompressionInterval.ONE_DAY
    assert config.segment_by == SegmentBy.SYMBOL
    assert "time" in config.orderby_columns
    assert "symbol" in config.orderby_columns


def test_predefined_config_tick_data():
    """tick_data 사전 설정 검증"""
    config = PREDEFINED_CONFIGS["tick_data"]
    
    assert config.hypertable_name == "tick_data"
    assert config.compress_after == CompressionInterval.ONE_DAY
    assert config.segment_by == SegmentBy.SYMBOL


def test_predefined_config_order_book():
    """order_book 사전 설정 검증"""
    config = PREDEFINED_CONFIGS["order_book"]
    
    assert config.hypertable_name == "order_book"
    assert config.compress_after == CompressionInterval.THREE_DAYS


def test_predefined_config_trades():
    """trades 사전 설정 검증"""
    config = PREDEFINED_CONFIGS["trades"]
    
    assert config.hypertable_name == "trades"
    assert config.compress_after == CompressionInterval.ONE_WEEK
    assert config.segment_by == SegmentBy.NONE


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_compression_with_very_large_orderby_list(compression_manager):
    """매우 긴 orderby 목록"""
    config = CompressionConfig(
        hypertable_name="test_table",
        orderby_columns=["col1", "col2", "col3", "col4", "col5", "col6", "col7", "col8"]
    )
    
    settings = compression_manager._build_compression_settings(config)
    
    assert "col1 DESC" in settings["orderby"]
    assert "col8 DESC" in settings["orderby"]
    assert settings["orderby"].count("DESC") == 8


@pytest.mark.asyncio
async def test_compression_stats_extreme_compression_ratio(compression_manager):
    """극단적인 압축률"""
    result = {
        "total_chunks": 100,
        "compressed_chunks": 100,
        "uncompressed_chunks": 0,
        "total_size_bytes": 100000000,
        "compressed_size_bytes": 1000000,  # 99% 압축
        "uncompressed_size_bytes": 100000000,
    }
    
    stats = CompressionStats.from_query_result("highly_compressed", result)
    
    assert stats.compression_ratio == 0.01
    assert stats.disk_savings_percent == 99.0


@pytest.mark.asyncio
async def test_enable_compression_with_empty_segment_by(compression_manager, mock_session):
    """segment_by 없는 압축 설정"""
    config = CompressionConfig(
        hypertable_name="simple_table",
        segment_by=SegmentBy.NONE
    )
    
    settings = compression_manager._build_compression_settings(config)
    
    assert settings["segment_by"] == ""


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
