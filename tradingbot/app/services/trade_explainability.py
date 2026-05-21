"""
Trade Explainability Logger

Generate natural language explanations for every trade executed by the system.
Provides transparency and auditability for algorithmic trading decisions.
"""
from datetime import datetime, timezone
from typing import Dict, Optional, Any, List
from decimal import Decimal
import json
from shared.core.logger import get_logger

from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from shared.clients.llm.prompt_manager import get_prompt_manager
from shared.clients.llm.base import LLMProvider
from shared.database.models import TradeExplanationModel, OrderModel
from shared.core.timezone import KST

logger = get_logger(__name__)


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


class TradeExplainabilityLogger:
    """
    Trade explainability logger
    
    Generates human-readable explanations for every trade:
    - Why the trade was made
    - What signals triggered it
    - Risk/reward assessment
    - Expected outcome
    """
    
    def __init__(
        self,
        session: Session,
        llm_adapter: Optional[LLMProvider] = None,
        api_key: Optional[str] = None,
        log_to_db: bool = True,
        log_to_file: bool = True,
        log_file_path: str = "logs/trade_explanations.jsonl",
    ):
        """
        Initialize trade explainability logger
        
        Args:
            session: Database session
            llm_adapter: LLM client adapter
            api_key: API key (ignored when _get_default_llm is used)
            log_to_db: Whether to log to database
            log_to_file: Whether to log to file
            log_file_path: Path to JSONL log file
        """
        self.session = session
        self.log_to_db = log_to_db
        self.log_to_file = log_to_file
        self.log_file_path = log_file_path
        
        # Initialize LLM
        if llm_adapter is None:
            self.llm = _get_default_llm()
        else:
            self.llm = llm_adapter
        
        # Initialize prompt manager
        self.prompt_manager = get_prompt_manager()
    
    async def explain_trade(
        self,
        order_id: str,
        symbol: str,
        side: str,
        quantity: int,
        price: Decimal,
        strategy_name: str,
        indicators: Dict[str, Any],
        reason: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Generate explanation for a trade
        
        Args:
            order_id: Unique order identifier
            symbol: Stock symbol
            side: BUY or SELL
            quantity: Number of shares
            price: Execution price
            strategy_name: Name of strategy that triggered trade
            indicators: Technical indicator values
            reason: Optional manual reason
            metadata: Additional context
            
        Returns:
            Dict with explanation and metadata
        """
        # Format indicators string
        indicators_str = ", ".join([
            f"{key}={value:.2f}" if isinstance(value, (int, float, Decimal)) else f"{key}={value}"
            for key, value in indicators.items()
        ])
        
        # Generate explanation using LLM (if available)
        explanation = None
        tokens_used = 0
        if self.llm:
            try:
                rendered_prompt = self.prompt_manager.render(
                    "trade_explanation",
                    symbol=symbol,
                    side=side,
                    quantity=str(quantity),
                    price=f"{float(price):,.2f} KRW",
                    strategy=strategy_name,
                    indicators=indicators_str,
                )
                
                if rendered_prompt:
                    llm_response = await self.llm.generate(
                        prompt=rendered_prompt,
                        max_tokens=300,
                        temperature=0.5,
                    )
                    explanation = llm_response.content.strip()
                    tokens_used = llm_response.tokens_used
            
            except Exception as e:
                logger.error(f"Failed to generate LLM explanation: {e}")
                explanation = None
                tokens_used = 0
        
        # Fallback to template-based explanation
        if not explanation:
            explanation = self._generate_template_explanation(
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=price,
                strategy_name=strategy_name,
                indicators=indicators,
                reason=reason,
            )
        
        # Build explanation record
        explanation_record = {
            "order_id": order_id,
            "timestamp": datetime.now(KST).isoformat(),
            "symbol": symbol,
            "side": side,
            "quantity": quantity,
            "price": float(price),
            "strategy": strategy_name,
            "indicators": indicators,
            "explanation": explanation,
            "metadata": metadata or {},
            "tokens_used": tokens_used,
        }
        
        # Log to database
        if self.log_to_db:
            await self._log_to_database(explanation_record)
        
        # Log to file
        if self.log_to_file:
            await self._log_to_file(explanation_record)
        
        logger.info(
            f"Generated trade explanation for {order_id}: "
            f"{symbol} {side} {quantity} @ {price}"
        )
        
        return explanation_record
    
    def _generate_template_explanation(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: Decimal,
        strategy_name: str,
        indicators: Dict[str, Any],
        reason: Optional[str] = None,
    ) -> str:
        """
        Generate template-based explanation (fallback when LLM unavailable)
        
        Args:
            symbol: Stock symbol
            side: BUY or SELL
            quantity: Number of shares
            price: Execution price
            strategy_name: Strategy name
            indicators: Technical indicators
            reason: Optional manual reason
            
        Returns:
            Explanation string
        """
        if reason:
            return reason
        
        # Extract key indicators
        rsi = indicators.get('RSI', indicators.get('rsi'))
        macd = indicators.get('MACD', indicators.get('macd'))
        volume_ratio = indicators.get('volume_ratio', indicators.get('Volume Ratio'))
        
        # Generate explanation based on strategy and indicators
        if side == "BUY":
            explanations = [
                f"Entered {side} position in {symbol} ({quantity} shares @ W{float(price):,.0f}) using {strategy_name} strategy."
            ]
            
            if rsi and rsi < 30:
                explanations.append(f"RSI indicates oversold condition ({rsi:.1f} < 30), suggesting potential reversal.")
            
            if macd and macd > 0:
                explanations.append("MACD shows bullish signal with positive histogram.")
            
            if volume_ratio and volume_ratio > 1.5:
                explanations.append(f"Volume surge detected ({volume_ratio:.1f}x average), confirming buying interest.")
            
            explanations.append(f"Expected to benefit from {strategy_name.lower()} momentum.")
        
        else:  # SELL
            explanations = [
                f"Exited position in {symbol} ({quantity} shares @ \u20a9{float(price):,.0f}) based on {strategy_name} exit criteria."
            ]
            
            if rsi and rsi > 70:
                explanations.append(f"RSI indicates overbought condition ({rsi:.1f} > 70), taking profit.")
            
            if macd and macd < 0:
                explanations.append("MACD turned bearish, closing position to preserve gains.")
            
            explanations.append("Risk management dictated exit at this price level.")
        
        return " ".join(explanations)
    
    async def _log_to_database(self, record: Dict[str, Any]) -> None:
        """
        Log explanation to database using TradeExplanationModel ORM
        
        Args:
            record: Explanation record
        """
        try:
            order_uuid = record["order_id"]
            
            # Find the Order by UUID to get the integer ID
            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(
                    select(OrderModel).where(OrderModel.uuid == order_uuid)
                )
                order = result.scalar_one_or_none()
            else:
                order = self.session.query(OrderModel).filter(
                    OrderModel.uuid == order_uuid
                ).first()
            
            if not order:
                logger.warning(f"Order with UUID {order_uuid} not found, skipping database log")
                return
            
            # Generate summary (first 500 chars of explanation)
            summary = record["explanation"][:497] + "..." if len(record["explanation"]) > 500 else record["explanation"]
            
            # Create TradeExplanation record
            trade_explanation = TradeExplanationModel(
                order_id=order.id,
                explanation=record["explanation"],
                summary=summary,
                market_context=record.get("metadata", {}),
                strategy_context={
                    "strategy": record["strategy"],
                    "indicators": record["indicators"],
                },
                risk_context={},  # Can be populated later
                llm_model=self.llm.__class__.__name__ if self.llm else "TemplateEngine",
                llm_version="1.0",
                prompt_version="1.0",
                tokens_used=record.get("tokens_used", 0),
                confidence_score=None,
            )
            
            if isinstance(self.session, AsyncSession):
                self.session.add(trade_explanation)
                await self.session.commit()
                await self.session.refresh(trade_explanation)
            else:
                self.session.add(trade_explanation)
                self.session.commit()
                self.session.refresh(trade_explanation)
            
            logger.debug(f"Logged explanation to database: order_id={order.id}, explanation_id={trade_explanation.id}")
        
        except Exception as e:
            logger.error(f"Failed to log explanation to database: {e}")
            if isinstance(self.session, AsyncSession):
                await self.session.rollback()
            else:
                self.session.rollback()
    
    async def _log_to_file(self, record: Dict[str, Any]) -> None:
        """
        Log explanation to JSONL file
        
        Args:
            record: Explanation record
        """
        try:
            import aiofiles
            
            # Ensure directory exists
            import os
            os.makedirs(os.path.dirname(self.log_file_path), exist_ok=True)
            
            # Append to JSONL file
            async with aiofiles.open(self.log_file_path, 'a', encoding='utf-8') as f:
                await f.write(json.dumps(record, ensure_ascii=False) + '\n')
            
            logger.debug(f"Logged explanation to file: {self.log_file_path}")
        
        except Exception as e:
            logger.error(f"Failed to log explanation to file: {e}")
    
    async def get_trade_history(
        self,
        symbol: Optional[str] = None,
        strategy: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Get trade explanation history using TradeExplanationModel ORM
        
        Args:
            symbol: Filter by symbol
            strategy: Filter by strategy name
            limit: Maximum number of records
            
        Returns:
            List of trade explanations with order details
        """
        try:
            # Build query with joins
            if isinstance(self.session, AsyncSession):
                query = (
                    select(TradeExplanationModel, OrderModel)
                    .join(OrderModel, TradeExplanationModel.order_id == OrderModel.id)
                )
                
                # Apply filters
                if symbol:
                    query = query.where(OrderModel.symbol == symbol)
                
                if strategy:
                    # Filter by strategy name in strategy_context JSON
                    query = query.where(
                        TradeExplanationModel.strategy_context["strategy"].astext == strategy
                    )
                
                query = query.order_by(TradeExplanationModel.created_at.desc()).limit(limit)
                
                result = await self.session.execute(query)
                rows = result.all()
            
            else:
                query = (
                    self.session.query(TradeExplanationModel, OrderModel)
                    .join(OrderModel, TradeExplanationModel.order_id == OrderModel.id)
                )
                
                # Apply filters
                if symbol:
                    query = query.filter(OrderModel.symbol == symbol)
                
                if strategy:
                    # Filter by strategy name in strategy_context JSON
                    query = query.filter(
                        TradeExplanationModel.strategy_context["strategy"].astext == strategy
                    )
                
                rows = query.order_by(TradeExplanationModel.created_at.desc()).limit(limit).all()
            
            # Format results
            history = [
                {
                    "order_id": order.uuid,
                    "order_db_id": order.id,
                    "timestamp": explanation.created_at.isoformat(),
                    "symbol": order.symbol,
                    "side": order.order_side.value,
                    "quantity": order.quantity,
                    "price": float(order.price) if order.price else None,
                    "strategy": explanation.strategy_context.get("strategy", "Unknown"),
                    "indicators": explanation.strategy_context.get("indicators", {}),
                    "explanation": explanation.explanation,
                    "summary": explanation.summary,
                }
                for explanation, order in rows
            ]
            
            logger.info(f"Fetched {len(history)} trade explanations")
            
            return history
        
        except Exception as e:
            logger.error(f"Failed to fetch trade history: {e}")
            return []
    
    async def close(self):
        """Close resources"""
        if self.llm:
            await self.llm.close()
