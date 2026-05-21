"""
Tests for Redis Persistence Manager
"""

import pytest
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch, MagicMock
from redis.asyncio import Redis

from shared.clients.redis.persistence import (
    PersistenceStrategy,
    RDBSavePolicy,
    AOFSyncPolicy,
    RDBConfig,
    AOFConfig,
    PersistenceInfo,
    RedisPersistenceManager,
    PredefinedPersistenceConfigs,
    create_persistence_manager,
)


# ========================================
# Fixtures
# ========================================

@pytest.fixture
def mock_redis():
    """Mock Redis client"""
    redis = AsyncMock(spec=Redis)
    redis.config_set = AsyncMock(return_value=True)
    redis.config_get = AsyncMock(return_value={"dir": "/data", "dbfilename": "dump.rdb"})
    redis.bgsave = AsyncMock(return_value=True)
    redis.save = AsyncMock(return_value=True)
    redis.bgrewriteaof = AsyncMock(return_value=True)
    redis.lastsave = AsyncMock(return_value=1705300000)
    redis.info = AsyncMock(return_value={})
    redis.execute_command = AsyncMock(return_value=True)
    return redis


@pytest.fixture
def persistence_manager(mock_redis):
    """RedisPersistenceManager instance"""
    return RedisPersistenceManager(mock_redis)


# ========================================
# Enum Tests
# ========================================

def test_persistence_strategy_enum():
    """PersistenceStrategy enum values"""
    assert PersistenceStrategy.NONE.value == "none"
    assert PersistenceStrategy.RDB_ONLY.value == "rdb"
    assert PersistenceStrategy.AOF_ONLY.value == "aof"
    assert PersistenceStrategy.BOTH.value == "both"


def test_rdb_save_policy_enum():
    """RDBSavePolicy enum values"""
    assert RDBSavePolicy.AGGRESSIVE.value == "aggressive"
    assert RDBSavePolicy.BALANCED.value == "balanced"
    assert RDBSavePolicy.CONSERVATIVE.value == "conservative"
    assert RDBSavePolicy.CUSTOM.value == "custom"


def test_aof_sync_policy_enum():
    """AOFSyncPolicy enum values"""
    assert AOFSyncPolicy.ALWAYS.value == "always"
    assert AOFSyncPolicy.EVERYSEC.value == "everysec"
    assert AOFSyncPolicy.NO.value == "no"


# ========================================
# RDBConfig Tests
# ========================================

def test_rdb_config_default():
    """RDBConfig default initialization"""
    config = RDBConfig()
    
    assert config.policy == RDBSavePolicy.BALANCED
    assert config.filename == "dump.rdb"
    assert config.compression is True
    assert config.checksum is True


def test_rdb_config_to_redis_config():
    """RDBConfig to Redis config conversion"""
    config = RDBConfig(
        filename="custom.rdb",
        compression=False,
        checksum=True,
    )
    
    redis_config = config.to_redis_config()
    
    assert redis_config["dbfilename"] == "custom.rdb"
    assert redis_config["rdbcompression"] == "no"
    assert redis_config["rdbchecksum"] == "yes"


def test_rdb_config_get_save_rules_aggressive():
    """RDBConfig get save rules - aggressive policy"""
    config = RDBConfig(policy=RDBSavePolicy.AGGRESSIVE)
    
    rules = config.get_save_rules()
    
    assert len(rules) == 1
    assert rules[0] == (60, 10000)


def test_rdb_config_get_save_rules_balanced():
    """RDBConfig get save rules - balanced policy"""
    config = RDBConfig(policy=RDBSavePolicy.BALANCED)
    
    rules = config.get_save_rules()
    
    assert len(rules) == 3
    assert (900, 1) in rules
    assert (300, 10) in rules
    assert (60, 10000) in rules


def test_rdb_config_get_save_rules_conservative():
    """RDBConfig get save rules - conservative policy"""
    config = RDBConfig(policy=RDBSavePolicy.CONSERVATIVE)
    
    rules = config.get_save_rules()
    
    assert len(rules) == 1
    assert rules[0] == (900, 1)


def test_rdb_config_get_save_rules_custom():
    """RDBConfig get save rules - custom policy"""
    custom_rules = [(1800, 1), (600, 100)]
    config = RDBConfig(
        policy=RDBSavePolicy.CUSTOM,
        custom_rules=custom_rules,
    )
    
    rules = config.get_save_rules()
    
    assert rules == custom_rules


# ========================================
# AOFConfig Tests
# ========================================

def test_aof_config_default():
    """AOFConfig default initialization"""
    config = AOFConfig()
    
    assert config.filename == "appendonly.aof"
    assert config.sync_policy == AOFSyncPolicy.EVERYSEC
    assert config.auto_rewrite is True
    assert config.auto_rewrite_percentage == 100
    assert config.auto_rewrite_min_size == 64


