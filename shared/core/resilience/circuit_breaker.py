"""
Circuit Breaker Pattern Implementation
Prevents cascade failures by failing fast when a service is down
"""
import asyncio
import time
from enum import Enum
from typing import Callable, Optional, Any
from dataclasses import dataclass, field

from shared.core.logger import get_logger
from shared.core.exceptions import CircuitBreakerOpenError

logger = get_logger(__name__)

# Prometheus metrics -- import safely so circuit breaker works even without prometheus_client
try:
    from backend.app.infrastructure.monitoring.prometheus_metrics import (
        circuit_breaker_state as _cb_state_gauge,
        circuit_breaker_failures_total as _cb_failures_counter,
    )
except Exception:
    _cb_state_gauge = None
    _cb_failures_counter = None

_STATE_CODE = {"CLOSED": 0, "OPEN": 1, "HALF_OPEN": 2}


class CircuitState(str, Enum):
    """Circuit breaker states"""
    CLOSED = "CLOSED"  # Normal operation
    OPEN = "OPEN"  # Failing, reject requests
    HALF_OPEN = "HALF_OPEN"  # Testing if service recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker"""
    failure_threshold: int = 5  # Number of failures before opening
    recovery_timeout: int = 60  # Seconds before attempting recovery
    success_threshold: int = 2  # Successes needed in half-open to close
    timeout: float = 30.0  # Request timeout in seconds


