"""
Redis Configuration

Supports three topologies:

1. **Standalone** (default) -- single ``redis://host:port/db`` URL.
2. **Sentinel** -- set ``REDIS_SENTINEL_ENABLED=true``, list masters/sentinels.
   ``redis_url`` will use the ``sentinel://`` scheme recognised by
   ``redis-py ≥ 5.0``.  You still need a ``redis.asyncio.Sentinel``
   wrapper (see ``shared.core.redis_client``).
3. **Cluster** -- future; set ``REDIS_CLUSTER_NODES`` when implemented.
"""
from typing import List, Optional

from pydantic import Field


class RedisConfigMixin:
    """Redis connection fields."""

    redis_enabled: bool = Field(default=True, alias="REDIS_ENABLED")
    redis_host: str = Field(default="redis", alias="REDIS_HOST")
    redis_port: int = Field(default=6379, alias="REDIS_PORT")
    redis_db: int = Field(default=0, alias="REDIS_DB")
    redis_password: Optional[str] = Field(default=None, alias="REDIS_PASSWORD")
    redis_max_connections: int = Field(default=50, alias="REDIS_MAX_CONNECTIONS")
    redis_socket_timeout: int = Field(default=5, alias="REDIS_SOCKET_TIMEOUT")
    redis_socket_connect_timeout: int = Field(default=5, alias="REDIS_SOCKET_CONNECT_TIMEOUT")

    # -- Sentinel (planned) ------------------------------------------
    redis_sentinel_enabled: bool = Field(
        default=False,
        alias="REDIS_SENTINEL_ENABLED",
        description="Enable Sentinel-based HA. When true, redis_url is ignored "
        "and the Sentinel hosts below are used instead.",
    )
    redis_sentinel_master: str = Field(
        default="mymaster",
        alias="REDIS_SENTINEL_MASTER",
        description="Sentinel master name.",
    )
    redis_sentinel_hosts: str = Field(
        default="sentinel1:26379,sentinel2:26379,sentinel3:26379",
        alias="REDIS_SENTINEL_HOSTS",
        description="Comma-separated sentinel host:port pairs.",
    )

    # -- Cluster (future) --------------------------------------------
    redis_cluster_enabled: bool = Field(
        default=False,
        alias="REDIS_CLUSTER_ENABLED",
    )
    redis_cluster_nodes: str = Field(
        default="",
        alias="REDIS_CLUSTER_NODES",
        description="Comma-separated cluster node host:port pairs.",
    )

    @property
    def redis_url(self) -> str:
        """Redis connection URL (Standalone mode)."""
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @property
    def sentinel_host_list(self) -> List[tuple]:
        """Parse ``REDIS_SENTINEL_HOSTS`` into ``[(host, port), ...]``."""
        pairs = []
        for entry in self.redis_sentinel_hosts.split(","):
            entry = entry.strip()
            if ":" in entry:
                host, port = entry.rsplit(":", 1)
                pairs.append((host, int(port)))
        return pairs
