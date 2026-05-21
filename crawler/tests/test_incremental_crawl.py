"""
Tests for Incremental Crawling Manager

증분 크롤링 관리자 테스트
"""

import pytest
import tempfile
import os
from datetime import datetime, timedelta, timezone

from crawler.app.core.incremental_crawl import (
    ChangeDetectionStrategy,
    CrawlCheckpoint,
    CrawlItem,
    IncrementalCrawlManager,
    create_incremental_crawl_manager,
)
from shared.core.timezone import KST


# ============================================================================
# Test: ChangeDetectionStrategy Enum
# ============================================================================

def test_change_detection_strategy_values():
    """변경 감지 전략 값 확인"""
    assert ChangeDetectionStrategy.TIMESTAMP.value == "timestamp"
    assert ChangeDetectionStrategy.HASH.value == "hash"
    assert ChangeDetectionStrategy.HYBRID.value == "hybrid"


# ============================================================================
# Test: CrawlCheckpoint
# ============================================================================

def test_crawl_checkpoint_initialization():
    """크롤링 체크포인트 초기화"""
    checkpoint = CrawlCheckpoint(
        source_id="005930",
        last_crawl_time=datetime(2024, 1, 1, 12, 0, 0),
        last_item_id="item_123",
        total_items_collected=100,
    )
    
    assert checkpoint.source_id == "005930"
    assert checkpoint.last_crawl_time == datetime(2024, 1, 1, 12, 0, 0)
    assert checkpoint.last_item_id == "item_123"
    assert checkpoint.total_items_collected == 100


def test_crawl_checkpoint_to_dict():
    """체크포인트 -> 딕셔너리"""
    checkpoint = CrawlCheckpoint(
        source_id="005930",
        last_crawl_time=datetime(2024, 1, 1, 12, 0, 0),
        last_item_id="item_123",
    )
    
    data = checkpoint.to_dict()
    
    assert data["source_id"] == "005930"
    assert data["last_crawl_time"] == "2024-01-01T12:00:00"
    assert data["last_item_id"] == "item_123"


def test_crawl_checkpoint_from_dict():
    """딕셔너리 -> 체크포인트"""
    data = {
        "source_id": "005930",
        "last_crawl_time": "2024-01-01T12:00:00",
        "last_item_id": "item_123",
        "total_items_collected": 100,
    }
    
    checkpoint = CrawlCheckpoint.from_dict(data)
    
    assert checkpoint.source_id == "005930"
    assert checkpoint.last_crawl_time == datetime(2024, 1, 1, 12, 0, 0)
    assert checkpoint.last_item_id == "item_123"
    assert checkpoint.total_items_collected == 100


# ============================================================================
# Test: CrawlItem
# ============================================================================

def test_crawl_item_initialization():
    """크롤링 아이템 초기화"""
    item = CrawlItem(
        item_id="item_123",
        data={"price": 50000, "volume": 1000000},
    )
    
    assert item.item_id == "item_123"
    assert item.data["price"] == 50000
    assert item.timestamp is not None


def test_crawl_item_compute_hash():
    """아이템 해시 계산"""
    item = CrawlItem(
        item_id="item_123",
        data={"price": 50000, "volume": 1000000},
    )
    
    hash1 = item.compute_hash()
    
    assert hash1 is not None
    assert len(hash1) == 64  # SHA256 = 64글자
    
    # 같은 데이터 = 같은 해시
    item2 = CrawlItem(
        item_id="item_123",
        data={"price": 50000, "volume": 1000000},
    )
    
    hash2 = item2.compute_hash()
    
    assert hash1 == hash2


def test_crawl_item_hash_different_data():
    """다른 데이터 = 다른 해시"""
    item1 = CrawlItem(
        item_id="item_123",
        data={"price": 50000},
    )
    
    item2 = CrawlItem(
        item_id="item_123",
        data={"price": 51000},
    )
    
    hash1 = item1.compute_hash()
    hash2 = item2.compute_hash()
    
    assert hash1 != hash2


# ============================================================================
# Test: IncrementalCrawlManager
# ============================================================================

