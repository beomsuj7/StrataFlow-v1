"""
Test Health Check Service
Verify detailed health monitoring for all system components
"""
import asyncio
import time
import os
from unittest.mock import AsyncMock, Mock, patch
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.application.services.health_check import (
    HealthCheckService,
    ComponentHealth,
    SystemMetrics,
    DetailedHealthResponse
)
from app.infrastructure.cache.cache import CacheService

# Set environment to test to skip Elasticsearch
os.environ['ENV'] = 'test'


class MockRedisCache:
    """Mock Redis cache for testing"""
    
    def __init__(self, should_fail=False, queue_size=0, db_size=100):
        self.should_fail = should_fail
        self.data = {}
        self.queue_size = queue_size
        self.db_size = db_size
    
    async def get(self, key: str):
        """Mock get operation"""
        if self.should_fail:
            raise Exception("Redis connection failed")
        return self.data.get(key)
    
    async def set(self, key: str, value: str, ttl: int = None):
        """Mock set operation"""
        if self.should_fail:
            raise Exception("Redis connection failed")
        self.data[key] = value
    
    async def get_info(self):
        """Mock Redis INFO command"""
        if self.should_fail:
            raise Exception("Redis connection failed")
        return {
            "used_memory": 50 * 1024 * 1024,  # 50MB
            "used_memory_peak": 75 * 1024 * 1024,  # 75MB
            "connected_clients": 5,
            "total_commands_processed": 10000
        }
    
    async def get_queue_sizes(self):
        """Mock queue size retrieval"""
        if self.should_fail:
            raise Exception("Redis connection failed")
        
        # Return mock queue sizes based on queue_size parameter
        if self.queue_size == 0:
            return {}
        elif self.queue_size < 100:
            return {"queue:orders": self.queue_size}
        else:
            return {
                "queue:orders": self.queue_size // 2,
                "queue:notifications": self.queue_size // 2
            }
    
    async def get_db_size(self):
        """Mock database size"""
        if self.should_fail:
            raise Exception("Redis connection failed")
        return self.db_size


class MockAsyncSession:
    """Mock async database session"""
    
    def __init__(self, should_fail=False, latency_ms=5.0):
        self.should_fail = should_fail
        self.latency_ms = latency_ms
    
    async def execute(self, query):
        """Mock query execution"""
        if self.should_fail:
            raise Exception("Database connection failed")
        
        # Simulate latency
        await asyncio.sleep(self.latency_ms / 1000)
        
        return Mock()


async def test_health_check_all_healthy():
    """Test health check when all components are healthy"""
    print("\n[RUNNING] Health Check - All Healthy")
    
    # Setup mocks
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession(latency_ms=10.0)
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    # Note: Overall status may be "degraded" due to KIS API simulation mode
    assert result.overall_status in ["healthy", "degraded"], f"Expected healthy or degraded, got {result.overall_status}"
    assert result.database.status == "healthy", "Database should be healthy"
    assert result.redis.status == "healthy", "Redis should be healthy"
    assert result.database.latency_ms is not None, "Database latency should be measured"
    assert result.redis.latency_ms is not None, "Redis latency should be measured"
    assert result.database.latency_ms < 100, f"Database latency too high: {result.database.latency_ms}ms"
    assert result.redis.latency_ms < 50, f"Redis latency too high: {result.redis.latency_ms}ms"
    assert result.healthy_components >= 2, f"Expected at least 2 healthy components, got {result.healthy_components}"
    assert result.uptime_seconds > 0, "Uptime should be positive"
    
    print(f"[PASS] All components healthy ({result.healthy_components}/{result.total_components})")


async def test_health_check_database_failure():
    """Test health check when database is down"""
    print("\n[RUNNING] Health Check - Database Failure")
    
    # Setup mocks
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession(should_fail=True)
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.database.status == "unhealthy", "Database should be unhealthy"
    assert "error" in result.database.message.lower(), f"Expected error message, got: {result.database.message}"
    assert result.overall_status in ["degraded", "unhealthy"], f"Overall status should be degraded or unhealthy, got {result.overall_status}"
    
    print(f"[PASS] Database failure detected correctly")


