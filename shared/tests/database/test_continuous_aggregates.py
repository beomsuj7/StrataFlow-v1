"""
Tests for TimescaleDB Continuous Aggregates Manager
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.continuous_aggregates import (
    AggregateColumn,
    ContinuousAggregateConfig,
    ContinuousAggregateManager,
    ContinuousAggregateStats,
    TimeInterval,
    AggregationType,
    create_continuous_aggregate_manager,
    create_ohlcv_aggregate_columns,
    PREDEFINED_AGGREGATE_CONFIGS,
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
def aggregate_manager(mock_session):
    """ContinuousAggregateManager 인스턴스"""
    return ContinuousAggregateManager(mock_session)


@pytest.fixture
def sample_config():
    """샘플 집계 뷰 설정"""
    return ContinuousAggregateConfig(
        view_name="stock_prices_5m",
        source_table="stock_prices",
        time_column="time",
        interval=TimeInterval.FIVE_MINUTES,
        group_by_columns=["symbol"],
        aggregate_columns=create_ohlcv_aggregate_columns()
    )


# ========================================
# TimeInterval Tests
# ========================================

def test_time_interval_enum():
    """TimeInterval enum 값 확인"""
    assert TimeInterval.ONE_MINUTE.interval == "1 minute"
    assert TimeInterval.ONE_MINUTE.suffix == "1m"
    assert TimeInterval.FIVE_MINUTES.interval == "5 minutes"
    assert TimeInterval.FIVE_MINUTES.suffix == "5m"
    assert TimeInterval.ONE_HOUR.interval == "1 hour"
    assert TimeInterval.ONE_HOUR.suffix == "1h"
    assert TimeInterval.ONE_DAY.interval == "1 day"
    assert TimeInterval.ONE_DAY.suffix == "1d"


# ========================================
# AggregationType Tests
# ========================================

def test_aggregation_type_enum():
    """AggregationType enum 값 확인"""
    assert AggregationType.OHLCV.value == "ohlcv"
    assert AggregationType.STATISTICS.value == "statistics"
    assert AggregationType.CUSTOM.value == "custom"


# ========================================
# AggregateColumn Tests
# ========================================

def test_aggregate_column_initialization():
    """AggregateColumn 초기화"""
    col = AggregateColumn(
        name="close",
        source_column="price",
        aggregate_function="last"
    )
    
    assert col.name == "close"
    assert col.source_column == "price"
    assert col.aggregate_function == "last"


def test_aggregate_column_to_sql():
    """AggregateColumn SQL 표현식 생성"""
    col = AggregateColumn("volume_sum", "volume", "sum")
    
    sql = col.to_sql()
    
    assert sql == "sum(volume) AS volume_sum"


def test_aggregate_column_various_functions():
    """다양한 집계 함수"""
    test_cases = [
        ("open", "price", "first", "first(price) AS open"),
        ("high", "price", "max", "max(price) AS high"),
        ("low", "price", "min", "min(price) AS low"),
        ("avg_price", "price", "avg", "avg(price) AS avg_price"),
        ("trade_count", "*", "count", "count(*) AS trade_count"),
    ]
    
    for name, source, func, expected in test_cases:
        col = AggregateColumn(name, source, func)
        assert col.to_sql() == expected


# ========================================
# ContinuousAggregateConfig Tests
# ========================================

def test_continuous_aggregate_config_initialization():
    """ContinuousAggregateConfig 초기화"""
    config = ContinuousAggregateConfig(
        view_name="test_view",
        source_table="test_table",
        time_column="timestamp",
        interval=TimeInterval.FIFTEEN_MINUTES
    )
    
    assert config.view_name == "test_view"
    assert config.source_table == "test_table"
    assert config.time_column == "timestamp"
    assert config.interval == TimeInterval.FIFTEEN_MINUTES
    assert config.with_data is True  # default


def test_continuous_aggregate_config_get_full_view_name():
    """ContinuousAggregateConfig 전체 뷰 이름 생성"""
    config = ContinuousAggregateConfig(
        view_name="custom_view",
        source_table="stock_prices",
        time_column="time",
        interval=TimeInterval.ONE_HOUR
    )
    
    assert config.get_full_view_name() == "custom_view"


def test_continuous_aggregate_config_auto_view_name():
    """ContinuousAggregateConfig 자동 뷰 이름 생성"""
    config = ContinuousAggregateConfig(
        view_name="",
        source_table="tick_data",
        time_column="time",
        interval=TimeInterval.FIVE_MINUTES
    )
    
    assert config.get_full_view_name() == "tick_data_5m"


def test_continuous_aggregate_config_time_bucket_expression():
    """ContinuousAggregateConfig time_bucket 표현식"""
    config = ContinuousAggregateConfig(
        view_name="test",
        source_table="data",
        time_column="timestamp",
        interval=TimeInterval.ONE_HOUR
    )
    
    expr = config.get_time_bucket_expression()
    
    assert expr == "time_bucket(INTERVAL '1 hour', timestamp)"


# ========================================
# ContinuousAggregateStats Tests
# ========================================

def test_continuous_aggregate_stats_initialization():
    """ContinuousAggregateStats 초기화"""
    stats = ContinuousAggregateStats(
        view_name="stock_prices_1h",
        source_table="stock_prices",
        time_interval="1 hour",
        total_rows=10000,
        materialized_rows=9500,
        refresh_lag_seconds=120.5,
        view_size_bytes=52428800  # 50 MB
    )
    
    assert stats.view_name == "stock_prices_1h"
    assert stats.total_rows == 10000
    assert stats.refresh_lag_seconds == 120.5


def test_continuous_aggregate_stats_view_size_mb():
    """ContinuousAggregateStats 뷰 크기 계산"""
    stats = ContinuousAggregateStats(
        view_name="test",
        source_table="test",
        time_interval="5m",
        total_rows=1000,
        materialized_rows=1000,
        refresh_lag_seconds=0,
        view_size_bytes=104857600  # 100 MB
    )
    
    assert stats.get_view_size_mb() == 100.0


# ========================================
# ContinuousAggregateManager Tests
# ========================================

@pytest.mark.asyncio
async def test_aggregate_manager_initialization(mock_session):
    """ContinuousAggregateManager 초기화"""
    manager = ContinuousAggregateManager(mock_session)
    
    assert manager.session == mock_session
    assert manager._refresh_jobs == {}


@pytest.mark.asyncio
async def test_create_continuous_aggregate_success(aggregate_manager, mock_session, sample_config):
    """연속 집계 뷰 생성 성공"""
    # Mock: 뷰 존재 확인 (존재하지 않음)
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=0)
    
    # Mock: CREATE VIEW 성공
    mock_result2 = Mock()
    
    # Mock: Refresh policy 추가
    mock_result3 = Mock()
    mock_result3.fetchone.return_value = None  # 기존 정책 없음
    
    mock_result4 = Mock()
    mock_result4.fetchone.return_value = Mock(job_id=4001)
    
    mock_session.execute.side_effect = [
        mock_result1,  # _view_exists
        mock_result2,  # CREATE VIEW
        mock_result3,  # _get_refresh_policy_job_id
        mock_result4   # add_refresh_policy
    ]
    
    result = await aggregate_manager.create_continuous_aggregate(sample_config)
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_create_continuous_aggregate_already_exists(aggregate_manager, mock_session, sample_config):
    """연속 집계 뷰 생성 실패 - 이미 존재"""
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(cnt=1)
    mock_session.execute.return_value = mock_result
    
    result = await aggregate_manager.create_continuous_aggregate(sample_config)
    
    assert result is False


@pytest.mark.asyncio
async def test_create_continuous_aggregate_without_refresh_policy(aggregate_manager, mock_session):
    """연속 집계 뷰 생성 - 자동 갱신 정책 없음"""
    config = ContinuousAggregateConfig(
        view_name="test_view",
        source_table="test_table",
        time_column="time",
        interval=TimeInterval.ONE_HOUR,
        aggregate_columns=create_ohlcv_aggregate_columns(),
        refresh_policy_interval=None  # 정책 없음
    )
    
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=0)
    
    mock_result2 = Mock()
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    result = await aggregate_manager.create_continuous_aggregate(config)
    
    assert result is True


@pytest.mark.asyncio
async def test_create_continuous_aggregate_exception(aggregate_manager, mock_session, sample_config):
    """연속 집계 뷰 생성 실패 - 예외"""
    mock_session.execute.side_effect = Exception("Database error")
    
    result = await aggregate_manager.create_continuous_aggregate(sample_config)
    
    assert result is False
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_drop_continuous_aggregate_success(aggregate_manager, mock_session):
    """연속 집계 뷰 삭제 성공"""
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=1)  # 뷰 존재
    
    mock_result2 = Mock()  # DROP VIEW 성공
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    aggregate_manager._refresh_jobs["test_view"] = 4001
    
    result = await aggregate_manager.drop_continuous_aggregate("test_view")
    
    assert result is True
    assert "test_view" not in aggregate_manager._refresh_jobs
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_drop_continuous_aggregate_not_exists(aggregate_manager, mock_session):
    """연속 집계 뷰 삭제 실패 - 존재하지 않음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = Mock(cnt=0)
    mock_session.execute.return_value = mock_result
    
    result = await aggregate_manager.drop_continuous_aggregate("nonexistent_view")
    
    assert result is False


