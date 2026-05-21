"""
Complete Circuit Breaker API Integration Tests
Tests comprehensive circuit breaker management and monitoring
"""
import pytest
import asyncio
from httpx import AsyncClient
from fastapi import status
from shared.core.resilience.circuit_breaker import (
    get_circuit_breaker,
    get_all_circuit_breaker_stats,
    reset_all_circuit_breakers,
    CircuitState,
    CircuitBreakerConfig,
    _circuit_breakers
)



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.fixture(autouse=True)
async def setup_circuit_breakers():
    """Setup test circuit breakers before each test"""
    # Clear existing breakers
    _circuit_breakers.clear()
    
    # Create test breakers in different states
    healthy_breaker = get_circuit_breaker("database", CircuitBreakerConfig(failure_threshold=3))
    healthy_breaker.reset()
    
    failing_breaker = get_circuit_breaker("kis_api", CircuitBreakerConfig(failure_threshold=2))
    failing_breaker._failure_count = 2
    failing_breaker._state = CircuitState.OPEN
    failing_breaker._last_failure_time = asyncio.get_event_loop().time()
    
    recovering_breaker = get_circuit_breaker("redis", CircuitBreakerConfig(failure_threshold=3))
    recovering_breaker._failure_count = 3
    recovering_breaker._state = CircuitState.HALF_OPEN
    recovering_breaker._last_failure_time = asyncio.get_event_loop().time() - 65
    
    yield
    
    # Cleanup
    _circuit_breakers.clear()


@pytest.mark.integration
@pytest.mark.priority("P2")
class TestCircuitBreakerStatusAPI:
    """Test circuit breaker status retrieval endpoints"""
    
    async def test_get_all_circuit_breaker_statuses(self, authenticated_client: AsyncClient):
        """Test retrieving all circuit breaker statuses"""
        response = await authenticated_client.get("/api/v1/circuit-breaker/status")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        # Verify structure
        assert "count" in data
        assert "circuit_breakers" in data
        
        # Should have 3 breakers from setup
        assert data["count"] >= 3
        
        # Check individual breaker structure
        for breaker in data["circuit_breakers"]:
            assert "name" in breaker
            assert "state" in breaker
            assert "failure_count" in breaker
            assert "success_count" in breaker
            assert "is_open" in breaker
            assert "is_closed" in breaker
            assert breaker["state"] in ["OPEN", "CLOSED", "HALF_OPEN"]
            
    async def test_get_specific_circuit_breaker_status(self, authenticated_client: AsyncClient):
        """Test retrieving specific circuit breaker status"""
        response = await authenticated_client.get("/api/v1/circuit-breaker/status/database")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["name"] == "database"
        assert data["state"] == "CLOSED"
        assert data["is_closed"] is True
        assert data["is_open"] is False
        assert data["failure_count"] == 0
        
    async def test_get_open_circuit_breaker_status(self, authenticated_client: AsyncClient):
        """Test retrieving status of an open circuit breaker"""
        response = await authenticated_client.get("/api/v1/circuit-breaker/status/kis_api")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["name"] == "kis_api"
        assert data["state"] == "OPEN"
        assert data["is_open"] is True
        assert data["is_closed"] is False
        assert data["failure_count"] >= 2
        assert data["last_failure_time"] is not None
        
    async def test_get_half_open_circuit_breaker_status(self, authenticated_client: AsyncClient):
        """Test retrieving status of a half-open circuit breaker"""
        response = await authenticated_client.get("/api/v1/circuit-breaker/status/redis")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["name"] == "redis"
        assert data["state"] == "HALF_OPEN"
        assert data["is_open"] is False
        assert data["is_closed"] is False
        assert data["failure_count"] >= 3
        
    async def test_get_nonexistent_circuit_breaker_status(self, authenticated_client: AsyncClient):
        """Test retrieving status of non-existent circuit breaker creates it"""
        response = await authenticated_client.get("/api/v1/circuit-breaker/status/nonexistent_service")
        
        # Should create the breaker dynamically
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["name"] == "nonexistent_service"
        assert data["state"] == "CLOSED"  # New breakers start closed


