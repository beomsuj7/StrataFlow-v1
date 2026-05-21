"""
Tests for Database Partitioning Manager
"""

import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.partitioning import (
    PartitionConfig,
    PartitionInfo,
    PartitionManager,
    PartitionStats,
    PartitionStrategy,
    PartitionType,
    create_partition_manager,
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
def partition_manager(mock_session):
    """PartitionManager 인스턴스"""
    return PartitionManager(mock_session)


@pytest.fixture
def sample_date_config():
    """샘플 날짜 파티션 설정"""
    return PartitionConfig(
        table_name="stock_prices",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_MONTHLY,
        partition_column="time",
        partitions_to_create=12
    )


@pytest.fixture
def sample_list_config():
    """샘플 리스트 파티션 설정"""
    return PartitionConfig(
        table_name="trades",
        partition_type=PartitionType.LIST,
        partition_strategy=PartitionStrategy.BY_EXCHANGE,
        partition_column="exchange",
        partitions_to_create=5
    )


# ========================================
# PartitionType Tests
# ========================================

def test_partition_type_enum():
    """PartitionType enum 값 확인"""
    assert PartitionType.RANGE.value == "range"
    assert PartitionType.LIST.value == "list"
    assert PartitionType.HASH.value == "hash"


# ========================================
# PartitionStrategy Tests
# ========================================

def test_partition_strategy_enum():
    """PartitionStrategy enum 값 확인"""
    assert PartitionStrategy.BY_DATE_DAILY.value == "daily"
    assert PartitionStrategy.BY_DATE_WEEKLY.value == "weekly"
    assert PartitionStrategy.BY_DATE_MONTHLY.value == "monthly"
    assert PartitionStrategy.BY_DATE_QUARTERLY.value == "quarterly"
    assert PartitionStrategy.BY_DATE_YEARLY.value == "yearly"
    assert PartitionStrategy.BY_SYMBOL.value == "symbol"
    assert PartitionStrategy.BY_EXCHANGE.value == "exchange"
    assert PartitionStrategy.BY_HASH.value == "hash"


# ========================================
# PartitionConfig Tests
# ========================================

def test_partition_config_initialization():
    """PartitionConfig 초기화"""
    config = PartitionConfig(
        table_name="test_table",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_DAILY,
        partition_column="created_at"
    )
    
    assert config.table_name == "test_table"
    assert config.partition_type == PartitionType.RANGE
    assert config.partition_strategy == PartitionStrategy.BY_DATE_DAILY
    assert config.partition_column == "created_at"
    assert config.partitions_to_create == 10  # default


def test_partition_config_get_suffix_daily():
    """PartitionConfig 일별 접미사 생성"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_DAILY,
        partition_column="time"
    )
    
    date = datetime(2024, 1, 15)
    suffix = config.get_partition_suffix(date)
    
    assert suffix == "20240115"


def test_partition_config_get_suffix_monthly():
    """PartitionConfig 월별 접미사 생성"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_MONTHLY,
        partition_column="time"
    )
    
    date = datetime(2024, 3, 10)
    suffix = config.get_partition_suffix(date)
    
    assert suffix == "202403"


def test_partition_config_get_suffix_quarterly():
    """PartitionConfig 분기별 접미사 생성"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_QUARTERLY,
        partition_column="time"
    )
    
    q1_date = datetime(2024, 2, 1)
    q2_date = datetime(2024, 5, 1)
    q3_date = datetime(2024, 8, 1)
    q4_date = datetime(2024, 11, 1)
    
    assert config.get_partition_suffix(q1_date) == "2024_q1"
    assert config.get_partition_suffix(q2_date) == "2024_q2"
    assert config.get_partition_suffix(q3_date) == "2024_q3"
    assert config.get_partition_suffix(q4_date) == "2024_q4"


def test_partition_config_get_suffix_yearly():
    """PartitionConfig 연별 접미사 생성"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_YEARLY,
        partition_column="time"
    )
    
    date = datetime(2024, 6, 15)
    suffix = config.get_partition_suffix(date)
    
    assert suffix == "2024"


