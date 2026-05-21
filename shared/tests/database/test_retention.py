"""
Tests for TimescaleDB Retention Policy Manager
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.retention import (
    RetentionConfig,
    RetentionPeriod,
    RetentionPolicyManager,
    RetentionStats,
    DropPolicy,
    DroppedChunkInfo,
    create_retention_manager,
    PREDEFINED_RETENTION_CONFIGS,
)
from shared.core.timezone import KST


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
def retention_manager(mock_session):
    """RetentionPolicyManager 인스턴스"""
    return RetentionPolicyManager(mock_session)


@pytest.fixture
def sample_config():
    """샘플 보관 정책 설정"""
    return RetentionConfig(
        hypertable_name="tick_data",
        retention_period=RetentionPeriod.ONE_MONTH,
        drop_policy=DropPolicy.DROP_CHUNKS
    )


# ========================================
# RetentionPeriod Tests
# ========================================

def test_retention_period_enum():
    """RetentionPeriod enum 값 확인"""
    assert RetentionPeriod.ONE_WEEK.value == "7 days"
    assert RetentionPeriod.TWO_WEEKS.value == "14 days"
    assert RetentionPeriod.ONE_MONTH.value == "30 days"
    assert RetentionPeriod.THREE_MONTHS.value == "90 days"
    assert RetentionPeriod.SIX_MONTHS.value == "180 days"
    assert RetentionPeriod.ONE_YEAR.value == "365 days"
    assert RetentionPeriod.TWO_YEARS.value == "730 days"


# ========================================
# DropPolicy Tests
# ========================================

def test_drop_policy_enum():
    """DropPolicy enum 값 확인"""
    assert DropPolicy.DROP_CHUNKS.value == "drop_chunks"
    assert DropPolicy.DELETE_ROWS.value == "delete_rows"


# ========================================
# RetentionConfig Tests
# ========================================

def test_retention_config_initialization():
    """RetentionConfig 초기화"""
    config = RetentionConfig(
        hypertable_name="test_table",
        retention_period=RetentionPeriod.SIX_MONTHS,
        drop_policy=DropPolicy.DROP_CHUNKS
    )
    
    assert config.hypertable_name == "test_table"
    assert config.retention_period == RetentionPeriod.SIX_MONTHS
    assert config.drop_policy == DropPolicy.DROP_CHUNKS
    assert config.enabled is True  # default


def test_retention_config_get_retention_interval():
    """RetentionConfig INTERVAL 문자열 생성"""
    config = RetentionConfig(
        hypertable_name="tick_data",
        retention_period=RetentionPeriod.ONE_YEAR
    )
    
    interval = config.get_retention_interval()
    
    assert interval == "INTERVAL '365 days'"


def test_retention_config_disabled():
    """RetentionConfig 비활성화"""
    config = RetentionConfig(
        hypertable_name="test_table",
        enabled=False
    )
    
    assert config.enabled is False


# ========================================
# RetentionStats Tests
# ========================================

def test_retention_stats_initialization():
    """RetentionStats 초기화"""
    stats = RetentionStats(
        hypertable_name="stock_prices",
        retention_period="365 days",
        total_chunks=200,
        chunks_to_drop=50,
        estimated_space_freed_bytes=5368709120  # 5 GB
    )
    
    assert stats.hypertable_name == "stock_prices"
    assert stats.total_chunks == 200
    assert stats.chunks_to_drop == 50


def test_retention_stats_space_calculation_mb():
    """RetentionStats MB 계산"""
    stats = RetentionStats(
        hypertable_name="test_table",
        retention_period="30 days",
        total_chunks=100,
        chunks_to_drop=20,
        estimated_space_freed_bytes=104857600  # 100 MB
    )
    
    assert stats.get_estimated_space_freed_mb() == 100.0


def test_retention_stats_space_calculation_gb():
    """RetentionStats GB 계산"""
    stats = RetentionStats(
        hypertable_name="test_table",
        retention_period="30 days",
        total_chunks=100,
        chunks_to_drop=20,
        estimated_space_freed_bytes=10737418240  # 10 GB
    )
    
    assert stats.get_estimated_space_freed_gb() == 10.0


def test_retention_stats_with_timestamps():
    """RetentionStats 타임스탬프 포함"""
    now = datetime.now(KST)
    one_year_ago = now - timedelta(days=365)
    
    stats = RetentionStats(
        hypertable_name="tick_data",
        retention_period="365 days",
        total_chunks=1000,
        chunks_to_drop=300,
        estimated_space_freed_bytes=1073741824,
        oldest_chunk_time=one_year_ago,
        newest_chunk_time=now,
        last_drop_time=now - timedelta(days=1)
    )
    
    assert stats.oldest_chunk_time == one_year_ago
    assert stats.newest_chunk_time == now
    assert stats.last_drop_time is not None


# ========================================
# DroppedChunkInfo Tests
# ========================================

def test_dropped_chunk_info():
    """DroppedChunkInfo 초기화"""
    now = datetime.now(KST)
    chunk_start = now - timedelta(days=10)
    chunk_end = now - timedelta(days=9)
    
    info = DroppedChunkInfo(
        chunk_name="_hyper_1_100_chunk",
        range_start=chunk_start,
        range_end=chunk_end,
        size_bytes=52428800  # 50 MB
    )
    
    assert info.chunk_name == "_hyper_1_100_chunk"
    assert info.range_start == chunk_start
    assert info.range_end == chunk_end
    assert info.size_bytes == 52428800
    assert info.dropped_at is not None


# ========================================
# RetentionPolicyManager Tests
# ========================================

@pytest.mark.asyncio
async def test_retention_manager_initialization(mock_session):
    """RetentionPolicyManager 초기화"""
    manager = RetentionPolicyManager(mock_session)
    
    assert manager.session == mock_session
    assert manager._retention_jobs == {}
    assert manager._drop_history == []


@pytest.mark.asyncio
async def test_add_retention_policy_success(retention_manager, mock_session, sample_config):
    """보관 정책 추가 성공"""
    # Mock: hypertable 존재
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=1)
    
    # Mock: 기존 정책 없음
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = None
    
    # Mock: 정책 추가 성공
    mock_result3 = Mock()
    mock_result3.fetchone.return_value = Mock(job_id=2001)
    
    mock_session.execute.side_effect = [mock_result1, mock_result2, mock_result3]
    
    job_id = await retention_manager.add_retention_policy(sample_config)
    
    assert job_id == 2001
    assert retention_manager._retention_jobs["tick_data"] == 2001
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_add_retention_policy_table_not_exists(retention_manager, mock_session, sample_config):
    """보관 정책 추가 실패 - 테이블 없음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(cnt=0)
    mock_session.execute.return_value = mock_result
    
    job_id = await retention_manager.add_retention_policy(sample_config)
    
    assert job_id is None