class CircuitBreaker:
    """
    Circuit Breaker implementation for async operations
    
    Usage:
        breaker = CircuitBreaker(name="database")
        
        async with breaker:
            result = await database_operation()
    """
    
    def __init__(
        self,
        name: str,
        config: Optional[CircuitBreakerConfig] = None
    ):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time: Optional[float] = None
        self._lock = asyncio.Lock()
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state"""
        return self._state
    
    @property
    def is_open(self) -> bool:
        """Check if circuit is open"""
        return self._state == CircuitState.OPEN
    
    @property
    def is_closed(self) -> bool:
        """Check if circuit is closed"""
        return self._state == CircuitState.CLOSED
    
    @property
    def failure_count(self) -> int:
        """Get current failure count"""
        return self._failure_count
    
    async def __aenter__(self):
        """Enter circuit breaker context"""
        await self._before_call()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Exit circuit breaker context"""
        if exc_type is None:
            await self._on_success()
        else:
            await self._on_failure(exc_val)
        return False  # Don't suppress exceptions
    
    async def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        Execute function with circuit breaker protection
        
        Args:
            func: Async function to execute
            *args: Positional arguments
            **kwargs: Keyword arguments
        
        Returns:
            Function result
        
        Raises:
            CircuitBreakerOpenError: If circuit is open
        """
        async with self:
            return await func(*args, **kwargs)
    
    async def _before_call(self) -> None:
        """Check circuit state before call"""
        async with self._lock:
            if self._state == CircuitState.OPEN:
                # Check if recovery timeout has passed
                if self._should_attempt_reset():
                    logger.info(
                        "Circuit breaker entering half-open state",
                        circuit=self.name,
                        state=self._state
                    )
                    self._state = CircuitState.HALF_OPEN
                    self._success_count = 0
                    self._emit_state_metric()
                else:
                    raise CircuitBreakerOpenError(
                        service=self.name,
                        context={
                            "failure_count": self._failure_count,
                            "last_failure": self._last_failure_time
                        }
                    )
    
    async def _on_success(self) -> None:
        """Handle successful call"""
        async with self._lock:
            self._failure_count = 0
            
            if self._state == CircuitState.HALF_OPEN:
                self._success_count += 1
                
                if self._success_count >= self.config.success_threshold:
                    logger.info(
                        "Circuit breaker closing after successful recovery",
                        circuit=self.name,
                        success_count=self._success_count
                    )
                    self._state = CircuitState.CLOSED
                    self._success_count = 0
                    self._emit_state_metric()
                    await self._on_state_closed()
    
    async def _on_failure(self, exception: Exception) -> None:
        """Handle failed call"""
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.time()
            self._emit_failure_metric()
            
            if self._state == CircuitState.HALF_OPEN:
                # Immediately open on failure in half-open state
                logger.warning(
                    "Circuit breaker opening after failure in half-open state",
                    circuit=self.name,
                    error=str(exception)
                )
                self._state = CircuitState.OPEN
                self._success_count = 0
                self._emit_state_metric()
                await self._on_state_open()
            
            elif self._failure_count >= self.config.failure_threshold:
                # Open circuit after reaching failure threshold
                logger.warning(
                    "Circuit breaker opening after reaching failure threshold",
                    circuit=self.name,
                    failure_count=self._failure_count,
                    threshold=self.config.failure_threshold,
                    error=str(exception)
                )
                self._state = CircuitState.OPEN
                self._emit_state_metric()
                await self._on_state_open()

    async def _on_state_open(self) -> None:
        """Hook: called when breaker transitions to OPEN. Auto-locks trading for KIS only.

        LS API is a secondary/fallback price provider, so its failure should
        NOT lock all trading globally.  Only KIS circuit breaker failures
        warrant a global trading lock.
        """
        if self.name == "kis_api":
            try:
                from shared.core.resilience.trading_lock import TradingLock, TradingLockReason
                lock = TradingLock()
                await lock.lock(TradingLockReason.KIS_DOWN, locked_by=f"circuit_breaker:{self.name}")
            except Exception as exc:
                logger.warning("Auto-lock on CB OPEN failed: %s", exc)
        elif self.name == "ls_api":
            logger.warning(
                "LS API circuit breaker OPEN -- price fallback degraded, but NOT locking trading",
            )

    async def _on_state_closed(self) -> None:
        """Hook: called when breaker transitions to CLOSED. Auto-unlocks trading."""
        if self.name == "kis_api":
            try:
                from shared.core.resilience.trading_lock import TradingLock
                lock = TradingLock()
                await lock.unlock(unlocked_by=f"circuit_breaker:{self.name}")
            except Exception as exc:
                logger.warning("Auto-unlock on CB CLOSED failed: %s", exc)
        elif self.name == "ls_api":
            logger.info("LS API circuit breaker CLOSED -- price fallback restored")
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset"""
        if self._last_failure_time is None:
            return True
        
        time_since_failure = time.time() - self._last_failure_time
        return time_since_failure >= self.config.recovery_timeout
    
    def reset(self) -> None:
        """Manually reset circuit breaker to CLOSED state"""
        logger.info("Manually resetting circuit breaker", circuit=self.name)
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._success_count = 0
        self._last_failure_time = None
        self._emit_state_metric()
    
    def force_open(self) -> None:
        """Manually force circuit breaker to OPEN state (blocks all requests)"""
        logger.warning("Force-opening circuit breaker", circuit=self.name)
        self._state = CircuitState.OPEN
        self._failure_count = self.config.failure_threshold
        self._success_count = 0
        self._last_failure_time = time.time()
        self._emit_state_metric()

    def _emit_state_metric(self) -> None:
        """Push current state to Prometheus gauge (best-effort)."""
        if _cb_state_gauge is not None:
            try:
                _cb_state_gauge.labels(circuit_name=self.name).set(
                    _STATE_CODE.get(self._state.value, -1)
                )
            except Exception:
                logger.debug("Failed to emit circuit breaker state metric", exc_info=True)

    def _emit_failure_metric(self) -> None:
        """Increment Prometheus failure counter (best-effort)."""
        if _cb_failures_counter is not None:
            try:
                _cb_failures_counter.labels(circuit_name=self.name).inc()
            except Exception:
                logger.debug("Failed to emit circuit breaker failure metric", exc_info=True)
    
    def get_stats(self) -> dict:
        """Get circuit breaker statistics"""
        return {
            "name": self.name,
            "state": self._state.value,
            "failure_count": self._failure_count,
            "success_count": self._success_count,
            "last_failure_time": self._last_failure_time,
        }


# Global registry of circuit breakers
_circuit_breakers: dict[str, CircuitBreaker] = {}


def get_circuit_breaker(
    name: str,
    config: Optional[CircuitBreakerConfig] = None
) -> CircuitBreaker:
    """
    Get or create a circuit breaker by name
    
    Args:
        name: Circuit breaker name
        config: Optional configuration
    
    Returns:
        CircuitBreaker instance
    """
    if name not in _circuit_breakers:
        _circuit_breakers[name] = CircuitBreaker(name, config)
    return _circuit_breakers[name]


def reset_all_circuit_breakers() -> None:
    """Reset all circuit breakers"""
    for breaker in _circuit_breakers.values():
        breaker.reset()


def get_all_circuit_breaker_stats() -> list[dict]:
    """Get statistics for all circuit breakers"""
    return [breaker.get_stats() for breaker in _circuit_breakers.values()]