def test_partition_config_get_suffix_symbol():
    """PartitionConfig 종목코드 접미사"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.LIST,
        partition_strategy=PartitionStrategy.BY_SYMBOL,
        partition_column="symbol"
    )
    
    suffix = config.get_partition_suffix("005930")
    
    assert suffix == "005930"


def test_partition_config_get_suffix_hash():
    """PartitionConfig 해시 접미사"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.HASH,
        partition_strategy=PartitionStrategy.BY_HASH,
        partition_column="id",
        partitions_to_create=10
    )
    
    suffix = config.get_partition_suffix(12345)
    
    assert suffix.startswith("h")
    assert int(suffix[1:]) < 10


# ========================================
# PartitionInfo Tests
# ========================================

def test_partition_info_initialization():
    """PartitionInfo 초기화"""
    info = PartitionInfo(
        partition_name="stock_prices_202401",
        parent_table="stock_prices",
        partition_type="range",
        partition_key="time",
        row_count=100000,
        size_bytes=104857600  # 100 MB
    )
    
    assert info.partition_name == "stock_prices_202401"
    assert info.row_count == 100000
    assert info.size_bytes == 104857600


def test_partition_info_size_calculations():
    """PartitionInfo 크기 계산"""
    info = PartitionInfo(
        partition_name="test",
        parent_table="test",
        partition_type="range",
        partition_key="time",
        size_bytes=2147483648  # 2 GB
    )
    
    assert info.get_size_mb() == 2048.0
    assert info.get_size_gb() == 2.0


# ========================================
# PartitionStats Tests
# ========================================

def test_partition_stats_initialization():
    """PartitionStats 초기화"""
    stats = PartitionStats(
        table_name="stock_prices",
        total_partitions=12,
        total_rows=5000000,
        total_size_bytes=5368709120  # 5 GB
    )
    
    assert stats.table_name == "stock_prices"
    assert stats.total_partitions == 12
    assert stats.total_rows == 5000000


def test_partition_stats_calculations():
    """PartitionStats 계산"""
    stats = PartitionStats(
        table_name="test",
        total_partitions=10,
        total_rows=1000000,
        total_size_bytes=10737418240  # 10 GB
    )
    
    assert stats.get_total_size_gb() == 10.0
    assert stats.get_avg_partition_size_mb() == 1024.0  # 10 GB / 10 partitions


def test_partition_stats_zero_partitions():
    """PartitionStats 파티션 없음"""
    stats = PartitionStats(
        table_name="empty",
        total_partitions=0,
        total_rows=0,
        total_size_bytes=0
    )
    
    assert stats.get_avg_partition_size_mb() == 0.0


# ========================================
# PartitionManager Tests
# ========================================

@pytest.mark.asyncio
async def test_partition_manager_initialization(mock_session):
    """PartitionManager 초기화"""
    manager = PartitionManager(mock_session)
    
    assert manager.session == mock_session
    assert manager._partition_configs == {}