@pytest.mark.integration
@pytest.mark.priority("P2")
class TestCircuitBreakerResetAPI:
    """Test circuit breaker manual reset operations"""
    
    async def test_reset_open_circuit_breaker(self, authenticated_client: AsyncClient):
        """Test manually resetting an open circuit breaker"""
        # Verify it's open first
        status_response = await authenticated_client.get("/api/v1/circuit-breaker/status/kis_api")
        assert status_response.json()["state"] == "OPEN"
        
        # Reset it
        response = await authenticated_client.post("/api/v1/circuit-breaker/reset/kis_api")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["name"] == "kis_api"
        assert data["previous_state"] == "OPEN"
        assert data["current_state"] == "CLOSED"
        assert "reset" in data["message"].lower()
        
        # Verify it's now closed
        status_response = await authenticated_client.get("/api/v1/circuit-breaker/status/kis_api")
        assert status_response.json()["state"] == "CLOSED"
        
    async def test_reset_half_open_to_closed(self, authenticated_client: AsyncClient):
        """Test resetting a half-open circuit breaker transitions to closed"""
        # Verify it's half-open first
        status_response = await authenticated_client.get("/api/v1/circuit-breaker/status/redis")
        assert status_response.json()["state"] == "HALF_OPEN"
        
        # Reset it
        response = await authenticated_client.post("/api/v1/circuit-breaker/reset/redis")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["previous_state"] == "HALF_OPEN"
        assert data["current_state"] == "CLOSED"
        
    async def test_reset_already_closed_breaker(self, authenticated_client: AsyncClient):
        """Test resetting an already closed circuit breaker is idempotent"""
        response = await authenticated_client.post("/api/v1/circuit-breaker/reset/database")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["previous_state"] == "CLOSED"
        assert data["current_state"] == "CLOSED"
        
    async def test_reset_clears_failure_count(self, authenticated_client: AsyncClient):
        """Test resetting a breaker clears failure count"""
        # Check failures before reset
        status_before = await authenticated_client.get("/api/v1/circuit-breaker/status/kis_api")
        assert status_before.json()["failure_count"] >= 2
        
        # Reset
        await authenticated_client.post("/api/v1/circuit-breaker/reset/kis_api")
        
        # Check failures after reset
        status_after = await authenticated_client.get("/api/v1/circuit-breaker/status/kis_api")
        assert status_after.json()["failure_count"] == 0


@pytest.mark.integration
@pytest.mark.priority("P2")
class TestCircuitBreakerResetAllAPI:
    """Test reset all circuit breakers operation"""
    
    async def test_reset_all_circuit_breakers(self, authenticated_client: AsyncClient):
        """Test resetting all circuit breakers at once"""
        # Verify we have breakers in different states
        all_status = await authenticated_client.get("/api/v1/circuit-breaker/status")
        assert all_status.json()["count"] >= 3
        
        # Reset all
        response = await authenticated_client.post("/api/v1/circuit-breaker/reset-all")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert "reset_count" in data
        assert data["reset_count"] >= 3
        assert "successfully reset" in data["message"].lower()
        
    async def test_reset_all_transitions_all_to_closed(self, authenticated_client: AsyncClient):
        """Test reset-all transitions all breakers to CLOSED state"""
        # Reset all
        await authenticated_client.post("/api/v1/circuit-breaker/reset-all")
        
        # Verify all are closed
        all_status = await authenticated_client.get("/api/v1/circuit-breaker/status")
        breakers = all_status.json()["circuit_breakers"]
        
        for breaker in breakers:
            assert breaker["state"] == "CLOSED"
            assert breaker["is_closed"] is True
            assert breaker["is_open"] is False
            assert breaker["failure_count"] == 0
            
    async def test_reset_all_with_no_breakers(self, authenticated_client: AsyncClient):
        """Test reset-all with no breakers returns 0 count"""
        # Clear all breakers
        _circuit_breakers.clear()
        
        response = await authenticated_client.post("/api/v1/circuit-breaker/reset-all")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["reset_count"] == 0
        
    async def test_reset_all_is_idempotent(self, authenticated_client: AsyncClient):
        """Test calling reset-all multiple times is safe"""
        # First reset
        response1 = await authenticated_client.post("/api/v1/circuit-breaker/reset-all")
        count1 = response1.json()["reset_count"]
        
        # Second reset
        response2 = await authenticated_client.post("/api/v1/circuit-breaker/reset-all")
        count2 = response2.json()["reset_count"]
        
        # Same count
        assert count1 == count2
        
        # All still closed
        all_status = await authenticated_client.get("/api/v1/circuit-breaker/status")
        for breaker in all_status.json()["circuit_breakers"]:
            assert breaker["state"] == "CLOSED"


