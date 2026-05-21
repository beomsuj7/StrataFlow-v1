"""
System Health Check Service
Detailed health monitoring for all system components
"""
from decimal import Decimal
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field
import time
import psutil
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from shared.core.logger import get_logger
from shared.core.config import settings
from app.infrastructure.cache.cache import CacheService
from shared.core.resilience.circuit_breaker import get_all_circuit_breaker_stats
from shared.core.timezone import KST

logger = get_logger(__name__)


class CircuitBreakerStatus(BaseModel):
    """Circuit breaker status"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "database",
                "state": "CLOSED",
                "failure_count": 0,
                "success_count": 0,
                "last_failure_time": None
            }
        },
    )

    name: str = Field(..., description="Circuit breaker name")
    state: str = Field(..., description="CLOSED, OPEN, or HALF_OPEN")
    failure_count: int = Field(..., description="Number of consecutive failures")
    success_count: int = Field(..., description="Number of consecutive successes (in HALF_OPEN)")
    last_failure_time: Optional[float] = Field(None, description="Unix timestamp of last failure")


class ComponentHealth(BaseModel):
    """Health status for a single component"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy",
                "latency_ms": 5.2,
                "message": "Connection pool healthy",
                "details": {
                    "pool_size": 20,
                    "active_connections": 3
                }
            }
        },
    )

    status: str = Field(..., description="healthy, degraded, or unhealthy")
    latency_ms: Optional[float] = Field(None, description="Response latency in milliseconds")
    message: Optional[str] = Field(None, description="Additional status message")
    details: Dict[str, Any] = Field(default_factory=dict, description="Component-specific details")


