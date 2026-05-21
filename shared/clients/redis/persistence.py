"""
Redis Persistence Manager
RDB snapshot and AOF (Append-Only File) configuration management
"""

from enum import Enum
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from redis.asyncio import Redis
from shared.core.logger import get_logger

logger = get_logger(__name__)


class PersistenceStrategy(str, Enum):
    """Redis persistence strategy"""
    
    # No persistence
    NONE = "none"
    
    # RDB only
    RDB_ONLY = "rdb"
    
    # AOF only
    AOF_ONLY = "aof"
    
    # Both RDB and AOF
    BOTH = "both"


class RDBSavePolicy(str, Enum):
    """RDB snapshot save policy"""
    
    # Aggressive (frequent snapshots)
    AGGRESSIVE = "aggressive"  # save after 60s if 10000 changes
    
    # Balanced
    BALANCED = "balanced"  # save after 300s if 100 changes, 60s if 10000
    
    # Conservative (infrequent snapshots)
    CONSERVATIVE = "conservative"  # save after 900s if 1 change
    
    # Custom
    CUSTOM = "custom"


class AOFSyncPolicy(str, Enum):
    """AOF fsync() policy"""
    
    # Sync after every write (slowest, safest)
    ALWAYS = "always"
    
    # Sync every second (good balance)
    EVERYSEC = "everysec"
    
    # Let OS decide when to sync (fastest, least safe)
    NO = "no"


@dataclass
class RDBConfig:
    """RDB snapshot configuration"""
    
    # Save policy
    policy: RDBSavePolicy = RDBSavePolicy.BALANCED
    
    # Custom save rules (seconds, changes)
    # Format: [(seconds, changes), ...]
    # Example: [(900, 1), (300, 10), (60, 10000)]
    custom_rules: list[tuple[int, int]] = field(default_factory=list)
    
    # RDB filename
    filename: str = "dump.rdb"
    
    # Enable RDB compression
    compression: bool = True
    
    # RDB checksum
    checksum: bool = True
    
    def to_redis_config(self) -> Dict[str, Any]:
        """Convert to Redis CONFIG SET commands"""
        config = {
            "dbfilename": self.filename,
            "rdbcompression": "yes" if self.compression else "no",
            "rdbchecksum": "yes" if self.checksum else "no",
        }
        
        return config
    
    def get_save_rules(self) -> list[tuple[int, int]]:
        """Get save rules based on policy"""
        if self.policy == RDBSavePolicy.CUSTOM:
            return self.custom_rules
        
        policy_rules = {
            RDBSavePolicy.AGGRESSIVE: [(60, 10000)],
            RDBSavePolicy.BALANCED: [(900, 1), (300, 10), (60, 10000)],
            RDBSavePolicy.CONSERVATIVE: [(900, 1)],
        }
        
        return policy_rules.get(self.policy, [])


@dataclass
class AOFConfig:
    """AOF (Append-Only File) configuration"""
    
    # AOF filename
    filename: str = "appendonly.aof"
    
    # fsync() policy
    sync_policy: AOFSyncPolicy = AOFSyncPolicy.EVERYSEC
    
    # Enable AOF rewrite (automatic compaction)
    auto_rewrite: bool = True
    
    # Minimum percentage growth to trigger rewrite
    auto_rewrite_percentage: int = 100
    
    # Minimum AOF size to trigger rewrite (in MB)
    auto_rewrite_min_size: int = 64
    
    # No fsync during rewrite (faster rewrite)
    no_appendfsync_on_rewrite: bool = False
    
    def to_redis_config(self) -> Dict[str, Any]:
        """Convert to Redis CONFIG SET commands"""
        config = {
            "appendfilename": self.filename,
            "appendfsync": self.sync_policy.value,
            "auto-aof-rewrite-percentage": str(self.auto_rewrite_percentage),
            "auto-aof-rewrite-min-size": f"{self.auto_rewrite_min_size}mb",
            "no-appendfsync-on-rewrite": "yes" if self.no_appendfsync_on_rewrite else "no",
        }
        
        return config


@dataclass
class PersistenceInfo:
    """Current persistence status"""
    
    # Strategy
    strategy: PersistenceStrategy
    
    # RDB info
    rdb_enabled: bool = False
    rdb_last_save_time: Optional[datetime] = None
    rdb_changes_since_last_save: int = 0
    rdb_last_bgsave_status: Optional[str] = None
    rdb_bgsave_in_progress: bool = False
    
    # AOF info
    aof_enabled: bool = False
    aof_current_size: int = 0
    aof_base_size: int = 0
    aof_pending_rewrite: bool = False
    aof_rewrite_in_progress: bool = False
    aof_last_rewrite_status: Optional[str] = None
    
    # Last save status
    last_save_status: str = "unknown"