@pytest.mark.integration
@pytest.mark.priority("P2")
class TestCircuitBreakerHealthCheckAPI:
    """Test circuit breaker health check endpoint"""
    
    async def test_health_check_with_open_circuits(self, authenticated_client: AsyncClient):
        """Test health check reports unhealthy when circuits are open"""
        response = await authenticated_client.get("/api/v1/circuit-breaker/health-check")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert "healthy" in data
        assert "open_circuits" in data
        assert "half_open_circuits" in data
        assert "total_circuits" in data
        
        # Should be unhealthy due to kis_api being open
        assert data["healthy"] is False
        assert "kis_api" in data["open_circuits"]
        assert len(data["open_circuits"]) >= 1
        
    async def test_health_check_with_half_open_circuits(self, authenticated_client: AsyncClient):
        """Test health check includes half-open circuits"""
        response = await authenticated_client.get("/api/v1/circuit-breaker/health-check")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert "redis" in data["half_open_circuits"]
        assert len(data["half_open_circuits"]) >= 1
        
    async def test_health_check_all_circuits_closed(self, authenticated_client: AsyncClient):
        """Test health check reports healthy when all circuits are closed"""
        # Reset all to close them
        await authenticated_client.post("/api/v1/circuit-breaker/reset-all")
        
        response = await authenticated_client.get("/api/v1/circuit-breaker/health-check")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["healthy"] is True
        assert data["open_circuits"] == []
        assert data["half_open_circuits"] == []
        assert data["total_circuits"] >= 3
        
    async def test_health_check_counts_match(self, authenticated_client: AsyncClient):
        """Test health check counts match actual breaker count"""
        all_status = await authenticated_client.get("/api/v1/circuit-breaker/status")
        total_breakers = all_status.json()["count"]
        
        health_response = await authenticated_client.get("/api/v1/circuit-breaker/health-check")
        health_data = health_response.json()
        
        assert health_data["total_circuits"] == total_breakers
        
        # Count open + half-open + closed should equal total
        open_count = len(health_data["open_circuits"])
        half_open_count = len(health_data["half_open_circuits"])
        
        # Could calculate closed count if needed
        closed_count = total_breakers - open_count - half_open_count
        assert closed_count >= 0