@pytest.mark.asyncio
async def test_drop_continuous_aggregate_with_cascade(aggregate_manager, mock_session):
    """연속 집계 뷰 삭제 - CASCADE 옵션"""
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=1)
    
    mock_result2 = Mock()
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    result = await aggregate_manager.drop_continuous_aggregate("test_view", cascade=True)
    
    assert result is True


@pytest.mark.asyncio
async def test_add_refresh_policy_success(aggregate_manager, mock_session, sample_config):
    """자동 갱신 정책 추가 성공"""
    # Mock: 기존 정책 없음
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = None
    
    # Mock: 정책 추가 성공
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = Mock(job_id=5001)
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    job_id = await aggregate_manager.add_refresh_policy(sample_config)
    
    assert job_id == 5001
    assert aggregate_manager._refresh_jobs["stock_prices_5m"] == 5001
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_add_refresh_policy_replace_existing(aggregate_manager, mock_session, sample_config):
    """자동 갱신 정책 추가 - 기존 정책 교체"""
    # Mock: 기존 정책 존재
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(job_id=4999)
    
    # Mock: 정책 제거
    mock_result2 = Mock()
    
    # Mock: 새 정책 추가
    mock_result3 = Mock()
    mock_result3.fetchone.return_value = Mock(job_id=5002)
    
    mock_session.execute.side_effect = [
        mock_result1, mock_result2,  # remove existing
        mock_result3   # add new
    ]
    
    job_id = await aggregate_manager.add_refresh_policy(sample_config)
    
    assert job_id == 5002