def test_incremental_crawl_manager_initialization():
    """증분 크롤링 관리자 초기화"""
    manager = IncrementalCrawlManager()
    
    assert len(manager.checkpoints) == 0
    assert manager.total_new_items == 0
    assert manager.total_duplicate_items == 0


def test_get_checkpoint():
    """체크포인트 조회"""
    manager = IncrementalCrawlManager()
    
    # 체크포인트 없음
    checkpoint = manager.get_checkpoint("005930")
    assert checkpoint is None
    
    # 체크포인트 추가
    manager.update_checkpoint("005930", last_item_id="item_123")
    
    checkpoint = manager.get_checkpoint("005930")
    assert checkpoint is not None
    assert checkpoint.source_id == "005930"


def test_update_checkpoint():
    """체크포인트 업데이트"""
    manager = IncrementalCrawlManager()
    
    # 첫 업데이트
    manager.update_checkpoint("005930", last_item_id="item_123")
    
    checkpoint = manager.get_checkpoint("005930")
    assert checkpoint.last_item_id == "item_123"
    
    # 재업데이트
    manager.update_checkpoint("005930", last_item_id="item_456")
    
    checkpoint = manager.get_checkpoint("005930")
    assert checkpoint.last_item_id == "item_456"


def test_should_crawl():
    """크롤링 필요 여부 확인"""
    manager = IncrementalCrawlManager()
    
    # 체크포인트 없으면 크롤링 필요
    assert manager.should_crawl("005930") is True
    
    # 체크포인트 추가 (방금 크롤링)
    manager.update_checkpoint("005930")
    
    # 최소 간격(300초) 미만이면 스킵
    assert manager.should_crawl("005930", min_interval_seconds=300) is False
    
    # 최소 간격 0초면 항상 크롤링
    assert manager.should_crawl("005930", min_interval_seconds=0) is True


def test_is_new_item_timestamp():
    """새로운 아이템 확인 (타임스탬프 전략)"""
    manager = IncrementalCrawlManager(strategy=ChangeDetectionStrategy.TIMESTAMP)
    
    # 체크포인트 설정 (1시간 전)
    old_time = datetime.now() - timedelta(hours=1)
    manager.checkpoints["005930"] = CrawlCheckpoint(
        source_id="005930",
        last_crawl_time=old_time,
    )
    
    # 최근 아이템 (새로움)
    new_item = CrawlItem(
        item_id="item_123",
        data={"price": 50000},
        timestamp=datetime.now(),
    )
    
    assert manager.is_new_item("005930", new_item) is True
    
    # 오래된 아이템 (중복)
    old_item = CrawlItem(
        item_id="item_456",
        data={"price": 51000},
        timestamp=old_time - timedelta(minutes=10),
    )
    
    assert manager.is_new_item("005930", old_item) is False


def test_is_new_item_hash():
    """새로운 아이템 확인 (해시 전략)"""
    manager = IncrementalCrawlManager(strategy=ChangeDetectionStrategy.HASH)
    
    # 체크포인트 설정
    item = CrawlItem(
        item_id="item_123",
        data={"price": 50000},
    )
    
    manager.checkpoints["005930"] = CrawlCheckpoint(
        source_id="005930",
        last_crawl_time=datetime.now(),
        last_item_hash=item.compute_hash(),
    )
    
    # 같은 해시 (중복)
    same_item = CrawlItem(
        item_id="item_456",
        data={"price": 50000},
    )
    
    assert manager.is_new_item("005930", same_item) is False
    
    # 다른 해시 (새로움)
    new_item = CrawlItem(
        item_id="item_789",
        data={"price": 51000},
    )
    
    assert manager.is_new_item("005930", new_item) is True


def test_is_new_item_duplicate_id():
    """중복 ID 감지"""
    manager = IncrementalCrawlManager()
    
    item1 = CrawlItem(
        item_id="item_123",
        data={"price": 50000},
    )
    
    # 첫 번째는 새로움
    assert manager.is_new_item("005930", item1) is True
    
    # 같은 ID는 중복
    item2 = CrawlItem(
        item_id="item_123",
        data={"price": 51000},
    )
    
    assert manager.is_new_item("005930", item2) is False


