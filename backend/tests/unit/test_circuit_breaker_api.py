"""
Circuit Breaker Management API - Unit Tests

Tests for circuit breaker status and control endpoints.
Uses FastAPI dependency overrides to inject a fake service.
"""

import pytest
from enum import Enum
from typing import Any, Dict, List, Optional
from unittest.mock import Mock
from fastapi import status
from fastapi.testclient import TestClient

from shared.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
)

from app.application.services.circuit_breaker_mgmt_service import (
    CircuitBreakerEventLog,
    CircuitBreakerMgmtService,
)


# --- Helpers ------------------------------------------------------


class _FakeState(Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class _FakeBreaker:
    def __init__(self, name: str, state_val: str = "CLOSED", failure_count: int = 0):
        self._name = name
        self.state = _FakeState(state_val)
        self._failure_count = failure_count

    def get_stats(self) -> Dict[str, Any]:
        return {
            "name": self._name,
            "state": self.state.value,
            "failure_count": self._failure_count,
            "success_count": 0,
            "last_failure_time": None,
        }

    def reset(self):
        self.state = _FakeState.CLOSED
        self._failure_count = 0

    def force_open(self):
        self.state = _FakeState.OPEN


def _build_service(
    breakers: Optional[Dict[str, _FakeBreaker]] = None,
    all_stats: Optional[List[Dict[str, Any]]] = None,
) -> CircuitBreakerMgmtService:
    breakers = breakers or {}
    all_stats = all_stats or []
    log = CircuitBreakerEventLog()
    return CircuitBreakerMgmtService(
        get_breaker_fn=lambda name: breakers[name],
        get_all_stats_fn=lambda: all_stats,
        reset_all_fn=lambda: None,
        event_log=log,
    )


class TestCircuitBreakerAPI:
    """Test circuit breaker management API endpoints"""

    @pytest.fixture
    def test_breaker(self):
        """Create test circuit breaker"""
        config = CircuitBreakerConfig(
            failure_threshold=3,
            recovery_timeout=10,
            success_threshold=2,
        )
        return CircuitBreaker("test_service", config)

    @staticmethod
    def _make_client(service: CircuitBreakerMgmtService) -> TestClient:
        from fastapi import FastAPI
        from app.api.routers.circuit_breaker import router
        from app.infrastructure.security import get_current_user
        from app.api.dependencies import get_circuit_breaker_mgmt_service

        app = FastAPI()

        fake_admin = Mock()
        fake_admin.username = "test_admin"
        fake_admin.scopes = ["read", "trade", "admin"]
        app.dependency_overrides[get_current_user] = lambda: fake_admin
        app.dependency_overrides[get_circuit_breaker_mgmt_service] = lambda: service

        app.include_router(router, prefix="/api/v1")
        return TestClient(app)

    def test_get_all_circuit_breaker_statuses_empty(self):
        """Test getting statuses when no circuit breakers exist"""
        svc = _build_service(all_stats=[])
        client = self._make_client(svc)
        response = client.get("/api/v1/circuit-breaker/status")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["count"] == 0
        assert data["circuit_breakers"] == []

    def test_get_all_circuit_breaker_statuses(self):
        """Test getting all circuit breaker statuses"""
        mock_stats = [
            {
                "name": "database",
                "state": CircuitState.CLOSED.value,
                "failure_count": 0,
                "success_count": 0,
                "last_failure_time": None,
            },
            {
                "name": "kis_api",
                "state": CircuitState.OPEN.value,
                "failure_count": 5,
                "success_count": 0,
                "last_failure_time": 1234567890.0,
            },
        ]
        svc = _build_service(all_stats=mock_stats)
        client = self._make_client(svc)
        response = client.get("/api/v1/circuit-breaker/status")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["count"] == 2
        assert len(data["circuit_breakers"]) == 2

        db_circuit = data["circuit_breakers"][0]
        assert db_circuit["name"] == "database"
        assert db_circuit["state"] == "CLOSED"
        assert db_circuit["is_closed"] is True
        assert db_circuit["is_open"] is False

        kis_circuit = data["circuit_breakers"][1]
        assert kis_circuit["name"] == "kis_api"
        assert kis_circuit["state"] == "OPEN"
        assert kis_circuit["is_open"] is True
        assert kis_circuit["is_closed"] is False

    def test_get_specific_circuit_breaker_status(self):
        """Test getting status of a specific circuit breaker"""
        breaker = _FakeBreaker("test_service", "CLOSED")
        svc = _build_service(breakers={"test_service": breaker})
        client = self._make_client(svc)
        response = client.get("/api/v1/circuit-breaker/status/test_service")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["name"] == "test_service"
        assert data["state"] == CircuitState.CLOSED.value
        assert data["failure_count"] == 0
        assert data["is_closed"] is True

    def test_reset_circuit_breaker(self):
        """Test manually resetting a circuit breaker"""
        breaker = _FakeBreaker("test_service", "OPEN", failure_count=5)
        svc = _build_service(breakers={"test_service": breaker})
        client = self._make_client(svc)
        response = client.post("/api/v1/circuit-breaker/reset/test_service")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["name"] == "test_service"
        assert data["previous_state"] == CircuitState.OPEN.value
        assert data["current_state"] == CircuitState.CLOSED.value
        assert breaker.state == _FakeState.CLOSED

    def test_reset_all_circuit_breakers(self):
        """Test resetting all circuit breakers"""
        mock_stats = [
            {"name": "service1", "state": "OPEN", "failure_count": 5, "success_count": 0, "last_failure_time": None},
            {"name": "service2", "state": "CLOSED", "failure_count": 0, "success_count": 0, "last_failure_time": None},
        ]
        svc = _build_service(all_stats=mock_stats)
        client = self._make_client(svc)
        response = client.post("/api/v1/circuit-breaker/reset-all")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["reset_count"] == 2

    def test_circuit_breaker_health_check_healthy(self):
        """Test health check when all circuits are closed"""
        mock_stats = [
            {"name": "service1", "state": CircuitState.CLOSED.value, "failure_count": 0, "success_count": 0, "last_failure_time": None},
            {"name": "service2", "state": CircuitState.CLOSED.value, "failure_count": 0, "success_count": 0, "last_failure_time": None},
        ]
        svc = _build_service(all_stats=mock_stats)
        client = self._make_client(svc)
        response = client.get("/api/v1/circuit-breaker/health-check")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["healthy"] is True
        assert data["open_circuits"] == []
        assert data["total_circuits"] == 2

    def test_circuit_breaker_health_check_unhealthy(self):
        """Test health check when some circuits are open"""
        mock_stats = [
            {"name": "service1", "state": CircuitState.OPEN.value, "failure_count": 5, "success_count": 0, "last_failure_time": None},
            {"name": "service2", "state": CircuitState.CLOSED.value, "failure_count": 0, "success_count": 0, "last_failure_time": None},
            {"name": "service3", "state": CircuitState.HALF_OPEN.value, "failure_count": 3, "success_count": 1, "last_failure_time": None},
        ]
        svc = _build_service(all_stats=mock_stats)
        client = self._make_client(svc)
        response = client.get("/api/v1/circuit-breaker/health-check")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["healthy"] is False
        assert "service1" in data["open_circuits"]
        assert "service3" in data["half_open_circuits"]
        assert data["total_circuits"] == 3


class TestCircuitBreakerIntegration:
    """Integration tests for circuit breaker API"""
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_lifecycle(self):
        """Test complete circuit breaker lifecycle"""
        from shared.core.resilience.circuit_breaker import (
            get_circuit_breaker,
            CircuitBreakerConfig
        )
        
        # Create circuit breaker
        config = CircuitBreakerConfig(
            failure_threshold=3,
            recovery_timeout=1,  # Short timeout for testing
            success_threshold=2
        )
        breaker = get_circuit_breaker("test_lifecycle", config)
        
        # Initial state should be CLOSED
        assert breaker.state == CircuitState.CLOSED
        stats = breaker.get_stats()
        assert stats["state"] == CircuitState.CLOSED.value
        assert stats["failure_count"] == 0
        
        # Simulate failures
        for i in range(3):
            try:
                async with breaker:
                    raise Exception(f"Test failure {i+1}")
            except Exception:
                pass
        
        # Should be OPEN now
        assert breaker.state == CircuitState.OPEN
        stats = breaker.get_stats()
        assert stats["state"] == CircuitState.OPEN.value
        assert stats["failure_count"] == 3
        
        # Try to call - should raise CircuitBreakerOpenError
        from shared.core.exceptions import CircuitBreakerOpenError
        with pytest.raises(CircuitBreakerOpenError):
            async with breaker:
                pass
        
        # Reset manually
        breaker.reset()
        assert breaker.state == CircuitState.CLOSED
        assert breaker._failure_count == 0


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