@pytest.mark.asyncio
async def test_remove_refresh_policy_success(aggregate_manager, mock_session):
    """자동 갱신 정책 제거 성공"""
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(job_id=5001)
    
    mock_result2 = Mock()
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    aggregate_manager._refresh_jobs["test_view"] = 5001
    
    result = await aggregate_manager.remove_refresh_policy("test_view")
    
    assert result is True
    assert "test_view" not in aggregate_manager._refresh_jobs


@pytest.mark.asyncio
async def test_refresh_continuous_aggregate_full(aggregate_manager, mock_session):
    """연속 집계 뷰 전체 갱신"""
    result = await aggregate_manager.refresh_continuous_aggregate("test_view")
    
    assert result is True
    assert mock_session.execute.called
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_refresh_continuous_aggregate_with_window(aggregate_manager, mock_session):
    """연속 집계 뷰 특정 기간 갱신"""
    start = datetime(2024, 1, 1, 0, 0, 0)
    end = datetime(2024, 1, 2, 0, 0, 0)
    
    result = await aggregate_manager.refresh_continuous_aggregate(
        "test_view",
        window_start=start,
        window_end=end
    )
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_refresh_continuous_aggregate_exception(aggregate_manager, mock_session):
    """연속 집계 뷰 갱신 실패"""
    mock_session.execute.side_effect = Exception("Refresh failed")
    
    result = await aggregate_manager.refresh_continuous_aggregate("test_view")
    
    assert result is False
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_get_continuous_aggregate_stats_success(aggregate_manager, mock_session):
    """연속 집계 뷰 통계 조회 성공"""
    # Mock: 뷰 정보 조회
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(
        view_name="stock_prices_1h",
        materialization_hypertable_name="stock_prices",
        refresh_lag=300.5,
        view_size=52428800
    )
    
    # Mock: 행 수 조회
    mock_result2 = Mock()
    mock_result2.fetchone.return_value = Mock(cnt=50000)
    
    mock_session.execute.side_effect = [mock_result1, mock_result2]
    
    stats = await aggregate_manager.get_continuous_aggregate_stats("stock_prices_1h")
    
    assert stats is not None
    assert stats.view_name == "stock_prices_1h"
    assert stats.total_rows == 50000
    assert stats.refresh_lag_seconds == 300.5
    assert stats.get_view_size_mb() == 50.0