@pytest.mark.asyncio
async def test_create_partitioned_table_success(partition_manager, mock_session, sample_date_config):
    """파티션 테이블 생성 성공"""
    table_def = """
        CREATE TABLE stock_prices (
            time TIMESTAMP NOT NULL,
            symbol VARCHAR(10),
            price DECIMAL(10,2)
        )
    """
    
    result = await partition_manager.create_partitioned_table(sample_date_config, table_def)
    
    assert result is True
    assert "stock_prices" in partition_manager._partition_configs
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_create_partitioned_table_exception(partition_manager, mock_session, sample_date_config):
    """파티션 테이블 생성 실패"""
    mock_session.execute.side_effect = Exception("Table creation failed")
    
    result = await partition_manager.create_partitioned_table(sample_date_config, "CREATE TABLE ...")
    
    assert result is False
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_create_partition_range_success(partition_manager, mock_session, sample_date_config):
    """RANGE 파티션 생성 성공"""
    partition_manager._partition_configs["stock_prices"] = sample_date_config
    
    result = await partition_manager.create_partition(
        "stock_prices",
        "stock_prices_202401",
        {"from_value": "2024-01-01", "to_value": "2024-02-01"}
    )
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_create_partition_list_success(partition_manager, mock_session, sample_list_config):
    """LIST 파티션 생성 성공"""
    partition_manager._partition_configs["trades"] = sample_list_config
    
    result = await partition_manager.create_partition(
        "trades",
        "trades_kospi",
        {"values": ["KOSPI", "KOSDAQ"]}
    )
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_create_partition_hash_success(partition_manager, mock_session):
    """HASH 파티션 생성 성공"""
    hash_config = PartitionConfig(
        table_name="orders",
        partition_type=PartitionType.HASH,
        partition_strategy=PartitionStrategy.BY_HASH,
        partition_column="order_id",
        partitions_to_create=10
    )
    partition_manager._partition_configs["orders"] = hash_config
    
    result = await partition_manager.create_partition(
        "orders",
        "orders_h5",
        {"modulus": 10, "remainder": 5}
    )
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_create_partition_no_config(partition_manager, mock_session):
    """파티션 생성 실패 - 설정 없음"""
    result = await partition_manager.create_partition(
        "nonexistent_table",
        "partition_1",
        {}
    )
    
    assert result is False


@pytest.mark.asyncio
async def test_drop_partition_success(partition_manager, mock_session):
    """파티션 삭제 성공"""
    result = await partition_manager.drop_partition("stock_prices_202401")
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_drop_partition_with_cascade(partition_manager, mock_session):
    """파티션 삭제 - CASCADE 옵션"""
    result = await partition_manager.drop_partition("stock_prices_202401", cascade=True)
    
    assert result is True


@pytest.mark.asyncio
async def test_drop_partition_exception(partition_manager, mock_session):
    """파티션 삭제 실패"""
    mock_session.execute.side_effect = Exception("Drop failed")
    
    result = await partition_manager.drop_partition("stock_prices_202401")
    
    assert result is False
    assert mock_session.rollback.called


@pytest.mark.asyncio
async def test_list_partitions_success(partition_manager, mock_session):
    """파티션 목록 조회 성공"""
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(
            partition_name="stock_prices_202401",
            partition_expr="FOR VALUES FROM ('2024-01-01') TO ('2024-02-01')",
            size_bytes=104857600,
            row_count=50000
        ),
        Mock(
            partition_name="stock_prices_202402",
            partition_expr="FOR VALUES FROM ('2024-02-01') TO ('2024-03-01')",
            size_bytes=209715200,
            row_count=100000
        ),
    ]
    mock_session.execute.return_value = mock_result
    
    partitions = await partition_manager.list_partitions("stock_prices")
    
    assert len(partitions) == 2
    assert partitions[0].partition_name == "stock_prices_202401"
    assert partitions[0].size_bytes == 104857600
    assert partitions[1].partition_name == "stock_prices_202402"


@pytest.mark.asyncio
async def test_list_partitions_empty(partition_manager, mock_session):
    """파티션 목록 조회 - 빈 결과"""
    mock_result = Mock()
    mock_result.fetchall.return_value = []
    mock_session.execute.return_value = mock_result
    
    partitions = await partition_manager.list_partitions("stock_prices")
    
    assert len(partitions) == 0


@pytest.mark.asyncio
async def test_get_partition_stats_success(partition_manager, mock_session):
    """파티션 통계 조회 성공"""
    mock_result = Mock()
    mock_result.fetchall.return_value = [
        Mock(partition_name="p1", partition_expr="", size_bytes=100000000, row_count=10000),
        Mock(partition_name="p2", partition_expr="", size_bytes=200000000, row_count=20000),
        Mock(partition_name="p3", partition_expr="", size_bytes=150000000, row_count=15000),
    ]
    mock_session.execute.return_value = mock_result
    
    stats = await partition_manager.get_partition_stats("test_table")
    
    assert stats is not None
    assert stats.total_partitions == 3
    assert stats.total_rows == 0  # list_partitions does not populate row_count from SQL
    assert stats.total_size_bytes == 450000000
    assert stats.largest_partition == "p2"
    assert stats.smallest_partition == "p1"


