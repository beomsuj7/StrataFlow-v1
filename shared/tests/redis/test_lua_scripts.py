"""
Tests for Redis Lua Scripting Manager
"""

import pytest
import time
from unittest.mock import AsyncMock, Mock, MagicMock
from redis.asyncio import Redis

from shared.clients.redis.lua_scripts import (
    LuaScript,
    ScriptResult,
    LuaScriptManager,
    create_lua_script_manager,
)


# ========================================
# Fixtures
# ========================================

@pytest.fixture
def mock_redis():
    """Mock Redis client"""
    redis = AsyncMock(spec=Redis)
    redis.register_script = Mock()
    return redis


@pytest.fixture
def script_manager(mock_redis):
    """LuaScriptManager instance"""
    return LuaScriptManager(mock_redis)


@pytest.fixture
def mock_script():
    """Mock registered script"""
    script = AsyncMock()
    script.return_value = 1
    return script


# ========================================
# LuaScript Enum Tests
# ========================================

def test_lua_script_enum_check_and_set():
    """LuaScript CHECK_AND_SET"""
    assert "CHECK_AND_SET" in LuaScript.__members__
    assert "redis.call('SET', key, new_value)" in LuaScript.CHECK_AND_SET.value


def test_lua_script_enum_increment_with_limit():
    """LuaScript INCREMENT_WITH_LIMIT"""
    assert "INCREMENT_WITH_LIMIT" in LuaScript.__members__
    assert "max_value" in LuaScript.INCREMENT_WITH_LIMIT.value


def test_lua_script_enum_rate_limit():
    """LuaScript RATE_LIMIT_SLIDING_WINDOW"""
    assert "RATE_LIMIT_SLIDING_WINDOW" in LuaScript.__members__
    assert "ZREMRANGEBYSCORE" in LuaScript.RATE_LIMIT_SLIDING_WINDOW.value


def test_lua_script_enum_all_scripts():
    """All predefined Lua scripts"""
    expected_scripts = [
        "CHECK_AND_SET",
        "INCREMENT_WITH_LIMIT",
        "DECREMENT_WITH_LIMIT",
        "GET_AND_DELETE",
        "SET_IF_NOT_EXISTS_WITH_TTL",
        "LIST_PUSH_WITH_LIMIT",
        "ZADD_WITH_LIMIT",
        "RATE_LIMIT_SLIDING_WINDOW",
        "HASH_INCR_WITH_LIMIT",
        "MULTI_KEY_INCREMENT",
        "DELETE_IF_EQUALS",
        "SWAP_VALUES",
        "BULK_GET_PATTERN",
        "CLEANUP_EXPIRED_KEYS",
    ]
    
    for script_name in expected_scripts:
        assert script_name in LuaScript.__members__


# ========================================
# ScriptResult Tests
# ========================================

def test_script_result_success():
    """ScriptResult success case"""
    result = ScriptResult(success=True, value=42)
    
    assert result.success is True
    assert result.value == 42
    assert result.error is None


def test_script_result_failure():
    """ScriptResult failure case"""
    result = ScriptResult(success=False, value=None, error="Script failed")
    
    assert result.success is False
    assert result.value is None
    assert result.error == "Script failed"


# ========================================
# LuaScriptManager Tests
# ========================================

@pytest.mark.asyncio
async def test_script_manager_initialization(mock_redis):
    """LuaScriptManager initialization"""
    manager = LuaScriptManager(mock_redis)
    
    assert manager.redis == mock_redis
    assert manager._script_cache == {}
    assert manager._loaded_scripts == {}


@pytest.mark.asyncio
async def test_register_script_success(script_manager, mock_redis, mock_script):
    """Register script successfully"""
    mock_redis.register_script.return_value = mock_script
    
    result = await script_manager.register_script(
        "TEST_SCRIPT",
        "return 1",
    )
    
    assert result is True
    assert "TEST_SCRIPT" in script_manager._script_cache
    assert "TEST_SCRIPT" in script_manager._loaded_scripts


@pytest.mark.asyncio
async def test_register_script_exception(script_manager, mock_redis):
    """Register script with exception"""
    mock_redis.register_script.side_effect = Exception("Registration failed")
    
    result = await script_manager.register_script("TEST", "return 1")
    
    assert result is False