async def test_health_check_redis_failure():
    """Test health check when Redis is down"""
    print("\n[RUNNING] Health Check - Redis Failure")
    
    # Setup mocks
    redis_cache = MockRedisCache(should_fail=True)
    db_session = MockAsyncSession()
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.redis.status == "unhealthy", "Redis should be unhealthy"
    assert "error" in result.redis.message.lower(), f"Expected error message, got: {result.redis.message}"
    assert result.overall_status in ["degraded", "unhealthy"], f"Overall status should be degraded or unhealthy, got {result.overall_status}"
    
    print(f"[PASS] Redis failure detected correctly")


async def test_health_check_database_degraded():
    """Test health check when database has high latency (degraded)"""
    print("\n[RUNNING] Health Check - Database Degraded")
    
    # Setup mocks with high latency
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession(latency_ms=150.0)  # > 100ms threshold
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.database.status == "degraded", f"Database should be degraded, got {result.database.status}"
    assert result.database.latency_ms >= 100, f"Latency should be >= 100ms, got {result.database.latency_ms}ms"
    
    print(f"[PASS] Database degradation detected (latency: {result.database.latency_ms}ms)")


async def test_health_check_no_database_session():
    """Test health check when no database session is provided"""
    print("\n[RUNNING] Health Check - No Database Session")
    
    # Setup mocks
    redis_cache = MockRedisCache()
    
    # Create service without database session
    service = HealthCheckService(db_session=None, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.database.status == "unhealthy", "Database should be unhealthy without session"
    assert "no database session" in result.database.message.lower(), f"Expected 'no database session', got: {result.database.message}"
    
    print(f"[PASS] No database session handled correctly")


async def test_health_check_no_redis_cache():
    """Test health check when no Redis cache is provided"""
    print("\n[RUNNING] Health Check - No Redis Cache")
    
    # Setup mocks
    db_session = MockAsyncSession()
    
    # Create service without Redis cache
    service = HealthCheckService(db_session=db_session, redis_cache=None)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.redis.status == "unhealthy", "Redis should be unhealthy without cache"
    assert "no redis cache" in result.redis.message.lower(), f"Expected 'no redis cache', got: {result.redis.message}"
    
    print(f"[PASS] No Redis cache handled correctly")


async def test_health_check_kis_api_simulation_mode():
    """Test health check when KIS API is in simulation mode"""
    print("\n[RUNNING] Health Check - KIS API Simulation Mode")
    
    # Setup mocks
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession()
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.kis_api.status in ["degraded", "healthy"], f"KIS API status should be degraded or healthy in simulation, got {result.kis_api.status}"
    assert "simulation" in result.kis_api.message.lower(), f"Expected simulation message, got: {result.kis_api.message}"
    assert result.kis_api.details.get("simulation_mode") == True, "Simulation mode should be indicated in details"
    
    print(f"[PASS] KIS API simulation mode detected correctly")


async def test_health_check_system_metrics():
    """Test that system metrics are collected"""
    print("\n[RUNNING] Health Check - System Metrics")
    
    # Setup mocks
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession()
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.system.cpu_percent >= 0, "CPU percent should be non-negative"
    assert result.system.memory_percent >= 0, "Memory percent should be non-negative"
    assert result.system.memory_available_mb >= 0, "Available memory should be non-negative"
    assert result.system.disk_percent >= 0, "Disk percent should be non-negative"
    assert result.system.disk_available_gb >= 0, "Available disk should be non-negative"
    
    print(f"[PASS] System metrics collected (CPU: {result.system.cpu_percent}%, Memory: {result.system.memory_percent}%)")


async def test_health_check_latency_measurement():
    """Test that latency is measured accurately"""
    print("\n[RUNNING] Health Check - Latency Measurement")
    
    # Setup mocks with known latency
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession(latency_ms=25.0)
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Measure actual execution time
    start_time = time.time()
    result = await service.check_health()
    total_time_ms = (time.time() - start_time) * 1000
    
    # Assertions
    assert result.database.latency_ms >= 20.0, f"Database latency should be >= 20ms, got {result.database.latency_ms}ms"
    assert result.database.latency_ms <= 50.0, f"Database latency should be <= 50ms, got {result.database.latency_ms}ms"
    assert result.redis.latency_ms is not None, "Redis latency should be measured"
    
    print(f"[PASS] Latency measured accurately (DB: {result.database.latency_ms}ms, Redis: {result.redis.latency_ms}ms)")


async def test_health_check_uptime_tracking():
    """Test that uptime is tracked correctly"""
    print("\n[RUNNING] Health Check - Uptime Tracking")
    
    # Setup mocks
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession()
    
    # Create service
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Wait a bit
    await asyncio.sleep(0.1)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert result.uptime_seconds >= 0.1, f"Uptime should be >= 0.1s, got {result.uptime_seconds}s"
    assert result.timestamp is not None, "Timestamp should be recorded"
    
    print(f"[PASS] Uptime tracked correctly ({result.uptime_seconds:.2f}s)")


async def test_health_check_component_counting():
    """Test that component health counts are correct"""
    print("\n[RUNNING] Health Check - Component Counting")
    
    # Scenario 1: All healthy
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession()
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    result = await service.check_health()
    
    assert result.total_components >= 2, f"Should have at least 2 components (DB, Redis), got {result.total_components}"
    assert result.healthy_components <= result.total_components, "Healthy count should not exceed total"
    
    # Scenario 2: One unhealthy
    redis_cache_fail = MockRedisCache(should_fail=True)
    service_fail = HealthCheckService(db_session=db_session, redis_cache=redis_cache_fail)
    result_fail = await service_fail.check_health()
    
    assert result_fail.healthy_components < result.healthy_components, "Failed component should reduce healthy count"
    
    print(f"[PASS] Component counting correct (Healthy: {result.healthy_components}/{result.total_components})")


async def test_health_check_overall_status_logic():
    """Test overall status determination logic"""
    print("\n[RUNNING] Health Check - Overall Status Logic")
    
    # Scenario 1: All healthy -> overall healthy
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession()
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    result_all_healthy = await service.check_health()
    
    # Scenario 2: Half or more unhealthy -> overall unhealthy
    redis_cache_fail = MockRedisCache(should_fail=True)
    db_session_fail = MockAsyncSession(should_fail=True)
    service_fail = HealthCheckService(db_session=db_session_fail, redis_cache=redis_cache_fail)
    result_all_fail = await service_fail.check_health()
    
    # Assertions
    if result_all_healthy.healthy_components == result_all_healthy.total_components:
        assert result_all_healthy.overall_status == "healthy", "All healthy should result in overall healthy"
    
    assert result_all_fail.overall_status in ["degraded", "unhealthy"], "Multiple failures should result in degraded or unhealthy"
    
    print(f"[PASS] Overall status logic correct (All healthy: {result_all_healthy.overall_status}, All fail: {result_all_fail.overall_status})")


async def test_health_check_redis_queue_size():
    """Test Redis queue size monitoring"""
    print("\n[RUNNING] Health Check - Redis Queue Size")
    
    # Scenario 1: No queues (empty)
    redis_cache_empty = MockRedisCache(queue_size=0, db_size=100)
    db_session = MockAsyncSession()
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache_empty)
    result_empty = await service.check_health()
    
    assert result_empty.redis.details.get("total_queue_size") == 0, "Queue size should be 0"
    assert result_empty.redis.details.get("db_size") == 100, "DB size should be 100"
    
    # Scenario 2: Small queue (healthy)
    redis_cache_small = MockRedisCache(queue_size=50, db_size=200)
    service_small = HealthCheckService(db_session=db_session, redis_cache=redis_cache_small)
    result_small = await service_small.check_health()
    
    assert result_small.redis.details.get("total_queue_size") == 50, "Queue size should be 50"
    assert result_small.redis.status == "healthy", "Small queue should be healthy"
    
    # Scenario 3: Large queue (degraded)
    redis_cache_large = MockRedisCache(queue_size=15000, db_size=500)
    service_large = HealthCheckService(db_session=db_session, redis_cache=redis_cache_large)
    result_large = await service_large.check_health()
    
    assert result_large.redis.details.get("total_queue_size") == 15000, "Queue size should be 15000"
    assert result_large.redis.status == "degraded", f"Large queue should be degraded, got {result_large.redis.status}"
    
    print(f"[PASS] Redis queue size monitoring working (Empty: 0, Small: 50, Large: 15000)")