@pytest.mark.asyncio
async def test_add_retention_policy_replace_existing(retention_manager, mock_session, sample_config):
    """보관 정책 추가 - 기존 정책 교체"""
    # Mock: hypertable 존재
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=1)
    
    # Mock: 기존 정책 존재
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = Mock(job_id=1999)
    
    # Mock: 정책 제거 성공
    mock_result3 = Mock()
    
    # Mock: 새 정책 추가 성공
    mock_result4 = Mock()
    mock_result4.fetchone.return_value = Mock(job_id=2002)
    
    mock_session.execute.side_effect = [
        mock_result1, mock_result2, mock_result3,  # hypertable check, get existing, remove
        mock_result4  # add new
    ]
    
    job_id = await retention_manager.add_retention_policy(sample_config)
    
    assert job_id == 2002


@pytest.mark.asyncio
async def test_add_retention_policy_exception(retention_manager, mock_session, sample_config):
    """보관 정책 추가 실패 - 예외 발생"""
    # Mock: hypertable exists, no existing policy, then exception on add
    mock_ht_result = Mock()
    mock_ht_result.fetchone.return_value = Mock(cnt=1)
    mock_no_policy = Mock()
    mock_no_policy.fetchone.return_value = None
    
    mock_session.execute.side_effect = [mock_ht_result, mock_no_policy, Exception("Database error")]
    
    job_id = await retention_manager.add_retention_policy(sample_config)
    
    assert job_id is None
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_remove_retention_policy_success(retention_manager, mock_session):
    """보관 정책 제거 성공"""
    # Mock: 정책 존재
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(job_id=2001)
    
    # Mock: 정책 제거 성공
    mock_result2 = Mock()
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    retention_manager._retention_jobs["tick_data"] = 2001
    
    result = await retention_manager.remove_retention_policy("tick_data")
    
    assert result is True
    assert "tick_data" not in retention_manager._retention_jobs
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_remove_retention_policy_not_found(retention_manager, mock_session):
    """보관 정책 제거 실패 - 정책 없음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = None
    mock_session.execute.return_value = mock_result
    
    result = await retention_manager.remove_retention_policy("nonexistent_table")
    
    assert result is False


@pytest.mark.asyncio
async def test_get_retention_stats_success(retention_manager, mock_session):
    """보관 정책 통계 조회 성공"""
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(
        total_chunks=500,
        chunks_to_drop=100,
        space_to_free=1073741824,  # 1 GB
        oldest_chunk_time=datetime(2023, 1, 1),
        newest_chunk_time=datetime(2024, 1, 1)
    )
    mock_session.execute.return_value = mock_result
    
    stats = await retention_manager.get_retention_stats("tick_data", RetentionPeriod.ONE_MONTH)
    
    assert stats is not None
    assert stats.total_chunks == 500
    assert stats.chunks_to_drop == 100
    assert stats.estimated_space_freed_bytes == 1073741824
    assert stats.get_estimated_space_freed_gb() == 1.0


@pytest.mark.asyncio
async def test_get_retention_stats_no_data(retention_manager, mock_session):
    """보관 정책 통계 조회 - 데이터 없음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = None
    mock_session.execute.return_value = mock_result
    
    stats = await retention_manager.get_retention_stats("nonexistent_table", RetentionPeriod.ONE_MONTH)
    
    assert stats is None


