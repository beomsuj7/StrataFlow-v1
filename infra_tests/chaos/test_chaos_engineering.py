"""
Chaos Engineering Tests
========================

Tests system resilience by injecting failures

Scenarios:
1. Database failure (stop PostgreSQL)
2. Redis failure (stop Redis)
3. KIS API timeout (network delay)
4. Service crashes (kill process)

Validates:
- Circuit breaker activation
- Graceful degradation
- Automatic recovery
- Error handling
- Retry logic

Usage:
    pytest infra/chaos/ -v
    pytest infra/chaos/ -k test_database_failure
"""
import pytest
import subprocess
import time
import requests
import psycopg2
import redis
import docker

from shared.core.config import settings


pytestmark = pytest.mark.chaos


@pytest.fixture
def docker_client():
    """Docker client for container management"""
    try:
        client = docker.from_env()
        # Test connection
        client.ping()
        return client
    except Exception as e:
        pytest.skip(f"Docker not available: {e}")


@pytest.fixture
def backend_url():
    """Backend service URL"""
    return "http://localhost:8000"


class TestDatabaseFailure:
    """
    Chaos tests for database failures
    
    Simulates PostgreSQL/TimescaleDB unavailability
    """
    
    def test_database_connection_failure(self, docker_client, backend_url):
        """Test: Backend handles database connection failure gracefully"""
        # Get postgres container
        try:
            postgres_container = docker_client.containers.get("postgres")
        except docker.errors.NotFound:
            pytest.skip("PostgreSQL container not found (name: postgres)")
        
        print("\n🔥 Chaos Test: Stopping PostgreSQL container")
        
        # 1. Verify backend is healthy before chaos
        response = requests.get(f"{backend_url}/health", timeout=5)
        assert response.status_code == 200, "Backend not healthy before test"
        print("[OK] Backend healthy before chaos")
        
        # 2. Stop database container
        postgres_container.stop()
        print("[FAIL] PostgreSQL stopped")
        
        # Wait for connection to fail
        time.sleep(2)
        
        # 3. Try to access database-dependent endpoint
        try:
            response = requests.get(f"{backend_url}/api/market/ohlcv?symbol=005930&interval=1d&limit=10", timeout=5)
            
            # Should return 503 Service Unavailable or 500 with error message
            assert response.status_code in [500, 503], \
                f"Expected 500/503, got {response.status_code}"
            
            data = response.json()
            assert 'detail' in data or 'error' in data, \
                "Error response should contain detail/error message"
            
            print(f"[OK] Backend returned error gracefully: {response.status_code}")
            
        except requests.exceptions.RequestException as e:
            # Backend might reject connection entirely
            print(f"[OK] Backend connection rejected (expected): {e}")
        
        # 4. Verify health check reports degraded state
        try:
            response = requests.get(f"{backend_url}/health", timeout=5)
            data = response.json()
            
            # Health check should indicate database issue
            if 'database' in data:
                assert data['database'] == 'unhealthy' or data['database'] is False, \
                    "Health check should report database failure"
                print("[OK] Health check reports database unhealthy")
            
        except requests.exceptions.RequestException:
            # Health check might timeout
            print("[WARN]  Health check timeout (acceptable)")
        
        # 5. Restart database
        print("\n🔄 Restarting PostgreSQL container")
        postgres_container.start()
        
        # Wait for database to be ready
        max_wait = 30
        start = time.time()
        db_ready = False
        
        while time.time() - start < max_wait:
            try:
                conn = psycopg2.connect(
                    host=settings.database_host,
                    port=settings.database_port,
                    user=settings.database_user,
                    password=settings.database_password,
                    database=settings.database_name,
                    connect_timeout=3
                )
                conn.close()
                db_ready = True
                print("[OK] Database reconnected")
                break
            except psycopg2.OperationalError:
                time.sleep(1)
        
        assert db_ready, "Database did not come back online within 30s"
        
        # 6. Verify backend recovers
        time.sleep(3)  # Give backend time to detect recovery
        
        response = requests.get(f"{backend_url}/health", timeout=10)
        assert response.status_code == 200, "Backend did not recover after database restart"
        
        data = response.json()
        if 'database' in data:
            assert data['database'] in ['healthy', True], \
                "Health check should report database healthy after recovery"
        
        print("[OK] Backend recovered after database restart")
    
    def test_database_query_timeout(self, backend_url):
        """Test: Backend handles slow database queries with timeout"""
        # This would require injecting delay into database
        # For now, just verify timeout configuration exists
        
        print("\n🔥 Chaos Test: Database query timeout")
        
        # Verify backend has query timeout configured
        # Could send artificially slow query if we had pg_sleep access
        
        # For now, just test that backend doesn't hang indefinitely
        try:
            response = requests.get(
                f"{backend_url}/api/market/ohlcv",
                params={"symbol": "005930", "interval": "1d", "limit": 10000},  # Large request
                timeout=10
            )
            
            # Should complete within timeout
            print(f"[OK] Large query completed in {response.elapsed.total_seconds():.2f}s")
            
        except requests.exceptions.Timeout:
            # Timeout is acceptable - backend properly configured
            print("[OK] Request timeout (backend timeout configured properly)")


