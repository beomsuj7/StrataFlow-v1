"""
RAG (Retrieval-Augmented Generation) Pipeline

Implements vector search to provide relevant context to LLM prompts:
- Semantic search across historical news
- Similar event retrieval
- Context-aware prompt enhancement
"""
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional, Dict, Any, Protocol, runtime_checkable

from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession

from shared.clients.llm.prompt_manager import get_prompt_manager
from shared.clients.llm.base import LLMProvider
from shared.core.logger import get_logger

logger = get_logger(__name__)


@runtime_checkable
class NewsVectorizerProtocol(Protocol):
    """Protocol for news vectorizer -- decouples backend from crawler internals."""

    async def generate_embedding(self, text: str, max_length: int = 8000) -> List[float]: ...
    async def find_similar_news(self, *args, **kwargs) -> Any: ...
    async def find_historical_similar_events(self, *args, **kwargs) -> Any: ...
    async def close(self) -> None: ...


def _get_default_llm() -> Optional[LLMProvider]:
    """Create the default LLM adapter based on settings (OpenRouter / Gemini / OpenAI / Claude)."""
    try:
        from shared.core.config import settings
        provider = getattr(settings, "llm_provider", "openrouter").lower()
        if provider == "openrouter":
            key = getattr(settings, "openrouter_api_key", None)
            if key:
                from shared.clients.llm.openrouter_adapter import OpenRouterAdapter
                models = getattr(settings, "openrouter_models", None)
                return OpenRouterAdapter(api_key=key, models=models)
        elif provider == "gemini":
            key = getattr(settings, "gemini_api_key", None)
            if key:
                from shared.clients.llm.gemini_adapter import GeminiAdapter
                return GeminiAdapter(api_key=key, model=getattr(settings, "llm_model", "gemini-2.0-flash"))
        elif provider == "claude":
            key = getattr(settings, "claude_api_key", None)
            if key:
                from shared.clients.llm.claude_adapter import ClaudeAdapter
                return ClaudeAdapter(api_key=key, model=getattr(settings, "llm_model", "claude-3-sonnet-20240229"))
        else:  # openai
            key = getattr(settings, "openai_api_key", None)
            if key:
                from shared.clients.llm.openai_adapter import OpenAIAdapter
                return OpenAIAdapter(api_key=key, model=getattr(settings, "llm_model", "gpt-4"))
    except Exception as e:
        logger.warning(f"Failed to create default LLM adapter: {e}")
    return None


