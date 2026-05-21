"""
TimescaleDB Compression Policy Management

이 모듈은 TimescaleDB hypertable에 대한 데이터 압축 정책을 설정하고 관리합니다.
오래된 데이터를 자동으로 압축하여 디스크 사용량을 최대 80% 절감합니다.
"""

import asyncio
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Optional, Any
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)

_SAFE_CHUNK_RE = re.compile(r'^(_timescaledb_internal\.)?_hyper_[0-9]+_[0-9]+_chunk$')

# SQL identifier validation -- prevents SQL injection in DDL statements
_SAFE_IDENTIFIER_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*\Z')


def _safe_id(name: str) -> str:
    """Validate and return a safe SQL identifier (table/column names)."""
    if not _SAFE_IDENTIFIER_RE.match(name):
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    return name


def _validate_chunk_name(name: str) -> str:
    """TimescaleDB 청크 이름 안전성 검증 (SQL injection 방지)"""
    if not _SAFE_CHUNK_RE.match(name):
        raise ValueError(f"안전하지 않은 청크 이름: {name}")
    return name


class CompressionInterval(Enum):
    """압축 정책 적용 간격"""
    ONE_DAY = "1 day"
    THREE_DAYS = "3 days"
    ONE_WEEK = "7 days"
    TWO_WEEKS = "14 days"
    ONE_MONTH = "30 days"


class SegmentBy(Enum):
    """압축 세그먼트 분할 기준"""
    NONE = None
    SYMBOL = "symbol"
    EXCHANGE = "exchange"
    SECTOR = "sector"


@dataclass
class CompressionConfig:
    """압축 설정"""
    hypertable_name: str
    compress_after: CompressionInterval = CompressionInterval.ONE_DAY
    segment_by: SegmentBy = SegmentBy.NONE
    orderby_columns: List[str] = field(default_factory=lambda: ["time"])
    chunk_time_interval: Optional[str] = "1 day"
    
    def __post_init__(self):
        if not self.orderby_columns:
            self.orderby_columns = ["time"]
        # Validate identifiers at construction time
        _safe_id(self.hypertable_name)
        for col in self.orderby_columns:
            _safe_id(col)


@dataclass
class CompressionStats:
    """압축 통계"""
    hypertable_name: str
    total_chunks: int
    compressed_chunks: int
    uncompressed_chunks: int
    total_size_bytes: int
    compressed_size_bytes: int
    uncompressed_size_bytes: int
    compression_ratio: float
    disk_savings_percent: float
    last_compressed_at: Optional[datetime] = None
    
    @classmethod
    def from_query_result(cls, hypertable_name: str, result: Dict[str, Any]) -> "CompressionStats":
        """쿼리 결과로부터 통계 생성"""
        total_size = result.get("total_size_bytes", 0) or 0
        compressed_size = result.get("compressed_size_bytes", 0) or 0
        uncompressed_size = result.get("uncompressed_size_bytes", 0) or 0
        
        # 압축률 계산 (압축 후 / 압축 전)
        if uncompressed_size > 0:
            compression_ratio = compressed_size / uncompressed_size
        else:
            compression_ratio = 1.0
        
        # 디스크 절감률 계산
        if total_size > 0:
            disk_savings_percent = ((uncompressed_size - compressed_size) / total_size) * 100
        else:
            disk_savings_percent = 0.0
        
        return cls(
            hypertable_name=hypertable_name,
            total_chunks=result.get("total_chunks", 0) or 0,
            compressed_chunks=result.get("compressed_chunks", 0) or 0,
            uncompressed_chunks=result.get("uncompressed_chunks", 0) or 0,
            total_size_bytes=total_size,
            compressed_size_bytes=compressed_size,
            uncompressed_size_bytes=uncompressed_size,
            compression_ratio=compression_ratio,
            disk_savings_percent=disk_savings_percent,
            last_compressed_at=result.get("last_compressed_at")
        )


