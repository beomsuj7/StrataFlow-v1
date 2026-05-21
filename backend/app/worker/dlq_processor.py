"""
Dead Letter Queue (DLQ) Processor

Handles failed tasks from Redis Streams with:
- Automatic retry with exponential backoff
- Maximum retry limits
- Error categorization
- Manual replay capability
- Monitoring and alerting
"""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional, Callable, Awaitable
from enum import Enum
from dataclasses import dataclass, asdict
from redis.asyncio import Redis
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class ErrorCategory(str, Enum):
    """Error categorization for better handling"""
    TRANSIENT = "transient"  # Temporary issues (network, timeout)
    RETRIABLE = "retriable"  # Can retry (rate limit, lock conflict)
    PERMANENT = "permanent"  # Cannot retry (validation, not found)
    UNKNOWN = "unknown"


class TaskStatus(str, Enum):
    """Task processing status"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DLQ = "dlq"
    ABANDONED = "abandoned"


@dataclass
class DLQMessage:
    """
    Dead Letter Queue message structure
    """
    task_id: str
    task_type: str
    payload: Dict[str, Any]
    
    # Failure tracking
    error_message: str
    error_category: ErrorCategory
    error_traceback: Optional[str] = None
    
    # Retry tracking
    retry_count: int = 0
    max_retries: int = 3
    last_retry_at: Optional[str] = None
    
    # Timestamps
    created_at: str = ""
    failed_at: str = ""
    next_retry_at: Optional[str] = None
    
    # Metadata
    source_stream: str = ""
    consumer_group: str = ""
    consumer_id: str = ""
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now(KST).isoformat()
        if not self.failed_at:
            self.failed_at = datetime.now(KST).isoformat()
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage"""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DLQMessage':
        """Create from dictionary"""
        return cls(**data)