def test_mark_item_collected():
    """아이템 수집 완료 표시"""
    manager = IncrementalCrawlManager(strategy=ChangeDetectionStrategy.HASH)
    
    manager.update_checkpoint("005930")
    
    item = CrawlItem(
        item_id="item_123",
        data={"price": 50000},
    )
    
    manager.mark_item_collected("005930", item)
    
    checkpoint = manager.get_checkpoint("005930")
    assert checkpoint.total_items_collected == 1
    assert checkpoint.last_item_id == "item_123"
    assert checkpoint.last_item_hash is not None


def test_filter_new_items():
    """새로운 아이템만 필터링"""
    manager = IncrementalCrawlManager()
    
    items = [
        CrawlItem(item_id="item_1", data={"price": 50000}),
        CrawlItem(item_id="item_2", data={"price": 51000}),
        CrawlItem(item_id="item_1", data={"price": 50000}),  # 중복
        CrawlItem(item_id="item_3", data={"price": 52000}),
    ]
    
    new_items = manager.filter_new_items("005930", items)
    
    # item_1, item_2, item_3 (중복 제외)
    assert len(new_items) == 3
    
    # 통계
    assert manager.total_new_items == 3
    assert manager.total_duplicate_items == 1


def test_save_and_load_checkpoints():
    """체크포인트 저장/로드"""
    with tempfile.TemporaryDirectory() as tmpdir:
        checkpoint_file = os.path.join(tmpdir, "checkpoints.json")
        
        # 저장
        manager1 = IncrementalCrawlManager(checkpoint_file=checkpoint_file)
        manager1.update_checkpoint("005930", last_item_id="item_123")
        manager1.update_checkpoint("000660", last_item_id="item_456")
        manager1.save_checkpoints()
        
        # 로드
        manager2 = IncrementalCrawlManager(checkpoint_file=checkpoint_file)
        
        assert len(manager2.checkpoints) == 2
        assert manager2.get_checkpoint("005930").last_item_id == "item_123"
        assert manager2.get_checkpoint("000660").last_item_id == "item_456"


def test_reset_checkpoint():
    """체크포인트 초기화"""
    manager = IncrementalCrawlManager()
    
    manager.update_checkpoint("005930", last_item_id="item_123")
    
    assert manager.get_checkpoint("005930") is not None
    
    manager.reset_checkpoint("005930")
    
    assert manager.get_checkpoint("005930") is None


def test_statistics():
    """통계"""
    manager = IncrementalCrawlManager()
    
    items = [
        CrawlItem(item_id="item_1", data={"price": 50000}),
        CrawlItem(item_id="item_2", data={"price": 51000}),
        CrawlItem(item_id="item_1", data={"price": 50000}),  # 중복
    ]
    
    manager.filter_new_items("005930", items)
    
    stats = manager.get_statistics()
    
    assert stats["total_sources"] == 1
    assert stats["total_new_items"] == 2
    assert stats["total_duplicate_items"] == 1


# ============================================================================
# Test: Integration
# ============================================================================

def test_realistic_incremental_crawling():
    """실전 증분 크롤링"""
    manager = IncrementalCrawlManager(strategy=ChangeDetectionStrategy.HYBRID)
    
    # Day 1: 첫 크롤링
    day1_items = [
        CrawlItem(item_id="item_1", data={"price": 50000}),
        CrawlItem(item_id="item_2", data={"price": 51000}),
        CrawlItem(item_id="item_3", data={"price": 52000}),
    ]
    
    new_items = manager.filter_new_items("005930", day1_items)
    
    # 첫 크롤링이므로 모두 새로움
    assert len(new_items) == 3
    
    # Day 2: 증분 크롤링 (1개 새로움, 2개 중복)
    day2_items = [
        CrawlItem(item_id="item_2", data={"price": 51000}),  # 중복
        CrawlItem(item_id="item_3", data={"price": 52000}),  # 중복
        CrawlItem(item_id="item_4", data={"price": 53000}),  # 새로움
    ]
    
    new_items = manager.filter_new_items("005930", day2_items)
    
    # 1개만 새로움
    assert len(new_items) == 1
    assert new_items[0].item_id == "item_4"