@pytest.mark.integration
@pytest.mark.priority("P2")
class TestCircuitBreakerConcurrency:
    """Test circuit breaker behavior under concurrent operations"""
    
    async def test_concurrent_status_reads(self, authenticated_client: AsyncClient):
        """Test concurrent status reads don't cause issues"""
        import asyncio
        
        async def read_status():
            return await authenticated_client.get("/api/v1/circuit-breaker/status/database")
        
        # Make 10 concurrent requests
        tasks = [read_status() for _ in range(10)]
        responses = await asyncio.gather(*tasks)
        
        # All should succeed
        for response in responses:
            assert response.status_code == status.HTTP_200_OK
            assert response.json()["name"] == "database"
            
    async def test_concurrent_resets(self, authenticated_client: AsyncClient):
        """Test concurrent reset operations are handled safely"""
        import asyncio
        
        async def reset_breaker():
            return await authenticated_client.post("/api/v1/circuit-breaker/reset/kis_api")
        
        # Make 5 concurrent reset requests
        tasks = [reset_breaker() for _ in range(5)]
        responses = await asyncio.gather(*tasks)
        
        # All should succeed (idempotent)
        for response in responses:
            assert response.status_code == status.HTTP_200_OK
            
        # Final state should be CLOSED
        final_status = await authenticated_client.get("/api/v1/circuit-breaker/status/kis_api")
        assert final_status.json()["state"] == "CLOSED"
        
    async def test_read_during_reset_all(self, authenticated_client: AsyncClient):
        """Test reading status during reset-all operation"""
        import asyncio
        
        async def reset_all():
            await asyncio.sleep(0.01)  # Small delay
            return await authenticated_client.post("/api/v1/circuit-breaker/reset-all")
        
        async def read_status():
            return await authenticated_client.get("/api/v1/circuit-breaker/status")
        
        # Start reset and immediately read
        reset_task = asyncio.create_task(reset_all())
        read_response = await read_status()
        await reset_task
        
        # Read should succeed regardless of reset timing
        assert read_response.status_code == status.HTTP_200_OK


@pytest.mark.integration
@pytest.mark.priority("P2")
class TestCircuitBreakerEdgeCases:
    """Test circuit breaker edge cases and error scenarios"""
    
    async def test_status_with_special_characters_in_name(self, authenticated_client: AsyncClient):
        """Test circuit breaker names with special characters"""
        # This will create a breaker with the special name
        response = await authenticated_client.get("/api/v1/circuit-breaker/status/service-with-dashes")
        
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["name"] == "service-with-dashes"
        
    async def test_reset_preserves_configuration(self, authenticated_client: AsyncClient):
        """Test resetting doesn't change circuit breaker configuration"""
        # Get breaker config indirectly through multiple failures
        kis_breaker = get_circuit_breaker("kis_api")
        original_threshold = kis_breaker.config.failure_threshold
        
        # Reset
        await authenticated_client.post("/api/v1/circuit-breaker/reset/kis_api")
        
        # Check config is unchanged
        assert kis_breaker.config.failure_threshold == original_threshold
        
    async def test_health_check_with_empty_breakers(self, authenticated_client: AsyncClient):
        """Test health check when no circuit breakers exist"""
        # Clear all
        _circuit_breakers.clear()
        
        response = await authenticated_client.get("/api/v1/circuit-breaker/health-check")
        
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        
        assert data["healthy"] is True
        assert data["total_circuits"] == 0
        assert data["open_circuits"] == []
        
    async def test_unauthenticated_access_rejected(self, client: AsyncClient):
        """Test unauthenticated requests to write endpoints are rejected"""
        # Read-only endpoints are accessible without auth
        read_endpoints = [
            "/api/v1/circuit-breaker/status",
            "/api/v1/circuit-breaker/status/database",
            "/api/v1/circuit-breaker/health-check"
        ]
        
        for endpoint in read_endpoints:
            response = await client.get(endpoint)
            assert response.status_code == status.HTTP_200_OK
        
        # Write endpoints require admin auth
        write_endpoints = [
            ("/api/v1/circuit-breaker/reset/database", "post"),
            ("/api/v1/circuit-breaker/reset-all", "post"),
        ]
        
        for endpoint, method in write_endpoints:
            response = await getattr(client, method)(endpoint)
            assert response.status_code in (
                status.HTTP_401_UNAUTHORIZED,
                status.HTTP_403_FORBIDDEN,
            )