class SystemMetrics(BaseModel):
    """System-level metrics"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "cpu_percent": 45.2,
                "memory_percent": 62.8,
                "memory_available_mb": 2048.5,
                "disk_percent": 35.4,
                "disk_available_gb": 120.3
            }
        },
    )

    cpu_percent: float = Field(..., description="CPU usage percentage")
    memory_percent: float = Field(..., description="Memory usage percentage")
    memory_available_mb: float = Field(..., description="Available memory in MB")
    disk_percent: float = Field(..., description="Disk usage percentage")
    disk_available_gb: float = Field(..., description="Available disk space in GB")


class DetailedHealthResponse(BaseModel):
    """Detailed health check response"""
    
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "overall_status": "healthy",
                "timestamp": "2024-01-01T10:00:00Z",
                "uptime_seconds": 3600.5,
                "database": {
                    "status": "healthy",
                    "latency_ms": 5.2,
                    "message": "Connection pool healthy"
                },
                "redis": {
                    "status": "healthy",
                    "latency_ms": 1.8,
                    "message": "Cache operational"
                },
                "elasticsearch": {
                    "status": "healthy",
                    "latency_ms": 12.3,
                    "message": "Index available"
                },
                "kis_api": {
                    "status": "degraded",
                    "latency_ms": 150.0,
                    "message": "Simulation mode active"
                },
                "circuit_breakers": [
                    {
                        "name": "database",
                        "state": "CLOSED",
                        "failure_count": 0,
                        "success_count": 0,
                        "last_failure_time": None
                    },
                    {
                        "name": "kis_api",
                        "state": "OPEN",
                        "failure_count": 5,
                        "success_count": 0,
                        "last_failure_time": 1704096000.0
                    }
                ],
                "system": {
                    "cpu_percent": 45.2,
                    "memory_percent": 62.8,
                    "memory_available_mb": 2048.5,
                    "disk_percent": 35.4,
                    "disk_available_gb": 120.3
                },
                "healthy_components": 3,
                "total_components": 4,
                "has_open_circuit_breakers": True
            }
        },
    )

    overall_status: str = Field(..., description="Overall system status")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(KST), description="Health check timestamp")
    uptime_seconds: float = Field(..., description="System uptime in seconds")
    
    # Component health
    database: ComponentHealth
    redis: ComponentHealth
    elasticsearch: Optional[ComponentHealth] = None
    kis_api: ComponentHealth
    
    # Circuit breakers
    circuit_breakers: List[CircuitBreakerStatus] = Field(
        default_factory=list,
        description="Circuit breaker statuses for resilience monitoring"
    )
    
    # System metrics
    system: SystemMetrics
    
    # Summary
    healthy_components: int = Field(..., description="Number of healthy components")
    total_components: int = Field(..., description="Total number of components")
    has_open_circuit_breakers: bool = Field(
        False,
        description="True if any circuit breakers are OPEN (partial outage)"
    )


class HealthCheckService:
    """
    Service for detailed system health monitoring
    
    Checks:
    - Database connection and latency
    - Redis connection and queue metrics
    - Elasticsearch status and disk space
    - KIS API connectivity
    - System resources (CPU, memory, disk)
    """
    
    # Track startup time for uptime calculation (set once at class load = first import)
    _startup_time: float = 0.0
    
    def __init__(self, db_session: Optional[AsyncSession] = None, redis_cache: Optional[CacheService] = None):
        """
        Initialize health check service
        
        Args:
            db_session: Database session for health checks
            redis_cache: Redis cache instance for health checks
        """
        if HealthCheckService._startup_time == 0.0:
            HealthCheckService._startup_time = time.time()
        self.db_session = db_session
        self.redis_cache = redis_cache
    
    async def check_health(self) -> DetailedHealthResponse:
        """
        Perform comprehensive health check
        
        Returns:
            DetailedHealthResponse with all component statuses
        """
        logger.info("Starting detailed health check")
        
        # Check all components in parallel
        db_health = await self._check_database()
        redis_health = await self._check_redis()
        
        # Skip external services in test environment
        import os
        is_test_env = os.environ.get('ENV') == 'test' or os.environ.get('ENVIRONMENT') == 'test'
        if is_test_env:
            es_health = None
            # Return deterministic KIS API status in test mode
            # (avoids hanging on real KIS API connection)
            is_simulation = settings.kis_mode != "real"
            kis_health = ComponentHealth(
                status="degraded" if is_simulation else "healthy",
                latency_ms=0.0,
                message="KIS API connected (simulation mode)" if is_simulation else "KIS API connected",
                details={
                    "kis_mode": settings.kis_mode,
                    "base_url": settings.kis_base_url,
                    "simulation_mode": is_simulation,
                }
            )
        else:
            es_health = await self._check_elasticsearch()
            kis_health = await self._check_kis_api()
        system_metrics = self._get_system_metrics()
        
        # Count healthy components
        # KIS API is excluded from overall status when not running in real
        # mode (kis_mode != "real") because network may be intentionally blocked.
        core_components = [db_health, redis_health]
        if es_health:
            core_components.append(es_health)
        if settings.kis_mode == "real":
            core_components.append(kis_health)
        
        healthy_count = sum(1 for c in core_components if c.status == "healthy")
        total_count = len(core_components)
        
        # Get circuit breaker statuses
        cb_stats = get_all_circuit_breaker_stats()
        circuit_breakers = [
            CircuitBreakerStatus(
                name=cb["name"],
                state=cb["state"],
                failure_count=cb["failure_count"],
                success_count=cb["success_count"],
                last_failure_time=cb["last_failure_time"]
            )
            for cb in cb_stats
        ]
        has_open_breakers = any(cb.state == "OPEN" for cb in circuit_breakers)
        
        # Determine overall status
        if healthy_count == total_count and not has_open_breakers:
            overall_status = "healthy"
        elif healthy_count >= total_count / 2 or has_open_breakers:
            overall_status = "degraded"  # Partial outage if any breaker is open
        else:
            overall_status = "unhealthy"
        
        # Calculate uptime
        uptime = time.time() - self._startup_time
        
        logger.info(
            f"Health check completed: {overall_status} ({healthy_count}/{total_count} components healthy, {len(circuit_breakers)} circuit breakers, {sum(1 for cb in circuit_breakers if cb.state == 'OPEN')} open)"
        )
        
        return DetailedHealthResponse(
            overall_status=overall_status,
            timestamp=datetime.now(KST),
            uptime_seconds=uptime,
            database=db_health,
            redis=redis_health,
            elasticsearch=es_health,
            kis_api=kis_health,
            circuit_breakers=circuit_breakers,
            system=system_metrics,
            healthy_components=healthy_count,
            total_components=total_count,
            has_open_circuit_breakers=has_open_breakers
        )
    
    async def _check_database(self) -> ComponentHealth:
        """Check database health and latency"""
        try:
            if not self.db_session:
                return ComponentHealth(
                    status="unhealthy",
                    message="No database session provided"
                )
            
            start_time = time.time()
            
            # Execute simple query to measure latency
            await self.db_session.execute(text("SELECT 1"))
            
            latency_ms = (time.time() - start_time) * 1000
            
            # Get connection pool stats (if available)
            pool_size = settings.database_pool_size
            
            return ComponentHealth(
                status="healthy" if latency_ms < 100 else "degraded",
                latency_ms=round(latency_ms, 2),
                message="Database connection healthy",
                details={
                    "pool_size": pool_size,
                    "latency_threshold_ms": 100
                }
            )
            
        except Exception as e:
            logger.error(f"Database health check failed: {e}")
            return ComponentHealth(
                status="unhealthy",
                message=f"Database error: {str(e)}"
            )
    
    async def _check_redis(self) -> ComponentHealth:
        """Check Redis health and queue metrics"""
        try:
            if not self.redis_cache:
                return ComponentHealth(
                    status="unhealthy",
                    message="No Redis cache provided"
                )
            
            start_time = time.time()
            
            # Test Redis with ping and set/get
            await self.redis_cache.set("health_check", "ok", ttl=5)
            await self.redis_cache.get("health_check")
            
            latency_ms = (time.time() - start_time) * 1000
            
            # Get Redis info (memory, keys, connections)
            info = await self.redis_cache.get_info()
            db_size = await self.redis_cache.get_db_size()
            queue_sizes = await self.redis_cache.get_queue_sizes()
            
            # Extract key metrics from info
            memory_used_mb = info.get("used_memory", 0) / (1024 ** 2)
            memory_peak_mb = info.get("used_memory_peak", 0) / (1024 ** 2)
            connected_clients = info.get("connected_clients", 0)
            total_commands = info.get("total_commands_processed", 0)
            
            # Calculate total queue size
            total_queue_size = sum(queue_sizes.values())
            
            # Determine status based on queue size and latency
            if latency_ms > 100 or total_queue_size > 10000:
                status = "degraded"
            elif latency_ms < 50:
                status = "healthy"
            else:
                status = "degraded"
            
            details = {
                "latency_threshold_ms": 50,
                "db_size": db_size,
                "memory_used_mb": round(memory_used_mb, 2),
                "memory_peak_mb": round(memory_peak_mb, 2),
                "connected_clients": connected_clients,
                "total_commands": total_commands,
                "total_queue_size": total_queue_size,
                "queues": {k: v for k, v in list(queue_sizes.items())[:5]}  # Show top 5 queues
            }
            
            return ComponentHealth(
                status=status,
                latency_ms=round(latency_ms, 2),
                message=f"Redis operational (keys: {db_size}, queues: {total_queue_size})",
                details=details
            )
            
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            return ComponentHealth(
                status="unhealthy",
                message=f"Redis error: {str(e)}"
            )
    
    async def _check_elasticsearch(self) -> Optional[ComponentHealth]:
        """Check Elasticsearch health and disk space"""
        # Elasticsearch is optional - return None if not available or takes too long
        try:
            import asyncio
            
            # Run ES check with 3 second timeout
            return await asyncio.wait_for(self._check_elasticsearch_internal(), timeout=3.0)
        except asyncio.TimeoutError:
            logger.warning("Elasticsearch health check timed out (optional)")
            return None
        except Exception as e:
            logger.warning(f"Elasticsearch health check failed (optional): {e}")
            return None
    
    async def _check_elasticsearch_internal(self) -> Optional[ComponentHealth]:
        """Internal ES check without timeout wrapper"""
        try:
            from app.infrastructure.external.connections import ElasticsearchConnectionManager
            
            start_time = time.time()
            
            # Create manager with minimal retries for testing
            es_manager = ElasticsearchConnectionManager(max_retries=1, retry_delay=1)
            client = es_manager.get_client()
            
            # Check cluster health
            health = client.cluster.health()
            latency_ms = (time.time() - start_time) * 1000
            
            # Get disk space info
            stats = client.cluster.stats()
            fs_data = stats.get("nodes", {}).get("fs", {})
            available_gb = fs_data.get("available_in_bytes", 0) / (1024 ** 3)
            total_gb = fs_data.get("total_in_bytes", 1) / (1024 ** 3)
            disk_percent = ((total_gb - available_gb) / total_gb * 100) if total_gb > 0 else 0
            
            status_map = {
                "green": "healthy",
                "yellow": "degraded",
                "red": "unhealthy"
            }
            
            es_status = status_map.get(health.get("status", "red"), "unhealthy")
            
            # Single-node clusters always report yellow (no replica targets).
            # Treat yellow as healthy when there is only one node.
            num_nodes = health.get("number_of_nodes", 1)
            if es_status == "degraded" and num_nodes <= 1:
                es_status = "healthy"
            
            return ComponentHealth(
                status=es_status,
                latency_ms=round(latency_ms, 2),
                message=f"Elasticsearch cluster {health.get('status', 'unknown')}",
                details={
                    "cluster_status": health.get("status"),
                    "number_of_nodes": health.get("number_of_nodes"),
                    "disk_available_gb": round(available_gb, 2),
                    "disk_usage_pct": round(disk_percent, 2)
                }
            )
            
        except Exception as e:
            logger.warning(f"Elasticsearch health check failed (optional): {e}")
            return None
    
    async def _check_kis_api(self) -> ComponentHealth:
        """Check KIS API connectivity with timeout protection."""
        try:
            import asyncio
            return await asyncio.wait_for(self._check_kis_api_internal(), timeout=5.0)
        except asyncio.TimeoutError:
            logger.warning("KIS API health check timed out after 5s")
            is_simulation = settings.kis_mode != "real"
            return ComponentHealth(
                status="degraded",
                latency_ms=5000.0,
                message="KIS API check timed out (simulation mode)" if is_simulation else "KIS API check timed out",
                details={
                    "kis_mode": settings.kis_mode,
                    "simulation_mode": is_simulation,
                    "timeout": True,
                }
            )
        except Exception as e:
            logger.error(f"KIS API health check failed: {e}")
            return ComponentHealth(
                status="unhealthy",
                message=f"KIS API error: {str(e)}",
                details={
                    "kis_mode": settings.kis_mode
                }
            )

    async def _check_kis_api_internal(self) -> ComponentHealth:
        """Internal KIS API check without timeout wrapper.

        Previous implementation only opened an ``httpx.AsyncClient`` and called
        ``AuthManager.initialize()`` which silently swallows all exceptions.
        This caused the health check to report **"healthy"** even when the KIS
        API server was completely unreachable.

        Fixed approach:
        1. Create client & attempt authentication.
        2. Verify that a valid access token was actually obtained.
        3. If token acquisition failed, report ``degraded`` (not ``healthy``).
        """
        try:
            from shared.clients.kis.client import KISAPIClient
            from shared.clients.kis.auth import get_auth_manager

            start_time = time.time()

            auth_mgr = get_auth_manager()
            async with KISAPIClient() as client:
                # After connect(), check if a valid token was actually obtained.
                # AuthManager.initialize() swallows errors silently, so we must
                # verify the token state explicitly.
                has_valid_token = auth_mgr.is_token_valid()

            latency_ms = (time.time() - start_time) * 1000
            is_simulation = settings.kis_mode != "real"

            if not has_valid_token:
                # Client opened OK but no valid token -- KIS auth failed silently
                return ComponentHealth(
                    status="unhealthy",
                    latency_ms=round(latency_ms, 2),
                    message="KIS API 인증 실패 -- 토큰을 발급받지 못했습니다"
                           + (" (모의투자)" if is_simulation else ""),
                    details={
                        "kis_mode": settings.kis_mode,
                        "base_url": settings.kis_base_url,
                        "simulation_mode": is_simulation,
                        "token_valid": False,
                    }
                )

            message = "KIS API connected (simulation mode)" if is_simulation else "KIS API connected"

            return ComponentHealth(
                status="healthy",
                latency_ms=round(latency_ms, 2),
                message=message,
                details={
                    "kis_mode": settings.kis_mode,
                    "base_url": settings.kis_base_url,
                    "simulation_mode": is_simulation,
                    "token_valid": True,
                }
            )

        except Exception as e:
            logger.error(f"KIS API health check failed: {e}")
            return ComponentHealth(
                status="unhealthy",
                message=f"KIS API error: {str(e)}",
                details={
                    "kis_mode": settings.kis_mode
                }
            )

    def _get_system_metrics(self) -> SystemMetrics:
        """Get system resource metrics"""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=0.1)
            
            # Memory usage
            memory = psutil.virtual_memory()
            memory_percent = memory.percent
            memory_available_mb = memory.available / (1024 ** 2)
            
            # Disk usage
            disk = psutil.disk_usage('/')
            disk_percent = disk.percent
            disk_available_gb = disk.free / (1024 ** 3)
            
            return SystemMetrics(
                cpu_percent=round(cpu_percent, 2),
                memory_percent=round(memory_percent, 2),
                memory_available_mb=round(memory_available_mb, 2),
                disk_percent=round(disk_percent, 2),
                disk_available_gb=round(disk_available_gb, 2)
            )
            
        except Exception as e:
            logger.error(f"Failed to get system metrics: {e}")
            # Return default values on error
            return SystemMetrics(
                cpu_percent=0.0,
                memory_percent=0.0,
                memory_available_mb=0.0,
                disk_percent=0.0,
                disk_available_gb=0.0
            )