def test_multiple_sources():
    """여러 소스 관리"""
    manager = IncrementalCrawlManager()
    
    # Source 1
    items1 = [
        CrawlItem(item_id="item_1", data={"price": 50000}),
        CrawlItem(item_id="item_2", data={"price": 51000}),
    ]
    
    manager.filter_new_items("005930", items1)
    
    # Source 2
    items2 = [
        CrawlItem(item_id="item_1", data={"price": 60000}),
        CrawlItem(item_id="item_2", data={"price": 61000}),
    ]
    
    manager.filter_new_items("000660", items2)
    
    # 2개 소스 체크포인트
    assert len(manager.checkpoints) == 2
    assert manager.get_checkpoint("005930") is not None
    assert manager.get_checkpoint("000660") is not None


def test_timestamp_vs_hash_strategy():
    """타임스탬프 vs 해시 전략"""
    # 타임스탬프 전략
    manager_ts = IncrementalCrawlManager(strategy=ChangeDetectionStrategy.TIMESTAMP)
    
    old_time = datetime.now() - timedelta(hours=1)
    manager_ts.checkpoints["005930"] = CrawlCheckpoint(
        source_id="005930",
        last_crawl_time=old_time,
    )
    
    # 같은 데이터지만 최근 타임스탬프 (새로움)
    item_ts = CrawlItem(
        item_id="item_1",
        data={"price": 50000},
        timestamp=datetime.now(),
    )
    
    assert manager_ts.is_new_item("005930", item_ts) is True
    
    # 해시 전략
    manager_hash = IncrementalCrawlManager(strategy=ChangeDetectionStrategy.HASH)
    
    item1 = CrawlItem(item_id="item_1", data={"price": 50000})
    manager_hash.checkpoints["000660"] = CrawlCheckpoint(
        source_id="000660",
        last_crawl_time=datetime.now(),
        last_item_hash=item1.compute_hash(),
    )
    
    # 같은 해시 (중복)
    item2 = CrawlItem(item_id="item_2", data={"price": 50000})
    
    assert manager_hash.is_new_item("000660", item2) is False


# ============================================================================
# Test: Edge Cases
# ============================================================================

def test_empty_items():
    """빈 아이템 리스트"""
    manager = IncrementalCrawlManager()
    
    new_items = manager.filter_new_items("005930", [])
    
    assert len(new_items) == 0


def test_checkpoint_file_not_found():
    """체크포인트 파일 없음"""
    with tempfile.TemporaryDirectory() as tmpdir:
        checkpoint_file = os.path.join(tmpdir, "nonexistent.json")
        
        manager = IncrementalCrawlManager(checkpoint_file=checkpoint_file)
        
        # 로드 실패해도 정상 동작
        assert len(manager.checkpoints) == 0


def test_should_crawl_edge_times():
    """크롤링 필요 여부 경계값"""
    manager = IncrementalCrawlManager()
    
    # 체크포인트 추가 (300초 전)
    old_time = datetime.now(KST) - timedelta(seconds=300)
    manager.checkpoints["005930"] = CrawlCheckpoint(
        source_id="005930",
        last_crawl_time=old_time,
    )
    
    # 정확히 300초 경과 (크롤링 필요)
    assert manager.should_crawl("005930", min_interval_seconds=300) is True
    
    # 299초 경과 (크롤링 불필요)
    recent_time = datetime.now(KST) - timedelta(seconds=299)
    manager.checkpoints["005930"].last_crawl_time = recent_time
    
    assert manager.should_crawl("005930", min_interval_seconds=300) is False


# ============================================================================
# Test: Factory
# ============================================================================

def test_create_incremental_crawl_manager():
    """팩토리 함수"""
    with tempfile.TemporaryDirectory() as tmpdir:
        checkpoint_file = os.path.join(tmpdir, "checkpoints.json")
        
        manager = create_incremental_crawl_manager(
            checkpoint_file=checkpoint_file,
            strategy=ChangeDetectionStrategy.HASH,
        )
        
        assert manager.checkpoint_file == checkpoint_file
        assert manager.strategy == ChangeDetectionStrategy.HASH


def test_factory_defaults():
    """팩토리 기본값"""
    manager = create_incremental_crawl_manager()
    
    assert manager.checkpoint_file is None
    assert manager.strategy == ChangeDetectionStrategy.TIMESTAMP