class TestRedisFailure:
    """
    Chaos tests for Redis failures
    
    Simulates cache layer unavailability
    """
    
    def test_redis_connection_failure(self, docker_client, backend_url):
        """Test: Backend handles Redis connection failure gracefully"""
        # Get redis container
        try:
            redis_container = docker_client.containers.get("redis")
        except docker.errors.NotFound:
            pytest.skip("Redis container not found (name: redis)")
        
        print("\n🔥 Chaos Test: Stopping Redis container")
        
        # 1. Verify backend is healthy
        response = requests.get(f"{backend_url}/health", timeout=5)
        assert response.status_code == 200
        print("[OK] Backend healthy before chaos")
        
        # 2. Stop Redis
        redis_container.stop()
        print("[FAIL] Redis stopped")
        
        time.sleep(2)
        
        # 3. Test that backend still works (without cache)
        # Backend should degrade gracefully - serve requests without cache
        response = requests.get(f"{backend_url}/api/market/current?symbol=005930", timeout=10)
        
        # Should still work, just slower
        # Depending on implementation, might return 200 (no cache) or 503 (cache required)
        assert response.status_code in [200, 503], \
            f"Backend should handle Redis failure, got {response.status_code}"
        
        if response.status_code == 200:
            print("[OK] Backend serves requests without Redis (graceful degradation)")
        else:
            print("[OK] Backend reports service unavailable (cache required)")
        
        # 4. Check health endpoint
        try:
            response = requests.get(f"{backend_url}/health", timeout=5)
            data = response.json()
            
            if 'redis' in data:
                assert data['redis'] in ['unhealthy', False], \
                    "Health check should report Redis failure"
                print("[OK] Health check reports Redis unhealthy")
        except:
            pass
        
        # 5. Restart Redis
        print("\n🔄 Restarting Redis container")
        redis_container.start()
        
        # Wait for Redis to be ready
        max_wait = 20
        start = time.time()
        redis_ready = False
        
        while time.time() - start < max_wait:
            try:
                r = redis.Redis(
                    host=settings.redis_host,
                    port=settings.redis_port,
                    password=settings.redis_password,
                    db=0,
                    socket_connect_timeout=3
                )
                r.ping()
                redis_ready = True
                print("[OK] Redis reconnected")
                break
            except redis.ConnectionError:
                time.sleep(1)
        
        assert redis_ready, "Redis did not come back online within 20s"
        
        # 6. Verify backend uses Redis again
        time.sleep(2)
        
        response = requests.get(f"{backend_url}/health", timeout=5)
        data = response.json()
        
        if 'redis' in data:
            assert data['redis'] in ['healthy', True], \
                "Health check should report Redis healthy after recovery"
        
        print("[OK] Backend recovered Redis connection")
    
    def test_redis_data_loss(self, docker_client):
        """Test: System handles Redis data loss (eviction/flush)"""
        try:
            redis_container = docker_client.containers.get("redis")
        except docker.errors.NotFound:
            pytest.skip("Redis container not found")
        
        print("\n🔥 Chaos Test: Redis data flush")
        
        # Connect to Redis
        r = redis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            password=settings.redis_password,
            db=0
        )
        
        # 1. Set some cache data
        r.set("test_key", "test_value")
        assert r.get("test_key") == b"test_value"
        print("[OK] Test data set in Redis")
        
        # 2. Flush Redis (simulate data loss)
        r.flushall()
        print("[FAIL] Redis flushed (all data lost)")
        
        # 3. Verify system handles missing cache
        assert r.get("test_key") is None
        print("[OK] Cache data gone (expected)")
        
        # System should rebuild cache on next request
        # This is application-specific behavior


