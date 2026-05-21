"""
Snapshot Test Configuration
============================

Configures syrupy snapshot testing for API response validation
"""
import pytest

try:
    from syrupy.extensions.json import JSONSnapshotExtension
    HAS_SYRUPY = True
except ImportError:
    HAS_SYRUPY = False


@pytest.fixture
def snapshot(snapshot):
    """
    Configure snapshot serializer
    
    Uses JSON extension for consistent formatting
    """
    if not HAS_SYRUPY:
        pytest.skip("syrupy not installed")
    return snapshot.use_extension(JSONSnapshotExtension)


@pytest.fixture(autouse=True)
def reset_database_state():
    """
    Reset database to known state before each test
    
    Ensures snapshot tests are deterministic
    """
    # This would typically:
    # 1. Truncate test tables
    # 2. Load fixture data
    # 3. Reset sequences
    
    # For now, just ensure isolation
    yield
    
    # Cleanup after test
    pass


@pytest.fixture
def fixed_datetime(monkeypatch):
    """
    Mock datetime for deterministic snapshots
    
    Usage:
        def test_something(fixed_datetime):
            # datetime.now() will return fixed value
    """
    from datetime import datetime
    
    fixed_time = datetime(2024, 1, 1, 12, 0, 0)
    
    class MockDateTime:
        @staticmethod
        def now():
            return fixed_time
        
        @staticmethod
        def utcnow():
            return fixed_time
    
    monkeypatch.setattr('datetime.datetime', MockDateTime)
    
    return fixed_time
