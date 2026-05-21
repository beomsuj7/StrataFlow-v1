"""
Retry Logic with Exponential Backoff
Automatically retry failed operations with configurable backoff
"""
import asyncio
import random
from typing import Callable, TypeVar, Optional, Type, Tuple
from functools import wraps

from shared.core.logger import get_logger

logger = get_logger(__name__)

T = TypeVar('T')


def retry_with_backoff(
    max_attempts: int = 3,
    backoff_factor: float = 2.0,
    min_wait: float = 1.0,
    max_wait: float = 60.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    jitter: bool = True
):
    """
    Decorator for automatic retry with exponential backoff
    
    Args:
        max_attempts: Maximum number of retry attempts
        backoff_factor: Multiplier for wait time between retries
        min_wait: Minimum wait time in seconds
        max_wait: Maximum wait time in seconds
        exceptions: Tuple of exception types to retry on
        jitter: Add random jitter to wait time
    
    Usage:
        @retry_with_backoff(max_attempts=3, backoff_factor=2)
        async def unstable_api_call():
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            
            for attempt in range(1, max_attempts + 1):
                try:
                    return await func(*args, **kwargs)
                
                except exceptions as e:
                    last_exception = e
                    
                    if attempt == max_attempts:
                        logger.error(
                            f"Max retry attempts reached for {func.__name__}",
                            function=func.__name__,
                            attempts=max_attempts,
                            error=str(e)
                        )
                        raise
                    
                    # Respect Retry-After from RateLimitError
                    retry_after = getattr(e, 'context', {}).get('retry_after') if hasattr(e, 'context') else None
                    if retry_after and isinstance(retry_after, (int, float)) and retry_after > 0:
                        wait_time = float(retry_after)
                    else:
                        # Calculate wait time with exponential backoff
                        wait_time = min(
                            min_wait * (backoff_factor ** (attempt - 1)),
                            max_wait
                        )
                    
                    # Add jitter to prevent thundering herd
                    if jitter:
                        wait_time = wait_time * (0.5 + random.random())
                    
                    logger.warning(
                        f"Retry attempt {attempt}/{max_attempts} for {func.__name__}",
                        function=func.__name__,
                        attempt=attempt,
                        max_attempts=max_attempts,
                        wait_time=round(wait_time, 2),
                        error=str(e)
                    )
                    
                    await asyncio.sleep(wait_time)
            
            # Should never reach here, but just in case
            if last_exception:
                raise last_exception
        
        return wrapper
    return decorator


async def retry_async(
    func: Callable[..., T],
    *args,
    max_attempts: int = 3,
    backoff_factor: float = 2.0,
    min_wait: float = 1.0,
    max_wait: float = 60.0,
    exceptions: Tuple[Type[Exception], ...] = (Exception,),
    jitter: bool = True,
    **kwargs
) -> T:
    """
    Retry an async function with exponential backoff
    
    Args:
        func: Async function to retry
        *args: Positional arguments for func
        max_attempts: Maximum number of retry attempts
        backoff_factor: Multiplier for wait time between retries
        min_wait: Minimum wait time in seconds
        max_wait: Maximum wait time in seconds
        exceptions: Tuple of exception types to retry on
        jitter: Add random jitter to wait time
        **kwargs: Keyword arguments for func
    
    Returns:
        Function result
    
    Usage:
        result = await retry_async(
            api_call,
            param1,
            param2,
            max_attempts=5
        )
    """
    last_exception = None
    
    for attempt in range(1, max_attempts + 1):
        try:
            return await func(*args, **kwargs)
        
        except exceptions as e:
            last_exception = e
            
            if attempt == max_attempts:
                logger.error(
                    f"Max retry attempts reached",
                    function=func.__name__,
                    attempts=max_attempts,
                    error=str(e)
                )
                raise
            
            # Calculate wait time with exponential backoff
            wait_time = min(
                min_wait * (backoff_factor ** (attempt - 1)),
                max_wait
            )
            
            # Add jitter to prevent thundering herd
            if jitter:
                wait_time = wait_time * (0.5 + random.random())
            
            logger.warning(
                f"Retry attempt {attempt}/{max_attempts}",
                function=func.__name__,
                attempt=attempt,
                max_attempts=max_attempts,
                wait_time=round(wait_time, 2),
                error=str(e)
            )
            
            await asyncio.sleep(wait_time)
    
    # Should never reach here
    if last_exception:
        raise last_exception