class RedisPersistenceManager:
    """Redis persistence (RDB/AOF) manager"""
    
    def __init__(self, redis_client: Redis):
        self.redis = redis_client
        self._strategy = PersistenceStrategy.NONE
        self._rdb_config: Optional[RDBConfig] = None
        self._aof_config: Optional[AOFConfig] = None
    
    async def configure(
        self,
        strategy: PersistenceStrategy,
        rdb_config: Optional[RDBConfig] = None,
        aof_config: Optional[AOFConfig] = None,
    ) -> bool:
        """
        Configure persistence strategy
        
        Args:
            strategy: Persistence strategy
            rdb_config: RDB configuration (required if strategy includes RDB)
            aof_config: AOF configuration (required if strategy includes AOF)
            
        Returns:
            True if configured successfully
        """
        try:
            self._strategy = strategy
            
            if strategy == PersistenceStrategy.NONE:
                # Disable both
                await self._disable_rdb()
                await self._disable_aof()
                logger.info("Persistence disabled")
                return True
            
            if strategy in [PersistenceStrategy.RDB_ONLY, PersistenceStrategy.BOTH]:
                if not rdb_config:
                    rdb_config = RDBConfig()
                self._rdb_config = rdb_config
                await self._configure_rdb(rdb_config)
            else:
                await self._disable_rdb()
            
            if strategy in [PersistenceStrategy.AOF_ONLY, PersistenceStrategy.BOTH]:
                if not aof_config:
                    aof_config = AOFConfig()
                self._aof_config = aof_config
                await self._configure_aof(aof_config)
            else:
                await self._disable_aof()
            
            logger.info(f"Persistence configured: {strategy.value}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to configure persistence: {e}")
            return False
    
    async def _configure_rdb(self, config: RDBConfig) -> None:
        """Configure RDB persistence"""
        # Set RDB config
        for key, value in config.to_redis_config().items():
            await self.redis.config_set(key, value)
        
        # Clear existing save rules
        await self.redis.config_set("save", "")
        
        # Set save rules
        for seconds, changes in config.get_save_rules():
            await self.redis.execute_command("CONFIG", "SET", "save", f"{seconds} {changes}")
        
        logger.info(f"RDB configured with {len(config.get_save_rules())} save rules")
    
    async def _disable_rdb(self) -> None:
        """Disable RDB persistence"""
        await self.redis.config_set("save", "")
        logger.info("RDB disabled")
    
    async def _configure_aof(self, config: AOFConfig) -> None:
        """Configure AOF persistence"""
        # Enable AOF
        await self.redis.config_set("appendonly", "yes")
        
        # Set AOF config
        for key, value in config.to_redis_config().items():
            await self.redis.config_set(key, value)
        
        logger.info(f"AOF configured with {config.sync_policy.value} sync policy")
    
    async def _disable_aof(self) -> None:
        """Disable AOF persistence"""
        await self.redis.config_set("appendonly", "no")
        logger.info("AOF disabled")
    
    async def save_snapshot(self, background: bool = True) -> bool:
        """
        Manually trigger RDB snapshot
        
        Args:
            background: If True, use BGSAVE (non-blocking), else SAVE (blocking)
            
        Returns:
            True if snapshot started successfully
        """
        try:
            if background:
                await self.redis.bgsave()
                logger.info("Background snapshot (BGSAVE) started")
            else:
                await self.redis.save()
                logger.info("Synchronous snapshot (SAVE) completed")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to save snapshot: {e}")
            return False
    
    async def rewrite_aof(self, background: bool = True) -> bool:
        """
        Manually trigger AOF rewrite
        
        Args:
            background: If True, use BGREWRITEAOF (non-blocking)
            
        Returns:
            True if rewrite started successfully
        """
        try:
            if background:
                await self.redis.bgrewriteaof()
                logger.info("Background AOF rewrite (BGREWRITEAOF) started")
            else:
                # No synchronous AOF rewrite in Redis
                await self.redis.bgrewriteaof()
                logger.info("Background AOF rewrite started")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to rewrite AOF: {e}")
            return False
    
    async def get_persistence_info(self) -> PersistenceInfo:
        """
        Get current persistence status
        
        Returns:
            Current persistence information
        """
        try:
            # Get INFO persistence
            info = await self.redis.info("persistence")
            
            # Parse RDB info
            rdb_enabled = info.get("rdb_last_save_time", 0) > 0
            rdb_last_save_time = None
            if info.get("rdb_last_save_time"):
                rdb_last_save_time = datetime.fromtimestamp(info["rdb_last_save_time"])
            
            # Parse AOF info
            aof_enabled = info.get("aof_enabled", 0) == 1
            
            persistence_info = PersistenceInfo(
                strategy=self._strategy,
                rdb_enabled=rdb_enabled,
                rdb_last_save_time=rdb_last_save_time,
                rdb_changes_since_last_save=info.get("rdb_changes_since_last_save", 0),
                rdb_last_bgsave_status=info.get("rdb_last_bgsave_status", "unknown"),
                rdb_bgsave_in_progress=info.get("rdb_bgsave_in_progress", 0) == 1,
                aof_enabled=aof_enabled,
                aof_current_size=info.get("aof_current_size", 0),
                aof_base_size=info.get("aof_base_size", 0),
                aof_pending_rewrite=info.get("aof_pending_rewrite", 0) == 1,
                aof_rewrite_in_progress=info.get("aof_rewrite_in_progress", 0) == 1,
                aof_last_rewrite_status=info.get("aof_last_rewrite_status", "unknown"),
                last_save_status="ok" if info.get("rdb_last_bgsave_status") == "ok" else "error",
            )
            
            return persistence_info
            
        except Exception as e:
            logger.error(f"Failed to get persistence info: {e}")
            return PersistenceInfo(strategy=PersistenceStrategy.NONE)
    
    async def get_last_save_time(self) -> Optional[datetime]:
        """
        Get last RDB save time
        
        Returns:
            Last save timestamp
        """
        try:
            timestamp = await self.redis.lastsave()
            return datetime.fromtimestamp(timestamp)
        except Exception as e:
            logger.error(f"Failed to get last save time: {e}")
            return None
    
    async def backup_rdb(self, backup_dir: Path) -> Optional[Path]:
        """
        Backup current RDB file
        
        Args:
            backup_dir: Backup directory
            
        Returns:
            Path to backup file
        """
        try:
            # Trigger snapshot
            await self.save_snapshot(background=False)
            
            # Get RDB directory
            config = await self.redis.config_get("dir")
            rdb_dir = Path(config.get("dir", "/data"))
            
            # Get RDB filename
            config = await self.redis.config_get("dbfilename")
            rdb_filename = config.get("dbfilename", "dump.rdb")
            
            rdb_path = rdb_dir / rdb_filename
            
            # Create backup filename with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = f"dump_{timestamp}.rdb"
            backup_path = backup_dir / backup_filename
            
            # Copy file (requires file system access)
            # Note: This assumes the Python process has access to Redis data directory
            if rdb_path.exists():
                import shutil
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(rdb_path, backup_path)
                logger.info(f"RDB backed up to: {backup_path}")
                return backup_path
            else:
                logger.warning(f"RDB file not found: {rdb_path}")
                return None
            
        except Exception as e:
            logger.error(f"Failed to backup RDB: {e}")
            return None
    
    async def restore_rdb(self, backup_path: Path) -> bool:
        """
        Restore RDB from backup
        
        Args:
            backup_path: Path to backup RDB file
            
        Returns:
            True if restored successfully
        """
        try:
            # Get RDB directory
            config = await self.redis.config_get("dir")
            rdb_dir = Path(config.get("dir", "/data"))
            
            # Get RDB filename
            config = await self.redis.config_get("dbfilename")
            rdb_filename = config.get("dbfilename", "dump.rdb")
            
            rdb_path = rdb_dir / rdb_filename
            
            # Stop Redis to restore (requires admin access)
            # Note: This is a simplified approach
            # In production, you should stop Redis service properly
            
            # Copy backup to RDB location
            if backup_path.exists():
                import shutil
                shutil.copy2(backup_path, rdb_path)
                logger.info(f"RDB restored from: {backup_path}")
                
                # Restart Redis to load data
                # Note: This requires Redis restart mechanism
                logger.warning("Redis needs to be restarted to load restored data")
                
                return True
            else:
                logger.error(f"Backup file not found: {backup_path}")
                return False
            
        except Exception as e:
            logger.error(f"Failed to restore RDB: {e}")
            return False


