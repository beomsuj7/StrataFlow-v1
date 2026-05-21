"""
Incremental Crawling Manager

증분 ?롤?관?

기능:
- 마???집 ?점 추적
- 변?감? (timestamp, hash)
- 중복 ?거
- 체크?인??관?
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set
from pathlib import Path
from enum import Enum
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class ChangeDetectionStrategy(Enum):
    """(docstring)"""
    TIMESTAMP = "timestamp"  # ??스?프 비교
    HASH = "hash"  # ?시 비교
    HYBRID = "hybrid"  # ??스?프 + ?시


@dataclass
class CrawlCheckpoint:
    """(docstring)"""
    source_id: str  # ?스 ?별??(URL, 종목코드 ??
    last_crawl_time: datetime
    last_item_id: Optional[str] = None
    last_item_hash: Optional[str] = None
    total_items_collected: int = 0
    
    def to_dict(self) -> Dict[str, Any]:
        """(docstring)"""
        return {
            "source_id": self.source_id,
            "last_crawl_time": self.last_crawl_time.isoformat(),
            "last_item_id": self.last_item_id,
            "last_item_hash": self.last_item_hash,
            "total_items_collected": self.total_items_collected,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CrawlCheckpoint":
        """(docstring)"""
        return cls(
            source_id=data["source_id"],
            last_crawl_time=datetime.fromisoformat(data["last_crawl_time"]),
            last_item_id=data.get("last_item_id"),
            last_item_hash=data.get("last_item_hash"),
            total_items_collected=data.get("total_items_collected", 0),
        )


@dataclass
class CrawlItem:
    """(docstring)"""
    item_id: str
    data: Dict[str, Any]
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))
    
    def compute_hash(self) -> str:
        """(docstring)"""
        # JSON 직렬????SHA256
        data_str = json.dumps(self.data, sort_keys=True, default=str)
        return hashlib.sha256(data_str.encode()).hexdigest()


class IncrementalCrawlManager:
    """(docstring)"""
    
    def __init__(
        self,
        checkpoint_file: Optional[str] = None,
        strategy: ChangeDetectionStrategy = ChangeDetectionStrategy.TIMESTAMP,
    ):
        """
        Args:
            checkpoint_file: 체크?인???일 경로
            strategy: 변?감? ?략
        """
        self.checkpoint_file = checkpoint_file
        self.strategy = strategy
        
        # 체크?인????소
        self.checkpoints: Dict[str, CrawlCheckpoint] = {}
        
        # 중복 ?거??(source_id -> Set[item_id])
        self.seen_items: Dict[str, Set[str]] = {}
        
        # ?계
        self.total_new_items = 0
        self.total_duplicate_items = 0
        self.total_updated_items = 0
        
        # 체크?인??로드
        if checkpoint_file:
            self.load_checkpoints()
    
    def get_checkpoint(self, source_id: str) -> Optional[CrawlCheckpoint]:
        """
        체크?인??조회
        
        Args:
            source_id: ?스 ?별??
        
        Returns:
            체크?인??(?으?None)
        """
        return self.checkpoints.get(source_id)
    
    def update_checkpoint(
        self,
        source_id: str,
        last_item_id: Optional[str] = None,
        last_item_hash: Optional[str] = None,
    ):
        """
        체크?인???데?트
        
        Args:
            source_id: ?스 ?별??
            last_item_id: 마???이??ID
            last_item_hash: 마???이???시
        """
        if source_id in self.checkpoints:
            checkpoint = self.checkpoints[source_id]
            checkpoint.last_crawl_time = datetime.now(KST)
            
            if last_item_id:
                checkpoint.last_item_id = last_item_id
            
            if last_item_hash:
                checkpoint.last_item_hash = last_item_hash
        else:
            checkpoint = CrawlCheckpoint(
                source_id=source_id,
                last_crawl_time=datetime.now(KST),
                last_item_id=last_item_id,
                last_item_hash=last_item_hash,
            )
            self.checkpoints[source_id] = checkpoint
        
        logger.debug(f"Updated checkpoint for {source_id}")
    
    def should_crawl(
        self,
        source_id: str,
        min_interval_seconds: int = 300,
    ) -> bool:
        """
        ?롤??요 ?? ?인
        
        Args:
            source_id: ?스 ?별??
            min_interval_seconds: 최소 ?롤?간격 (?
        
        Returns:
            ?롤??요 ??
        """
        checkpoint = self.get_checkpoint(source_id)
        
        if checkpoint is None:
            # 체크?인???으??롤??요
            return True
        
        # 마???롤??간 ?인
        elapsed = (datetime.now(KST) - checkpoint.last_crawl_time).total_seconds()
        
        if elapsed < min_interval_seconds:
            logger.debug(
                f"Skipping {source_id}: crawled {elapsed:.0f}s ago "
                f"(min: {min_interval_seconds}s)"
            )
            return False
        
        return True
    
    def is_new_item(self, source_id: str, item: CrawlItem) -> bool:
        """
        ?로???이?인지 ?인
        
        Args:
            source_id: ?스 ?별??
            item: ?롤??이??
        
        Returns:
            ?로???이????
        """
        if source_id not in self.seen_items:
            self.seen_items[source_id] = set()
        
        if item.item_id in self.seen_items[source_id]:
            self.total_duplicate_items += 1
            return False
        
        # ??스?프 기반 ?인
        checkpoint = self.get_checkpoint(source_id)
        
        if checkpoint and self.strategy in [ChangeDetectionStrategy.TIMESTAMP, ChangeDetectionStrategy.HYBRID]:
            # 마???롤??후 ?이?인지 ?인
            if item.timestamp < checkpoint.last_crawl_time:
                self.total_duplicate_items += 1
                return False
        
        # ?시 기반 ?인
        if checkpoint and self.strategy in [ChangeDetectionStrategy.HASH, ChangeDetectionStrategy.HYBRID]:
            item_hash = item.compute_hash()
            
            if checkpoint.last_item_hash == item_hash:
                self.total_duplicate_items += 1
                return False
        
        # ?로???이??
        self.seen_items[source_id].add(item.item_id)
        self.total_new_items += 1
        
        return True
    
    def mark_item_collected(
        self,
        source_id: str,
        item: CrawlItem,
    ):
        """
        ?이???집 ?료 ?시
        
        Args:
            source_id: ?스 ?별??
            item: ?롤??이??
        """
        checkpoint = self.checkpoints.get(source_id)
        
        if checkpoint:
            checkpoint.total_items_collected += 1
            checkpoint.last_item_id = item.item_id
            
            if self.strategy in [ChangeDetectionStrategy.HASH, ChangeDetectionStrategy.HYBRID]:
                checkpoint.last_item_hash = item.compute_hash()
    
    def filter_new_items(
        self,
        source_id: str,
        items: List[CrawlItem],
    ) -> List[CrawlItem]:
        """
        ?로???이?만 ?터?
        
        Args:
            source_id: ?스 ?별??
            items: ?롤??이??리스??
        
        Returns:
            ?로???이??리스??
        """
        new_items = []
        
        for item in items:
            if self.is_new_item(source_id, item):
                new_items.append(item)
                self.mark_item_collected(source_id, item)
        
        # 체크?인???데?트
        if new_items:
            last_item = new_items[-1]
            self.update_checkpoint(
                source_id,
                last_item_id=last_item.item_id,
                last_item_hash=last_item.compute_hash() if self.strategy in [ChangeDetectionStrategy.HASH, ChangeDetectionStrategy.HYBRID] else None,
            )
        
        logger.info(
            f"Filtered {len(items)} items -> {len(new_items)} new items "
            f"for {source_id}"
        )
        
        return new_items
    
    def save_checkpoints(self):
        """(docstring)"""
        if not self.checkpoint_file:
            return
        
        try:
            checkpoint_path = Path(self.checkpoint_file)
            checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                source_id: checkpoint.to_dict()
                for source_id, checkpoint in self.checkpoints.items()
            }
            
            with open(checkpoint_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Saved {len(self.checkpoints)} checkpoints to {self.checkpoint_file}")
        
        except Exception as e:
            logger.error(f"Failed to save checkpoints: {e}")
    
    def load_checkpoints(self):
        """(docstring)"""
        if not self.checkpoint_file:
            return
        
        try:
            checkpoint_path = Path(self.checkpoint_file)
            
            if not checkpoint_path.exists():
                logger.info(f"Checkpoint file not found: {self.checkpoint_file}")
                return
            
            with open(checkpoint_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            for source_id, checkpoint_dict in data.items():
                self.checkpoints[source_id] = CrawlCheckpoint.from_dict(checkpoint_dict)
            
            logger.info(f"Loaded {len(self.checkpoints)} checkpoints from {self.checkpoint_file}")
        
        except Exception as e:
            logger.error(f"Failed to load checkpoints: {e}")
    
    def reset_checkpoint(self, source_id: str):
        """
        체크?인??초기??
        
        Args:
            source_id: ?스 ?별??
        """
        if source_id in self.checkpoints:
            del self.checkpoints[source_id]
        
        if source_id in self.seen_items:
            del self.seen_items[source_id]
        
        logger.info(f"Reset checkpoint for {source_id}")
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        return {
            "total_sources": len(self.checkpoints),
            "total_new_items": self.total_new_items,
            "total_duplicate_items": self.total_duplicate_items,
            "total_updated_items": self.total_updated_items,
            "checkpoints": {
                source_id: {
                    "last_crawl_time": checkpoint.last_crawl_time.isoformat(),
                    "total_items_collected": checkpoint.total_items_collected,
                }
                for source_id, checkpoint in self.checkpoints.items()
            },
        }


def create_incremental_crawl_manager(
    checkpoint_file: Optional[str] = None,
    strategy: ChangeDetectionStrategy = ChangeDetectionStrategy.TIMESTAMP,
) -> IncrementalCrawlManager:
    """
    증분 ?롤?관리자 ?성 (?토??수)
    
    Args:
        checkpoint_file: 체크?인???일 경로
        strategy: 변?감? ?략
    
    Returns:
        IncrementalCrawlManager
    """
    return IncrementalCrawlManager(
        checkpoint_file=checkpoint_file,
        strategy=strategy,
    )
