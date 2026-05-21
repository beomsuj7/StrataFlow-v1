"""
Redis Lua Scripting Manager
Atomic operations using Lua scripts
"""

from enum import Enum
from typing import Dict, Any, Optional, List
from dataclasses import dataclass

from redis.asyncio import Redis
from shared.core.logger import get_logger

logger = get_logger(__name__)


# ========================================
# Predefined Lua Scripts
# ========================================

class LuaScript(str, Enum):
    """Predefined Lua scripts"""
    
    # Atomic check-and-set with TTL
    CHECK_AND_SET = """
        local key = KEYS[1]
        local expected = ARGV[1]
        local new_value = ARGV[2]
        local ttl = tonumber(ARGV[3])
        
        local current = redis.call('GET', key)
        if current == expected then
            redis.call('SET', key, new_value)
            if ttl > 0 then
                redis.call('EXPIRE', key, ttl)
            end
            return 1
        end
        return 0
    """
    
    # Atomic increment with max limit
    INCREMENT_WITH_LIMIT = """
        local key = KEYS[1]
        local increment = tonumber(ARGV[1])
        local max_value = tonumber(ARGV[2])
        
        local current = tonumber(redis.call('GET', key) or '0')
        local new_value = current + increment
        
        if new_value <= max_value then
            redis.call('SET', key, new_value)
            return new_value
        end
        return -1
    """
    
    # Atomic decrement with min limit
    DECREMENT_WITH_LIMIT = """
        local key = KEYS[1]
        local decrement = tonumber(ARGV[1])
        local min_value = tonumber(ARGV[2])
        
        local current = tonumber(redis.call('GET', key) or '0')
        local new_value = current - decrement
        
        if new_value >= min_value then
            redis.call('SET', key, new_value)
            return new_value
        end
        return -1
    """
    
    # Get and delete
    GET_AND_DELETE = """
        local key = KEYS[1]
        local value = redis.call('GET', key)
        if value then
            redis.call('DEL', key)
        end
        return value
    """
    
    # Set if not exists with TTL
    SET_IF_NOT_EXISTS_WITH_TTL = """
        local key = KEYS[1]
        local value = ARGV[1]
        local ttl = tonumber(ARGV[2])
        
        local exists = redis.call('EXISTS', key)
        if exists == 0 then
            redis.call('SET', key, value)
            if ttl > 0 then
                redis.call('EXPIRE', key, ttl)
            end
            return 1
        end
        return 0
    """
    
    # Atomic list push with max size
    LIST_PUSH_WITH_LIMIT = """
        local key = KEYS[1]
        local value = ARGV[1]
        local max_size = tonumber(ARGV[2])
        
        redis.call('LPUSH', key, value)
        local size = redis.call('LLEN', key)
        
        if size > max_size then
            redis.call('RPOP', key)
        end
        
        return size
    """
    
    # Atomic sorted set add with max size
    ZADD_WITH_LIMIT = """
        local key = KEYS[1]
        local score = tonumber(ARGV[1])
        local member = ARGV[2]
        local max_size = tonumber(ARGV[3])
        
        redis.call('ZADD', key, score, member)
        local size = redis.call('ZCARD', key)
        
        if size > max_size then
            redis.call('ZPOPMIN', key)
        end
        
        return size
    """
    
    # Rate limiting (sliding window)
    RATE_LIMIT_SLIDING_WINDOW = """
        local key = KEYS[1]
        local window = tonumber(ARGV[1])
        local limit = tonumber(ARGV[2])
        local now = tonumber(ARGV[3])
        
        local min_time = now - window
        redis.call('ZREMRANGEBYSCORE', key, '-inf', min_time)
        
        local count = redis.call('ZCARD', key)
        if count < limit then
            redis.call('ZADD', key, now, now)
            redis.call('EXPIRE', key, window)
            return 1
        end
        return 0
    """
    
    # Atomic hash field increment with limit
    HASH_INCR_WITH_LIMIT = """
        local key = KEYS[1]
        local field = ARGV[1]
        local increment = tonumber(ARGV[2])
        local max_value = tonumber(ARGV[3])
        
        local current = tonumber(redis.call('HGET', key, field) or '0')
        local new_value = current + increment
        
        if new_value <= max_value then
            redis.call('HSET', key, field, new_value)
            return new_value
        end
        return -1
    """
    
    # Multi-key atomic increment
    MULTI_KEY_INCREMENT = """
        local keys = KEYS
        local increment = tonumber(ARGV[1])
        
        local results = {}
        for i, key in ipairs(keys) do
            local new_value = redis.call('INCRBY', key, increment)
            table.insert(results, new_value)
        end
        
        return results
    """
    
    # Conditional delete (delete if value matches)
    DELETE_IF_EQUALS = """
        local key = KEYS[1]
        local expected = ARGV[1]
        
        local current = redis.call('GET', key)
        if current == expected then
            redis.call('DEL', key)
            return 1
        end
        return 0
    """
    
    # Atomic swap
    SWAP_VALUES = """
        local key1 = KEYS[1]
        local key2 = KEYS[2]
        
        local value1 = redis.call('GET', key1)
        local value2 = redis.call('GET', key2)
        
        if value1 then
            redis.call('SET', key2, value1)
        else
            redis.call('DEL', key2)
        end
        
        if value2 then
            redis.call('SET', key1, value2)
        else
            redis.call('DEL', key1)
        end
        
        return {value1, value2}
    """
    
    # Bulk get with pattern
    BULK_GET_PATTERN = """
        local pattern = ARGV[1]
        local keys = redis.call('KEYS', pattern)
        
        local results = {}
        for i, key in ipairs(keys) do
            local value = redis.call('GET', key)
            table.insert(results, key)
            table.insert(results, value)
        end
        
        return results
    """
    
    # Time-based cache cleanup
    CLEANUP_EXPIRED_KEYS = """
        local pattern = ARGV[1]
        local now = tonumber(ARGV[2])
        local keys = redis.call('KEYS', pattern)
        
        local deleted = 0
        for i, key in ipairs(keys) do
            local ttl = redis.call('TTL', key)
            if ttl == -1 or ttl == -2 then
                redis.call('DEL', key)
                deleted = deleted + 1
            end
        end
        
        return deleted
    """


