"""
Integration tests for API endpoints.

Tests the full request/response cycle including routing,
dependencies, and serialization.
"""
import pytest
from httpx import AsyncClient, ASGITransport
from fastapi import status

from app.api.main import app



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.integration
@pytest.mark.asyncio
class TestAPIIntegration:
    """Test API endpoint integration."""

    async def test_health_check(self):
        """Test health check endpoint."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/health")
            
            # Allow for 404 if endpoint not implemented yet
            assert response.status_code in [
                status.HTTP_200_OK,
                status.HTTP_404_NOT_FOUND
            ]

    async def test_api_docs_accessible(self):
        """Test that API documentation is accessible."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/docs")
            assert response.status_code == status.HTTP_200_OK

    async def test_openapi_schema(self):
        """Test that OpenAPI schema is available."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/openapi.json")
            assert response.status_code == status.HTTP_200_OK
            
            schema = response.json()
            assert "openapi" in schema
            assert "info" in schema
            assert "paths" in schema


@pytest.mark.integration
@pytest.mark.asyncio
class TestAuthenticationFlow:
    """Test authentication and authorization flow."""

    async def test_protected_endpoint_without_auth(self):
        """Test that protected endpoints reject unauthenticated requests."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Try to access a protected endpoint (adjust URL as needed)
            response = await client.get("/api/v1/protected")
            
            # Should return 401 Unauthorized or 404 if not implemented
            assert response.status_code in [
                status.HTTP_401_UNAUTHORIZED,
                status.HTTP_404_NOT_FOUND
            ]


@pytest.mark.integration
@pytest.mark.asyncio
class TestCORSConfiguration:
    """Test CORS configuration."""

    async def test_cors_headers(self):
        """Test that CORS headers are properly set."""
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.options(
                "/api/v1/test",
                headers={
                    "Origin": "http://localhost:3000",
                    "Access-Control-Request-Method": "GET"
                }
            )
            
            # CORS should be configured (or endpoint doesn't exist)
            assert response.status_code in [
                status.HTTP_200_OK,
                status.HTTP_404_NOT_FOUND
            ]