class DLQProcessor:
    """
    Processes messages from Dead Letter Queue with retry logic
    
    Features:
    - Exponential backoff
    - Error categorization
    - Manual replay
    - Monitoring hooks
    """
    
    # Redis keys
    ABANDONED_KEY = f"dlq:{TaskStatus.ABANDONED.value}"
    
    def __init__(
        self,
        redis: Redis,
        dlq_stream: str = "dlq:main",
        retry_stream: str = "tasks:retry",
        max_retries: int = 3,
        base_backoff_seconds: int = 60,
        max_backoff_seconds: int = 3600,
    ):
        self.redis = redis
        self.dlq_stream = dlq_stream
        self.retry_stream = retry_stream
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.max_backoff_seconds = max_backoff_seconds
        
        # Task handlers registry
        self.task_handlers: Dict[str, Callable[[Dict[str, Any]], Awaitable[None]]] = {}
    
    def register_handler(
        self,
        task_type: str,
        handler: Callable[[Dict[str, Any]], Awaitable[None]]
    ):
        """
        Register a task handler
        
        Args:
            task_type: Type of task to handle
            handler: Async function to process the task
        
        Example:
            async def handle_order(payload):
                order_id = payload['order_id']
                # Process order...
            
            dlq_processor.register_handler('order.process', handle_order)
        """
        self.task_handlers[task_type] = handler
        logger.info(f"Registered DLQ handler for task type: {task_type}")
    
    async def add_to_dlq(
        self,
        task_id: str,
        task_type: str,
        payload: Dict[str, Any],
        error: Exception,
        retry_count: int = 0,
        source_stream: str = "",
        consumer_group: str = "",
        consumer_id: str = "",
    ) -> None:
        """
        Add a failed task to DLQ
        
        Args:
            task_id: Unique task identifier
            task_type: Type of task
            payload: Original task payload
            error: Exception that caused failure
            retry_count: Current retry count
            source_stream: Origin stream name
            consumer_group: Consumer group name
            consumer_id: Consumer ID
        """
        # Categorize error
        error_category = self._categorize_error(error)
        
        # Calculate next retry time if retriable
        next_retry_at = None
        if error_category in [ErrorCategory.TRANSIENT, ErrorCategory.RETRIABLE]:
            backoff = self._calculate_backoff(retry_count)
            next_retry_at = (datetime.now(KST) + timedelta(seconds=backoff)).isoformat()
        
        # Create DLQ message
        dlq_message = DLQMessage(
            task_id=task_id,
            task_type=task_type,
            payload=payload,
            error_message=str(error),
            error_category=error_category,
            error_traceback=self._get_traceback(error),
            retry_count=retry_count,
            max_retries=self.max_retries,
            next_retry_at=next_retry_at,
            source_stream=source_stream,
            consumer_group=consumer_group,
            consumer_id=consumer_id,
        )
        
        # Add to DLQ stream
        await self.redis.xadd(
            self.dlq_stream,
            {"data": json.dumps(dlq_message.to_dict())},
            maxlen=100000  # Keep last 100k DLQ entries
        )
        
        logger.warning(
            f"Task {task_id} ({task_type}) added to DLQ. "
            f"Retry {retry_count}/{self.max_retries}. "
            f"Error: {error_category.value}"
        )
        
        # Add to sorted set for scheduled retry
        if next_retry_at:
            retry_key = f"dlq:retry_schedule"
            retry_timestamp = datetime.fromisoformat(next_retry_at).timestamp()
            await self.redis.zadd(retry_key, {task_id: retry_timestamp})
    
    async def process_scheduled_retries(self) -> int:
        """
        Process tasks that are ready for retry
        
        Returns:
            Number of tasks retried
        """
        retry_key = "dlq:retry_schedule"
        now = _now_kst().timestamp()
        
        # Get tasks ready for retry
        ready_task_ids = await self.redis.zrangebyscore(
            retry_key,
            min=0,
            max=now,
            start=0,
            num=100  # Process 100 at a time
        )
        
        if not ready_task_ids:
            return 0
        
        retried_count = 0
        
        # Read DLQ stream ONCE and build a task_id -> DLQMessage lookup dict
        messages = await self.redis.xread(
            {self.dlq_stream: '0'},
            count=1000
        )
        dlq_lookup: dict = {}
        for stream_name, stream_messages in messages:
            for message_id, message_data in stream_messages:
                data = json.loads(message_data[b'data'])
                tid = data.get('task_id')
                if tid:
                    dlq_lookup[tid] = DLQMessage.from_dict(data)
        
        for task_id in ready_task_ids:
            # zrangebyscore may return bytes -- normalize to str for lookup
            task_id_str = task_id.decode() if isinstance(task_id, bytes) else str(task_id)
            try:
                # O(1) lookup instead of O(N) scan per task
                dlq_message = dlq_lookup.get(task_id_str)
                
                if not dlq_message:
                    logger.warning("Task %s not found in DLQ", task_id_str)
                    await self.redis.zrem(retry_key, task_id)
                    continue
                
                # Retry task
                success = await self._retry_task(dlq_message)
                
                if success:
                    retried_count += 1
                    # Remove from retry schedule
                    await self.redis.zrem(retry_key, task_id)
                else:
                    # Update retry count and reschedule
                    dlq_message.retry_count += 1
                    
                    if dlq_message.retry_count >= self.max_retries:
                        # Max retries exceeded - abandon
                        await self._abandon_task(dlq_message)
                        await self.redis.zrem(retry_key, task_id)
                    else:
                        # Reschedule with exponential backoff
                        backoff = self._calculate_backoff(dlq_message.retry_count)
                        next_retry = (_now_kst() + timedelta(seconds=backoff)).timestamp()
                        await self.redis.zadd(retry_key, {task_id: next_retry})
            
            except Exception as e:
                logger.error("Error processing retry for task %s: %s", task_id_str, e)
        
        if retried_count > 0:
            logger.info("Successfully retried %d tasks from DLQ", retried_count)
        
        return retried_count
    
    async def _retry_task(self, dlq_message: DLQMessage) -> bool:
        """
        Retry a failed task
        
        Args:
            dlq_message: DLQ message to retry
        
        Returns:
            True if retry succeeded, False otherwise
        """
        task_type = dlq_message.task_type
        
        # Update last retry timestamp
        dlq_message.last_retry_at = datetime.now(KST).isoformat()
        
        # Get handler
        handler = self.task_handlers.get(task_type)
        if not handler:
            logger.error("No handler registered for task type: %s", task_type)
            return False
        
        try:
            # Execute handler
            await handler(dlq_message.payload)
            
            logger.info("Successfully retried task %s (%s)", dlq_message.task_id, task_type)
            return True
        
        except Exception as e:
            logger.error("Retry failed for task %s: %s", dlq_message.task_id, e)
            
            # Let the caller (process_scheduled_retries) handle rescheduling/abandon
            # Do NOT re-add to DLQ here -- that would create duplicates
            return False
    
    async def _abandon_task(self, dlq_message: DLQMessage) -> None:
        """
        Abandon a task that has exceeded max retries
        
        Args:
            dlq_message: DLQ message to abandon
        """
        # Move to abandoned set
        await self.redis.lpush(
            self.ABANDONED_KEY,
            json.dumps(dlq_message.to_dict())
        )
        
        logger.error(
            "Task %s (%s) ABANDONED after %d retries. Error: %s",
            dlq_message.task_id,
            dlq_message.task_type,
            dlq_message.retry_count,
            dlq_message.error_message,
        )
    
    async def get_abandoned_tasks(self, limit: int = 100) -> List[DLQMessage]:
        """
        Get list of abandoned tasks
        
        Args:
            limit: Maximum number of tasks to return
        
        Returns:
            List of abandoned DLQ messages
        """
        tasks_json = await self.redis.lrange(self.ABANDONED_KEY, 0, limit - 1)
        
        return [
            DLQMessage.from_dict(json.loads(task_json))
            for task_json in tasks_json
        ]
    
    async def manual_replay(self, task_ids: List[str]) -> int:
        """
        Manually replay specific tasks
        
        Args:
            task_ids: List of task IDs to replay
        
        Returns:
            Number of tasks successfully replayed
        """
        replayed_count = 0
        
        for task_id in task_ids:
            try:
                # Check abandoned tasks first
                tasks_json = await self.redis.lrange(self.ABANDONED_KEY, 0, -1)
                
                for task_json in tasks_json:
                    data = json.loads(task_json)
                    if data['task_id'] == task_id:
                        dlq_message = DLQMessage.from_dict(data)
                        
                        # Reset retry count
                        dlq_message.retry_count = 0
                        
                        # Retry
                        success = await self._retry_task(dlq_message)
                        
                        if success:
                            replayed_count += 1
                            # Remove from abandoned
                            await self.redis.lrem(self.ABANDONED_KEY, 1, task_json)
                        
                        break
            
            except Exception as e:
                logger.error("Error replaying task %s: %s", task_id, e)
        
        logger.info("Manually replayed %d/%d tasks", replayed_count, len(task_ids))
        return replayed_count
    
    def _categorize_error(self, error: Exception) -> ErrorCategory:
        """
        Categorize error for retry strategy
        
        Args:
            error: Exception to categorize
        
        Returns:
            ErrorCategory
        """
        error_str = str(error).lower()
        
        # Transient errors
        if any(keyword in error_str for keyword in ['timeout', 'connection', 'network']):
            return ErrorCategory.TRANSIENT
        
        # Retriable errors
        if any(keyword in error_str for keyword in ['rate limit', 'lock', 'conflict']):
            return ErrorCategory.RETRIABLE
        
        # Permanent errors
        if any(keyword in error_str for keyword in ['not found', 'invalid', 'validation']):
            return ErrorCategory.PERMANENT
        
        return ErrorCategory.UNKNOWN
    
    def _calculate_backoff(self, retry_count: int) -> int:
        """
        Calculate exponential backoff delay
        
        Args:
            retry_count: Current retry attempt
        
        Returns:
            Delay in seconds
        """
        backoff = min(
            self.base_backoff_seconds * (2 ** retry_count),
            self.max_backoff_seconds
        )
        return backoff
    
    async def get_pending_tasks(self, limit: int = 100) -> List[DLQMessage]:
        """
        Get list of pending tasks from the DLQ stream.

        Args:
            limit: Maximum number of tasks to return.

        Returns:
            List of pending DLQ messages.
        """
        try:
            entries = await self.redis.xrange(self.dlq_stream, count=limit)
        except Exception:
            entries = []

        results: List[DLQMessage] = []
        for _entry_id, fields in entries:
            try:
                raw = fields.get(b"data") or fields.get("data")
                if raw is None:
                    continue
                if isinstance(raw, bytes):
                    raw = raw.decode()
                data = json.loads(raw)
                results.append(DLQMessage.from_dict(data))
            except Exception:
                continue
        return results

    async def get_dlq_stats(self) -> Dict[str, Any]:
        """
        Get DLQ statistics for monitoring.

        Returns:
            Dictionary with pending_count, abandoned_count, scheduled_count.
        """
        try:
            pending_count = await self.redis.xlen(self.dlq_stream)
        except Exception:
            pending_count = 0

        try:
            abandoned_count = await self.redis.llen(self.ABANDONED_KEY)
        except Exception:
            abandoned_count = 0

        try:
            scheduled_count = await self.redis.zcard("dlq:retry_schedule")
        except Exception:
            scheduled_count = 0

        return {
            "pending_count": pending_count,
            "abandoned_count": abandoned_count,
            "scheduled_count": scheduled_count,
            "total": pending_count + abandoned_count,
        }

    def _get_traceback(self, error: Exception) -> str:
        """Get error traceback"""
        import traceback
        return ''.join(traceback.format_exception(type(error), error, error.__traceback__))


async def dlq_worker(dlq_processor: DLQProcessor, interval_seconds: int = 60):
    """
    Background worker to process DLQ scheduled retries
    
    Args:
        dlq_processor: DLQProcessor instance
        interval_seconds: Polling interval
    
    Usage:
        asyncio.create_task(dlq_worker(dlq_processor))
    """
    logger.info("DLQ worker started")
    
    while True:
        try:
            retried = await dlq_processor.process_scheduled_retries()
            
            if retried > 0:
                logger.info("DLQ worker processed %d retries", retried)
        
        except Exception as e:
            logger.error("DLQ worker error: %s", e)
        
        await asyncio.sleep(interval_seconds)