@pytest.mark.asyncio
async def test_get_continuous_aggregate_stats_not_found(aggregate_manager, mock_session):
    """연속 집계 뷰 통계 조회 - 뷰 없음"""
    mock_result = Mock()
    mock_result.fetchone.return_value = None
    mock_session.execute.return_value = mock_result
    
    stats = await aggregate_manager.get_continuous_aggregate_stats("nonexistent_view")
    
    assert stats is None


@pytest.mark.asyncio
async def test_list_continuous_aggregates_success(aggregate_manager, mock_session):
    """연속 집계 뷰 목록 조회"""
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(
            view_name="stock_prices_5m",
            view_definition="SELECT ...",
            materialization_hypertable_name="stock_prices",
            refresh_lag=60.0
        ),
        Mock(
            view_name="stock_prices_1h",
            view_definition="SELECT ...",
            materialization_hypertable_name="stock_prices",
            refresh_lag=300.0
        ),
    ]
    mock_session.execute.return_value = mock_result
    
    views = await aggregate_manager.list_continuous_aggregates()
    
    assert len(views) == 2
    assert views[0]["view_name"] == "stock_prices_5m"
    assert views[1]["view_name"] == "stock_prices_1h"


@pytest.mark.asyncio
async def test_list_continuous_aggregates_empty(aggregate_manager, mock_session):
    """연속 집계 뷰 목록 조회 - 빈 결과"""
    mock_result = Mock()
    mock_result.fetchall.return_value = []
    mock_session.execute.return_value = mock_result
    
    views = await aggregate_manager.list_continuous_aggregates()
    
    assert len(views) == 0


# ========================================
# Integration Tests
# ========================================