class CompressionPolicyManager:
    """TimescaleDB 압축 정책 관리자"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._compression_jobs: Dict[str, int] = {}  # hypertable_name -> job_id
        
    async def enable_compression(self, config: CompressionConfig) -> bool:
        """
        Hypertable에 압축 활성화
        
        Args:
            config: 압축 설정
            
        Returns:
            성공 여부
        """
        try:
            # 1. Hypertable 존재 확인
            if not await self._is_hypertable(config.hypertable_name):
                logger.error(f"Hypertable {config.hypertable_name} does not exist")
                return False
            
            # 2. 압축 설정 구성
            compression_settings = self._build_compression_settings(config)
            
            # 3. 압축 활성화
            safe_table = _safe_id(config.hypertable_name)
            compression_settings = self._build_compression_settings(config)
            query = text(f"""
                ALTER TABLE {safe_table}
                SET (
                    timescaledb.compress,
                    timescaledb.compress_segmentby = '{compression_settings['segment_by']}',
                    timescaledb.compress_orderby = '{compression_settings['orderby']}'
                );
            """)
            
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(
                f"Enabled compression on {config.hypertable_name} "
                f"with segment_by={compression_settings['segment_by']}, "
                f"orderby={compression_settings['orderby']}"
            )
            return True
            
        except Exception as e:
            logger.error(f"Failed to enable compression on {config.hypertable_name}: {e}")
            await self.session.rollback()
            return False
    
    async def add_compression_policy(self, config: CompressionConfig) -> Optional[int]:
        """
        압축 정책 추가 (자동 압축 스케줄링)
        
        Args:
            config: 압축 설정
            
        Returns:
            Job ID (성공 시) 또는 None (실패 시)
        """
        try:
            # 1. 기존 정책 확인 및 제거
            existing_job_id = await self._get_compression_policy_job_id(config.hypertable_name)
            if existing_job_id:
                await self._remove_compression_policy(config.hypertable_name, existing_job_id)
            
            # 2. 새 정책 추가
            safe_table = _safe_id(config.hypertable_name)
            query = text(f"""
                SELECT add_compression_policy(
                    :ht_name,
                    INTERVAL '{config.compress_after.value}'
                ) AS job_id;
            """).bindparams(ht_name=config.hypertable_name)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            if row and row.job_id:
                job_id = int(row.job_id)
                self._compression_jobs[config.hypertable_name] = job_id
                await self.session.commit()
                
                logger.info(
                    f"Added compression policy for {config.hypertable_name} "
                    f"(compress after {config.compress_after.value}, job_id={job_id})"
                )
                return job_id
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to add compression policy for {config.hypertable_name}: {e}")
            await self.session.rollback()
            return None
    
    async def compress_chunk_manually(self, hypertable_name: str, chunk_name: str) -> bool:
        """
        특정 청크를 수동으로 압축
        
        Args:
            hypertable_name: Hypertable 이름
            chunk_name: 청크 이름
            
        Returns:
            성공 여부
        """
        try:
            _validate_chunk_name(chunk_name)
            query = text(f"SELECT compress_chunk('{chunk_name}');")
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Manually compressed chunk {chunk_name} of {hypertable_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to compress chunk {chunk_name}: {e}")
            await self.session.rollback()
            return False
    
    async def decompress_chunk(self, chunk_name: str) -> bool:
        """
        압축된 청크를 압축 해제 (수정이 필요한 경우)
        
        Args:
            chunk_name: 청크 이름
            
        Returns:
            성공 여부
        """
        try:
            _validate_chunk_name(chunk_name)
            query = text(f"SELECT decompress_chunk('{chunk_name}');")
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Decompressed chunk {chunk_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to decompress chunk {chunk_name}: {e}")
            await self.session.rollback()
            return False
    
    async def get_compression_stats(self, hypertable_name: str) -> Optional[CompressionStats]:
        """
        압축 통계 조회
        
        Args:
            hypertable_name: Hypertable 이름
            
        Returns:
            압축 통계 또는 None
        """
        try:
            _safe_id(hypertable_name)  # validate identifier format
            query = text("""
                SELECT
                    COUNT(*) as total_chunks,
                    COUNT(*) FILTER (WHERE is_compressed = TRUE) as compressed_chunks,
                    COUNT(*) FILTER (WHERE is_compressed = FALSE) as uncompressed_chunks,
                    SUM(CASE WHEN is_compressed = TRUE 
                        THEN compressed_total_bytes 
                        ELSE uncompressed_total_bytes 
                    END) as total_size_bytes,
                    SUM(compressed_total_bytes) as compressed_size_bytes,
                    SUM(uncompressed_total_bytes) as uncompressed_size_bytes,
                    MAX(CASE WHEN is_compressed = TRUE THEN range_end END) as last_compressed_at
                FROM timescaledb_information.chunks
                WHERE hypertable_name = :ht_name;
            """).bindparams(ht_name=hypertable_name)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            if row:
                result_dict = {
                    "total_chunks": row.total_chunks,
                    "compressed_chunks": row.compressed_chunks,
                    "uncompressed_chunks": row.uncompressed_chunks,
                    "total_size_bytes": row.total_size_bytes,
                    "compressed_size_bytes": row.compressed_size_bytes,
                    "uncompressed_size_bytes": row.uncompressed_size_bytes,
                    "last_compressed_at": row.last_compressed_at
                }
                return CompressionStats.from_query_result(hypertable_name, result_dict)
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get compression stats for {hypertable_name}: {e}")
            return None
    
    async def get_uncompressed_chunks(
        self, 
        hypertable_name: str, 
        older_than: Optional[timedelta] = None
    ) -> List[str]:
        """
        압축되지 않은 청크 목록 조회
        
        Args:
            hypertable_name: Hypertable 이름
            older_than: 지정된 시간보다 오래된 청크만 조회 (선택적)
            
        Returns:
            청크 이름 목록
        """
        try:
            _safe_id(hypertable_name)  # validate identifier format
            params: dict = {"ht_name": hypertable_name}
            where_clause = "WHERE hypertable_name = :ht_name AND is_compressed = FALSE"
            
            if older_than:
                cutoff_time = _now_kst() - older_than
                where_clause += " AND range_end < :cutoff_time"
                params["cutoff_time"] = cutoff_time.isoformat()
            
            query = text(f"""
                SELECT chunk_name
                FROM timescaledb_information.chunks
                {where_clause}
                ORDER BY range_start;
            """).bindparams(**params)
            
            result = await self.session.execute(query)
            chunks = [row.chunk_name for row in result.fetchall()]
            
            return chunks
            
        except Exception as e:
            logger.error(f"Failed to get uncompressed chunks for {hypertable_name}: {e}")
            return []
    
    async def remove_compression_policy(self, hypertable_name: str) -> bool:
        """
        압축 정책 제거
        
        Args:
            hypertable_name: Hypertable 이름
            
        Returns:
            성공 여부
        """
        try:
            job_id = await self._get_compression_policy_job_id(hypertable_name)
            if not job_id:
                logger.warning(f"No compression policy found for {hypertable_name}")
                return False
            
            return await self._remove_compression_policy(hypertable_name, job_id)
            
        except Exception as e:
            logger.error(f"Failed to remove compression policy for {hypertable_name}: {e}")
            return False
    
    async def _is_hypertable(self, table_name: str) -> bool:
        """Hypertable 존재 확인"""
        try:
            _safe_id(table_name)  # validate identifier format
            query = text("""
                SELECT COUNT(*) as cnt
                FROM timescaledb_information.hypertables
                WHERE hypertable_name = :ht_name;
            """).bindparams(ht_name=table_name)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            return row.cnt > 0 if row else False
            
        except Exception as e:
            logger.error(f"Failed to check if {table_name} is a hypertable: {e}")
            return False
    
    def _build_compression_settings(self, config: CompressionConfig) -> Dict[str, str]:
        """압축 설정 문자열 생성"""
        settings = {}
        
        # segment_by 설정
        if config.segment_by == SegmentBy.NONE or config.segment_by.value is None:
            settings["segment_by"] = ""
        else:
            settings["segment_by"] = config.segment_by.value
        
        # orderby 설정 (validate each column name)
        settings["orderby"] = ", ".join(
            f"{_safe_id(col)} DESC" for col in config.orderby_columns
        )
        
        return settings
    
    async def _get_compression_policy_job_id(self, hypertable_name: str) -> Optional[int]:
        """압축 정책 Job ID 조회"""
        try:
            _safe_id(hypertable_name)  # validate identifier format
            query = text("""
                SELECT job_id
                FROM timescaledb_information.jobs
                WHERE hypertable_name = :ht_name
                  AND proc_name = 'policy_compression';
            """).bindparams(ht_name=hypertable_name)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            return int(row.job_id) if row else None
            
        except Exception as e:
            logger.error(f"Failed to get compression policy job ID for {hypertable_name}: {e}")
            return None
    
    async def _remove_compression_policy(self, hypertable_name: str, job_id: int) -> bool:
        """압축 정책 제거 (내부용)"""
        try:
            _safe_id(hypertable_name)  # validate identifier format
            query = text("SELECT remove_compression_policy(:ht_name);").bindparams(ht_name=hypertable_name)
            await self.session.execute(query)
            await self.session.commit()
            
            if hypertable_name in self._compression_jobs:
                del self._compression_jobs[hypertable_name]
            
            logger.info(f"Removed compression policy for {hypertable_name} (job_id={job_id})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to remove compression policy (job_id={job_id}): {e}")
            await self.session.rollback()
            return False

    async def repair_failed_chunks(self, hypertable_name: str) -> int:
        """
        TimescaleDB columnstore 변환 실패 청크를 복구.

        Decompress → recompress 순서로 처리하여 불일치 상태를 해소합니다.
        이 메서드는 ``recompress columnstore policy`` 경고가 발생할 때 호출합니다.

        Args:
            hypertable_name: Hypertable 이름

        Returns:
            복구된 청크 수
        """
        _safe_id(hypertable_name)
        repaired = 0
        try:
            # 1. 압축된 상태인 청크 목록 조회
            query = text("""
                SELECT chunk_schema || '.' || chunk_name AS full_name
                FROM timescaledb_information.chunks
                WHERE hypertable_name = :ht_name
                  AND is_compressed = TRUE
                ORDER BY range_start;
            """).bindparams(ht_name=hypertable_name)
            result = await self.session.execute(query)
            compressed_chunks = [row.full_name for row in result.fetchall()]

            if not compressed_chunks:
                logger.info("No compressed chunks to repair for %s", hypertable_name)
                return 0

            logger.info("Attempting to repair %d compressed chunks for %s",
                        len(compressed_chunks), hypertable_name)

            for chunk_name in compressed_chunks:
                if not _SAFE_CHUNK_RE.match(chunk_name):
                    logger.warning("Skipping invalid chunk name: %s", chunk_name)
                    continue
                try:
                    # Decompress
                    await self.session.execute(
                        text(f"SELECT decompress_chunk('{chunk_name}', if_compressed => true);")
                    )
                    await self.session.commit()
                    # Recompress
                    await self.session.execute(
                        text(f"SELECT compress_chunk('{chunk_name}');")
                    )
                    await self.session.commit()
                    repaired += 1
                except Exception as chunk_exc:
                    await self.session.rollback()
                    logger.debug("Chunk %s repair skipped: %s", chunk_name, chunk_exc)

            logger.info("Repaired %d / %d chunks for %s",
                        repaired, len(compressed_chunks), hypertable_name)
        except Exception as e:
            logger.error("Failed to repair chunks for %s: %s", hypertable_name, e)
            await self.session.rollback()

        return repaired


def create_compression_manager(session: AsyncSession) -> CompressionPolicyManager:
    """압축 정책 관리자 팩토리 함수"""
    return CompressionPolicyManager(session)


# 사전 정의된 압축 설정
PREDEFINED_CONFIGS = {
    "stock_prices": CompressionConfig(
        hypertable_name="stock_prices",
        compress_after=CompressionInterval.ONE_DAY,
        segment_by=SegmentBy.SYMBOL,
        orderby_columns=["time", "symbol"]
    ),
    "tick_data": CompressionConfig(
        hypertable_name="tick_data",
        compress_after=CompressionInterval.ONE_DAY,
        segment_by=SegmentBy.SYMBOL,
        orderby_columns=["time"]
    ),
    "order_book": CompressionConfig(
        hypertable_name="order_book",
        compress_after=CompressionInterval.THREE_DAYS,
        segment_by=SegmentBy.SYMBOL,
        orderby_columns=["time", "symbol"]
    ),
    "trades": CompressionConfig(
        hypertable_name="trades",
        compress_after=CompressionInterval.ONE_WEEK,
        segment_by=SegmentBy.NONE,
        orderby_columns=["time", "trade_id"]
    ),
}
