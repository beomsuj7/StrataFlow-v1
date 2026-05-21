"""
TimescaleDB Retention Policy Management

이 모듈은 TimescaleDB hypertable에 대한 데이터 보관 정책을 설정하고 관리합니다.
오래된 데이터를 자동으로 삭제하여 디스크 공간을 확보하고 쿼리 성능을 향상시킵니다.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Optional, Any
import re
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# SQL Identifier validation pattern -- prevents SQL injection in DDL statements
_SAFE_IDENTIFIER_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')


def _safe_id(name: str) -> str:
    """
    Validate and return a safe SQL identifier.
    Raises ValueError if the name contains characters that could enable SQL injection.
    """
    if not _SAFE_IDENTIFIER_RE.match(name):
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    return name


class RetentionPeriod(Enum):
    """데이터 보관 기간"""
    ONE_WEEK = "7 days"
    TWO_WEEKS = "14 days"
    ONE_MONTH = "30 days"
    THREE_MONTHS = "90 days"
    SIX_MONTHS = "180 days"
    ONE_YEAR = "365 days"
    TWO_YEARS = "730 days"


class DropPolicy(Enum):
    """데이터 삭제 정책"""
    DROP_CHUNKS = "drop_chunks"  # 청크 전체 삭제 (빠름)
    DELETE_ROWS = "delete_rows"  # 행 단위 삭제 (느리지만 유연)


@dataclass
class RetentionConfig:
    """보관 정책 설정"""
    hypertable_name: str
    retention_period: RetentionPeriod = RetentionPeriod.ONE_YEAR
    drop_policy: DropPolicy = DropPolicy.DROP_CHUNKS
    schedule_interval: str = "1 day"
    enabled: bool = True
    
    def get_retention_interval(self) -> str:
        """보관 기간을 INTERVAL 문자열로 반환"""
        return f"INTERVAL '{self.retention_period.value}'"


@dataclass
class RetentionStats:
    """보관 정책 통계"""
    hypertable_name: str
    retention_period: str
    total_chunks: int
    chunks_to_drop: int
    estimated_space_freed_bytes: int
    oldest_chunk_time: Optional[datetime] = None
    newest_chunk_time: Optional[datetime] = None
    last_drop_time: Optional[datetime] = None
    
    def get_estimated_space_freed_mb(self) -> float:
        """예상 확보 공간 (MB)"""
        return self.estimated_space_freed_bytes / (1024 * 1024)
    
    def get_estimated_space_freed_gb(self) -> float:
        """예상 확보 공간 (GB)"""
        return self.estimated_space_freed_bytes / (1024 * 1024 * 1024)


@dataclass
class DroppedChunkInfo:
    """삭제된 청크 정보"""
    chunk_name: str
    range_start: datetime
    range_end: datetime
    size_bytes: int
    dropped_at: datetime = field(default_factory=lambda: datetime.now(KST))


class RetentionPolicyManager:
    """TimescaleDB 보관 정책 관리자"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._retention_jobs: Dict[str, int] = {}  # hypertable_name -> job_id
        self._drop_history: List[DroppedChunkInfo] = []
        
    async def add_retention_policy(self, config: RetentionConfig) -> Optional[int]:
        """
        보관 정책 추가 (자동 삭제 스케줄링)
        
        Args:
            config: 보관 정책 설정
            
        Returns:
            Job ID (성공 시) 또는 None (실패 시)
        """
        try:
            # 1. Hypertable 존재 확인
            if not await self._is_hypertable(config.hypertable_name):
                logger.error(f"Hypertable {config.hypertable_name} does not exist")
                return None
            
            # 2. 기존 정책 확인 및 제거
            existing_job_id = await self._get_retention_policy_job_id(config.hypertable_name)
            if existing_job_id:
                await self._remove_retention_policy(config.hypertable_name, existing_job_id)
            
            # 3. 새 정책 추가
            safe_table = _safe_id(config.hypertable_name)
            retention_interval = config.get_retention_interval()
            query = text(f"""
                SELECT add_retention_policy(
                    :hypertable_name,
                    {retention_interval}
                ) AS job_id;
            """).bindparams(hypertable_name=config.hypertable_name)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            if row and row.job_id:
                job_id = int(row.job_id)
                self._retention_jobs[config.hypertable_name] = job_id
                await self.session.commit()
                
                logger.info(
                    f"Added retention policy for {config.hypertable_name} "
                    f"(retain for {config.retention_period.value}, job_id={job_id})"
                )
                return job_id
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to add retention policy for {config.hypertable_name}: {e}")
            await self.session.rollback()
            return None
    
    async def remove_retention_policy(self, hypertable_name: str) -> bool:
        """
        보관 정책 제거
        
        Args:
            hypertable_name: Hypertable 이름
            
        Returns:
            성공 여부
        """
        try:
            job_id = await self._get_retention_policy_job_id(hypertable_name)
            if not job_id:
                logger.warning(f"No retention policy found for {hypertable_name}")
                return False
            
            return await self._remove_retention_policy(hypertable_name, job_id)
            
        except Exception as e:
            logger.error(f"Failed to remove retention policy for {hypertable_name}: {e}")
            return False
    
    async def get_retention_stats(self, hypertable_name: str, retention_period: RetentionPeriod) -> Optional[RetentionStats]:
        """
        보관 정책 통계 조회 (삭제 대상 청크 수 및 예상 확보 공간)
        
        Args:
            hypertable_name: Hypertable 이름
            retention_period: 보관 기간
            
        Returns:
            보관 정책 통계 또는 None
        """
        try:
            cutoff_time = _now_kst() - self._parse_retention_period(retention_period)
            
            _safe_id(hypertable_name)
            query = text("""
                WITH chunk_info AS (
                    SELECT
                        chunk_name,
                        range_start,
                        range_end,
                        total_bytes
                    FROM timescaledb_information.chunks
                    WHERE hypertable_name = :ht_name
                )
                SELECT
                    COUNT(*) as total_chunks,
                    COUNT(*) FILTER (WHERE range_end < :cutoff) as chunks_to_drop,
                    SUM(CASE WHEN range_end < :cutoff THEN total_bytes ELSE 0 END) as space_to_free,
                    MIN(range_start) as oldest_chunk_time,
                    MAX(range_end) as newest_chunk_time
                FROM chunk_info;
            """).bindparams(ht_name=hypertable_name, cutoff=cutoff_time.isoformat())
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            if row:
                return RetentionStats(
                    hypertable_name=hypertable_name,
                    retention_period=retention_period.value,
                    total_chunks=row.total_chunks or 0,
                    chunks_to_drop=row.chunks_to_drop or 0,
                    estimated_space_freed_bytes=row.space_to_free or 0,
                    oldest_chunk_time=row.oldest_chunk_time,
                    newest_chunk_time=row.newest_chunk_time
                )
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get retention stats for {hypertable_name}: {e}")
            return None
    
    async def drop_chunks_manually(
        self, 
        hypertable_name: str, 
        older_than: timedelta,
        cascade: bool = False
    ) -> List[DroppedChunkInfo]:
        """
        지정된 기간보다 오래된 청크를 수동으로 삭제
        
        Args:
            hypertable_name: Hypertable 이름
            older_than: 삭제할 청크의 기준 시간
            cascade: CASCADE 옵션 사용 여부 (외래 키 관계)
            
        Returns:
            삭제된 청크 정보 목록
        """
        dropped_chunks = []
        
        try:
            cutoff_time = _now_kst() - older_than
            
            # 1. 삭제 대상 청크 조회
            chunks_to_drop = await self._get_chunks_older_than(hypertable_name, cutoff_time)
            
            if not chunks_to_drop:
                logger.info(f"No chunks to drop for {hypertable_name} older than {cutoff_time}")
                return []
            
            # 2. 각 청크 삭제
            cascade_option = "CASCADE" if cascade else ""
            
            for chunk in chunks_to_drop:
                try:
                    _safe_id(hypertable_name)
                    cascade_sql = ", cascade_to_materializations => true" if cascade else ""
                    query = text("""
                        SELECT drop_chunks(:ht_name, older_than => :cutoff_ts);
                    """).bindparams(ht_name=hypertable_name, cutoff_ts=cutoff_time.isoformat())
                    await self.session.execute(query)
                    
                    dropped_info = DroppedChunkInfo(
                        chunk_name=chunk["chunk_name"],
                        range_start=chunk["range_start"],
                        range_end=chunk["range_end"],
                        size_bytes=chunk["total_bytes"]
                    )
                    dropped_chunks.append(dropped_info)
                    self._drop_history.append(dropped_info)
                    
                except Exception as chunk_error:
                    logger.error(f"Failed to drop chunk {chunk['chunk_name']}: {chunk_error}")
                    continue
            
            await self.session.commit()
            
            total_size_mb = sum(c.size_bytes for c in dropped_chunks) / (1024 * 1024)
            logger.info(
                f"Dropped {len(dropped_chunks)} chunks from {hypertable_name}, "
                f"freed {total_size_mb:.2f} MB"
            )
            
            return dropped_chunks
            
        except Exception as e:
            logger.error(f"Failed to drop chunks for {hypertable_name}: {e}")
            await self.session.rollback()
            return []
    
    async def get_chunks_to_drop(
        self, 
        hypertable_name: str, 
        retention_period: RetentionPeriod
    ) -> List[Dict[str, Any]]:
        """
        삭제 대상 청크 목록 조회 (미리보기)
        
        Args:
            hypertable_name: Hypertable 이름
            retention_period: 보관 기간
            
        Returns:
            삭제 대상 청크 정보 목록
        """
        try:
            cutoff_time = _now_kst() - self._parse_retention_period(retention_period)
            return await self._get_chunks_older_than(hypertable_name, cutoff_time)
            
        except Exception as e:
            logger.error(f"Failed to get chunks to drop for {hypertable_name}: {e}")
            return []
    
    async def dry_run_retention(
        self, 
        hypertable_name: str, 
        retention_period: RetentionPeriod
    ) -> Dict[str, Any]:
        """
        보관 정책 시뮬레이션 (실제 삭제 없이 통계만 조회)
        
        Args:
            hypertable_name: Hypertable 이름
            retention_period: 보관 기간
            
        Returns:
            시뮬레이션 결과
        """
        try:
            stats = await self.get_retention_stats(hypertable_name, retention_period)
            chunks = await self.get_chunks_to_drop(hypertable_name, retention_period)
            
            if not stats:
                return {
                    "error": "Failed to get retention stats",
                    "hypertable_name": hypertable_name
                }
            
            return {
                "hypertable_name": hypertable_name,
                "retention_period": retention_period.value,
                "total_chunks": stats.total_chunks,
                "chunks_to_drop": stats.chunks_to_drop,
                "chunks_to_keep": stats.total_chunks - stats.chunks_to_drop,
                "space_to_free_mb": stats.get_estimated_space_freed_mb(),
                "space_to_free_gb": stats.get_estimated_space_freed_gb(),
                "oldest_chunk_time": stats.oldest_chunk_time.isoformat() if stats.oldest_chunk_time else None,
                "newest_chunk_time": stats.newest_chunk_time.isoformat() if stats.newest_chunk_time else None,
                "chunk_details": [
                    {
                        "chunk_name": c["chunk_name"],
                        "range_start": c["range_start"].isoformat(),
                        "range_end": c["range_end"].isoformat(),
                        "size_mb": c["total_bytes"] / (1024 * 1024)
                    }
                    for c in chunks
                ]
            }
            
        except Exception as e:
            logger.error(f"Failed to dry run retention for {hypertable_name}: {e}")
            return {"error": str(e)}
    
    async def get_drop_history(self, limit: int = 100) -> List[DroppedChunkInfo]:
        """
        최근 삭제 이력 조회
        
        Args:
            limit: 조회할 최대 개수
            
        Returns:
            삭제된 청크 정보 목록
        """
        return self._drop_history[-limit:]
    
    async def _is_hypertable(self, table_name: str) -> bool:
        """Hypertable 존재 확인"""
        try:
            _safe_id(table_name)
            query = text("""
                SELECT COUNT(*) as cnt
                FROM timescaledb_information.hypertables
                WHERE hypertable_name = :tbl_name;
            """).bindparams(tbl_name=table_name)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            return row.cnt > 0 if row else False
            
        except Exception as e:
            logger.error(f"Failed to check if {table_name} is a hypertable: {e}")
            return False
    
    async def _get_retention_policy_job_id(self, hypertable_name: str) -> Optional[int]:
        """보관 정책 Job ID 조회"""
        try:
            _safe_id(hypertable_name)
            query = text("""
                SELECT job_id
                FROM timescaledb_information.jobs
                WHERE hypertable_name = :ht_name
                  AND proc_name = 'policy_retention';
            """).bindparams(ht_name=hypertable_name)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            return int(row.job_id) if row else None
            
        except Exception as e:
            logger.error(f"Failed to get retention policy job ID for {hypertable_name}: {e}")
            return None
    
    async def _remove_retention_policy(self, hypertable_name: str, job_id: int) -> bool:
        """보관 정책 제거 (내부용)"""
        try:
            _safe_id(hypertable_name)
            query = text("""
                SELECT remove_retention_policy(:ht_name);
            """).bindparams(ht_name=hypertable_name)
            await self.session.execute(query)
            await self.session.commit()
            
            if hypertable_name in self._retention_jobs:
                del self._retention_jobs[hypertable_name]
            
            logger.info(f"Removed retention policy for {hypertable_name} (job_id={job_id})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to remove retention policy (job_id={job_id}): {e}")
            await self.session.rollback()
            return False
    
    async def _get_chunks_older_than(
        self, 
        hypertable_name: str, 
        cutoff_time: datetime
    ) -> List[Dict[str, Any]]:
        """지정된 시간보다 오래된 청크 조회"""
        try:
            _safe_id(hypertable_name)
            query = text("""
                SELECT
                    chunk_name,
                    range_start,
                    range_end,
                    total_bytes
                FROM timescaledb_information.chunks
                WHERE hypertable_name = :ht_name
                  AND range_end < :cutoff_ts
                ORDER BY range_start;
            """).bindparams(ht_name=hypertable_name, cutoff_ts=cutoff_time.isoformat())
            
            result = await self.session.execute(query)
            
            chunks = []
            for row in result.fetchall():
                chunks.append({
                    "chunk_name": row.chunk_name,
                    "range_start": row.range_start,
                    "range_end": row.range_end,
                    "total_bytes": row.total_bytes or 0
                })
            
            return chunks
            
        except Exception as e:
            logger.error(f"Failed to get chunks older than {cutoff_time}: {e}")
            return []
    
    def _parse_retention_period(self, period: RetentionPeriod) -> timedelta:
        """보관 기간을 timedelta로 변환"""
        days_map = {
            RetentionPeriod.ONE_WEEK: 7,
            RetentionPeriod.TWO_WEEKS: 14,
            RetentionPeriod.ONE_MONTH: 30,
            RetentionPeriod.THREE_MONTHS: 90,
            RetentionPeriod.SIX_MONTHS: 180,
            RetentionPeriod.ONE_YEAR: 365,
            RetentionPeriod.TWO_YEARS: 730,
        }
        return timedelta(days=days_map[period])


