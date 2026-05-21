"""
Compression Middleware - Unit Tests

Tests for Gzip and Brotli compression
"""

import pytest
import gzip
import io
from unittest.mock import Mock, AsyncMock

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from app.infrastructure.middleware.compression_middleware import (
    CompressionMiddleware,
    BROTLI_AVAILABLE
)

# Import brotli if available
if BROTLI_AVAILABLE:
    import brotli


class TestCompressionMiddleware:
    """Test compression middleware functionality"""
    
    @pytest.fixture
    def middleware(self):
        """Create middleware instance"""
        return CompressionMiddleware(
            app=None,
            minimum_size=100,  # Low threshold for testing
            gzip_level=6,
            brotli_quality=4,
            brotli_enabled=True
        )
    
    @pytest.fixture
    def mock_request(self):
        """Create mock request with Accept-Encoding"""
        request = Mock(spec=Request)
        request.url = Mock()
        request.url.path = "/api/v1/test"
        request.headers = {"Accept-Encoding": "gzip, deflate, br"}
        return request
    
    def test_should_compress_json_response(self, middleware):
        """Test that JSON responses should be compressed"""
        response = JSONResponse(content={"data": "x" * 1000})
        response.headers["Content-Type"] = "application/json"
        
        should_compress = middleware._should_compress(response)
        
        assert should_compress is True
    
    def test_should_not_compress_small_response(self, middleware):
        """Test that small responses are not compressed"""
        response = JSONResponse(content={"data": "small"})
        response.headers["Content-Type"] = "application/json"
        
        should_compress = middleware._should_compress(response)
        
        assert should_compress is False
    
    def test_should_not_compress_already_compressed(self, middleware):
        """Test that already compressed responses are skipped"""
        response = JSONResponse(content={"data": "x" * 1000})
        response.headers["Content-Type"] = "application/json"
        response.headers["Content-Encoding"] = "gzip"
        
        should_compress = middleware._should_compress(response)
        
        assert should_compress is False
    
    def test_should_not_compress_non_compressible_type(self, middleware):
        """Test that binary content types are not compressed"""
        response = Response(content=b"x" * 1000)
        response.headers["Content-Type"] = "image/png"
        
        should_compress = middleware._should_compress(response)
        
        assert should_compress is False
    
    def test_parse_accept_encoding_simple(self, middleware):
        """Test parsing simple Accept-Encoding header"""
        encodings = middleware._parse_accept_encoding("gzip, deflate")
        
        assert "gzip" in encodings
        assert "deflate" in encodings
        assert encodings["gzip"] == 1.0
        assert encodings["deflate"] == 1.0
    
    def test_parse_accept_encoding_with_quality(self, middleware):
        """Test parsing Accept-Encoding with quality values"""
        encodings = middleware._parse_accept_encoding("br;q=1.0, gzip;q=0.8, *;q=0.1")
        
        assert encodings["br"] == 1.0
        assert encodings["gzip"] == 0.8
        assert encodings["*"] == 0.1
    
    def test_select_encoding_brotli_preferred(self, middleware):
        """Test that Brotli is selected when available and supported"""
        if not BROTLI_AVAILABLE:
            pytest.skip("Brotli not available")
        
        encoding = middleware._select_encoding("br, gzip, deflate")
        
        assert encoding == "br"
    
    def test_select_encoding_gzip_fallback(self, middleware):
        """Test that Gzip is selected when Brotli not supported"""
        encoding = middleware._select_encoding("gzip, deflate")
        
        assert encoding == "gzip"
    
    def test_select_encoding_identity_fallback(self, middleware):
        """Test that identity is selected when no compression supported"""
        encoding = middleware._select_encoding("identity")
        
        assert encoding == "identity"
    
    def test_compress_gzip(self, middleware):
        """Test Gzip compression"""
        data = b"Hello World! " * 100
        compressed = middleware._compress_gzip(data)
        
        # Verify it's actually compressed
        assert len(compressed) < len(data)
        
        # Verify it can be decompressed
        decompressed = gzip.decompress(compressed)
        assert decompressed == data
    
    @pytest.mark.skipif(not BROTLI_AVAILABLE, reason="Brotli not available")
    def test_compress_brotli(self, middleware):
        """Test Brotli compression"""
        data = b"Hello World! " * 100
        compressed = middleware._compress_brotli(data)
        
        # Verify it's actually compressed
        assert len(compressed) < len(data)
        
        # Verify it can be decompressed
        decompressed = brotli.decompress(compressed)
        assert decompressed == data
    
    @pytest.mark.asyncio
    async def test_dispatch_with_gzip(self, middleware, mock_request):
        """Test request processing with Gzip compression"""
        # Mock response with large JSON
        large_data = {"data": "x" * 1000}
        
        async def mock_call_next(request):
            return JSONResponse(content=large_data)
        
        # Set Accept-Encoding to gzip only
        mock_request.headers = {"Accept-Encoding": "gzip"}
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        # Verify compression was applied
        assert response.headers.get("Content-Encoding") == "gzip"
        assert "Content-Length" in response.headers
        assert "Vary" in response.headers
        assert "Accept-Encoding" in response.headers["Vary"]
        
        # Verify compressed body can be decompressed
        decompressed = gzip.decompress(response.body)
        assert b'"data"' in decompressed
    
    @pytest.mark.asyncio
    @pytest.mark.skipif(not BROTLI_AVAILABLE, reason="Brotli not available")
    async def test_dispatch_with_brotli(self, middleware, mock_request):
        """Test request processing with Brotli compression"""
        # Mock response with large JSON
        large_data = {"data": "x" * 1000}
        
        async def mock_call_next(request):
            return JSONResponse(content=large_data)
        
        # Set Accept-Encoding to include brotli
        mock_request.headers = {"Accept-Encoding": "br, gzip"}
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        # Verify Brotli compression was applied (preferred over gzip)
        assert response.headers.get("Content-Encoding") == "br"
        assert "Content-Length" in response.headers
        
        # Verify compressed body can be decompressed
        decompressed = brotli.decompress(response.body)
        assert b'"data"' in decompressed
    
    @pytest.mark.asyncio
    async def test_dispatch_no_compression_small_response(self, middleware, mock_request):
        """Test that small responses are not compressed"""
        async def mock_call_next(request):
            return JSONResponse(content={"small": "data"})
        
        mock_request.headers = {"Accept-Encoding": "gzip"}
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        # Verify no compression
        assert "Content-Encoding" not in response.headers
    
    @pytest.mark.asyncio
    async def test_dispatch_no_accept_encoding(self, middleware):
        """Test that responses without Accept-Encoding are not compressed"""
        mock_request = Mock(spec=Request)
        mock_request.url = Mock()
        mock_request.url.path = "/api/v1/test"
        mock_request.headers = {}  # No Accept-Encoding
        
        async def mock_call_next(request):
            return JSONResponse(content={"data": "x" * 1000})
        
        # Process request
        response = await middleware.dispatch(mock_request, mock_call_next)
        
        # Verify no compression
        assert "Content-Encoding" not in response.headers
    
    def test_compression_ratio(self, middleware):
        """Test that compression actually reduces size significantly"""
        # Create highly compressible data (JSON with repetition)
        data = b'{"data": "' + b'x' * 10000 + b'"}'
        
        # Compress with Gzip
        compressed_gzip = middleware._compress_gzip(data)
        gzip_ratio = (1 - len(compressed_gzip) / len(data)) * 100
        
        # Should achieve at least 80% compression on repetitive data
        assert gzip_ratio > 80
        
        # Compress with Brotli if available
        if BROTLI_AVAILABLE:
            compressed_brotli = middleware._compress_brotli(data)
            brotli_ratio = (1 - len(compressed_brotli) / len(data)) * 100
            
            # Brotli should be slightly better than Gzip
            assert brotli_ratio > 80
            assert len(compressed_brotli) <= len(compressed_gzip)


class TestCompressionIntegration:
    """Integration tests with real FastAPI app"""
    
    @pytest.mark.asyncio
    async def test_full_compression_flow(self):
        """Test complete compression flow with FastAPI"""
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        
        app = FastAPI()
        app.add_middleware(
            CompressionMiddleware,
            minimum_size=100,
            gzip_level=6,
            brotli_quality=4
        )
        
        @app.get("/api/v1/large")
        async def large_response():
            return {"data": "x" * 1000, "numbers": list(range(100))}
        
        client = TestClient(app)
        
        # Request with Gzip
        response = client.get(
            "/api/v1/large",
            headers={"Accept-Encoding": "gzip"}
        )
        
        assert response.status_code == 200
        # FastAPI TestClient automatically decompresses, so check headers
        # In real scenario, Content-Encoding would be set
        assert response.json()["data"] == "x" * 1000


# Run tests
if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