@pytest.mark.asyncio
async def test_get_partition_stats_no_partitions(partition_manager, mock_session):
    """파티션 통계 조회 - 파티션 없음"""
    mock_result = Mock()
    mock_result.fetchall.return_value = []
    mock_session.execute.return_value = mock_result
    
    stats = await partition_manager.get_partition_stats("empty_table")
    
    assert stats is None


@pytest.mark.asyncio
async def test_optimize_partition_success(partition_manager, mock_session):
    """파티션 최적화 성공"""
    result = await partition_manager.optimize_partition("stock_prices_202401")
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_attach_partition_range(partition_manager, mock_session, sample_date_config):
    """RANGE 파티션 연결"""
    partition_manager._partition_configs["stock_prices"] = sample_date_config
    
    result = await partition_manager.attach_partition(
        "stock_prices",
        "external_table",
        {"from_value": "2024-01-01", "to_value": "2024-02-01"}
    )
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_attach_partition_list(partition_manager, mock_session, sample_list_config):
    """LIST 파티션 연결"""
    partition_manager._partition_configs["trades"] = sample_list_config
    
    result = await partition_manager.attach_partition(
        "trades",
        "external_trades",
        {"values": ["NYSE", "NASDAQ"]}
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_detach_partition_success(partition_manager, mock_session):
    """파티션 연결 해제 성공"""
    result = await partition_manager.detach_partition("stock_prices", "stock_prices_202401")
    
    assert result is True
    assert mock_session.commit.called


@pytest.mark.asyncio
async def test_get_partition_by_clause_range(partition_manager):
    """PARTITION BY 절 생성 - RANGE"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_DAILY,
        partition_column="created_at"
    )
    
    clause = partition_manager._get_partition_by_clause(config)
    
    assert clause == "RANGE (created_at)"


@pytest.mark.asyncio
async def test_get_partition_by_clause_list(partition_manager):
    """PARTITION BY 절 생성 - LIST"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.LIST,
        partition_strategy=PartitionStrategy.BY_SYMBOL,
        partition_column="symbol"
    )
    
    clause = partition_manager._get_partition_by_clause(config)
    
    assert clause == "LIST (symbol)"


@pytest.mark.asyncio
async def test_get_partition_by_clause_hash(partition_manager):
    """PARTITION BY 절 생성 - HASH"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.HASH,
        partition_strategy=PartitionStrategy.BY_HASH,
        partition_column="id"
    )
    
    clause = partition_manager._get_partition_by_clause(config)
    
    assert clause == "HASH (id)"


# ========================================
# Factory Tests
# ========================================

def test_create_partition_manager(mock_session):
    """팩토리 함수 테스트"""
    manager = create_partition_manager(mock_session)
    
    assert isinstance(manager, PartitionManager)
    assert manager.session == mock_session


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_partition_config_weekly_suffix():
    """주별 파티션 접미사"""
    config = PartitionConfig(
        table_name="test",
        partition_type=PartitionType.RANGE,
        partition_strategy=PartitionStrategy.BY_DATE_WEEKLY,
        partition_column="time"
    )
    
    date = datetime(2024, 1, 15)
    suffix = config.get_partition_suffix(date)
    
    assert "2024_w" in suffix


@pytest.mark.asyncio
async def test_partition_stats_with_metadata():
    """메타데이터 포함 통계"""
    now = datetime.now(KST)
    
    stats = PartitionStats(
        table_name="trades",
        total_partitions=24,
        total_rows=10000000,
        total_size_bytes=21474836480,  # 20 GB
        oldest_partition_date=now - timedelta(days=365),
        newest_partition_date=now
    )
    
    assert stats.oldest_partition_date is not None
    assert stats.newest_partition_date is not None
    assert stats.get_total_size_gb() == 20.0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
