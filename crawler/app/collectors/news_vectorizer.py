"""
News Vectorizer - Generate Embeddings for RAG

Generates vector embeddings for news articles to enable:
- Semantic similarity search
- Historical event matching
- Contextual retrieval for LLM prompts

Uses OpenAI's text-embedding models or open-source alternatives.
"""
from datetime import datetime, timezone
from decimal import Decimal
from typing import List, Optional, Dict, Tuple
import uuid

import httpx
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class NewsVectorizer:
    """
    Vectorizer for news articles
    
    Supports multiple embedding models:
    - OpenAI text-embedding-3-small (1536 dims, $0.02/1M tokens)
    - OpenAI text-embedding-3-large (3072 dims, $0.13/1M tokens)
    - sentence-transformers/all-MiniLM-L6-v2 (384 dims, free)
    - sentence-transformers/paraphrase-multilingual-mpnet-base-v2 (768 dims, free)
    """
    
    def __init__(
        self,
        session: Session,
        model: str = "text-embedding-3-small",
        api_key: Optional[str] = None,
        use_local: bool = False,
    ):
        """
        Initialize news vectorizer
        
        Args:
            session: Database session
            model: Embedding model name
            api_key: OpenAI API key (required if use_local=False)
            use_local: Use local sentence-transformers instead of API
        """
        self.session = session
        self.model = model
        self.api_key = api_key
        self.use_local = use_local
        
        if use_local:
            try:
                from sentence_transformers import SentenceTransformer
                self.local_model = SentenceTransformer(model)
                logger.info(f"[OK] Loaded local embedding model: {model}")
            except ImportError:
                logger.error("sentence-transformers not installed. Run: pip install sentence-transformers")
                raise
        else:
            if not api_key:
                raise ValueError("API key required for OpenAI embeddings")
            self.client = httpx.AsyncClient()
    
    async def generate_embedding(
        self,
        text: str,
        max_length: int = 8000,
    ) -> List[float]:
        """
        Generate embedding vector for text
        
        Args:
            text: Input text to embed
            max_length: Maximum text length (truncate if longer)
            
        Returns:
            List of floats representing the embedding vector
        """
        # Truncate text if too long
        if len(text) > max_length:
            text = text[:max_length]
            logger.debug(f"Truncated text to {max_length} characters")
        
        if self.use_local:
            # Local embedding with sentence-transformers
            embedding = self.local_model.encode(text, show_progress_bar=False)
            return embedding.tolist()
        
        else:
            # OpenAI API embedding
            try:
                response = await self.client.post(
                    "https://api.openai.com/v1/embeddings",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.model,
                        "input": text,
                    },
                    timeout=30.0,
                )
                response.raise_for_status()
                
                data = response.json()
                embedding = data["data"][0]["embedding"]
                
                logger.debug(
                    f"Generated embedding: {len(embedding)} dimensions, "
                    f"usage: {data.get('usage', {}).get('total_tokens', 0)} tokens"
                )
                
                return embedding
            
            except httpx.HTTPError as e:
                logger.error(f"Failed to generate embedding: {e}")
                raise
    
    async def embed_news_article(
        self,
        news_id: int,
        symbol: str,
        title: str,
        summary: Optional[str] = None,
        content: Optional[str] = None,
        published_at: Optional[datetime] = None,
    ) -> str:
        """
        Generate and store embedding for a news article
        
        Args:
            news_id: News article ID
            symbol: Stock symbol mentioned in news
            title: News title
            summary: News summary
            content: Full news content
            published_at: Publication timestamp
            
        Returns:
            UUID of created embedding record
        """
        # Combine title, summary, and content for embedding
        text_parts = [title]
        if summary:
            text_parts.append(summary)
        if content:
            # Truncate content to avoid token limits
            text_parts.append(content[:2000])
        
        combined_text = " ".join(text_parts)
        
        # Generate embedding
        embedding = await self.generate_embedding(combined_text)
        
        # Store in database
        embedding_uuid = str(uuid.uuid4())
        
        query = """
        INSERT INTO news_embeddings (uuid, news_id, symbol, embedding, title, summary, published_at)
        VALUES (:uuid, :news_id, :symbol, :embedding::vector, :title, :summary, :published_at)
        ON CONFLICT (news_id) DO UPDATE SET
            embedding = EXCLUDED.embedding,
            title = EXCLUDED.title,
            summary = EXCLUDED.summary,
            published_at = EXCLUDED.published_at,
            updated_at = CURRENT_TIMESTAMP
        RETURNING uuid;
        """
        
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(
                text(query),
                {
                    "uuid": embedding_uuid,
                    "news_id": news_id,
                    "symbol": symbol,
                    "embedding": str(embedding),
                    "title": title,
                    "summary": summary,
                    "published_at": published_at or datetime.now(KST),
                },
            )
            await self.session.commit()
        else:
            result = self.session.execute(
                text(query),
                {
                    "uuid": embedding_uuid,
                    "news_id": news_id,
                    "symbol": symbol,
                    "embedding": str(embedding),
                    "title": title,
                    "summary": summary,
                    "published_at": published_at or datetime.now(KST),
                },
            )
            self.session.commit()
        
        logger.info(
            f"[OK] Created embedding for news {news_id} ({symbol}): {embedding_uuid}"
        )
        
        return embedding_uuid
    
    async def find_similar_news(
        self,
        query_text: str,
        symbol: Optional[str] = None,
        limit: int = 10,
        similarity_threshold: float = 0.7,
        days_back: Optional[int] = None,
    ) -> List[Dict]:
        """
        Find similar news articles using vector similarity search
        
        Args:
            query_text: Query text to find similar articles
            symbol: Filter by stock symbol (optional)
            limit: Maximum number of results
            similarity_threshold: Minimum similarity score (0-1)
            days_back: Only search news from last N days
            
        Returns:
            List of dicts with keys: news_id, symbol, title, summary, 
                                     published_at, similarity
        """
        # Generate query embedding
        query_embedding = await self.generate_embedding(query_text)
        
        # Build SQL query
        filters = []
        params = {
            "query_embedding": str(query_embedding),
            "limit": limit,
            "similarity_threshold": similarity_threshold,
        }
        
        if symbol:
            filters.append("symbol = :symbol")
            params["symbol"] = symbol
        
        if days_back:
            filters.append("published_at >= NOW() - make_interval(days => :days_back)")
            params["days_back"] = days_back
        
        where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""
        
        query = f"""
        SELECT 
            news_id,
            symbol,
            title,
            summary,
            published_at,
            1 - (embedding <=> :query_embedding::vector) AS similarity
        FROM news_embeddings
        {where_clause}
        ORDER BY embedding <=> :query_embedding::vector
        LIMIT :limit;
        """
        
        if isinstance(self.session, AsyncSession):
            result = await self.session.execute(text(query), params)
            rows = result.fetchall()
        else:
            result = self.session.execute(text(query), params)
            rows = result.fetchall()
        
        # Filter by similarity threshold
        similar_news = []
        for row in rows:
            if row.similarity >= similarity_threshold:
                similar_news.append({
                    "news_id": row.news_id,
                    "symbol": row.symbol,
                    "title": row.title,
                    "summary": row.summary,
                    "published_at": row.published_at,
                    "similarity": float(row.similarity),
                })
        
        logger.info(
            f"Found {len(similar_news)} similar news articles "
            f"(threshold: {similarity_threshold:.2f})"
        )
        
        return similar_news
    
    async def find_historical_similar_events(
        self,
        current_event: str,
        symbol: str,
        lookback_days: int = 365,
        limit: int = 5,
    ) -> List[Dict]:
        """
        Find historically similar events for a given stock
        
        Useful for contextualizing current events:
        - "Has this stock reacted to similar news before?"
        - "What was the market reaction to similar events?"
        
        Args:
            current_event: Description of current event
            symbol: Stock symbol
            lookback_days: How far back to search
            limit: Maximum number of results
            
        Returns:
            List of similar historical events with metadata
        """
        similar_events = await self.find_similar_news(
            query_text=current_event,
            symbol=symbol,
            limit=limit,
            similarity_threshold=0.6,
            days_back=lookback_days,
        )
        
        logger.info(
            f"Found {len(similar_events)} historically similar events for {symbol} "
            f"(lookback: {lookback_days} days)"
        )
        
        return similar_events
    
    async def batch_embed_news(
        self,
        news_articles: List[Dict],
        batch_size: int = 10,
    ) -> int:
        """
        Batch process multiple news articles for embedding
        
        Args:
            news_articles: List of dicts with keys: news_id, symbol, title, 
                          summary, content, published_at
            batch_size: Number of articles to process at once
            
        Returns:
            Number of embeddings created
        """
        total_embedded = 0
        
        for i in range(0, len(news_articles), batch_size):
            batch = news_articles[i:i + batch_size]
            
            for article in batch:
                try:
                    await self.embed_news_article(
                        news_id=article["news_id"],
                        symbol=article["symbol"],
                        title=article["title"],
                        summary=article.get("summary"),
                        content=article.get("content"),
                        published_at=article.get("published_at"),
                    )
                    total_embedded += 1
                
                except Exception as e:
                    logger.error(
                        f"Failed to embed news {article['news_id']}: {e}",
                        exc_info=True,
                    )
            
            logger.info(
                f"Processed batch {i // batch_size + 1}: "
                f"{total_embedded}/{len(news_articles)} embedded"
            )
        
        logger.info(f"[OK] Batch embedding complete: {total_embedded} articles")
        
        return total_embedded
    
    async def close(self):
        """Close resources"""
        if not self.use_local and hasattr(self, 'client'):
            await self.client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()