def test_aof_config_to_redis_config():
    """AOFConfig to Redis config conversion"""
    config = AOFConfig(
        filename="custom.aof",
        sync_policy=AOFSyncPolicy.ALWAYS,
        auto_rewrite_percentage=150,
        auto_rewrite_min_size=128,
    )
    
    redis_config = config.to_redis_config()
    
    assert redis_config["appendfilename"] == "custom.aof"
    assert redis_config["appendfsync"] == "always"
    assert redis_config["auto-aof-rewrite-percentage"] == "150"
    assert redis_config["auto-aof-rewrite-min-size"] == "128mb"


# ========================================
# PersistenceInfo Tests
# ========================================

def test_persistence_info_initialization():
    """PersistenceInfo initialization"""
    info = PersistenceInfo(
        strategy=PersistenceStrategy.BOTH,
        rdb_enabled=True,
        aof_enabled=True,
    )
    
    assert info.strategy == PersistenceStrategy.BOTH
    assert info.rdb_enabled is True
    assert info.aof_enabled is True


# ========================================
# RedisPersistenceManager Tests
# ========================================

@pytest.mark.asyncio
async def test_persistence_manager_initialization(mock_redis):
    """RedisPersistenceManager initialization"""
    manager = RedisPersistenceManager(mock_redis)
    
    assert manager.redis == mock_redis
    assert manager._strategy == PersistenceStrategy.NONE


@pytest.mark.asyncio
async def test_configure_none_strategy(persistence_manager, mock_redis):
    """Configure with NONE strategy"""
    result = await persistence_manager.configure(PersistenceStrategy.NONE)
    
    assert result is True
    assert persistence_manager._strategy == PersistenceStrategy.NONE


@pytest.mark.asyncio
async def test_configure_rdb_only(persistence_manager, mock_redis):
    """Configure with RDB_ONLY strategy"""
    rdb_config = RDBConfig(policy=RDBSavePolicy.BALANCED)
    
    result = await persistence_manager.configure(
        PersistenceStrategy.RDB_ONLY,
        rdb_config=rdb_config,
    )
    
    assert result is True
    assert persistence_manager._strategy == PersistenceStrategy.RDB_ONLY
    assert mock_redis.config_set.called


@pytest.mark.asyncio
async def test_configure_aof_only(persistence_manager, mock_redis):
    """Configure with AOF_ONLY strategy"""
    aof_config = AOFConfig(sync_policy=AOFSyncPolicy.EVERYSEC)
    
    result = await persistence_manager.configure(
        PersistenceStrategy.AOF_ONLY,
        aof_config=aof_config,
    )
    
    assert result is True
    assert persistence_manager._strategy == PersistenceStrategy.AOF_ONLY


@pytest.mark.asyncio
async def test_configure_both(persistence_manager, mock_redis):
    """Configure with BOTH strategy"""
    rdb_config = RDBConfig(policy=RDBSavePolicy.BALANCED)
    aof_config = AOFConfig(sync_policy=AOFSyncPolicy.EVERYSEC)
    
    result = await persistence_manager.configure(
        PersistenceStrategy.BOTH,
        rdb_config=rdb_config,
        aof_config=aof_config,
    )
    
    assert result is True
    assert persistence_manager._strategy == PersistenceStrategy.BOTH


@pytest.mark.asyncio
async def test_configure_with_defaults(persistence_manager, mock_redis):
    """Configure with default configs"""
    result = await persistence_manager.configure(PersistenceStrategy.BOTH)
    
    assert result is True
    assert persistence_manager._rdb_config is not None
    assert persistence_manager._aof_config is not None


@pytest.mark.asyncio
async def test_save_snapshot_background(persistence_manager, mock_redis):
    """Save snapshot in background (BGSAVE)"""
    result = await persistence_manager.save_snapshot(background=True)
    
    assert result is True
    assert mock_redis.bgsave.called


@pytest.mark.asyncio
async def test_save_snapshot_synchronous(persistence_manager, mock_redis):
    """Save snapshot synchronously (SAVE)"""
    result = await persistence_manager.save_snapshot(background=False)
    
    assert result is True
    assert mock_redis.save.called


@pytest.mark.asyncio
async def test_save_snapshot_exception(persistence_manager, mock_redis):
    """Save snapshot with exception"""
    mock_redis.bgsave.side_effect = Exception("BGSAVE failed")
    
    result = await persistence_manager.save_snapshot()
    
    assert result is False


@pytest.mark.asyncio
async def test_rewrite_aof_background(persistence_manager, mock_redis):
    """Rewrite AOF in background"""
    result = await persistence_manager.rewrite_aof(background=True)
    
    assert result is True
    assert mock_redis.bgrewriteaof.called


