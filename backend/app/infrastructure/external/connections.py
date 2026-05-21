"""
Connection Managers

REFACTORED: DatabaseConnectionManager removed - use shared.database.session instead.
This module now only contains infrastructure-specific connection managers (Elasticsearch).
"""
import asyncio
import time
from typing import Optional

from elasticsearch import AsyncElasticsearch, Elasticsearch

from shared.core.config import settings
from shared.core.logger import get_logger

logger = get_logger(__name__)


class ElasticsearchConnectionManager:
    """Manages Elasticsearch connections with retry logic"""
    
    def __init__(
        self,
        max_retries: int = 3,
        retry_delay: int = 5
    ):
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._client = None
        self._async_client: Optional[AsyncElasticsearch] = None
    
    def connect(self) -> Elasticsearch:
        """Connect to Elasticsearch with retry logic"""
        for attempt in range(1, self.max_retries + 1):
            try:
                url = settings.elasticsearch_url
                self._client = Elasticsearch(
                    [url],
                    basic_auth=(settings.elasticsearch_username, settings.elasticsearch_password),
                    verify_certs=settings.elasticsearch_verify_certs,
                )
                
                if not self._client.ping():
                    raise ConnectionError("Elasticsearch ping failed")
                
                logger.debug(f"Connected to Elasticsearch (attempt {attempt}/{self.max_retries})")
                return self._client
            except Exception as e:
                logger.warning(f"Failed to connect to Elasticsearch (attempt {attempt}/{self.max_retries}): {e}")
                if attempt < self.max_retries:
                    logger.info(f"Retrying in {self.retry_delay} seconds...")
                    time.sleep(self.retry_delay)
                else:
                    logger.warning("Max connection retries reached. Giving up.")
                    raise
    
    async def connect_async(self) -> AsyncElasticsearch:
        """Connect to Elasticsearch with retry logic (async, returns AsyncElasticsearch)"""
        for attempt in range(1, self.max_retries + 1):
            try:
                url = settings.elasticsearch_url
                self._async_client = AsyncElasticsearch(
                    [url],
                    basic_auth=(settings.elasticsearch_username, settings.elasticsearch_password),
                    verify_certs=settings.elasticsearch_verify_certs,
                )
                if not await self._async_client.ping():
                    raise ConnectionError("Elasticsearch ping failed")
                logger.debug(f"Connected to Elasticsearch (attempt {attempt}/{self.max_retries})")
                return self._async_client
            except Exception as e:
                logger.warning(f"Failed to connect to Elasticsearch (attempt {attempt}/{self.max_retries}): {e}")
                if self._async_client:
                    await self._async_client.close()
                    self._async_client = None
                if attempt < self.max_retries:
                    logger.info(f"Retrying in {self.retry_delay} seconds...")
                    await asyncio.sleep(self.retry_delay)
                else:
                    logger.warning("Max connection retries reached. Giving up.")
                    raise

    def _create_and_ping_client(self) -> Elasticsearch:
        """Sync helper: create client and ping (for use in to_thread)"""
        url = settings.elasticsearch_url
        client = Elasticsearch(
            [url],
            basic_auth=(settings.elasticsearch_username, settings.elasticsearch_password),
            verify_certs=settings.elasticsearch_verify_certs,
        )
        if not client.ping():
            raise ConnectionError("Elasticsearch ping failed")
        return client
    
    def get_client(self) -> Elasticsearch:
        """Get existing Elasticsearch client or create new one"""
        if self._client is None:
            return self.connect()
        
        try:
            if not self._client.ping():
                logger.warning("Elasticsearch ping failed, reconnecting...")
                return self.connect()
        except Exception:
            logger.warning("Elasticsearch health check failed, reconnecting...")
            return self.connect()
        
        return self._client
    
    def close(self):
        """Close Elasticsearch connection (sync client only)"""
        if self._client:
            try:
                self._client.close()
                logger.info("Closed Elasticsearch connection")
            except RecursionError:
                # urllib3 finalizer can cause RecursionError during shutdown
                pass
            except Exception as e:
                logger.warning(f"Error closing Elasticsearch connection: {e}")
            finally:
                self._client = None

    async def close_async(self):
        """Close async Elasticsearch connection"""
        if self._async_client:
            try:
                await self._async_client.close()
                logger.debug("Closed async Elasticsearch connection")
            except Exception as e:
                logger.warning(f"Error closing async Elasticsearch connection: {e}")
            finally:
                self._async_client = None
    
    def __enter__(self):
        return self.connect()
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