@pytest.mark.asyncio
async def test_drop_chunks_manually_success(retention_manager, mock_session):
    """청크 수동 삭제 성공"""
    # Mock: 삭제 대상 청크 조회
    now = datetime.now(KST)
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(
            chunk_name="_hyper_1_50_chunk",
            range_start=now - timedelta(days=40),
            range_end=now - timedelta(days=39),
            total_bytes=104857600  # 100 MB
        ),
        Mock(
            chunk_name="_hyper_1_51_chunk",
            range_start=now - timedelta(days=39),
            range_end=now - timedelta(days=38),
            total_bytes=104857600
        ),
    ]
    mock_session.execute.return_value = mock_result
    
    dropped = await retention_manager.drop_chunks_manually(
        "tick_data",
        older_than=timedelta(days=35)
    )
    
    assert len(dropped) == 2
    assert dropped[0].chunk_name == "_hyper_1_50_chunk"
    assert dropped[1].chunk_name == "_hyper_1_51_chunk"
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_drop_chunks_manually_no_chunks(retention_manager, mock_session):
    """청크 수동 삭제 - 삭제 대상 없음"""
    mock_result = Mock()
    mock_result.fetchall.return_value = []
    mock_session.execute.return_value = mock_result
    
    dropped = await retention_manager.drop_chunks_manually(
        "tick_data",
        older_than=timedelta(days=100)
    )
    
    assert len(dropped) == 0


@pytest.mark.asyncio
async def test_drop_chunks_manually_with_cascade(retention_manager, mock_session):
    """청크 수동 삭제 - CASCADE 옵션"""
    now = datetime.now(KST)
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(
            chunk_name="_hyper_1_60_chunk",
            range_start=now - timedelta(days=50),
            range_end=now - timedelta(days=49),
            total_bytes=52428800
        ),
    ]
    mock_session.execute.return_value = mock_result
    
    dropped = await retention_manager.drop_chunks_manually(
        "tick_data",
        older_than=timedelta(days=45),
        cascade=True
    )
    
    assert len(dropped) == 1


@pytest.mark.asyncio
async def test_drop_chunks_manually_exception(retention_manager, mock_session):
    """청크 수동 삭제 실패"""
    # _get_chunks_older_than catches exceptions internally and returns [],
    # so the outer rollback is never reached
    mock_session.execute.side_effect = Exception("Drop failed")
    
    dropped = await retention_manager.drop_chunks_manually(
        "tick_data",
        older_than=timedelta(days=30)
    )
    
    assert len(dropped) == 0


@pytest.mark.asyncio
async def test_get_chunks_to_drop_success(retention_manager, mock_session):
    """삭제 대상 청크 조회 성공"""
    now = datetime.now(KST)
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(
            chunk_name="_hyper_1_70_chunk",
            range_start=now - timedelta(days=40),
            range_end=now - timedelta(days=39),
            total_bytes=104857600
        ),
        Mock(
            chunk_name="_hyper_1_71_chunk",
            range_start=now - timedelta(days=39),
            range_end=now - timedelta(days=38),
            total_bytes=104857600
        ),
    ]
    mock_session.execute.return_value = mock_result
    
    chunks = await retention_manager.get_chunks_to_drop("tick_data", RetentionPeriod.ONE_MONTH)
    
    assert len(chunks) == 2
    assert chunks[0]["chunk_name"] == "_hyper_1_70_chunk"
    assert chunks[1]["chunk_name"] == "_hyper_1_71_chunk"