def create_retention_manager(session: AsyncSession) -> RetentionPolicyManager:
    """보관 정책 관리자 팩토리 함수"""
    return RetentionPolicyManager(session)


# 사전 정의된 보관 정책
PREDEFINED_RETENTION_CONFIGS = {
    "tick_data": RetentionConfig(
        hypertable_name="tick_data",
        retention_period=RetentionPeriod.ONE_MONTH,
        drop_policy=DropPolicy.DROP_CHUNKS
    ),
    "stock_prices": RetentionConfig(
        hypertable_name="stock_prices",
        retention_period=RetentionPeriod.TWO_YEARS,
        drop_policy=DropPolicy.DROP_CHUNKS
    ),
    "order_book": RetentionConfig(
        hypertable_name="order_book",
        retention_period=RetentionPeriod.TWO_WEEKS,
        drop_policy=DropPolicy.DROP_CHUNKS
    ),
    "trades": RetentionConfig(
        hypertable_name="trades",
        retention_period=RetentionPeriod.ONE_YEAR,
        drop_policy=DropPolicy.DROP_CHUNKS
    ),
    "market_events": RetentionConfig(
        hypertable_name="market_events",
        retention_period=RetentionPeriod.SIX_MONTHS,
        drop_policy=DropPolicy.DROP_CHUNKS
    ),
}