@pytest.mark.asyncio
async def test_rewrite_aof_exception(persistence_manager, mock_redis):
    """Rewrite AOF with exception"""
    mock_redis.bgrewriteaof.side_effect = Exception("BGREWRITEAOF failed")
    
    result = await persistence_manager.rewrite_aof()
    
    assert result is False


@pytest.mark.asyncio
async def test_get_persistence_info_rdb_enabled(persistence_manager, mock_redis):
    """Get persistence info with RDB enabled"""
    mock_redis.info.return_value = {
        "rdb_last_save_time": 1705300000,
        "rdb_changes_since_last_save": 100,
        "rdb_last_bgsave_status": "ok",
        "rdb_bgsave_in_progress": 0,
        "aof_enabled": 0,
    }
    
    info = await persistence_manager.get_persistence_info()
    
    assert info.rdb_enabled is True
    assert info.rdb_changes_since_last_save == 100
    assert info.rdb_last_bgsave_status == "ok"


@pytest.mark.asyncio
async def test_get_persistence_info_aof_enabled(persistence_manager, mock_redis):
    """Get persistence info with AOF enabled"""
    mock_redis.info.return_value = {
        "rdb_last_save_time": 0,
        "aof_enabled": 1,
        "aof_current_size": 1024000,
        "aof_base_size": 512000,
        "aof_rewrite_in_progress": 0,
    }
    
    info = await persistence_manager.get_persistence_info()
    
    assert info.aof_enabled is True
    assert info.aof_current_size == 1024000
    assert info.aof_base_size == 512000


@pytest.mark.asyncio
async def test_get_persistence_info_exception(persistence_manager, mock_redis):
    """Get persistence info with exception"""
    mock_redis.info.side_effect = Exception("INFO failed")
    
    info = await persistence_manager.get_persistence_info()
    
    assert info.strategy == PersistenceStrategy.NONE


@pytest.mark.asyncio
async def test_get_last_save_time(persistence_manager, mock_redis):
    """Get last save time"""
    mock_redis.lastsave.return_value = 1705300000
    
    last_save = await persistence_manager.get_last_save_time()
    
    assert last_save is not None
    assert isinstance(last_save, datetime)


@pytest.mark.asyncio
async def test_get_last_save_time_exception(persistence_manager, mock_redis):
    """Get last save time with exception"""
    mock_redis.lastsave.side_effect = Exception("LASTSAVE failed")
    
    last_save = await persistence_manager.get_last_save_time()
    
    assert last_save is None


@pytest.mark.asyncio
async def test_backup_rdb_success(persistence_manager, mock_redis, tmp_path):
    """Backup RDB file successfully"""
    # Mock file existence
    with patch("pathlib.Path.exists", return_value=True):
        with patch("shutil.copy2"):
            backup_path = await persistence_manager.backup_rdb(tmp_path)
            
            assert backup_path is not None
            assert backup_path.parent == tmp_path


@pytest.mark.asyncio
async def test_backup_rdb_file_not_found(persistence_manager, mock_redis, tmp_path):
    """Backup RDB file not found"""
    with patch("pathlib.Path.exists", return_value=False):
        backup_path = await persistence_manager.backup_rdb(tmp_path)
        
        assert backup_path is None


@pytest.mark.asyncio
async def test_restore_rdb_success(persistence_manager, mock_redis, tmp_path):
    """Restore RDB file successfully"""
    backup_file = tmp_path / "backup.rdb"
    backup_file.touch()
    
    with patch("pathlib.Path.exists", return_value=True):
        with patch("shutil.copy2"):
            result = await persistence_manager.restore_rdb(backup_file)
            
            assert result is True


@pytest.mark.asyncio
async def test_restore_rdb_file_not_found(persistence_manager, mock_redis, tmp_path):
    """Restore RDB file not found"""
    backup_file = tmp_path / "nonexistent.rdb"
    
    result = await persistence_manager.restore_rdb(backup_file)
    
    assert result is False


# ========================================
# Predefined Configurations Tests
# ========================================

def test_predefined_configs_development():
    """Predefined configuration - DEVELOPMENT"""
    strategy, rdb_config, aof_config = PredefinedPersistenceConfigs.DEVELOPMENT
    
    assert strategy == PersistenceStrategy.NONE
    assert rdb_config is None
    assert aof_config is None


def test_predefined_configs_testing():
    """Predefined configuration - TESTING"""
    strategy, rdb_config, aof_config = PredefinedPersistenceConfigs.TESTING
    
    assert strategy == PersistenceStrategy.RDB_ONLY
    assert rdb_config.policy == RDBSavePolicy.CONSERVATIVE
    assert aof_config is None