@pytest.mark.asyncio
async def test_dry_run_retention_success(retention_manager, mock_session):
    """보관 정책 시뮬레이션 성공"""
    now = datetime.now(KST)
    
    # Mock: 통계 조회
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(
        total_chunks=200,
        chunks_to_drop=50,
        space_to_free=5368709120,  # 5 GB
        oldest_chunk_time=now - timedelta(days=200),
        newest_chunk_time=now
    )
    
    # Mock: 청크 목록 조회
    mock_result2 = Mock()
    mock_result2.fetchall.return_value = [
        Mock(
            chunk_name="_hyper_1_80_chunk",
            range_start=now - timedelta(days=40),
            range_end=now - timedelta(days=39),
            total_bytes=104857600
        ),
    ]
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    result = await retention_manager.dry_run_retention("tick_data", RetentionPeriod.ONE_MONTH)
    
    assert result["hypertable_name"] == "tick_data"
    assert result["total_chunks"] == 200
    assert result["chunks_to_drop"] == 50
    assert result["chunks_to_keep"] == 150
    assert result["space_to_free_gb"] == 5.0
    assert len(result["chunk_details"]) == 1


@pytest.mark.asyncio
async def test_dry_run_retention_no_stats(retention_manager, mock_session):
    """보관 정책 시뮬레이션 - 통계 없음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = None
    mock_session.execute.return_value = mock_result
    
    result = await retention_manager.dry_run_retention("nonexistent_table", RetentionPeriod.ONE_MONTH)
    
    assert "error" in result


@pytest.mark.asyncio
async def test_get_drop_history(retention_manager):
    """삭제 이력 조회"""
    now = datetime.now(KST)
    
    # 이력 추가
    for i in range(5):
        chunk_info = DroppedChunkInfo(
            chunk_name=f"_hyper_1_{i}_chunk",
            range_start=now - timedelta(days=i+10),
            range_end=now - timedelta(days=i+9),
            size_bytes=52428800
        )
        retention_manager._drop_history.append(chunk_info)
    
    history = await retention_manager.get_drop_history(limit=3)
    
    assert len(history) == 3
    assert history[0].chunk_name == "_hyper_1_2_chunk"


@pytest.mark.asyncio
async def test_parse_retention_period(retention_manager):
    """보관 기간 파싱"""
    assert retention_manager._parse_retention_period(RetentionPeriod.ONE_WEEK) == timedelta(days=7)
    assert retention_manager._parse_retention_period(RetentionPeriod.ONE_MONTH) == timedelta(days=30)
    assert retention_manager._parse_retention_period(RetentionPeriod.THREE_MONTHS) == timedelta(days=90)
    assert retention_manager._parse_retention_period(RetentionPeriod.ONE_YEAR) == timedelta(days=365)
    assert retention_manager._parse_retention_period(RetentionPeriod.TWO_YEARS) == timedelta(days=730)


# ========================================
# Integration Tests
# ========================================

@pytest.mark.asyncio
async def test_full_retention_workflow(retention_manager, mock_session, sample_config):
    """전체 보관 정책 워크플로우"""
    now = datetime.now(KST)
    
    # Step 1: 정책 추가
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=1)
    
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = None
    
    mock_result3 = Mock()
    mock_result3.fetchone.return_value = Mock(job_id=3001)
    
    # Step 2: 통계 조회
    mock_result4 = Mock()
    mock_result4.fetchone.return_value = Mock(
        total_chunks=100,
        chunks_to_drop=20,
        space_to_free=2147483648,  # 2 GB
        oldest_chunk_time=now - timedelta(days=60),
        newest_chunk_time=now
    )
    
    # Step 3: 삭제 대상 조회
    mock_result5 = Mock()
    mock_result5.fetchall.return_value = [
        Mock(
            chunk_name="_hyper_1_90_chunk",
            range_start=now - timedelta(days=40),
            range_end=now - timedelta(days=39),
            total_bytes=104857600
        ),
    ]
    
    mock_session.execute.side_effect = [
        mock_result1, mock_result2, mock_result3,  # add_retention_policy
        mock_result4,  # get_retention_stats
        mock_result5   # get_chunks_to_drop
    ]
    
    # 실행
    job_id = await retention_manager.add_retention_policy(sample_config)
    assert job_id == 3001
    
    stats = await retention_manager.get_retention_stats("tick_data", RetentionPeriod.ONE_MONTH)
    assert stats is not None
    assert stats.chunks_to_drop == 20
    assert stats.get_estimated_space_freed_gb() == 2.0
    
    chunks = await retention_manager.get_chunks_to_drop("tick_data", RetentionPeriod.ONE_MONTH)
    assert len(chunks) == 1


# ========================================
# Factory & Predefined Configs Tests
# ========================================

def test_create_retention_manager(mock_session):
    """팩토리 함수 테스트"""
    manager = create_retention_manager(mock_session)
    
    assert isinstance(manager, RetentionPolicyManager)
    assert manager.session == mock_session


def test_predefined_retention_configs_existence():
    """사전 정의된 설정 존재 확인"""
    assert "tick_data" in PREDEFINED_RETENTION_CONFIGS
    assert "stock_prices" in PREDEFINED_RETENTION_CONFIGS
    assert "order_book" in PREDEFINED_RETENTION_CONFIGS
    assert "trades" in PREDEFINED_RETENTION_CONFIGS
    assert "market_events" in PREDEFINED_RETENTION_CONFIGS


def test_predefined_config_tick_data():
    """tick_data 사전 설정 검증"""
    config = PREDEFINED_RETENTION_CONFIGS["tick_data"]
    
    assert config.hypertable_name == "tick_data"
    assert config.retention_period == RetentionPeriod.ONE_MONTH
    assert config.drop_policy == DropPolicy.DROP_CHUNKS


def test_predefined_config_stock_prices():
    """stock_prices 사전 설정 검증"""
    config = PREDEFINED_RETENTION_CONFIGS["stock_prices"]
    
    assert config.hypertable_name == "stock_prices"
    assert config.retention_period == RetentionPeriod.TWO_YEARS


def test_predefined_config_order_book():
    """order_book 사전 설정 검증"""
    config = PREDEFINED_RETENTION_CONFIGS["order_book"]
    
    assert config.hypertable_name == "order_book"
    assert config.retention_period == RetentionPeriod.TWO_WEEKS


def test_predefined_config_trades():
    """trades 사전 설정 검증"""
    config = PREDEFINED_RETENTION_CONFIGS["trades"]
    
    assert config.hypertable_name == "trades"
    assert config.retention_period == RetentionPeriod.ONE_YEAR


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_retention_stats_zero_chunks_to_drop():
    """삭제할 청크가 없는 경우"""
    stats = RetentionStats(
        hypertable_name="test_table",
        retention_period="365 days",
        total_chunks=100,
        chunks_to_drop=0,
        estimated_space_freed_bytes=0
    )
    
    assert stats.chunks_to_drop == 0
    assert stats.get_estimated_space_freed_mb() == 0.0
    assert stats.get_estimated_space_freed_gb() == 0.0


@pytest.mark.asyncio
async def test_drop_chunks_partial_failure(retention_manager, mock_session):
    """일부 청크 삭제 실패"""
    now = datetime.now(KST)
    
    # Mock: 3개 청크 조회
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(chunk_name="_hyper_1_100_chunk", range_start=now - timedelta(days=40), 
             range_end=now - timedelta(days=39), total_bytes=104857600),
        Mock(chunk_name="_hyper_1_101_chunk", range_start=now - timedelta(days=39), 
             range_end=now - timedelta(days=38), total_bytes=104857600),
        Mock(chunk_name="_hyper_1_102_chunk", range_start=now - timedelta(days=38), 
             range_end=now - timedelta(days=37), total_bytes=104857600),
    ]
    
    # Mock: 첫 번째 성공, 두 번째 실패, 세 번째 성공
    mock_session.execute.side_effect = [
        mock_result,  # 청크 조회
        None,  # 첫 번째 삭제 성공
        Exception("Drop failed"),  # 두 번째 삭제 실패
        None   # 세 번째 삭제 성공
    ]
    
    dropped = await retention_manager.drop_chunks_manually(
        "tick_data",
        older_than=timedelta(days=35)
    )
    
    # 성공한 것만 카운트
    assert len(dropped) == 2


@pytest.mark.asyncio
async def test_retention_config_custom_schedule():
    """커스텀 스케줄 간격"""
    config = RetentionConfig(
        hypertable_name="custom_table",
        retention_period=RetentionPeriod.SIX_MONTHS,
        schedule_interval="6 hours"
    )
    
    assert config.schedule_interval == "6 hours"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