@dataclass
class ScriptResult:
    """Result of Lua script execution"""
    
    success: bool
    value: Any
    error: Optional[str] = None


class LuaScriptManager:
    """Redis Lua script manager"""
    
    def __init__(self, redis_client: Redis):
        self.redis = redis_client
        self._script_cache: Dict[str, str] = {}
        self._loaded_scripts: Dict[str, Any] = {}
    
    async def register_script(self, name: str, script: str) -> bool:
        """
        Register a Lua script
        
        Args:
            name: Script name
            script: Lua script code
            
        Returns:
            True if registered successfully
        """
        try:
            # Register with Redis
            script_obj = self.redis.register_script(script)
            
            # Cache
            self._script_cache[name] = script
            self._loaded_scripts[name] = script_obj
            
            logger.info(f"Lua script registered: {name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to register script {name}: {e}")
            return False
    
    async def register_predefined_scripts(self) -> Dict[str, bool]:
        """
        Register all predefined scripts
        
        Returns:
            Dictionary of script names and registration results
        """
        results = {}
        
        for script_name in LuaScript:
            success = await self.register_script(
                script_name.name,
                script_name.value,
            )
            results[script_name.name] = success
        
        logger.info(f"Registered {sum(results.values())}/{len(results)} scripts")
        return results
    
    async def execute_script(
        self,
        name: str,
        keys: Optional[List[str]] = None,
        args: Optional[List[Any]] = None,
    ) -> ScriptResult:
        """
        Execute a registered Lua script
        
        Args:
            name: Script name
            keys: List of Redis keys
            args: List of script arguments
            
        Returns:
            Script execution result
        """
        try:
            if name not in self._loaded_scripts:
                return ScriptResult(
                    success=False,
                    value=None,
                    error=f"Script not found: {name}",
                )
            
            script = self._loaded_scripts[name]
            keys = keys or []
            args = args or []
            
            result = await script(keys=keys, args=args)
            
            return ScriptResult(success=True, value=result)
            
        except Exception as e:
            logger.error(f"Failed to execute script {name}: {e}")
            return ScriptResult(success=False, value=None, error=str(e))
    
    async def check_and_set(
        self,
        key: str,
        expected: str,
        new_value: str,
        ttl: int = 0,
    ) -> bool:
        """
        Atomic check-and-set operation
        
        Args:
            key: Redis key
            expected: Expected current value
            new_value: New value to set
            ttl: TTL in seconds (0 for no expiration)
            
        Returns:
            True if value was updated
        """
        result = await self.execute_script(
            "CHECK_AND_SET",
            keys=[key],
            args=[expected, new_value, ttl],
        )
        return result.success and result.value == 1
    
    async def increment_with_limit(
        self,
        key: str,
        increment: int,
        max_value: int,
    ) -> Optional[int]:
        """
        Atomic increment with maximum limit
        
        Args:
            key: Redis key
            increment: Amount to increment
            max_value: Maximum allowed value
            
        Returns:
            New value if successful, None if limit exceeded
        """
        result = await self.execute_script(
            "INCREMENT_WITH_LIMIT",
            keys=[key],
            args=[increment, max_value],
        )
        
        if result.success and result.value != -1:
            return result.value
        return None
    
    async def decrement_with_limit(
        self,
        key: str,
        decrement: int,
        min_value: int,
    ) -> Optional[int]:
        """
        Atomic decrement with minimum limit
        
        Args:
            key: Redis key
            decrement: Amount to decrement
            min_value: Minimum allowed value
            
        Returns:
            New value if successful, None if limit exceeded
        """
        result = await self.execute_script(
            "DECREMENT_WITH_LIMIT",
            keys=[key],
            args=[decrement, min_value],
        )
        
        if result.success and result.value != -1:
            return result.value
        return None
    
    async def get_and_delete(self, key: str) -> Optional[str]:
        """
        Atomic get and delete operation
        
        Args:
            key: Redis key
            
        Returns:
            Value before deletion
        """
        result = await self.execute_script(
            "GET_AND_DELETE",
            keys=[key],
        )
        return result.value if result.success else None
    
    async def set_if_not_exists_with_ttl(
        self,
        key: str,
        value: str,
        ttl: int,
    ) -> bool:
        """
        Set key if it doesn't exist, with TTL
        
        Args:
            key: Redis key
            value: Value to set
            ttl: TTL in seconds
            
        Returns:
            True if value was set
        """
        result = await self.execute_script(
            "SET_IF_NOT_EXISTS_WITH_TTL",
            keys=[key],
            args=[value, ttl],
        )
        return result.success and result.value == 1
    
    async def list_push_with_limit(
        self,
        key: str,
        value: str,
        max_size: int,
    ) -> Optional[int]:
        """
        Push to list with maximum size limit
        
        Args:
            key: Redis key
            value: Value to push
            max_size: Maximum list size
            
        Returns:
            New list size
        """
        result = await self.execute_script(
            "LIST_PUSH_WITH_LIMIT",
            keys=[key],
            args=[value, max_size],
        )
        return result.value if result.success else None
    
    async def zadd_with_limit(
        self,
        key: str,
        score: float,
        member: str,
        max_size: int,
    ) -> Optional[int]:
        """
        Add to sorted set with maximum size limit
        
        Args:
            key: Redis key
            score: Member score
            member: Member value
            max_size: Maximum set size
            
        Returns:
            New set size
        """
        result = await self.execute_script(
            "ZADD_WITH_LIMIT",
            keys=[key],
            args=[score, member, max_size],
        )
        return result.value if result.success else None
    
    async def rate_limit_check(
        self,
        key: str,
        window: int,
        limit: int,
        now: Optional[float] = None,
    ) -> bool:
        """
        Check rate limit (sliding window)
        
        Args:
            key: Redis key for rate limit tracking
            window: Time window in seconds
            limit: Maximum requests in window
            now: Current timestamp (default: current time)
            
        Returns:
            True if request is allowed
        """
        import time
        if now is None:
            now = time.time()
        
        result = await self.execute_script(
            "RATE_LIMIT_SLIDING_WINDOW",
            keys=[key],
            args=[window, limit, now],
        )
        return result.success and result.value == 1
    
    async def hash_incr_with_limit(
        self,
        key: str,
        field: str,
        increment: int,
        max_value: int,
    ) -> Optional[int]:
        """
        Atomic hash field increment with limit
        
        Args:
            key: Redis key
            field: Hash field
            increment: Amount to increment
            max_value: Maximum allowed value
            
        Returns:
            New value if successful
        """
        result = await self.execute_script(
            "HASH_INCR_WITH_LIMIT",
            keys=[key],
            args=[field, increment, max_value],
        )
        
        if result.success and result.value != -1:
            return result.value
        return None
    
    async def multi_key_increment(
        self,
        keys: List[str],
        increment: int,
    ) -> Optional[List[int]]:
        """
        Atomic increment multiple keys
        
        Args:
            keys: List of Redis keys
            increment: Amount to increment
            
        Returns:
            List of new values
        """
        result = await self.execute_script(
            "MULTI_KEY_INCREMENT",
            keys=keys,
            args=[increment],
        )
        return result.value if result.success else None
    
    async def delete_if_equals(self, key: str, expected: str) -> bool:
        """
        Delete key if value matches
        
        Args:
            key: Redis key
            expected: Expected value
            
        Returns:
            True if key was deleted
        """
        result = await self.execute_script(
            "DELETE_IF_EQUALS",
            keys=[key],
            args=[expected],
        )
        return result.success and result.value == 1
    
    async def swap_values(self, key1: str, key2: str) -> Optional[tuple]:
        """
        Atomic swap two values
        
        Args:
            key1: First key
            key2: Second key
            
        Returns:
            Tuple of (old_value1, old_value2)
        """
        result = await self.execute_script(
            "SWAP_VALUES",
            keys=[key1, key2],
        )
        
        if result.success and result.value:
            return tuple(result.value)
        return None
    
    def get_registered_scripts(self) -> List[str]:
        """
        Get list of registered script names
        
        Returns:
            List of script names
        """
        return list(self._loaded_scripts.keys())
    
    def get_script_code(self, name: str) -> Optional[str]:
        """
        Get Lua script code by name
        
        Args:
            name: Script name
            
        Returns:
            Script code
        """
        return self._script_cache.get(name)


def create_lua_script_manager(redis_client: Redis) -> LuaScriptManager:
    """
    Factory function to create Lua script manager
    
    Args:
        redis_client: Redis async client
        
    Returns:
        LuaScriptManager instance
    """
    return LuaScriptManager(redis_client)