def test_predefined_configs_production_balanced():
    """Predefined configuration - PRODUCTION_BALANCED"""
    strategy, rdb_config, aof_config = PredefinedPersistenceConfigs.PRODUCTION_BALANCED
    
    assert strategy == PersistenceStrategy.BOTH
    assert rdb_config.policy == RDBSavePolicy.BALANCED
    assert aof_config.sync_policy == AOFSyncPolicy.EVERYSEC


def test_predefined_configs_production_high_performance():
    """Predefined configuration - PRODUCTION_HIGH_PERFORMANCE"""
    strategy, rdb_config, aof_config = PredefinedPersistenceConfigs.PRODUCTION_HIGH_PERFORMANCE
    
    assert strategy == PersistenceStrategy.AOF_ONLY
    assert rdb_config is None
    assert aof_config.sync_policy == AOFSyncPolicy.NO


def test_predefined_configs_production_high_durability():
    """Predefined configuration - PRODUCTION_HIGH_DURABILITY"""
    strategy, rdb_config, aof_config = PredefinedPersistenceConfigs.PRODUCTION_HIGH_DURABILITY
    
    assert strategy == PersistenceStrategy.BOTH
    assert rdb_config.policy == RDBSavePolicy.AGGRESSIVE
    assert aof_config.sync_policy == AOFSyncPolicy.ALWAYS


def test_predefined_configs_cache():
    """Predefined configuration - CACHE"""
    strategy, rdb_config, aof_config = PredefinedPersistenceConfigs.CACHE
    
    assert strategy == PersistenceStrategy.RDB_ONLY
    assert rdb_config.policy == RDBSavePolicy.CONSERVATIVE
    assert rdb_config.compression is True
    assert aof_config is None


# ========================================
# Factory Tests
# ========================================

def test_create_persistence_manager(mock_redis):
    """Factory function test"""
    manager = create_persistence_manager(mock_redis)
    
    assert isinstance(manager, RedisPersistenceManager)
    assert manager.redis == mock_redis


# ========================================
# Integration Tests
# ========================================

@pytest.mark.asyncio
async def test_full_configuration_flow(persistence_manager, mock_redis):
    """Full configuration flow"""
    # Configure with BOTH strategy
    rdb_config = RDBConfig(policy=RDBSavePolicy.BALANCED)
    aof_config = AOFConfig(sync_policy=AOFSyncPolicy.EVERYSEC)
    
    result = await persistence_manager.configure(
        PersistenceStrategy.BOTH,
        rdb_config=rdb_config,
        aof_config=aof_config,
    )
    
    assert result is True
    
    # Save snapshot
    result = await persistence_manager.save_snapshot()
    assert result is True
    
    # Rewrite AOF
    result = await persistence_manager.rewrite_aof()
    assert result is True


@pytest.mark.asyncio
async def test_switch_persistence_strategy(persistence_manager, mock_redis):
    """Switch between persistence strategies"""
    # Start with RDB only
    await persistence_manager.configure(
        PersistenceStrategy.RDB_ONLY,
        rdb_config=RDBConfig(),
    )
    
    assert persistence_manager._strategy == PersistenceStrategy.RDB_ONLY
    
    # Switch to AOF only
    await persistence_manager.configure(
        PersistenceStrategy.AOF_ONLY,
        aof_config=AOFConfig(),
    )
    
    assert persistence_manager._strategy == PersistenceStrategy.AOF_ONLY
    
    # Disable persistence
    await persistence_manager.configure(PersistenceStrategy.NONE)
    
    assert persistence_manager._strategy == PersistenceStrategy.NONE


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_configure_with_invalid_strategy(persistence_manager, mock_redis):
    """Configure with exception during setup"""
    mock_redis.config_set.side_effect = Exception("Config failed")
    
    result = await persistence_manager.configure(PersistenceStrategy.RDB_ONLY)
    
    assert result is False


@pytest.mark.asyncio
async def test_custom_rdb_save_rules(persistence_manager, mock_redis):
    """Configure with custom RDB save rules"""
    custom_rules = [(3600, 1), (1800, 10), (900, 100)]
    rdb_config = RDBConfig(
        policy=RDBSavePolicy.CUSTOM,
        custom_rules=custom_rules,
    )
    
    result = await persistence_manager.configure(
        PersistenceStrategy.RDB_ONLY,
        rdb_config=rdb_config,
    )
    
    assert result is True
    assert persistence_manager._rdb_config.get_save_rules() == custom_rules


@pytest.mark.asyncio
async def test_aof_no_appendfsync_on_rewrite(persistence_manager, mock_redis):
    """Configure AOF with no appendfsync on rewrite"""
    aof_config = AOFConfig(
        no_appendfsync_on_rewrite=True,
    )
    
    result = await persistence_manager.configure(
        PersistenceStrategy.AOF_ONLY,
        aof_config=aof_config,
    )
    
    assert result is True
    assert persistence_manager._aof_config.no_appendfsync_on_rewrite is True


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