@pytest.mark.asyncio
async def test_full_aggregate_workflow(aggregate_manager, mock_session, sample_config):
    """전체 집계 뷰 워크플로우"""
    # Step 1: 생성
    mock_result1 = Mock()
    mock_result1.fetchone.return_value = Mock(cnt=0)  # 뷰 없음
    
    mock_result2 = Mock()  # CREATE VIEW
    
    mock_result3 = Mock()
    mock_result3.fetchone.return_value = None  # 정책 없음
    
    mock_result4 = Mock()
    mock_result4.fetchone.return_value = Mock(job_id=6001)
    
    # Step 2: 갱신
    mock_result5 = Mock()
    
    # Step 3: 통계 조회
    mock_result6 = Mock()
    mock_result6.fetchone.return_value = Mock(
        view_name="stock_prices_5m",
        materialization_hypertable_name="stock_prices",
        refresh_lag=120.0,
        view_size=104857600
    )
    
    mock_result7 = Mock()
    mock_result7.fetchone.return_value = Mock(cnt=10000)
    
    mock_session.execute.side_effect = [
        mock_result1, mock_result2, mock_result3, mock_result4,  # create
        mock_result5,  # refresh
        mock_result6, mock_result7  # stats
    ]
    
    # 실행
    created = await aggregate_manager.create_continuous_aggregate(sample_config)
    assert created is True
    
    refreshed = await aggregate_manager.refresh_continuous_aggregate("stock_prices_5m")
    assert refreshed is True
    
    stats = await aggregate_manager.get_continuous_aggregate_stats("stock_prices_5m")
    assert stats is not None
    assert stats.total_rows == 10000


# ========================================
# Factory & Helper Tests
# ========================================

def test_create_continuous_aggregate_manager(mock_session):
    """팩토리 함수 테스트"""
    manager = create_continuous_aggregate_manager(mock_session)
    
    assert isinstance(manager, ContinuousAggregateManager)
    assert manager.session == mock_session


def test_create_ohlcv_aggregate_columns():
    """OHLCV 집계 컬럼 생성"""
    columns = create_ohlcv_aggregate_columns()
    
    assert len(columns) == 6
    assert columns[0].name == "open"
    assert columns[1].name == "high"
    assert columns[2].name == "low"
    assert columns[3].name == "close"
    assert columns[4].name == "volume"
    assert columns[5].name == "trade_count"


def test_predefined_aggregate_configs_existence():
    """사전 정의된 설정 존재 확인"""
    assert "stock_prices_5m" in PREDEFINED_AGGREGATE_CONFIGS
    assert "stock_prices_15m" in PREDEFINED_AGGREGATE_CONFIGS
    assert "stock_prices_1h" in PREDEFINED_AGGREGATE_CONFIGS
    assert "stock_prices_1d" in PREDEFINED_AGGREGATE_CONFIGS


def test_predefined_config_5m():
    """5분봉 설정 검증"""
    config = PREDEFINED_AGGREGATE_CONFIGS["stock_prices_5m"]
    
    assert config.view_name == "stock_prices_5m"
    assert config.source_table == "stock_prices"
    assert config.interval == TimeInterval.FIVE_MINUTES
    assert "symbol" in config.group_by_columns
    assert len(config.aggregate_columns) == 6


def test_predefined_config_1h():
    """1시간봉 설정 검증"""
    config = PREDEFINED_AGGREGATE_CONFIGS["stock_prices_1h"]
    
    assert config.interval == TimeInterval.ONE_HOUR
    assert config.refresh_policy_interval == "1 hour"


def test_predefined_config_1d():
    """일봉 설정 검증"""
    config = PREDEFINED_AGGREGATE_CONFIGS["stock_prices_1d"]
    
    assert config.interval == TimeInterval.ONE_DAY
    assert config.refresh_policy_interval == "1 day"


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_aggregate_column_with_special_characters():
    """특수 문자가 포함된 컬럼"""
    col = AggregateColumn("avg_price_usd", "price_usd", "avg")
    
    assert col.to_sql() == "avg(price_usd) AS avg_price_usd"


@pytest.mark.asyncio
async def test_continuous_aggregate_config_no_group_by():
    """GROUP BY 없는 집계"""
    config = ContinuousAggregateConfig(
        view_name="global_stats",
        source_table="trades",
        time_column="time",
        interval=TimeInterval.ONE_HOUR,
        group_by_columns=[],  # 빈 리스트
        aggregate_columns=[
            AggregateColumn("total_volume", "volume", "sum"),
            AggregateColumn("trade_count", "*", "count")
        ]
    )
    
    assert config.group_by_columns == []


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