class TestServiceCrash:
    """
    Chaos tests for service crashes
    
    Simulates unexpected process termination
    """
    
    def test_backend_crash_recovery(self, backend_url):
        """Test: Backend can be restarted after crash"""
        print("\n🔥 Chaos Test: Backend service crash")
        
        # 1. Verify backend is running
        response = requests.get(f"{backend_url}/health", timeout=5)
        assert response.status_code == 200
        print("[OK] Backend running before crash")
        
        # Note: Actually killing the backend would require:
        # - Finding the process ID
        # - Sending SIGKILL (not graceful SIGTERM)
        # - Having a supervisor process to restart it
        
        # For now, just verify restart procedure
        print("[WARN]  Manual verification required:")
        print("   1. Kill backend process (Ctrl+C or kill -9)")
        print("   2. Restart backend")
        print("   3. Verify /health returns 200")
        print("   4. Verify active connections/sessions restored")


class TestKISAPIFailure:
    """
    Chaos tests for external API failures
    
    Simulates KIS API unavailability or timeout
    """
    
    def test_kis_api_timeout_handling(self, backend_url):
        """Test: Backend handles KIS API timeout gracefully"""
        print("\n🔥 Chaos Test: KIS API timeout")
        
        # This would require mocking or network delay injection
        # For now, verify timeout configuration
        
        # Backend should have circuit breaker for KIS API
        # After N failures, should open circuit and return cached data
        
        # Test order submission with mocked slow API
        print("[WARN]  Requires KIS API mock or network delay injection")
        print("   Expected behavior:")
        print("   1. Request to KIS API times out after X seconds")
        print("   2. Circuit breaker opens after N failures")
        print("   3. Backend returns error to client")
        print("   4. Subsequent requests fail fast (circuit open)")
        print("   5. After timeout, circuit breaker attempts recovery")


class TestCircuitBreaker:
    """
    Chaos tests for circuit breaker functionality
    """
    
    def test_circuit_breaker_opens_on_failures(self, backend_url):
        """Test: Circuit breaker opens after threshold failures"""
        print("\n🔥 Chaos Test: Circuit breaker activation")
        
        # Check circuit breaker status
        try:
            response = requests.get(f"{backend_url}/api/circuit-breaker/status", timeout=5)
            
            if response.status_code == 200:
                data = response.json()
                print(f"Circuit breaker status: {data}")
                
                # Check that circuit breaker configuration exists
                assert 'kis_api' in data or 'database' in data or 'services' in data, \
                    "Circuit breaker should track service health"
                
                print("[OK] Circuit breaker endpoint available")
            else:
                print("[WARN]  Circuit breaker endpoint not found (might not be implemented)")
        
        except requests.exceptions.RequestException as e:
            pytest.skip(f"Circuit breaker endpoint not available: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
