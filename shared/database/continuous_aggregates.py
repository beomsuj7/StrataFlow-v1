"""
TimescaleDB Continuous Aggregates Management

이 모듈은 TimescaleDB의 Continuous Aggregates(연속 집계 뷰)를 관리합니다.
1분봉 데이터를 자동으로 5분봉, 15분봉, 1시간봉, 일봉으로 집계하여
쿼리 성능을 향상시키고 반복 계산을 제거합니다.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Any
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger

logger = get_logger(__name__)

_SAFE_IDENTIFIER_RE = re.compile(r'^[a-zA-Z_][a-zA-Z0-9_]*$')


def _validate_identifier(name: str) -> str:
    """SQL 식별자 안전성 검증 (SQL injection 방지)"""
    if not _SAFE_IDENTIFIER_RE.match(name):
        raise ValueError(f"안전하지 않은 SQL 식별자: {name}")
    return name


class TimeInterval(Enum):
    """시간 간격"""
    ONE_MINUTE = ("1 minute", "1m")
    FIVE_MINUTES = ("5 minutes", "5m")
    FIFTEEN_MINUTES = ("15 minutes", "15m")
    THIRTY_MINUTES = ("30 minutes", "30m")
    ONE_HOUR = ("1 hour", "1h")
    FOUR_HOURS = ("4 hours", "4h")
    ONE_DAY = ("1 day", "1d")
    ONE_WEEK = ("7 days", "1w")
    
    def __init__(self, interval: str, suffix: str):
        self.interval = interval
        self.suffix = suffix


class AggregationType(Enum):
    """집계 함수 타입"""
    OHLCV = "ohlcv"  # Open, High, Low, Close, Volume
    STATISTICS = "statistics"  # Count, Sum, Avg, StdDev
    CUSTOM = "custom"  # 사용자 정의


@dataclass
class AggregateColumn:
    """집계 컬럼 정의"""
    name: str
    source_column: str
    aggregate_function: str  # first, last, max, min, sum, avg, count, stddev

    _ALLOWED_AGG_FUNCTIONS = frozenset({
        "first", "last", "max", "min", "sum", "avg", "count", "stddev",
    })

    def to_sql(self) -> str:
        """SQL 표현식 생성"""
        # Allow '*' only with count(); validate everything else as identifier
        if self.source_column != "*":
            _validate_identifier(self.source_column)
        elif self.aggregate_function.lower() != "count":
            raise ValueError("'*' is only valid with the count() aggregate function")
        _validate_identifier(self.name)
        if self.aggregate_function.lower() not in self._ALLOWED_AGG_FUNCTIONS:
            raise ValueError(f"Unsupported aggregate function: {self.aggregate_function!r}")
        return f"{self.aggregate_function}({self.source_column}) AS {self.name}"


@dataclass
class ContinuousAggregateConfig:
    """연속 집계 뷰 설정"""
    view_name: str
    source_table: str
    time_column: str
    interval: TimeInterval
    group_by_columns: List[str] = field(default_factory=list)
    aggregate_columns: List[AggregateColumn] = field(default_factory=list)
    refresh_policy_interval: Optional[str] = "1 hour"
    refresh_policy_start_offset: Optional[str] = "1 hour"
    refresh_policy_end_offset: Optional[str] = "1 minute"
    with_data: bool = True
    
    def get_full_view_name(self) -> str:
        """전체 뷰 이름 생성 (source_table_interval)"""
        if not self.view_name:
            return f"{self.source_table}_{self.interval.suffix}"
        return self.view_name
    
    def get_time_bucket_expression(self) -> str:
        """time_bucket 표현식 생성"""
        return f"time_bucket(INTERVAL '{self.interval.interval}', {self.time_column})"


@dataclass
class ContinuousAggregateStats:
    """연속 집계 뷰 통계"""
    view_name: str
    source_table: str
    time_interval: str
    total_rows: int
    materialized_rows: int
    refresh_lag_seconds: float
    last_refresh_time: Optional[datetime] = None
    view_size_bytes: int = 0
    compression_enabled: bool = False
    
    def get_view_size_mb(self) -> float:
        """뷰 크기 (MB)"""
        return self.view_size_bytes / (1024 * 1024)


class ContinuousAggregateManager:
    """TimescaleDB 연속 집계 뷰 관리자"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._refresh_jobs: Dict[str, int] = {}  # view_name -> job_id
        
    async def create_continuous_aggregate(self, config: ContinuousAggregateConfig) -> bool:
        """
        연속 집계 뷰 생성
        
        Args:
            config: 집계 뷰 설정
            
        Returns:
            성공 여부
        """
        try:
            view_name = config.get_full_view_name()
            
            # 1. 기존 뷰 존재 확인
            if await self._view_exists(view_name):
                logger.warning(f"Continuous aggregate view {view_name} already exists")
                return False
            
            # Validate all identifiers used in DDL
            _validate_identifier(view_name)
            _validate_identifier(config.source_table)
            _validate_identifier(config.time_column)
            for col in config.group_by_columns:
                _validate_identifier(col)
            
            # 2. SELECT 절 구성
            select_columns = [config.get_time_bucket_expression() + " AS bucket"]
            select_columns.extend(config.group_by_columns)
            select_columns.extend([col.to_sql() for col in config.aggregate_columns])
            
            # 3. GROUP BY 절 구성
            group_by_list = ["bucket"] + config.group_by_columns
            
            # 4. CREATE VIEW 쿼리 생성
            with_data_clause = "WITH DATA" if config.with_data else "WITH NO DATA"
            
            query = text(f"""
                CREATE MATERIALIZED VIEW {view_name}
                {with_data_clause}
                AS
                SELECT {', '.join(select_columns)}
                FROM {config.source_table}
                GROUP BY {', '.join(group_by_list)};
            """)
            
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Created continuous aggregate view: {view_name}")
            
            # 5. Refresh Policy 추가 (설정된 경우)
            if config.refresh_policy_interval:
                await self.add_refresh_policy(config)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to create continuous aggregate {view_name}: {e}")
            await self.session.rollback()
            return False
    
    async def drop_continuous_aggregate(self, view_name: str, cascade: bool = False) -> bool:
        """
        연속 집계 뷰 삭제
        
        Args:
            view_name: 뷰 이름
            cascade: CASCADE 옵션
            
        Returns:
            성공 여부
        """
        try:
            if not await self._view_exists(view_name):
                logger.warning(f"Continuous aggregate view {view_name} does not exist")
                return False
            
            cascade_clause = "CASCADE" if cascade else ""
            query = text(f"DROP MATERIALIZED VIEW {view_name} {cascade_clause};")
            
            await self.session.execute(query)
            await self.session.commit()
            
            if view_name in self._refresh_jobs:
                del self._refresh_jobs[view_name]
            
            logger.info(f"Dropped continuous aggregate view: {view_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to drop continuous aggregate {view_name}: {e}")
            await self.session.rollback()
            return False
    
    async def add_refresh_policy(self, config: ContinuousAggregateConfig) -> Optional[int]:
        """
        자동 갱신 정책 추가
        
        Args:
            config: 집계 뷰 설정
            
        Returns:
            Job ID 또는 None
        """
        try:
            view_name = config.get_full_view_name()
            
            # 기존 정책 제거
            existing_job_id = await self._get_refresh_policy_job_id(view_name)
            if existing_job_id:
                await self._remove_refresh_policy(view_name, existing_job_id)
            
            query = text(f"""
                SELECT add_continuous_aggregate_policy(
                    '{view_name}',
                    start_offset => INTERVAL '{config.refresh_policy_start_offset}',
                    end_offset => INTERVAL '{config.refresh_policy_end_offset}',
                    schedule_interval => INTERVAL '{config.refresh_policy_interval}'
                ) AS job_id;
            """)
            
            result = await self.session.execute(query)
            row = result.fetchone()
            
            if row and row.job_id:
                job_id = int(row.job_id)
                self._refresh_jobs[view_name] = job_id
                await self.session.commit()
                
                logger.info(
                    f"Added refresh policy for {view_name} "
                    f"(interval={config.refresh_policy_interval}, job_id={job_id})"
                )
                return job_id
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to add refresh policy for {view_name}: {e}")
            await self.session.rollback()
            return None
    
    async def remove_refresh_policy(self, view_name: str) -> bool:
        """
        자동 갱신 정책 제거
        
        Args:
            view_name: 뷰 이름
            
        Returns:
            성공 여부
        """
        try:
            job_id = await self._get_refresh_policy_job_id(view_name)
            if not job_id:
                logger.warning(f"No refresh policy found for {view_name}")
                return False
            
            return await self._remove_refresh_policy(view_name, job_id)
            
        except Exception as e:
            logger.error(f"Failed to remove refresh policy for {view_name}: {e}")
            return False
    
    async def refresh_continuous_aggregate(
        self, 
        view_name: str, 
        window_start: Optional[datetime] = None,
        window_end: Optional[datetime] = None
    ) -> bool:
        """
        연속 집계 뷰 수동 갱신
        
        Args:
            view_name: 뷰 이름
            window_start: 갱신 시작 시간 (선택적)
            window_end: 갱신 종료 시간 (선택적)
            
        Returns:
            성공 여부
        """
        try:
            if window_start and window_end:
                query = text(f"""
                    CALL refresh_continuous_aggregate(
                        '{view_name}',
                        '{window_start.isoformat()}',
                        '{window_end.isoformat()}'
                    );
                """)
            else:
                query = text(f"CALL refresh_continuous_aggregate('{view_name}', NULL, NULL);")
            
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Refreshed continuous aggregate: {view_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to refresh continuous aggregate {view_name}: {e}")
            await self.session.rollback()
            return False
    
    async def get_continuous_aggregate_stats(self, view_name: str) -> Optional[ContinuousAggregateStats]:
        """
        연속 집계 뷰 통계 조회
        
        Args:
            view_name: 뷰 이름
            
        Returns:
            통계 정보 또는 None
        """
        try:
            _validate_identifier(view_name)
            query = text("""
                SELECT
                    view_name,
                    materialization_hypertable_name,
                    refresh_lag,
                    pg_total_relation_size(format('%I.%I', view_schema, view_name)::regclass) as view_size
                FROM timescaledb_information.continuous_aggregates
                WHERE view_name = :vn;
            """)
            
            result = await self.session.execute(query, {"vn": view_name})
            row = result.fetchone()
            
            if not row:
                return None
            
            # 행 수 조회 (identifier validated above)
            count_query = text(f"SELECT COUNT(*) as cnt FROM {view_name};")
            count_result = await self.session.execute(count_query)
            count_row = count_result.fetchone()
            total_rows = count_row.cnt if count_row else 0
            
            return ContinuousAggregateStats(
                view_name=view_name,
                source_table=row.materialization_hypertable_name or "",
                time_interval="",  # 별도 조회 필요
                total_rows=total_rows,
                materialized_rows=total_rows,
                refresh_lag_seconds=float(row.refresh_lag) if row.refresh_lag else 0.0,
                view_size_bytes=row.view_size or 0
            )
            
        except Exception as e:
            logger.error(f"Failed to get stats for continuous aggregate {view_name}: {e}")
            return None
    
    async def list_continuous_aggregates(self) -> List[Dict[str, Any]]:
        """
        모든 연속 집계 뷰 목록 조회
        
        Returns:
            뷰 정보 목록
        """
        try:
            query = text("""
                SELECT
                    view_name,
                    view_definition,
                    materialization_hypertable_name,
                    refresh_lag
                FROM timescaledb_information.continuous_aggregates
                ORDER BY view_name;
            """)
            
            result = await self.session.execute(query)
            
            views = []
            for row in result.fetchall():
                views.append({
                    "view_name": row.view_name,
                    "view_definition": row.view_definition,
                    "source_table": row.materialization_hypertable_name,
                    "refresh_lag_seconds": float(row.refresh_lag) if row.refresh_lag else 0.0
                })
            
            return views
            
        except Exception as e:
            logger.error(f"Failed to list continuous aggregates: {e}")
            return []
    
    async def _view_exists(self, view_name: str) -> bool:
        """뷰 존재 확인"""
        try:
            _validate_identifier(view_name)
            query = text("""
                SELECT COUNT(*) as cnt
                FROM timescaledb_information.continuous_aggregates
                WHERE view_name = :vn;
            """)
            
            result = await self.session.execute(query, {"vn": view_name})
            row = result.fetchone()
            
            return row.cnt > 0 if row else False
            
        except Exception as e:
            logger.error(f"Failed to check if view {view_name} exists: {e}")
            return False
    
    async def _get_refresh_policy_job_id(self, view_name: str) -> Optional[int]:
        """갱신 정책 Job ID 조회"""
        try:
            _validate_identifier(view_name)
            query = text("""
                SELECT job_id
                FROM timescaledb_information.jobs
                WHERE hypertable_name = :vn
                  AND proc_name = 'policy_refresh_continuous_aggregate';
            """)
            
            result = await self.session.execute(query, {"vn": view_name})
            row = result.fetchone()
            
            return int(row.job_id) if row else None
            
        except Exception as e:
            logger.error(f"Failed to get refresh policy job ID for {view_name}: {e}")
            return None
    
    async def _remove_refresh_policy(self, view_name: str, job_id: int) -> bool:
        """갱신 정책 제거 (내부용)"""
        try:
            query = text(f"SELECT remove_continuous_aggregate_policy('{view_name}');")
            await self.session.execute(query)
            await self.session.commit()
            
            if view_name in self._refresh_jobs:
                del self._refresh_jobs[view_name]
            
            logger.info(f"Removed refresh policy for {view_name} (job_id={job_id})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to remove refresh policy (job_id={job_id}): {e}")
            await self.session.rollback()
            return False


def create_continuous_aggregate_manager(session: AsyncSession) -> ContinuousAggregateManager:
    """연속 집계 뷰 관리자 팩토리 함수"""
    return ContinuousAggregateManager(session)


def create_ohlcv_aggregate_columns() -> List[AggregateColumn]:
    """OHLCV 집계 컬럼 생성 (주가 데이터용)"""
    return [
        AggregateColumn("open", "price", "first"),
        AggregateColumn("high", "price", "max"),
        AggregateColumn("low", "price", "min"),
        AggregateColumn("close", "price", "last"),
        AggregateColumn("volume", "volume", "sum"),
        AggregateColumn("trade_count", "*", "count"),
    ]


# 사전 정의된 집계 뷰 설정
PREDEFINED_AGGREGATE_CONFIGS = {
    "stock_prices_5m": ContinuousAggregateConfig(
        view_name="stock_prices_5m",
        source_table="stock_prices",
        time_column="time",
        interval=TimeInterval.FIVE_MINUTES,
        group_by_columns=["symbol"],
        aggregate_columns=create_ohlcv_aggregate_columns(),
        refresh_policy_interval="5 minutes",
        refresh_policy_start_offset="15 minutes",
        refresh_policy_end_offset="1 minute"
    ),
    "stock_prices_15m": ContinuousAggregateConfig(
        view_name="stock_prices_15m",
        source_table="stock_prices",
        time_column="time",
        interval=TimeInterval.FIFTEEN_MINUTES,
        group_by_columns=["symbol"],
        aggregate_columns=create_ohlcv_aggregate_columns(),
        refresh_policy_interval="15 minutes",
        refresh_policy_start_offset="30 minutes",
        refresh_policy_end_offset="1 minute"
    ),
    "stock_prices_1h": ContinuousAggregateConfig(
        view_name="stock_prices_1h",
        source_table="stock_prices",
        time_column="time",
        interval=TimeInterval.ONE_HOUR,
        group_by_columns=["symbol"],
        aggregate_columns=create_ohlcv_aggregate_columns(),
        refresh_policy_interval="1 hour",
        refresh_policy_start_offset="2 hours",
        refresh_policy_end_offset="5 minutes"
    ),
    "stock_prices_1d": ContinuousAggregateConfig(
        view_name="stock_prices_1d",
        source_table="stock_prices",
        time_column="time",
        interval=TimeInterval.ONE_DAY,
        group_by_columns=["symbol"],
        aggregate_columns=create_ohlcv_aggregate_columns(),
        refresh_policy_interval="1 day",
        refresh_policy_start_offset="2 days",
        refresh_policy_end_offset="1 hour"
    ),
}
