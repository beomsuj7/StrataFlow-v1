"""
Database Partitioning Strategy

이 모듈은 PostgreSQL/TimescaleDB의 테이블 파티셔닝 전략을 관리합니다.
대용량 데이터를 효율적으로 분할하여 쿼리 성능을 향상시키고
유지보수를 용이하게 합니다.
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


class PartitionType(Enum):
    """파티션 타입"""
    RANGE = "range"  # 범위 기반 (날짜, 숫자)
    LIST = "list"  # 리스트 기반 (종목코드, 거래소)
    HASH = "hash"  # 해시 기반 (균등 분산)


class PartitionStrategy(Enum):
    """파티션 전략"""
    BY_DATE_DAILY = "daily"  # 일별
    BY_DATE_WEEKLY = "weekly"  # 주별
    BY_DATE_MONTHLY = "monthly"  # 월별
    BY_DATE_QUARTERLY = "quarterly"  # 분기별
    BY_DATE_YEARLY = "yearly"  # 연별
    BY_SYMBOL = "symbol"  # 종목코드별
    BY_EXCHANGE = "exchange"  # 거래소별
    BY_HASH = "hash"  # 해시 분산


@dataclass
class PartitionConfig:
    """파티션 설정"""
    table_name: str
    partition_type: PartitionType
    partition_strategy: PartitionStrategy
    partition_column: str
    partitions_to_create: int = 10  # 생성할 파티션 수
    auto_create_partitions: bool = True
    retention_period: Optional[int] = None  # days (자동 삭제)
    
    def get_partition_suffix(self, value: Any) -> str:
        """파티션 접미사 생성"""
        if self.partition_strategy in [
            PartitionStrategy.BY_DATE_DAILY,
            PartitionStrategy.BY_DATE_WEEKLY,
            PartitionStrategy.BY_DATE_MONTHLY,
            PartitionStrategy.BY_DATE_QUARTERLY,
            PartitionStrategy.BY_DATE_YEARLY
        ]:
            if isinstance(value, datetime):
                if self.partition_strategy == PartitionStrategy.BY_DATE_DAILY:
                    return value.strftime("%Y%m%d")
                elif self.partition_strategy == PartitionStrategy.BY_DATE_WEEKLY:
                    return value.strftime("%Y_w%U")
                elif self.partition_strategy == PartitionStrategy.BY_DATE_MONTHLY:
                    return value.strftime("%Y%m")
                elif self.partition_strategy == PartitionStrategy.BY_DATE_QUARTERLY:
                    quarter = (value.month - 1) // 3 + 1
                    return f"{value.year}_q{quarter}"
                elif self.partition_strategy == PartitionStrategy.BY_DATE_YEARLY:
                    return value.strftime("%Y")
        elif self.partition_strategy == PartitionStrategy.BY_SYMBOL:
            return str(value).lower()
        elif self.partition_strategy == PartitionStrategy.BY_EXCHANGE:
            return str(value).lower()
        elif self.partition_strategy == PartitionStrategy.BY_HASH:
            return f"h{hash(value) % self.partitions_to_create}"
        
        return str(value)


@dataclass
class PartitionInfo:
    """파티션 정보"""
    partition_name: str
    parent_table: str
    partition_type: str
    partition_key: str
    partition_value_from: Optional[str] = None
    partition_value_to: Optional[str] = None
    row_count: int = 0
    size_bytes: int = 0
    
    def get_size_mb(self) -> float:
        """파티션 크기 (MB)"""
        return self.size_bytes / (1024 * 1024)
    
    def get_size_gb(self) -> float:
        """파티션 크기 (GB)"""
        return self.size_bytes / (1024 * 1024 * 1024)


@dataclass
class PartitionStats:
    """파티션 통계"""
    table_name: str
    total_partitions: int
    total_rows: int
    total_size_bytes: int
    largest_partition: Optional[str] = None
    smallest_partition: Optional[str] = None
    oldest_partition_date: Optional[datetime] = None
    newest_partition_date: Optional[datetime] = None
    
    def get_total_size_gb(self) -> float:
        """전체 크기 (GB)"""
        return self.total_size_bytes / (1024 * 1024 * 1024)
    
    def get_avg_partition_size_mb(self) -> float:
        """평균 파티션 크기 (MB)"""
        if self.total_partitions == 0:
            return 0.0
        return (self.total_size_bytes / self.total_partitions) / (1024 * 1024)


class PartitionManager:
    """데이터베이스 파티션 관리자"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
        self._partition_configs: Dict[str, PartitionConfig] = {}
        
    async def create_partitioned_table(
        self,
        config: PartitionConfig,
        table_definition: str
    ) -> bool:
        """
        파티션 테이블 생성
        
        Args:
            config: 파티션 설정
            table_definition: 테이블 생성 SQL (CREATE TABLE ... 부분)
            
        Returns:
            성공 여부
        """
        try:
            # 1. 파티션 타입에 따른 CREATE TABLE
            partition_by_clause = self._get_partition_by_clause(config)
            _safe_id(config.table_name)

            # Validate table_definition starts with CREATE TABLE <safe_name>
            import re as _re
            _td_pattern = _re.compile(
                r'^CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[a-zA-Z_][a-zA-Z0-9_]*\s*\(',
                _re.IGNORECASE,
            )
            if not _td_pattern.match(table_definition.strip()):
                raise ValueError("table_definition must be a valid CREATE TABLE statement")
            
            query = text(f"""
                {table_definition}
                PARTITION BY {partition_by_clause};
            """)
            
            await self.session.execute(query)
            await self.session.commit()
            
            self._partition_configs[config.table_name] = config
            
            logger.info(
                f"Created partitioned table {config.table_name} "
                f"(type={config.partition_type.value}, strategy={config.partition_strategy.value})"
            )
            
            # 2. 초기 파티션 생성
            if config.auto_create_partitions:
                await self._create_initial_partitions(config)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to create partitioned table {config.table_name}: {e}")
            await self.session.rollback()
            return False
    
    async def create_partition(
        self,
        parent_table: str,
        partition_name: str,
        partition_values: Dict[str, Any]
    ) -> bool:
        """
        개별 파티션 생성
        
        Args:
            parent_table: 부모 테이블 이름
            partition_name: 파티션 이름
            partition_values: 파티션 값 범위 (from_value, to_value)
            
        Returns:
            성공 여부
        """
        try:
            config = self._partition_configs.get(parent_table)
            if not config:
                logger.error(f"No partition config found for {parent_table}")
                return False
            
            if config.partition_type == PartitionType.RANGE:
                safe_part = _safe_id(partition_name)
                safe_parent = _safe_id(parent_table)
                query = text(f"""
                    CREATE TABLE {safe_part}
                    PARTITION OF {safe_parent}
                    FOR VALUES FROM (:from_val)
                    TO (:to_val);
                """).bindparams(
                    from_val=str(partition_values['from_value']),
                    to_val=str(partition_values['to_value'])
                )
            elif config.partition_type == PartitionType.LIST:
                safe_part = _safe_id(partition_name)
                safe_parent = _safe_id(parent_table)
                values_list = partition_values.get('values', [])
                # Build parameterized placeholders for LIST partition values
                param_names = [f"lv_{i}" for i in range(len(values_list))]
                values_str = ', '.join(f":{p}" for p in param_names)
                params = {p: str(v) for p, v in zip(param_names, values_list)}
                query = text(f"""
                    CREATE TABLE {safe_part}
                    PARTITION OF {safe_parent}
                    FOR VALUES IN ({values_str});
                """).bindparams(**params)
            elif config.partition_type == PartitionType.HASH:
                safe_part = _safe_id(partition_name)
                safe_parent = _safe_id(parent_table)
                modulus = int(partition_values.get('modulus', 10))
                remainder = int(partition_values.get('remainder', 0))
                query = text(f"""
                    CREATE TABLE {safe_part}
                    PARTITION OF {safe_parent}
                    FOR VALUES WITH (MODULUS {modulus}, REMAINDER {remainder});
                """)
            else:
                logger.error(f"Unsupported partition type: {config.partition_type}")
                return False
            
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Created partition {partition_name} for {parent_table}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to create partition {partition_name}: {e}")
            await self.session.rollback()
            return False
    
    async def drop_partition(self, partition_name: str, cascade: bool = False) -> bool:
        """
        파티션 삭제
        
        Args:
            partition_name: 파티션 이름
            cascade: CASCADE 옵션
            
        Returns:
            성공 여부
        """
        try:
            cascade_clause = "CASCADE" if cascade else ""
            safe_part = _safe_id(partition_name)
            query = text(f"DROP TABLE {safe_part} {cascade_clause};")
            
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Dropped partition {partition_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to drop partition {partition_name}: {e}")
            await self.session.rollback()
            return False
    
    async def list_partitions(self, parent_table: str) -> List[PartitionInfo]:
        """
        파티션 목록 조회
        
        Args:
            parent_table: 부모 테이블 이름
            
        Returns:
            파티션 정보 목록
        """
        try:
            safe_parent = _safe_id(parent_table)
            query = text("""
                SELECT
                    c.relname AS partition_name,
                    pg_get_expr(c.relpartbound, c.oid) AS partition_expr,
                    pg_total_relation_size(c.oid) AS size_bytes
                FROM pg_class c
                JOIN pg_inherits i ON i.inhrelid = c.oid
                JOIN pg_class p ON p.oid = i.inhparent
                WHERE p.relname = :parent_name
                ORDER BY c.relname;
            """).bindparams(parent_name=parent_table)
            
            result = await self.session.execute(query)
            
            partitions = []
            for row in result.fetchall():
                partitions.append(PartitionInfo(
                    partition_name=row.partition_name,
                    parent_table=parent_table,
                    partition_type="",  # partition_expr에서 파싱 필요
                    partition_key="",
                    row_count=0,
                    size_bytes=row.size_bytes or 0
                ))
            
            return partitions
            
        except Exception as e:
            logger.error(f"Failed to list partitions for {parent_table}: {e}")
            return []
    
    async def get_partition_stats(self, parent_table: str) -> Optional[PartitionStats]:
        """
        파티션 통계 조회
        
        Args:
            parent_table: 부모 테이블 이름
            
        Returns:
            파티션 통계 또는 None
        """
        try:
            partitions = await self.list_partitions(parent_table)
            
            if not partitions:
                return None
            
            total_rows = sum(p.row_count for p in partitions)
            total_size = sum(p.size_bytes for p in partitions)
            
            largest = max(partitions, key=lambda p: p.size_bytes)
            smallest = min(partitions, key=lambda p: p.size_bytes)
            
            return PartitionStats(
                table_name=parent_table,
                total_partitions=len(partitions),
                total_rows=total_rows,
                total_size_bytes=total_size,
                largest_partition=largest.partition_name,
                smallest_partition=smallest.partition_name
            )
            
        except Exception as e:
            logger.error(f"Failed to get partition stats for {parent_table}: {e}")
            return None
    
    async def optimize_partition(self, partition_name: str) -> bool:
        """
        파티션 최적화 (VACUUM ANALYZE)
        
        Args:
            partition_name: 파티션 이름
            
        Returns:
            성공 여부
        """
        try:
            safe_part = _safe_id(partition_name)
            query = text(f"VACUUM ANALYZE {safe_part};")
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Optimized partition {partition_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to optimize partition {partition_name}: {e}")
            await self.session.rollback()
            return False
    
    async def attach_partition(
        self,
        parent_table: str,
        partition_table: str,
        partition_values: Dict[str, Any]
    ) -> bool:
        """
        기존 테이블을 파티션으로 연결
        
        Args:
            parent_table: 부모 테이블
            partition_table: 연결할 테이블
            partition_values: 파티션 값 범위
            
        Returns:
            성공 여부
        """
        try:
            config = self._partition_configs.get(parent_table)
            if not config:
                logger.error(f"No partition config found for {parent_table}")
                return False
            
            if config.partition_type == PartitionType.RANGE:
                safe_parent = _safe_id(parent_table)
                safe_part_table = _safe_id(partition_table)
                query = text(f"""
                    ALTER TABLE {safe_parent}
                    ATTACH PARTITION {safe_part_table}
                    FOR VALUES FROM (:from_val)
                    TO (:to_val);
                """).bindparams(
                    from_val=str(partition_values['from_value']),
                    to_val=str(partition_values['to_value'])
                )
            elif config.partition_type == PartitionType.LIST:
                safe_parent = _safe_id(parent_table)
                safe_part_table = _safe_id(partition_table)
                values_list = partition_values.get('values', [])
                for v in values_list:
                    _safe_id(str(v))
                values_str = ', '.join(f"'{v}'" for v in values_list)
                query = text(f"""
                    ALTER TABLE {safe_parent}
                    ATTACH PARTITION {safe_part_table}
                    FOR VALUES IN ({values_str});
                """)
            else:
                logger.error(f"ATTACH not supported for {config.partition_type}")
                return False
            
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Attached partition {partition_table} to {parent_table}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to attach partition {partition_table}: {e}")
            await self.session.rollback()
            return False
    
    async def detach_partition(self, parent_table: str, partition_name: str) -> bool:
        """
        파티션 연결 해제
        
        Args:
            parent_table: 부모 테이블
            partition_name: 파티션 이름
            
        Returns:
            성공 여부
        """
        try:
            safe_parent = _safe_id(parent_table)
            safe_part = _safe_id(partition_name)
            query = text(f"ALTER TABLE {safe_parent} DETACH PARTITION {safe_part};")
            await self.session.execute(query)
            await self.session.commit()
            
            logger.info(f"Detached partition {partition_name} from {parent_table}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to detach partition {partition_name}: {e}")
            await self.session.rollback()
            return False
    
    def _get_partition_by_clause(self, config: PartitionConfig) -> str:
        """PARTITION BY 절 생성"""
        safe_col = _safe_id(config.partition_column)
        if config.partition_type == PartitionType.RANGE:
            return f"RANGE ({safe_col})"
        elif config.partition_type == PartitionType.LIST:
            return f"LIST ({safe_col})"
        elif config.partition_type == PartitionType.HASH:
            return f"HASH ({safe_col})"
        else:
            raise ValueError(f"Unsupported partition type: {config.partition_type}")
    
    async def _create_initial_partitions(self, config: PartitionConfig) -> None:
        """초기 파티션 생성"""
        try:
            if config.partition_strategy in [
                PartitionStrategy.BY_DATE_DAILY,
                PartitionStrategy.BY_DATE_WEEKLY,
                PartitionStrategy.BY_DATE_MONTHLY
            ]:
                await self._create_date_partitions(config)
            elif config.partition_strategy == PartitionStrategy.BY_HASH:
                await self._create_hash_partitions(config)
            
        except Exception as e:
            logger.error(f"Failed to create initial partitions for {config.table_name}: {e}")
    
    async def _create_date_partitions(self, config: PartitionConfig) -> None:
        """날짜 기반 파티션 생성"""
        now = _now_kst()
        
        for i in range(config.partitions_to_create):
            if config.partition_strategy == PartitionStrategy.BY_DATE_DAILY:
                start_date = now + timedelta(days=i)
                end_date = start_date + timedelta(days=1)
            elif config.partition_strategy == PartitionStrategy.BY_DATE_WEEKLY:
                start_date = now + timedelta(weeks=i)
                end_date = start_date + timedelta(weeks=1)
            elif config.partition_strategy == PartitionStrategy.BY_DATE_MONTHLY:
                # 월별 계산 (간단 구현)
                start_date = now.replace(day=1) + timedelta(days=30 * i)
                end_date = start_date + timedelta(days=30)
            else:
                continue
            
            partition_suffix = config.get_partition_suffix(start_date)
            partition_name = f"{config.table_name}_{partition_suffix}"
            
            await self.create_partition(
                config.table_name,
                partition_name,
                {
                    'from_value': start_date.strftime('%Y-%m-%d'),
                    'to_value': end_date.strftime('%Y-%m-%d')
                }
            )
    
    async def _create_hash_partitions(self, config: PartitionConfig) -> None:
        """해시 기반 파티션 생성"""
        for i in range(config.partitions_to_create):
            partition_name = f"{config.table_name}_h{i}"
            
            await self.create_partition(
                config.table_name,
                partition_name,
                {
                    'modulus': config.partitions_to_create,
                    'remainder': i
                }
            )


def create_partition_manager(session: AsyncSession) -> PartitionManager:
    """파티션 관리자 팩토리 함수"""
    return PartitionManager(session)
