#!/usr/bin/env python3
"""One-shot DART crawl for all tradable stocks."""
import asyncio
from crawler.app.collectors.dart import DartCrawler
from shared.database.sync_session import get_sync_connection


async def main():
    with get_sync_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT symbol FROM stocks WHERE stock_type != 'INDEX' AND is_tradable = true"
        )
        codes = [row[0] for row in cursor.fetchall()]
    print(f"Crawling DART for {len(codes)} stocks...")
    async with DartCrawler() as crawler:
        result = await crawler.crawl(stock_codes=codes)
    print(f"Result: {result}")


if __name__ == "__main__":
    asyncio.run(main())