@pytest.mark.asyncio
async def test_register_predefined_scripts(script_manager, mock_redis, mock_script):
    """Register all predefined scripts"""
    mock_redis.register_script.return_value = mock_script
    
    results = await script_manager.register_predefined_scripts()
    
    assert len(results) == len(LuaScript)
    assert all(results.values())


@pytest.mark.asyncio
async def test_execute_script_success(script_manager, mock_script):
    """Execute script successfully"""
    script_manager._loaded_scripts["TEST"] = mock_script
    mock_script.return_value = 42
    
    result = await script_manager.execute_script(
        "TEST",
        keys=["key1"],
        args=["arg1"],
    )
    
    assert result.success is True
    assert result.value == 42


@pytest.mark.asyncio
async def test_execute_script_not_found(script_manager):
    """Execute non-existent script"""
    result = await script_manager.execute_script("NONEXISTENT")
    
    assert result.success is False
    assert "not found" in result.error


@pytest.mark.asyncio
async def test_execute_script_exception(script_manager, mock_script):
    """Execute script with exception"""
    script_manager._loaded_scripts["TEST"] = mock_script
    mock_script.side_effect = Exception("Execution failed")
    
    result = await script_manager.execute_script("TEST")
    
    assert result.success is False
    assert result.error is not None


@pytest.mark.asyncio
async def test_check_and_set_success(script_manager, mock_script):
    """check_and_set operation success"""
    script_manager._loaded_scripts["CHECK_AND_SET"] = mock_script
    mock_script.return_value = 1
    
    result = await script_manager.check_and_set(
        "mykey",
        "old_value",
        "new_value",
        ttl=60,
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_check_and_set_failure(script_manager, mock_script):
    """check_and_set operation failure (value doesn't match)"""
    script_manager._loaded_scripts["CHECK_AND_SET"] = mock_script
    mock_script.return_value = 0
    
    result = await script_manager.check_and_set(
        "mykey",
        "wrong_value",
        "new_value",
    )
    
    assert result is False


@pytest.mark.asyncio
async def test_increment_with_limit_success(script_manager, mock_script):
    """increment_with_limit success"""
    script_manager._loaded_scripts["INCREMENT_WITH_LIMIT"] = mock_script
    mock_script.return_value = 15
    
    result = await script_manager.increment_with_limit("counter", 5, 100)
    
    assert result == 15


@pytest.mark.asyncio
async def test_increment_with_limit_exceeded(script_manager, mock_script):
    """increment_with_limit exceeds maximum"""
    script_manager._loaded_scripts["INCREMENT_WITH_LIMIT"] = mock_script
    mock_script.return_value = -1
    
    result = await script_manager.increment_with_limit("counter", 50, 100)
    
    assert result is None


@pytest.mark.asyncio
async def test_decrement_with_limit_success(script_manager, mock_script):
    """decrement_with_limit success"""
    script_manager._loaded_scripts["DECREMENT_WITH_LIMIT"] = mock_script
    mock_script.return_value = 5
    
    result = await script_manager.decrement_with_limit("counter", 5, 0)
    
    assert result == 5


@pytest.mark.asyncio
async def test_decrement_with_limit_exceeded(script_manager, mock_script):
    """decrement_with_limit below minimum"""
    script_manager._loaded_scripts["DECREMENT_WITH_LIMIT"] = mock_script
    mock_script.return_value = -1
    
    result = await script_manager.decrement_with_limit("counter", 50, 0)
    
    assert result is None


@pytest.mark.asyncio
async def test_get_and_delete(script_manager, mock_script):
    """get_and_delete operation"""
    script_manager._loaded_scripts["GET_AND_DELETE"] = mock_script
    mock_script.return_value = "deleted_value"
    
    result = await script_manager.get_and_delete("mykey")
    
    assert result == "deleted_value"


@pytest.mark.asyncio
async def test_set_if_not_exists_with_ttl_success(script_manager, mock_script):
    """set_if_not_exists_with_ttl when key doesn't exist"""
    script_manager._loaded_scripts["SET_IF_NOT_EXISTS_WITH_TTL"] = mock_script
    mock_script.return_value = 1
    
    result = await script_manager.set_if_not_exists_with_ttl(
        "newkey",
        "value",
        300,
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_set_if_not_exists_with_ttl_exists(script_manager, mock_script):
    """set_if_not_exists_with_ttl when key exists"""
    script_manager._loaded_scripts["SET_IF_NOT_EXISTS_WITH_TTL"] = mock_script
    mock_script.return_value = 0
    
    result = await script_manager.set_if_not_exists_with_ttl(
        "existingkey",
        "value",
        300,
    )
    
    assert result is False


@pytest.mark.asyncio
async def test_list_push_with_limit(script_manager, mock_script):
    """list_push_with_limit operation"""
    script_manager._loaded_scripts["LIST_PUSH_WITH_LIMIT"] = mock_script
    mock_script.return_value = 100
    
    result = await script_manager.list_push_with_limit(
        "mylist",
        "item",
        100,
    )
    
    assert result == 100


@pytest.mark.asyncio
async def test_zadd_with_limit(script_manager, mock_script):
    """zadd_with_limit operation"""
    script_manager._loaded_scripts["ZADD_WITH_LIMIT"] = mock_script
    mock_script.return_value = 50
    
    result = await script_manager.zadd_with_limit(
        "myzset",
        1.5,
        "member",
        50,
    )
    
    assert result == 50


@pytest.mark.asyncio
async def test_rate_limit_check_allowed(script_manager, mock_script):
    """rate_limit_check when request is allowed"""
    script_manager._loaded_scripts["RATE_LIMIT_SLIDING_WINDOW"] = mock_script
    mock_script.return_value = 1
    
    result = await script_manager.rate_limit_check(
        "ratelimit:user123",
        60,
        100,
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_rate_limit_check_blocked(script_manager, mock_script):
    """rate_limit_check when request is blocked"""
    script_manager._loaded_scripts["RATE_LIMIT_SLIDING_WINDOW"] = mock_script
    mock_script.return_value = 0
    
    result = await script_manager.rate_limit_check(
        "ratelimit:user123",
        60,
        100,
    )
    
    assert result is False


@pytest.mark.asyncio
async def test_rate_limit_check_with_custom_time(script_manager, mock_script):
    """rate_limit_check with custom timestamp"""
    script_manager._loaded_scripts["RATE_LIMIT_SLIDING_WINDOW"] = mock_script
    mock_script.return_value = 1
    
    now = time.time()
    result = await script_manager.rate_limit_check(
        "ratelimit:user123",
        60,
        100,
        now=now,
    )
    
    assert result is True


@pytest.mark.asyncio
async def test_hash_incr_with_limit_success(script_manager, mock_script):
    """hash_incr_with_limit success"""
    script_manager._loaded_scripts["HASH_INCR_WITH_LIMIT"] = mock_script
    mock_script.return_value = 25
    
    result = await script_manager.hash_incr_with_limit(
        "myhash",
        "field1",
        5,
        100,
    )
    
    assert result == 25


@pytest.mark.asyncio
async def test_hash_incr_with_limit_exceeded(script_manager, mock_script):
    """hash_incr_with_limit exceeds maximum"""
    script_manager._loaded_scripts["HASH_INCR_WITH_LIMIT"] = mock_script
    mock_script.return_value = -1
    
    result = await script_manager.hash_incr_with_limit(
        "myhash",
        "field1",
        50,
        100,
    )
    
    assert result is None


@pytest.mark.asyncio
async def test_multi_key_increment(script_manager, mock_script):
    """multi_key_increment operation"""
    script_manager._loaded_scripts["MULTI_KEY_INCREMENT"] = mock_script
    mock_script.return_value = [11, 21, 31]
    
    result = await script_manager.multi_key_increment(
        ["key1", "key2", "key3"],
        10,
    )
    
    assert result == [11, 21, 31]


@pytest.mark.asyncio
async def test_delete_if_equals_success(script_manager, mock_script):
    """delete_if_equals when value matches"""
    script_manager._loaded_scripts["DELETE_IF_EQUALS"] = mock_script
    mock_script.return_value = 1
    
    result = await script_manager.delete_if_equals("mykey", "expected_value")
    
    assert result is True


@pytest.mark.asyncio
async def test_delete_if_equals_failure(script_manager, mock_script):
    """delete_if_equals when value doesn't match"""
    script_manager._loaded_scripts["DELETE_IF_EQUALS"] = mock_script
    mock_script.return_value = 0
    
    result = await script_manager.delete_if_equals("mykey", "wrong_value")
    
    assert result is False


@pytest.mark.asyncio
async def test_swap_values(script_manager, mock_script):
    """swap_values operation"""
    script_manager._loaded_scripts["SWAP_VALUES"] = mock_script
    mock_script.return_value = ["value1", "value2"]
    
    result = await script_manager.swap_values("key1", "key2")
    
    assert result == ("value1", "value2")


@pytest.mark.asyncio
async def test_get_registered_scripts(script_manager, mock_redis, mock_script):
    """get_registered_scripts"""
    mock_redis.register_script.return_value = mock_script
    
    await script_manager.register_script("SCRIPT1", "return 1")
    await script_manager.register_script("SCRIPT2", "return 2")
    
    scripts = script_manager.get_registered_scripts()
    
    assert "SCRIPT1" in scripts
    assert "SCRIPT2" in scripts


@pytest.mark.asyncio
async def test_get_script_code(script_manager, mock_redis, mock_script):
    """get_script_code"""
    mock_redis.register_script.return_value = mock_script
    
    script_code = "return 42"
    await script_manager.register_script("TEST", script_code)
    
    code = script_manager.get_script_code("TEST")
    
    assert code == script_code


# ========================================
# Factory Tests
# ========================================

def test_create_lua_script_manager(mock_redis):
    """Factory function test"""
    manager = create_lua_script_manager(mock_redis)
    
    assert isinstance(manager, LuaScriptManager)
    assert manager.redis == mock_redis


# ========================================
# Integration Tests
# ========================================

@pytest.mark.asyncio
async def test_full_script_lifecycle(script_manager, mock_redis, mock_script):
    """Full script lifecycle"""
    mock_redis.register_script.return_value = mock_script
    
    # Register
    result = await script_manager.register_script("TEST", "return 1")
    assert result is True
    
    # Execute
    mock_script.return_value = 100
    exec_result = await script_manager.execute_script("TEST", keys=["key1"])
    assert exec_result.success is True
    
    # Get code
    code = script_manager.get_script_code("TEST")
    assert code == "return 1"


@pytest.mark.asyncio
async def test_multiple_scripts_execution(script_manager, mock_redis):
    """Execute multiple scripts"""
    # Setup mock scripts
    check_and_set_script = AsyncMock(return_value=1)
    increment_script = AsyncMock(return_value=15)
    
    script_manager._loaded_scripts["CHECK_AND_SET"] = check_and_set_script
    script_manager._loaded_scripts["INCREMENT_WITH_LIMIT"] = increment_script
    
    # Execute check_and_set
    result1 = await script_manager.check_and_set("key1", "old", "new")
    assert result1 is True
    
    # Execute increment
    result2 = await script_manager.increment_with_limit("counter", 5, 100)
    assert result2 == 15


# ========================================
# Edge Cases
# ========================================

@pytest.mark.asyncio
async def test_execute_script_with_empty_keys_args(script_manager, mock_script):
    """Execute script with empty keys and args"""
    script_manager._loaded_scripts["TEST"] = mock_script
    mock_script.return_value = 0
    
    result = await script_manager.execute_script("TEST")
    
    assert result.success is True


@pytest.mark.asyncio
async def test_rate_limit_check_zero_limit(script_manager, mock_script):
    """Rate limit with zero limit"""
    script_manager._loaded_scripts["RATE_LIMIT_SLIDING_WINDOW"] = mock_script
    mock_script.return_value = 0
    
    result = await script_manager.rate_limit_check("key", 60, 0)
    
    assert result is False


@pytest.mark.asyncio
async def test_swap_values_one_key_empty(script_manager, mock_script):
    """Swap values when one key is empty"""
    script_manager._loaded_scripts["SWAP_VALUES"] = mock_script
    mock_script.return_value = ["value1", None]
    
    result = await script_manager.swap_values("key1", "key2")
    
    assert result == ("value1", None)


@pytest.mark.asyncio
async def test_increment_with_limit_at_boundary(script_manager, mock_script):
    """Increment with limit at exact boundary"""
    script_manager._loaded_scripts["INCREMENT_WITH_LIMIT"] = mock_script
    mock_script.return_value = 100
    
    result = await script_manager.increment_with_limit("counter", 10, 100)
    
    assert result == 100


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
