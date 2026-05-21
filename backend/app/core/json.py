"""
Ultra-Fast JSON Serialization with ORJSON
Provides 10x faster JSON encoding/decoding compared to standard library

Performance Comparison:
- Standard json: ~1000 qps for large responses
- orjson: ~10000+ qps for large responses
- Automatically handles datetime, UUID, numpy types

Usage:
    app = FastAPI(default_response_class=ORJSONResponse)
"""
from typing import Any
from decimal import Decimal
import orjson
from fastapi.responses import JSONResponse


def _orjson_default(obj: Any) -> Any:
    """Default handler for types orjson can't natively serialize"""
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


class ORJSONResponse(JSONResponse):
    """
    Custom JSONResponse class using ORJSON for ultra-fast serialization
    
    Drop-in replacement for standard JSONResponse:
    - 10x faster JSON encoding
    - Automatic datetime, UUID, numpy, Decimal support
    - Same API as standard JSONResponse
    
    Example:
        @app.get("/orders", response_class=ORJSONResponse)
        async def get_orders():
            return {"orders": [...]}
    
    Or set as default for entire app:
        app = FastAPI(default_response_class=ORJSONResponse)
    """
    
    media_type = "application/json"
    
    def render(self, content: Any) -> bytes:
        """
        Render content to JSON bytes using ORJSON
        
        Args:
            content: Any JSON-serializable value
            
        Returns:
            UTF-8 encoded JSON bytes
        """
        # ORJSON options for production:
        # - No indentation (compact format for bandwidth)
        # - Serialize numpy arrays/types
        # - Serialize dataclasses
        # - Serialize UUID objects
        # - Naive datetimes treated as UTC
        return orjson.dumps(
            content,
            default=_orjson_default,
            option=orjson.OPT_SERIALIZE_NUMPY
            | orjson.OPT_SERIALIZE_DATACLASS
            | orjson.OPT_SERIALIZE_UUID
            | orjson.OPT_NAIVE_UTC
        )


class ORJSONPrettyResponse(ORJSONResponse):
    """
    Pretty-printed JSON response for debugging
    
    Use in development mode for human-readable JSON:
        @app.get("/debug", response_class=ORJSONPrettyResponse)
        async def debug_endpoint():
            return {"data": [...]}
    """
    
    def render(self, content: Any) -> bytes:
        """Render with indentation for readability"""
        return orjson.dumps(
            content,
            default=_orjson_default,
            option=orjson.OPT_SERIALIZE_NUMPY
            | orjson.OPT_SERIALIZE_DATACLASS
            | orjson.OPT_SERIALIZE_UUID
            | orjson.OPT_NAIVE_UTC
            | orjson.OPT_INDENT_2  # 2-space indentation
        )