class RAGPipeline:
    """
    Retrieval-Augmented Generation Pipeline
    
    Enhances LLM responses with relevant historical context
    retrieved via vector similarity search.
    """
    
    def __init__(
        self,
        session: Session,
        llm_adapter: Optional[LLMProvider] = None,
        vectorizer: Optional[NewsVectorizerProtocol] = None,
        api_key: Optional[str] = None,
    ):
        """
        Initialize RAG pipeline
        
        Args:
            session: Database session
            llm_adapter: LLM client adapter (auto-detected from settings)
            vectorizer: News vectorizer implementing NewsVectorizerProtocol
            api_key: API key (ignored when _get_default_llm is used)
        """
        self.session = session
        
        # Initialize LLM adapter
        if llm_adapter is None:
            self.llm = _get_default_llm()
        else:
            self.llm = llm_adapter
        
        # Initialize vectorizer (lazy import to avoid cross-service coupling)
        if vectorizer is None:
            try:
                from crawler.app.collectors.news_vectorizer import NewsVectorizer
                self.vectorizer = NewsVectorizer(
                    session=session,
                    model="text-embedding-3-small",
                    api_key=api_key,
                    use_local=False,
                ) if api_key else None
            except ImportError:
                logger.warning("NewsVectorizer not available -- RAG vector search disabled")
                self.vectorizer = None
        else:
            self.vectorizer = vectorizer
        
        # Initialize prompt manager
        self.prompt_manager = get_prompt_manager()

    async def close(self) -> None:
        """Release resources held by the RAG pipeline."""
        if self.vectorizer is not None:
            try:
                await self.vectorizer.close()
            except Exception:
                pass  # best-effort cleanup

    def is_vector_search_available(self) -> bool:
        """Return True if the vectorizer is initialized and usable."""
        return self.vectorizer is not None
    
    async def retrieve_context(
        self,
        query: str,
        symbol: Optional[str] = None,
        top_k: int = 5,
        similarity_threshold: float = 0.7,
        days_back: int = 365,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant context documents using vector search
        
        Args:
            query: Query text for retrieval
            symbol: Filter by stock symbol (optional)
            top_k: Number of documents to retrieve
            similarity_threshold: Minimum similarity score
            days_back: Search window in days
            
        Returns:
            List of relevant documents with metadata
        """
        if not self.vectorizer:
            logger.error("Vectorizer not initialized")
            return []
        
        # Perform vector similarity search
        similar_docs = await self.vectorizer.find_similar_news(
            query_text=query,
            symbol=symbol,
            limit=top_k,
            similarity_threshold=similarity_threshold,
            days_back=days_back,
        )
        
        logger.info(
            f"Retrieved {len(similar_docs)} relevant documents for query: '{query[:50]}...'"
        )
        
        return similar_docs
    
    def format_context(
        self,
        documents: List[Dict[str, Any]],
        max_length: int = 2000,
    ) -> str:
        """
        Format retrieved documents into context string
        
        Args:
            documents: List of retrieved documents
            max_length: Maximum context length in characters
            
        Returns:
            Formatted context string
        """
        if not documents:
            return "No relevant historical context found."
        
        context_parts = []
        current_length = 0
        
        for i, doc in enumerate(documents, 1):
            doc_text = (
                f"[{i}] {doc['published_at'].date()} - {doc['title']}\n"
                f"    Summary: {doc.get('summary', 'N/A')}\n"
                f"    Similarity: {doc['similarity']:.2f}\n"
            )
            
            if current_length + len(doc_text) > max_length:
                break
            
            context_parts.append(doc_text)
            current_length += len(doc_text)
        
        context = "\n".join(context_parts)
        
        logger.debug(f"Formatted context: {len(context)} characters from {len(context_parts)} documents")
        
        return context
    
    async def generate_with_context(
        self,
        prompt_name: str,
        query: str,
        symbol: Optional[str] = None,
        retrieve_context: bool = True,
        top_k: int = 5,
        **prompt_variables,
    ) -> Optional[str]:
        """
        Generate LLM response with retrieved context
        
        Args:
            prompt_name: Name of prompt template to use
            query: User query for context retrieval
            symbol: Stock symbol filter
            retrieve_context: Whether to retrieve context via RAG
            top_k: Number of context documents to retrieve
            **prompt_variables: Additional template variables
            
        Returns:
            LLM-generated response with context
        """
        if not self.llm:
            logger.error("LLM adapter not initialized")
            return None
        
        # Retrieve relevant context if enabled
        retrieved_context = ""
        if retrieve_context:
            docs = await self.retrieve_context(
                query=query,
                symbol=symbol,
                top_k=top_k,
            )
            retrieved_context = self.format_context(docs)
        
        # Render prompt with context
        prompt_variables["retrieved_context"] = retrieved_context
        
        rendered_prompt = self.prompt_manager.render(
            prompt_name,
            **prompt_variables,
        )
        
        if not rendered_prompt:
            logger.error(f"Failed to render prompt: {prompt_name}")
            return None
        
        # Generate LLM response
        try:
            response = await self.llm.generate(
                prompt=rendered_prompt,
                max_tokens=1000,
                temperature=0.7,
            )
            
            logger.info(f"Generated response using RAG pipeline (prompt: {prompt_name})")
            
            return response.content if hasattr(response, 'content') else response
        
        except Exception as e:
            logger.error(f"Failed to generate LLM response: {e}", exc_info=True)
            return None
    
    async def answer_question(
        self,
        question: str,
        symbol: Optional[str] = None,
        top_k: int = 5,
    ) -> Dict[str, Any]:
        """
        Answer user question with RAG-enhanced context
        
        Args:
            question: User's question
            symbol: Stock symbol context (optional)
            top_k: Number of context documents
            
        Returns:
            Dict with keys: answer, sources, confidence
        """
        # Retrieve relevant context
        docs = await self.retrieve_context(
            query=question,
            symbol=symbol,
            top_k=top_k,
        )
        
        if not docs:
            return {
                "answer": "I don't have enough historical context to answer this question.",
                "sources": [],
                "confidence": 0.0,
            }
        
        # Format context
        context = self.format_context(docs)
        
        # Generate answer using RAG context summary prompt
        rendered_prompt = self.prompt_manager.render(
            "rag_context_summary",
            query=question,
            retrieved_docs=context,
        )
        
        if not rendered_prompt or not self.llm:
            return {
                "answer": "Unable to generate response.",
                "sources": [],
                "confidence": 0.0,
            }
        
        try:
            answer = await self.llm.generate(
                prompt=rendered_prompt,
                max_tokens=500,
                temperature=0.5,
            )
            
            # Calculate confidence based on average similarity
            avg_similarity = sum(doc['similarity'] for doc in docs) / len(docs)
            
            return {
                "answer": answer.content.strip() if hasattr(answer, 'content') else str(answer).strip(),
                "sources": [
                    {
                        "title": doc["title"],
                        "date": doc["published_at"].date().isoformat(),
                        "similarity": doc["similarity"],
                    }
                    for doc in docs
                ],
                "confidence": avg_similarity,
            }
        
        except Exception as e:
            logger.error(f"Failed to answer question: {e}", exc_info=True)
            return {
                "answer": f"Error: {str(e)}",
                "sources": [],
                "confidence": 0.0,
            }
    
    async def validate_signal_with_history(
        self,
        symbol: str,
        signal_type: str,
        current_price: Decimal,
        indicators: str,
        lookback_days: int = 365,
    ) -> Dict[str, Any]:
        """
        Validate trading signal against historical similar events
        
        Args:
            symbol: Stock symbol
            signal_type: Type of signal (e.g., "BUY", "SELL")
            current_price: Current stock price
            indicators: Technical indicator values
            lookback_days: Historical lookback period
            
        Returns:
            Dict with validation results and recommendations
        """
        # Find historically similar events
        if not self.vectorizer:
            logger.error("Vectorizer not initialized -- cannot validate signal")
            return {
                "is_valid": False,
                "confidence": 0.0,
                "recommendation": "HOLD",
                "reasoning": "No vectorizer available for historical validation",
            }

        query = f"{signal_type} signal for {symbol} based on {indicators}"
        
        similar_events = await self.vectorizer.find_historical_similar_events(
            current_event=query,
            symbol=symbol,
            lookback_days=lookback_days,
            limit=5,
        )
        
        if not similar_events:
            logger.warning(f"No historical similar events found for {symbol}")
            historical_context = "No similar historical events found."
        else:
            historical_context = self.format_context(similar_events, max_length=1000)
        
        # Generate validation using signal_validation prompt
        if not self.llm:
            logger.error("LLM adapter not initialized")
            return {
                "is_valid": False,
                "confidence": 0.0,
                "recommendation": "HOLD",
                "reasoning": "Cannot validate without LLM",
            }
        
        rendered_prompt = self.prompt_manager.render(
            "signal_validation",
            symbol=symbol,
            signal_type=signal_type,
            current_price=f"{current_price:,.2f}",
            indicators=indicators,
            historical_events=historical_context,
        )
        
        if not rendered_prompt:
            logger.error("Failed to render signal_validation prompt")
            return {
                "is_valid": False,
                "confidence": 0.0,
                "recommendation": "HOLD",
                "reasoning": "Failed to generate validation prompt",
            }
        
        try:
            validation = await self.llm.generate(
                prompt=rendered_prompt,
                max_tokens=500,
                temperature=0.4,
            )
            
            # Parse validation response (simplified - should use structured output)
            return {
                "is_valid": True,
                "confidence": 0.75,  # Would extract from LLM response
                "recommendation": "BUY",  # Would extract from LLM response
                "reasoning": validation.content.strip() if hasattr(validation, 'content') else str(validation).strip(),
                "historical_matches": len(similar_events),
            }
        
        except Exception as e:
            logger.error(f"Failed to validate signal: {e}", exc_info=True)
            return {
                "is_valid": False,
                "confidence": 0.0,
                "recommendation": "HOLD",
                "reasoning": f"Validation error: {str(e)}",
            }
    
    async def close(self):
        """Close resources"""
        if self.vectorizer:
            await self.vectorizer.close()
        if self.llm:
            await self.llm.close()
