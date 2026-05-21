"""
Re-export bridge for test compatibility.

Many test files import `from app.main import app`.
The actual FastAPI application is defined in `app.api.main`.
"""
from app.api.main import app  # noqa: F401

__all__ = ["app"]