# ========================================
# Predefined Configurations
# ========================================

class PredefinedPersistenceConfigs:
    """Predefined persistence configurations for common scenarios"""
    
    # Development: No persistence (fast, no durability)
    DEVELOPMENT = (
        PersistenceStrategy.NONE,
        None,
        None,
    )
    
    # Testing: Minimal persistence (RDB only, conservative)
    TESTING = (
        PersistenceStrategy.RDB_ONLY,
        RDBConfig(policy=RDBSavePolicy.CONSERVATIVE),
        None,
    )
    
    # Production (Balanced): Both RDB and AOF with good balance
    PRODUCTION_BALANCED = (
        PersistenceStrategy.BOTH,
        RDBConfig(policy=RDBSavePolicy.BALANCED),
        AOFConfig(sync_policy=AOFSyncPolicy.EVERYSEC),
    )
    
    # Production (High Performance): AOF only with OS sync
    PRODUCTION_HIGH_PERFORMANCE = (
        PersistenceStrategy.AOF_ONLY,
        None,
        AOFConfig(sync_policy=AOFSyncPolicy.NO),
    )
    
    # Production (High Durability): Both with always sync
    PRODUCTION_HIGH_DURABILITY = (
        PersistenceStrategy.BOTH,
        RDBConfig(policy=RDBSavePolicy.AGGRESSIVE),
        AOFConfig(sync_policy=AOFSyncPolicy.ALWAYS),
    )
    
    # Cache: RDB only with conservative save
    CACHE = (
        PersistenceStrategy.RDB_ONLY,
        RDBConfig(policy=RDBSavePolicy.CONSERVATIVE, compression=True),
        None,
    )


def create_persistence_manager(redis_client: Redis) -> RedisPersistenceManager:
    """
    Factory function to create persistence manager
    
    Args:
        redis_client: Redis async client
        
    Returns:
        RedisPersistenceManager instance
    """
    return RedisPersistenceManager(redis_client)
