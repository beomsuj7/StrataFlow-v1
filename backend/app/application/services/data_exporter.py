"""
Data Exporter Service
Syncs database data to Elasticsearch for advanced analytics.

REFACTORED: Now uses shared.database.session (SQLAlchemy async) instead of raw psycopg2.
Expanded: Exports market_data, news_articles, and sentiment data to ES.
"""
import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import text
from elasticsearch import AsyncElasticsearch

from shared.database.session import get_session
from app.infrastructure.external.connections import ElasticsearchConnectionManager
from shared.core.logger import get_logger
from shared.core.config import settings

# Setup logging
logger = get_logger(__name__)

# Nori mapping file path (check multiple locations for Docker vs local dev)
_NORI_MAPPING_CANDIDATES = [
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "infra", "elasticsearch", "news-mapping-nori.json"),
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "config", "news-mapping-nori.json"),
    "/app/config/news-mapping-nori.json",
]
_NORI_MAPPING_PATH = ""
for _candidate in _NORI_MAPPING_CANDIDATES:
    _norm = os.path.normpath(_candidate)
    if os.path.exists(_norm):
        _NORI_MAPPING_PATH = _norm
        break
_NEWS_INDEX = "news_articles"


def _naive_utcnow() -> datetime:
    """Return current UTC time as timezone-naive datetime."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class DataExporter:
    """Exports data from PostgreSQL to Elasticsearch using async operations"""
    
    def __init__(self):
        # Use shared Elasticsearch connection manager
        self.es_manager = ElasticsearchConnectionManager()
        self.es_client: Optional[AsyncElasticsearch] = None
        
    async def connect_elasticsearch(self) -> None:
        """Connect to Elasticsearch using shared manager (async-safe)"""
        self.es_client = await self.es_manager.connect_async()
        
    async def export_data(self, start_date: Optional[datetime] = None) -> None:
        """Export data to Elasticsearch using shared database session"""
        if start_date is None:
            start_date = _naive_utcnow() - timedelta(days=30)
        
        logger.info(f"Exporting data from {start_date}")
        
        # Use shared database session for querying
        async with get_session() as session:
            # Example query - adapt to your actual schema
            query = text("""
                SELECT * FROM market_data 
                WHERE timestamp >= :start_date
                ORDER BY timestamp DESC
            """)
            result = await session.execute(query, {"start_date": start_date})
            rows = result.fetchall()
            
            logger.info(f"Retrieved {len(rows)} rows from database")
            
            # Elasticsearch bulk insert implementation
            # NOTE: This is a basic implementation. For production, consider:
            # 1. Using elasticsearch-py async client (AsyncElasticsearch)
            # 2. Implementing proper index templates and mappings
            # 3. Adding retry logic and error handling
            # 4. Implementing batch processing for large datasets (chunk_size)
            if rows and self.es_client:
                await self._bulk_insert_to_elasticsearch(rows)
            elif rows:
                logger.warning("Elasticsearch client not initialized, skipping export")
        
    async def _bulk_insert_to_elasticsearch(self, rows):
        """
        Bulk insert data into Elasticsearch.
        
        Runs sync bulk operation in a thread to avoid blocking the event loop.
        
        Args:
            rows: Database query results to export
        """
        try:
            # Convert rows to Elasticsearch documents
            actions = []
            for row in rows:
                doc = {
                    "_index": "market_data",
                    "_source": dict(row._mapping)
                }
                actions.append(doc)
            
            logger.info(f"Preparing to bulk insert {len(actions)} documents to Elasticsearch")
            
            if hasattr(self.es_client, 'bulk'):
                from elasticsearch.helpers import async_bulk
                # Use async bulk helper with AsyncElasticsearch client
                success, failed = await async_bulk(
                    self.es_client, actions, raise_on_error=False
                )
                logger.info(f"Elasticsearch bulk insert: {success} succeeded, {len(failed)} failed")
            else:
                logger.warning("Elasticsearch client does not support bulk operations")
                
        except Exception as e:
            logger.error(f"Elasticsearch bulk insert failed: {e}", exc_info=True)
        
    async def run_export_job(self) -> None:
        """Run export job with async/await"""
        logger.info("Starting export job")
        try:
            if not self.es_client:
                await self.connect_elasticsearch()
            
            await self.export_data()
            await self.export_news_to_es()
            await self.export_journal_to_es()
            await self.export_ohlcv_to_es()
            logger.info("Export job completed successfully")
        except Exception as e:
            logger.error(f"Export job failed: {e}", exc_info=True)

    # ------------------------------------------------------------------
    # A4.1 — News & Sentiment Export
    # ------------------------------------------------------------------

    async def ensure_news_index(self) -> None:
        """Create or upgrade the news_articles ES index with Nori mapping (A4.2).

        If the index exists but lacks the Nori analyzer (e.g., was auto-mapped),
        it will be deleted and re-created with the proper mapping.
        After re-creation, all articles' es_synced_at are reset for full re-export.
        """
        if not self.es_client:
            await self.connect_elasticsearch()
        if not self.es_client:
            logger.warning("ES not available — cannot ensure news index")
            return

        mapping_path = _NORI_MAPPING_PATH

        try:
            exists = await self.es_client.indices.exists(index=_NEWS_INDEX)
            if exists:
                # Check if index has Nori analyzer configured
                settings = await self.es_client.indices.get_settings(index=_NEWS_INDEX)
                index_settings = settings.get(_NEWS_INDEX, {}).get("settings", {}).get("index", {})
                analysis = index_settings.get("analysis", {})
                has_nori = "nori_analyzer" in analysis.get("analyzer", {})

                if has_nori:
                    logger.debug("ES index '%s' already has Nori analyzer", _NEWS_INDEX)
                    return

                # Check if Nori plugin is available before attempting re-creation
                nodes_info = await self.es_client.nodes.info(node_id="_local", metric="plugins")
                plugins = []
                for node_data in nodes_info.get("nodes", {}).values():
                    plugins.extend(p.get("name", "") for p in node_data.get("plugins", []))

                if "analysis-nori" not in plugins:
                    logger.warning(
                        "ES index '%s' lacks Nori but plugin not installed — keeping current mapping",
                        _NEWS_INDEX,
                    )
                    return

                # Nori plugin is available but index doesn't have it — re-create
                logger.info("Upgrading ES index '%s' to Nori mapping", _NEWS_INDEX)
                await self.es_client.indices.delete(index=_NEWS_INDEX)

                # Reset es_synced_at so all articles are re-exported
                async with get_session() as session:
                    await session.execute(
                        text("UPDATE news_articles SET es_synced_at = NULL")
                    )
                    await session.commit()
                logger.info("Reset es_synced_at for full re-export after Nori upgrade")

            # Create index with Nori mapping
            if mapping_path and os.path.exists(mapping_path):
                with open(mapping_path, "r", encoding="utf-8") as f:
                    mapping = json.load(f)
                await self.es_client.indices.create(
                    index=_NEWS_INDEX,
                    body=mapping,
                )
                logger.info("Created ES index '%s' with Nori mapping", _NEWS_INDEX)
            else:
                logger.warning("Nori mapping file not found at %s — creating basic index", mapping_path)
                await self.es_client.indices.create(index=_NEWS_INDEX)
        except Exception as exc:
            logger.error("Failed to ensure news index: %s", exc)

    async def export_news_to_es(
        self,
        start_date: Optional[datetime] = None,
        batch_size: int = 100,
    ) -> dict:
        """
        Export only NEW or UPDATED news articles to Elasticsearch.

        Uses es_synced_at column to track which articles have already
        been exported. Only articles with es_synced_at IS NULL are sent.

        Returns:
            Summary dict with success/failure counts.
        """
        if not self.es_client:
            await self.connect_elasticsearch()

        await self.ensure_news_index()

        logger.debug("Exporting un-synced news to ES")

        async with get_session() as session:
            query = text("""
                SELECT id, title, summary, content, url, source, category,
                       author, symbol, language, sentiment_score,
                       positive_prob, negative_prob, neutral_prob,
                       CASE
                           WHEN sentiment_score >= 0.6 THEN 'positive'
                           WHEN sentiment_score <= 0.4 THEN 'negative'
                           ELSE 'neutral'
                       END AS sentiment_label,
                       published_at, created_at
                FROM news_articles
                WHERE es_synced_at IS NULL
                ORDER BY created_at DESC
            """)
            result = await session.execute(query)
            rows = result.fetchall()

        if not rows:
            logger.debug("No news articles to export")
            return {"exported": 0, "failed": 0}

        # Build ES bulk actions
        actions = []
        for row in rows:
            row_dict = dict(row._mapping)
            doc = {
                "_index": _NEWS_INDEX,
                "_id": str(row_dict.get("id", "")),
                "_source": {
                    "article_id": str(row_dict.get("id", "")),
                    "title": row_dict.get("title"),
                    "summary": row_dict.get("summary"),
                    "content": row_dict.get("content"),
                    "url": row_dict.get("url"),
                    "source": row_dict.get("source"),
                    "category": row_dict.get("category"),
                    "author": row_dict.get("author"),
                    "symbols": [row_dict.get("symbol")] if row_dict.get("symbol") else [],
                    "language": row_dict.get("language", "ko"),
                    "sentiment": row_dict.get("sentiment_label"),
                    "sentiment_score": float(row_dict["sentiment_score"]) if row_dict.get("sentiment_score") is not None else None,
                    "positive_prob": float(row_dict["positive_prob"]) if row_dict.get("positive_prob") is not None else None,
                    "negative_prob": float(row_dict["negative_prob"]) if row_dict.get("negative_prob") is not None else None,
                    "neutral_prob": float(row_dict["neutral_prob"]) if row_dict.get("neutral_prob") is not None else None,
                    "published_at": row_dict.get("published_at").isoformat() if row_dict.get("published_at") else None,
                    "collected_at": row_dict.get("created_at").isoformat() if row_dict.get("created_at") else None,
                },
            }
            actions.append(doc)

        logger.info("Bulk indexing %d news articles to ES", len(actions))

        # Collect IDs of successfully exported articles
        exported_ids = [row_dict.get("id") for row_dict in (dict(r._mapping) for r in rows)]

        try:
            from elasticsearch.helpers import async_bulk

            success, errors = await async_bulk(
                self.es_client, actions, raise_on_error=False, chunk_size=batch_size,
            )
            failed_count = len(errors) if isinstance(errors, list) else 0
            logger.info("News ES export: %d succeeded, %d failed", success, failed_count)

            # Mark exported articles so they are not re-sent next cycle
            if exported_ids:
                async with get_session() as session:
                    await session.execute(
                        text("""
                            UPDATE news_articles
                            SET es_synced_at = NOW()
                            WHERE id = ANY(:ids)
                        """),
                        {"ids": exported_ids},
                    )
                    await session.commit()

            return {"exported": success, "failed": failed_count}
        except Exception as exc:
            logger.error("News ES bulk export failed: %s", exc)
            return {"exported": 0, "failed": len(actions), "error": str(exc)}

    async def export_sentiment_to_es(
        self,
        start_date: Optional[datetime] = None,
        batch_size: int = 100,
    ) -> dict:
        """
        Update sentiment data in ES for articles that were exported before
        sentiment was analyzed, or where sentiment was re-calculated.

        Targets articles where:
        - Already synced to ES (es_synced_at IS NOT NULL)
        - Have sentiment data (positive_prob IS NOT NULL)
        - Either sentiment_updated_at > es_synced_at (re-analysis)
          OR sentiment_updated_at IS NULL but sentiment exists (legacy backfill)
        """
        if not self.es_client:
            await self.connect_elasticsearch()

        async with get_session() as session:
            query = text("""
                SELECT id as article_id,
                       sentiment_score,
                       positive_prob,
                       negative_prob,
                       neutral_prob,
                       CASE
                           WHEN sentiment_score >= 0.6 THEN 'positive'
                           WHEN sentiment_score <= 0.4 THEN 'negative'
                           ELSE 'neutral'
                       END as sentiment
                FROM news_articles
                WHERE es_synced_at IS NOT NULL
                  AND positive_prob IS NOT NULL
                  AND (
                      sentiment_updated_at > es_synced_at
                      OR (sentiment_updated_at IS NULL AND sentiment_score IS NOT NULL)
                  )
                LIMIT 500
            """)
            try:
                result = await session.execute(query)
                rows = result.fetchall()
            except Exception as exc:
                logger.warning("Sentiment export query failed: %s", exc)
                return {"updated": 0, "failed": 0}

        if not rows:
            return {"updated": 0, "failed": 0}

        actions = []
        article_ids = []
        for row in rows:
            row_dict = dict(row._mapping)
            article_ids.append(row_dict["article_id"])
            actions.append({
                "_op_type": "update",
                "_index": _NEWS_INDEX,
                "_id": str(row_dict.get("article_id", "")),
                "doc": {
                    "sentiment": row_dict.get("sentiment"),
                    "sentiment_score": float(row_dict["sentiment_score"]) if row_dict.get("sentiment_score") is not None else None,
                    "positive_prob": float(row_dict["positive_prob"]) if row_dict.get("positive_prob") is not None else None,
                    "negative_prob": float(row_dict["negative_prob"]) if row_dict.get("negative_prob") is not None else None,
                    "neutral_prob": float(row_dict["neutral_prob"]) if row_dict.get("neutral_prob") is not None else None,
                },
                "doc_as_upsert": False,
            })

        try:
            from elasticsearch.helpers import async_bulk
            success, errors = await async_bulk(
                self.es_client, actions, raise_on_error=False, chunk_size=batch_size,
            )
            failed_count = len(errors) if isinstance(errors, list) else 0
            logger.info("Sentiment ES update: %d succeeded, %d failed", success, failed_count)

            # Update sentiment_updated_at to prevent re-export
            if article_ids:
                async with get_session() as session:
                    await session.execute(
                        text("UPDATE news_articles SET sentiment_updated_at = NOW(), es_synced_at = NOW() WHERE id = ANY(:ids)"),
                        {"ids": article_ids},
                    )
                    await session.commit()

            return {"updated": success, "failed": failed_count}
        except Exception as exc:
            logger.error("Sentiment ES update failed: %s", exc)
            return {"updated": 0, "failed": len(actions), "error": str(exc)}
        
    # ------------------------------------------------------------------
    # Journal Export
    # ------------------------------------------------------------------

    _JOURNAL_INDEX = "trading_journal"
    _JOURNAL_MAPPING_CANDIDATES = [
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "config", "journal-mapping.json"),
        "/app/config/journal-mapping.json",
    ]

    async def ensure_journal_index(self) -> None:
        """Create trading_journal ES index with Nori mapping if not exists."""
        if not self.es_client:
            await self.connect_elasticsearch()
        if not self.es_client:
            return

        try:
            exists = await self.es_client.indices.exists(index=self._JOURNAL_INDEX)
            if exists:
                return

            mapping_path = ""
            for candidate in self._JOURNAL_MAPPING_CANDIDATES:
                norm = os.path.normpath(candidate)
                if os.path.exists(norm):
                    mapping_path = norm
                    break

            if mapping_path:
                with open(mapping_path, "r", encoding="utf-8") as f:
                    mapping = json.load(f)
                await self.es_client.indices.create(index=self._JOURNAL_INDEX, body=mapping)
                logger.info("Created ES index '%s' with journal mapping", self._JOURNAL_INDEX)
            else:
                await self.es_client.indices.create(index=self._JOURNAL_INDEX)
                logger.warning("Journal mapping not found — created basic index")
        except Exception as exc:
            logger.error("Failed to ensure journal index: %s", exc)

    async def export_journal_to_es(self, batch_size: int = 100) -> dict:
        """
        Export un-synced trading journal entries to Elasticsearch.

        Uses es_synced_at column on trading_journal table.
        """
        if not self.es_client:
            await self.connect_elasticsearch()

        await self.ensure_journal_index()

        async with get_session() as session:
            query = text("""
                SELECT id, entry_id, timestamp, symbol, side, quantity, price,
                       executed_price, commission, tax,
                       trigger_strategy_name, trigger_condition,
                       trigger_indicator_values,
                       status, realized_pnl, pnl_percentage,
                       notes, market_conditions, account_id
                FROM trading_journal
                WHERE es_synced_at IS NULL
                ORDER BY timestamp DESC
                LIMIT 1000
            """)
            result = await session.execute(query)
            rows = result.fetchall()

        if not rows:
            return {"exported": 0, "failed": 0}

        actions = []
        row_ids = []
        for row in rows:
            d = dict(row._mapping)
            row_ids.append(d["id"])
            doc = {
                "_index": self._JOURNAL_INDEX,
                "_id": d.get("entry_id") or str(d["id"]),
                "_source": {
                    "entry_id": d.get("entry_id"),
                    "timestamp": d["timestamp"].isoformat() if d.get("timestamp") else None,
                    "symbol": d.get("symbol"),
                    "side": d.get("side"),
                    "quantity": d.get("quantity"),
                    "price": float(d["price"]) if d.get("price") is not None else None,
                    "executed_price": float(d["executed_price"]) if d.get("executed_price") is not None else None,
                    "commission": float(d["commission"]) if d.get("commission") is not None else None,
                    "tax": float(d["tax"]) if d.get("tax") is not None else None,
                    "trigger_strategy_name": d.get("trigger_strategy_name"),
                    "trigger_condition": d.get("trigger_condition"),
                    "trigger_indicator_values": d.get("trigger_indicator_values"),
                    "status": d.get("status"),
                    "realized_pnl": float(d["realized_pnl"]) if d.get("realized_pnl") is not None else None,
                    "pnl_percentage": float(d["pnl_percentage"]) if d.get("pnl_percentage") is not None else None,
                    "notes": d.get("notes"),
                    "market_conditions": d.get("market_conditions"),
                    "account_id": d.get("account_id"),
                },
            }
            actions.append(doc)

        logger.info("Bulk indexing %d journal entries to ES", len(actions))

        try:
            from elasticsearch.helpers import async_bulk
            success, errors = await async_bulk(
                self.es_client, actions, raise_on_error=False, chunk_size=batch_size,
            )
            failed_count = len(errors) if isinstance(errors, list) else 0
            logger.info("Journal ES export: %d succeeded, %d failed", success, failed_count)

            if row_ids:
                async with get_session() as session:
                    await session.execute(
                        text("UPDATE trading_journal SET es_synced_at = NOW() WHERE id = ANY(:ids)"),
                        {"ids": row_ids},
                    )
                    await session.commit()

            return {"exported": success, "failed": failed_count}
        except Exception as exc:
            logger.error("Journal ES bulk export failed: %s", exc)
            return {"exported": 0, "failed": len(actions), "error": str(exc)}

    # ------------------------------------------------------------------
    # Market Data (OHLCV) Export
    # ------------------------------------------------------------------

    _MARKET_INDEX = "market_data"
    _MARKET_MAPPING_CANDIDATES = [
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "config", "elasticsearch-mapping.json"),
        "/app/config/elasticsearch-mapping.json",
    ]

    async def ensure_market_index(self) -> None:
        """Create market_data ES index if not exists."""
        if not self.es_client:
            await self.connect_elasticsearch()
        if not self.es_client:
            return

        try:
            exists = await self.es_client.indices.exists(index=self._MARKET_INDEX)
            if exists:
                return

            mapping_path = ""
            for candidate in self._MARKET_MAPPING_CANDIDATES:
                norm = os.path.normpath(candidate)
                if os.path.exists(norm):
                    mapping_path = norm
                    break

            if mapping_path:
                with open(mapping_path, "r", encoding="utf-8") as f:
                    mapping = json.load(f)
                await self.es_client.indices.create(index=self._MARKET_INDEX, body=mapping)
                logger.info("Created ES index '%s' with market mapping", self._MARKET_INDEX)
            else:
                await self.es_client.indices.create(index=self._MARKET_INDEX)
                logger.warning("Market mapping not found — created basic index")
        except Exception as exc:
            logger.error("Failed to ensure market index: %s", exc)

    async def export_ohlcv_to_es(
        self,
        days_back: int = 1,
        batch_size: int = 500,
    ) -> dict:
        """
        Export recent OHLCV market data to Elasticsearch.

        Designed to be called daily by a scheduler.
        Only exports data from the last N days to avoid duplicating everything.
        Uses _id = {symbol}_{timestamp} for idempotent upsert.
        """
        if not self.es_client:
            await self.connect_elasticsearch()

        await self.ensure_market_index()

        async with get_session() as session:
            query = text("""
                SELECT symbol, timestamp, open, high, low, close, volume
                FROM market_data
                WHERE timestamp >= NOW() - INTERVAL ':days days'
                ORDER BY timestamp DESC
                LIMIT 10000
            """.replace(":days", str(int(days_back))))
            result = await session.execute(query)
            rows = result.fetchall()

        if not rows:
            return {"exported": 0, "failed": 0}

        actions = []
        for row in rows:
            d = dict(row._mapping)
            ts = d["timestamp"]
            doc_id = f"{d['symbol']}_{ts.strftime('%Y%m%d%H%M%S') if hasattr(ts, 'strftime') else str(ts)}"
            actions.append({
                "_index": self._MARKET_INDEX,
                "_id": doc_id,
                "_source": {
                    "symbol": d["symbol"],
                    "timestamp": ts.isoformat() if hasattr(ts, "isoformat") else str(ts),
                    "open_price": float(d["open"]) if d.get("open") is not None else None,
                    "high_price": float(d["high"]) if d.get("high") is not None else None,
                    "low_price": float(d["low"]) if d.get("low") is not None else None,
                    "close_price": float(d["close"]) if d.get("close") is not None else None,
                    "volume": int(d["volume"]) if d.get("volume") is not None else 0,
                },
            })

        logger.info("Bulk indexing %d OHLCV records to ES", len(actions))

        try:
            from elasticsearch.helpers import async_bulk
            success, errors = await async_bulk(
                self.es_client, actions, raise_on_error=False, chunk_size=batch_size,
            )
            failed_count = len(errors) if isinstance(errors, list) else 0
            logger.info("OHLCV ES export: %d succeeded, %d failed", success, failed_count)
            return {"exported": success, "failed": failed_count}
        except Exception as exc:
            logger.error("OHLCV ES bulk export failed: %s", exc)
            return {"exported": 0, "failed": len(actions), "error": str(exc)}

    def close(self) -> None:
        """Close Elasticsearch connection (sync only)"""
        self.es_manager.close()

    async def close_async(self) -> None:
        """Close Elasticsearch async connection (prevents unclosed aiohttp sessions)"""
        await self.es_manager.close_async()
        self.es_client = None


async def main():
    """Async entry point for standalone execution"""
    exporter = DataExporter()
    try:
        exporter.connect_elasticsearch()
        await exporter.run_export_job()
    finally:
        exporter.close()


if __name__ == '__main__':
    # Run async main function
    asyncio.run(main())