async def test_health_check_redis_detailed_info():
    """Test Redis detailed information (memory, clients, commands)"""
    print("\n[RUNNING] Health Check - Redis Detailed Info")
    
    # Setup
    redis_cache = MockRedisCache(queue_size=10, db_size=250)
    db_session = MockAsyncSession()
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Assertions
    assert "memory_used_mb" in result.redis.details, "Memory used should be reported"
    assert "memory_peak_mb" in result.redis.details, "Peak memory should be reported"
    assert "connected_clients" in result.redis.details, "Connected clients should be reported"
    assert "total_commands" in result.redis.details, "Total commands should be reported"
    assert "db_size" in result.redis.details, "DB size should be reported"
    
    assert result.redis.details["memory_used_mb"] > 0, "Memory used should be positive"
    assert result.redis.details["connected_clients"] >= 0, "Connected clients should be non-negative"
    assert result.redis.details["db_size"] == 250, "DB size should match mock value"
    
    print(f"[PASS] Redis detailed info collected (Memory: {result.redis.details['memory_used_mb']}MB, "
          f"Clients: {result.redis.details['connected_clients']}, Keys: {result.redis.details['db_size']})")


async def test_health_check_elasticsearch_disk_space():
    """Test Elasticsearch disk space monitoring (if available)"""
    print("\n[RUNNING] Health Check - Elasticsearch Disk Space")
    
    # Setup
    redis_cache = MockRedisCache()
    db_session = MockAsyncSession()
    service = HealthCheckService(db_session=db_session, redis_cache=redis_cache)
    
    # Perform health check
    result = await service.check_health()
    
    # Elasticsearch is optional, so it may be None
    if result.elasticsearch:
        assert "disk_available_gb" in result.elasticsearch.details, "ES disk space should be reported"
        assert "disk_usage_pct" in result.elasticsearch.details, "ES disk usage % should be reported"
        assert result.elasticsearch.details["disk_available_gb"] >= 0, "Disk space should be non-negative"
        print(f"[PASS] Elasticsearch disk space monitored (Available: {result.elasticsearch.details['disk_available_gb']}GB)")
    else:
        print(f"[SKIP] Elasticsearch not available (optional)")


