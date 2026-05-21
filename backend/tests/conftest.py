"""
Pytest Configuration for Backend Tests

Shared fixtures and configuration for all tests.
Environment variables are set in root conftest.py.
"""
import os
import pytest
import asyncio
from typing import Generator


# =====================================
# Infrastructure Skip: --run-infra flag
# =====================================

def pytest_addoption(parser):
    """Register --run-infra command-line option."""
    parser.addoption(
        "--run-infra",
        action="store_true",
        default=False,
        help="Run tests that require infrastructure (DB, Redis, running servers).",
    )


def pytest_collection_modifyitems(config, items):
    """Auto-skip tests marked with ``requires_infra`` unless --run-infra is set."""
    if config.getoption("--run-infra"):
        return  # run everything
    skip_marker = pytest.mark.skip(
        reason="Requires running infrastructure (DB/Redis/servers). Use --run-infra to run."
    )
    for item in items:
        if "requires_infra" in item.keywords:
            item.add_marker(skip_marker)


# =====================================
# Async Test Configuration
# =====================================

@pytest.fixture(scope="session")
def event_loop() -> Generator:
    """
    Create event loop for async tests
    
    This fixture ensures a single event loop is used for all tests
    """
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


# =====================================
# HTTP Client Fixtures (httpx 0.28+ compatible via ASGITransport)
# =====================================

@pytest.fixture
async def client():
    """Create an async HTTP client connected to the FastAPI app via ASGITransport"""
    from httpx import AsyncClient, ASGITransport
    from app.api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def _create_test_jwt() -> str:
    """Generate a real JWT token for test authentication"""
    from app.infrastructure.security.jwt_auth import create_access_token
    from datetime import timedelta

    return create_access_token(
        data={"sub": "admin", "user_id": 1, "scopes": ["read", "trade", "admin"]},
        expires_delta=timedelta(hours=1),
    )


@pytest.fixture
async def async_client():
    """Alias for client fixture -- used by some test files"""
    from httpx import AsyncClient, ASGITransport
    from app.api.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def auth_headers():
    """Return real JWT authentication headers for test requests"""
    token = _create_test_jwt()
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Admin-API-Key": "admin_secret_key_change_in_production",
    }


@pytest.fixture
async def authenticated_client():
    """Create an async HTTP client with real JWT authentication headers"""
    from httpx import AsyncClient, ASGITransport
    from app.api.main import app

    token = _create_test_jwt()
    transport = ASGITransport(app=app)
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-Admin-API-Key": "admin_secret_key_change_in_production",
    }
    async with AsyncClient(
        transport=transport, base_url="http://test", headers=headers
    ) as c:
        yield c


# =====================================
# Test Environment Configuration
# =====================================

@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """Setup test environment variables"""
    import os
    
    # Set test environment
    os.environ["ENVIRONMENT"] = "test"
    
    # Mock sensitive credentials
    os.environ["KIS_APP_KEY"] = "test_app_key"
    os.environ["KIS_APP_SECRET"] = "test_app_secret"
    os.environ["DATABASE_PASSWORD"] = "test_password"
    os.environ["REDIS_PASSWORD"] = "test_redis_password"
    
    yield
    
    # Cleanup not needed as tests should use mocks


# =====================================
# Database Fixtures
# =====================================

@pytest.fixture(scope="session")
async def _test_engine():
    """
    Create a single async SQLite in-memory engine for the test session.

    All ORM models are registered via Base.metadata, so create_all builds
    every table recognised by the declarative base.

    For PostgreSQL-specific tests, swap the URL for a real PostgreSQL
    connection or use ``testcontainers``.
    """
    from sqlalchemy.ext.asyncio import create_async_engine
    from shared.database.models.base import Base
    # Ensure every model is imported so Base.metadata is complete
    import shared.database.models  # noqa: F401

    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        future=True,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(_test_engine):
    """
    Per-test async DB session wrapped in a SAVEPOINT.

    Every test gets a clean transactional scope -- changes are rolled back
    automatically after the test finishes, so tests never pollute each
    other.

    Usage::

        async def test_create_user(db_session):
            from shared.database.models import UserModel
            user = UserModel(uuid="abc", username="test", email="t@t.com",
                             hashed_password="pw")
            db_session.add(user)
            await db_session.flush()
            assert user.id is not None
            # ← rolled back automatically
    """
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.orm import sessionmaker

    async with _test_engine.connect() as connection:
        # Begin an outer transaction that will be rolled back at the end
        trans = await connection.begin()
        Session = sessionmaker(  # noqa: N806
            bind=connection,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        session = Session()
        try:
            yield session
        finally:
            await session.close()
            await trans.rollback()


# =====================================
# Pytest Configuration
# =====================================

def pytest_configure(config):
    """Configure pytest markers"""
    config.addinivalue_line(
        "markers", "unit: Unit tests (no external dependencies)"
    )
    config.addinivalue_line(
        "markers", "integration: Integration tests (mocked external services)"
    )
    config.addinivalue_line(
        "markers", "e2e: End-to-end tests (real external services)"
    )
    config.addinivalue_line(
        "markers", "slow: Slow running tests"
    )
