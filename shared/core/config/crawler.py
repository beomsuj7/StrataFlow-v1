"""
Crawler Service Configuration
"""
from typing import List

from pydantic import Field


class CrawlerConfigMixin:
    """Crawler scheduling and batch-processing fields."""

    crawler_api_url: str = Field(default="http://localhost:8002", alias="CRAWLER_API_URL")
    crawler_schedule: str = Field(default="00:00,06:00,12:00,18:00", alias="CRAWLER_SCHEDULE")
    crawler_max_retries: int = Field(default=3, alias="CRAWLER_MAX_RETRIES")
    crawler_retry_delay: int = Field(default=5, alias="CRAWLER_RETRY_DELAY")
    crawler_batch_size: int = Field(default=1000, alias="CRAWLER_BATCH_SIZE")

    @property
    def crawler_schedule_list(self) -> List[str]:
        """Crawler schedule as a list of time strings."""
        return [s.strip() for s in self.crawler_schedule.split(",")]