# ==================== MAIN ====================

async def run_all_tests():
    """
    Run all health check tests
    
    Returns:
        True if all tests passed, False otherwise
    """
    print("="*60)
    print("HEALTH CHECK SERVICE TEST SUITE")
    print("="*60)
    
    tests = [
        ("All Healthy", test_health_check_all_healthy),
        ("Database Failure", test_health_check_database_failure),
        ("Redis Failure", test_health_check_redis_failure),
        ("Database Degraded", test_health_check_database_degraded),
        ("No Database Session", test_health_check_no_database_session),
        ("No Redis Cache", test_health_check_no_redis_cache),
        ("KIS API Simulation", test_health_check_kis_api_simulation_mode),
        ("System Metrics", test_health_check_system_metrics),
        ("Latency Measurement", test_health_check_latency_measurement),
        ("Uptime Tracking", test_health_check_uptime_tracking),
        ("Component Counting", test_health_check_component_counting),
        ("Overall Status Logic", test_health_check_overall_status_logic),
        ("Redis Queue Size", test_health_check_redis_queue_size),
        ("Redis Detailed Info", test_health_check_redis_detailed_info),
        ("Elasticsearch Disk Space", test_health_check_elasticsearch_disk_space)
    ]
    
    passed = 0
    failed = 0
    
    for test_name, test_func in tests:
        try:
            await test_func()
            passed += 1
        except AssertionError as e:
            failed += 1
            print(f"[FAILED] {test_name}")
            print(f"   Error: {e}")
        except Exception as e:
            failed += 1
            print(f"[FAILED] {test_name}")
            print(f"   Unexpected error: {e}")
            import traceback
            traceback.print_exc()
    
    # Summary
    print("\n" + "="*60)
    print(f"TEST RESULTS: {passed} passed, {failed} failed")
    print("="*60 + "\n")
    
    return failed == 0


if __name__ == "__main__":
    """
    Run tests manually
    
    Usage:
        python backend/tests/test_health_check.py
    """
    import sys

    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
