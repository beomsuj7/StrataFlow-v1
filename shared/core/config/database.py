"""
Database (PostgreSQL / TimescaleDB) Configuration
"""
from pydantic import Field


class DatabaseConfigMixin:
    """Database connection and pool tuning fields."""

    database_host: str = Field(default="db", alias="DB_HOST")
    database_port: int = Field(default=5432, alias="DB_PORT")
    database_name: str = Field(default="trading_db", alias="DB_NAME")
    database_user: str = Field(default="trading_user", alias="DB_USER")
    database_password: str = Field(default="", alias="DB_PASSWORD")

    # Connection Pool Tuning
    database_pool_size: int = Field(default=10, alias="DB_POOL_SIZE")
    database_max_overflow: int = Field(default=20, alias="DB_MAX_OVERFLOW")
    database_pool_timeout: int = Field(default=30, alias="DB_POOL_TIMEOUT")
    database_echo: bool = Field(default=False, alias="DB_ECHO")

    @property
    def database_url(self) -> str:
        """Synchronous database connection URL."""
        return (
            f"postgresql://{self.database_user}:{self.database_password}"
            f"@{self.database_host}:{self.database_port}/{self.database_name}"
        )

    @property
    def database_async_url(self) -> str:
        """Async database connection URL."""
        return (
            f"postgresql+asyncpg://{self.database_user}:{self.database_password}"
            f"@{self.database_host}:{self.database_port}/{self.database_name}"
        )


class ElasticsearchConfigMixin:
    """Elasticsearch connection fields."""

    elasticsearch_host: str = Field(default="elasticsearch", alias="ES_HOST")
    elasticsearch_port: int = Field(default=9200, alias="ES_PORT")
    elasticsearch_scheme: str = Field(default="http", alias="ES_SCHEME")
    elasticsearch_password: str = Field(default="changeme", alias="ES_PASSWORD")
    elasticsearch_username: str = Field(default="elastic", alias="ES_USERNAME")
    elasticsearch_verify_certs: bool = Field(default=True, alias="ES_VERIFY_CERTS")

    @property
    def elasticsearch_url(self) -> str:
        """Full Elasticsearch URL."""
        return f"{self.elasticsearch_scheme}://{self.elasticsearch_host}:{self.elasticsearch_port}"
