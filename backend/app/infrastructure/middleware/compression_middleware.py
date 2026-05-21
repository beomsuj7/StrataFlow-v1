"""
Brotli Compression Middleware

Provides both Gzip and Brotli compression for API responses with:
- Automatic compression algorithm selection (Brotli > Gzip > None)
- Configurable compression levels
- Content-type based filtering
- Minimum size threshold
- Quality-based negotiation
"""

from typing import Callable, Awaitable
import gzip
import io

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from shared.core.logger import get_logger

logger = get_logger(__name__)

# Try to import brotli (optional dependency)
try:
    import brotli
    BROTLI_AVAILABLE = True
except ImportError:
    BROTLI_AVAILABLE = False
    logger.warning("Brotli not available. Install with: pip install brotli")


class CompressionMiddleware(BaseHTTPMiddleware):
    """
    Advanced compression middleware with Gzip and Brotli support
    
    Features:
    - Brotli compression (best ratio, modern browsers)
    - Gzip fallback (universal support)
    - Content-type filtering
    - Minimum size threshold
    - Configurable compression levels
    - Proper Accept-Encoding negotiation
    """
    
    # Content types that should be compressed
    COMPRESSIBLE_TYPES = {
        "text/html",
        "text/css",
        "text/plain",
        "text/xml",
        "text/javascript",
        "application/json",
        "application/javascript",
        "application/xml",
        "application/xml+rss",
        "application/xhtml+xml",
        "application/x-javascript",
        "image/svg+xml",
    }
    
    def __init__(
        self,
        app,
        minimum_size: int = 1000,
        gzip_level: int = 6,
        brotli_quality: int = 4,
        brotli_enabled: bool = True
    ):
        """
        Initialize compression middleware
        
        Args:
            app: FastAPI application
            minimum_size: Minimum response size in bytes to compress (default: 1KB)
            gzip_level: Gzip compression level 0-9 (default: 6, balanced)
            brotli_quality: Brotli quality level 0-11 (default: 4, fast)
            brotli_enabled: Enable Brotli compression if available
        """
        super().__init__(app)
        self.minimum_size = minimum_size
        self.gzip_level = gzip_level
        self.brotli_quality = brotli_quality
        self.brotli_enabled = brotli_enabled and BROTLI_AVAILABLE
    
    def _should_compress(self, response: Response) -> bool:
        """
        Check if response should be compressed
        
        Args:
            response: Response object
        
        Returns:
            True if response should be compressed
        """
        # Check if already compressed
        if "Content-Encoding" in response.headers:
            return False
        
        # Check content type
        content_type = response.headers.get("Content-Type", "").split(";")[0].strip()
        if content_type not in self.COMPRESSIBLE_TYPES:
            return False
        
        # Check size threshold
        if hasattr(response, "body"):
            body_size = len(response.body)
            if body_size < self.minimum_size:
                return False
        
        return True
    
    def _parse_accept_encoding(self, accept_encoding: str) -> dict:
        """
        Parse Accept-Encoding header and return supported algorithms with quality
        
        Args:
            accept_encoding: Accept-Encoding header value
        
        Returns:
            Dict of {algorithm: quality}
        """
        encodings = {}
        
        for part in accept_encoding.lower().split(","):
            part = part.strip()
            
            if ";" in part:
                encoding, quality_str = part.split(";", 1)
                encoding = encoding.strip()
                
                # Parse quality value
                try:
                    quality = float(quality_str.split("=")[1])
                except (ValueError, IndexError):
                    quality = 1.0
            else:
                encoding = part
                quality = 1.0
            
            encodings[encoding] = quality
        
        return encodings
    
    def _select_encoding(self, accept_encoding: str) -> str:
        """
        Select best compression algorithm based on Accept-Encoding header
        
        Priority: Brotli > Gzip > Identity
        
        Args:
            accept_encoding: Accept-Encoding header value
        
        Returns:
            Selected encoding: "br", "gzip", or "identity"
        """
        encodings = self._parse_accept_encoding(accept_encoding)
        
        # Check for brotli
        if self.brotli_enabled and "br" in encodings and encodings["br"] > 0:
            return "br"
        
        # Check for gzip
        if "gzip" in encodings and encodings["gzip"] > 0:
            return "gzip"
        
        # Fallback to identity (no compression)
        return "identity"
    
    def _compress_brotli(self, data: bytes) -> bytes:
        """
        Compress data using Brotli
        
        Args:
            data: Raw data to compress
        
        Returns:
            Compressed data
        """
        try:
            return brotli.compress(
                data,
                quality=self.brotli_quality,
                mode=brotli.MODE_TEXT
            )
        except Exception as e:
            logger.error("Brotli compression failed", error=str(e))
            return data
    
    def _compress_gzip(self, data: bytes) -> bytes:
        """
        Compress data using Gzip
        
        Args:
            data: Raw data to compress
        
        Returns:
            Compressed data
        """
        try:
            buffer = io.BytesIO()
            with gzip.GzipFile(
                fileobj=buffer,
                mode="wb",
                compresslevel=self.gzip_level
            ) as gz_file:
                gz_file.write(data)
            return buffer.getvalue()
        except Exception as e:
            logger.error("Gzip compression failed", error=str(e))
            return data
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """
        Process request and apply compression to response
        """
        # Get response from endpoint
        response = await call_next(request)
        
        # Check if should compress
        if not self._should_compress(response):
            return response
        
        # Get Accept-Encoding header
        accept_encoding = request.headers.get("Accept-Encoding", "")
        if not accept_encoding:
            return response
        
        # Select encoding
        encoding = self._select_encoding(accept_encoding)
        
        # No compression needed
        if encoding == "identity":
            return response
        
        # Get response body
        if not hasattr(response, "body"):
            return response
        
        original_body = response.body
        original_size = len(original_body)
        
        # Compress body
        if encoding == "br":
            compressed_body = self._compress_brotli(original_body)
            encoding_name = "Brotli"
        elif encoding == "gzip":
            compressed_body = self._compress_gzip(original_body)
            encoding_name = "Gzip"
        else:
            return response
        
        compressed_size = len(compressed_body)
        compression_ratio = (1 - compressed_size / original_size) * 100 if original_size > 0 else 0
        
        # Log compression statistics
        logger.debug(
            f"Response compressed with {encoding_name}",
            path=request.url.path,
            original_size=original_size,
            compressed_size=compressed_size,
            ratio=f"{compression_ratio:.1f}%"
        )
        
        # Update response
        response.body = compressed_body
        response.headers["Content-Encoding"] = encoding
        response.headers["Content-Length"] = str(compressed_size)
        
        # Add Vary header to indicate compression was applied
        if "Vary" in response.headers:
            vary = response.headers["Vary"]
            if "Accept-Encoding" not in vary:
                response.headers["Vary"] = f"{vary}, Accept-Encoding"
        else:
            response.headers["Vary"] = "Accept-Encoding"
        
        return response


# Factory function
def create_compression_middleware(
    minimum_size: int = 1000,
    gzip_level: int = 6,
    brotli_quality: int = 4,
    brotli_enabled: bool = True
) -> CompressionMiddleware:
    """
    Create compression middleware instance
    
    Args:
        minimum_size: Minimum response size to compress (bytes)
        gzip_level: Gzip compression level 0-9 (6 is balanced)
        brotli_quality: Brotli quality 0-11 (4 is fast, 11 is best)
        brotli_enabled: Enable Brotli if available
    
    Returns:
        Configured CompressionMiddleware instance
    """
    return CompressionMiddleware(
        app=None,
        minimum_size=minimum_size,
        gzip_level=gzip_level,
        brotli_quality=brotli_quality,
        brotli_enabled=brotli_enabled
    )
