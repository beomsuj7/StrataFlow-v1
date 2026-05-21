"""
Daily Briefing Generator

Automatically generate morning market briefing with:
- Market overview (indices, sentiment)
- Top news affecting portfolio
- Portfolio status and performance
- Recommended actions for the day
"""
from datetime import datetime, date, timedelta, timezone
from typing import Dict, List, Optional, Any
from decimal import Decimal

from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from shared.clients.llm.prompt_manager import get_prompt_manager
from shared.clients.llm.base import LLMProvider
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


def _get_default_llm() -> Optional[LLMProvider]:
    """Create the default LLM adapter based on settings (Gemini / OpenAI / Claude)."""
    try:
        from shared.core.config import settings
        provider = getattr(settings, "llm_provider", "openai").lower()
        if provider == "gemini":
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


class DailyBriefingGenerator:
    """
    Daily market briefing generator
    
    Generates comprehensive morning briefings including:
    - Market summary (global indices, forex, commodities)
    - News impact analysis
    - Portfolio performance
    - Action items for the day
    """
    
    def __init__(
        self,
        session: Session,
        llm_adapter: Optional[LLMProvider] = None,
        api_key: Optional[str] = None,
    ):
        """
        Initialize daily briefing generator
        
        Args:
            session: Database session
            llm_adapter: LLM client adapter (any provider)
            api_key: Legacy API key (auto-detects provider from settings)
        """
        self.session = session
        
        # Initialize LLM -- prefer injected adapter, then auto-detect from settings
        if llm_adapter is not None:
            self.llm = llm_adapter
        elif api_key:
            # Legacy: caller passed explicit key -- use default provider from settings
            self.llm = _get_default_llm()
        else:
            self.llm = _get_default_llm()
        
        # Initialize prompt manager
        self.prompt_manager = get_prompt_manager()
    
    async def get_market_summary(
        self,
        target_date: Optional[date] = None,
    ) -> str:
        """
        Get market summary for the day
        
        Args:
            target_date: Date for summary (defaults to today)
            
        Returns:
            Formatted market summary string
        """
        if target_date is None:
            target_date = date.today()
        
        # Fetch market data from database
        # This is a simplified example - real implementation would query TimescaleDB
        
        query = text("""
        SELECT 
            symbol,
            close AS close_price,
            (close - open) / NULLIF(open, 0) * 100 AS change_pct
        FROM market_data
        WHERE timestamp::date = :target_date
        AND symbol IN ('KOSPI', 'KOSDAQ', 'S&P500', 'NASDAQ')
        ORDER BY symbol;
        """)
        
        try:
            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(query, {"target_date": target_date})
                rows = result.fetchall()
            else:
                result = self.session.execute(query, {"target_date": target_date})
                rows = result.fetchall()
            
            # Format market summary
            summary_parts = [f"Market Overview ({target_date}):\n"]
            
            for row in rows:
                summary_parts.append(
                    f"  - {row.symbol}: {row.change_pct:+.2f}% "
                    f"(W{row.close_price:,.0f})"
                )
            
            return "\n".join(summary_parts)
        
        except Exception as e:
            logger.error(f"Failed to fetch market summary: {e}")
            return "Market data unavailable."
    
    async def get_top_news(
        self,
        limit: int = 10,
        hours_back: int = 24,
    ) -> List[Dict[str, Any]]:
        """
        Get top news from last N hours
        
        Args:
            limit: Maximum number of news items
            hours_back: Lookback window in hours
            
        Returns:
            List of news dicts
        """
        cutoff_time = _now_kst() - timedelta(hours=hours_back)
        
        query = text("""
        SELECT 
            id,
            symbol,
            title,
            summary,
            published_at,
            sentiment_score
        FROM news_articles
        WHERE published_at >= :cutoff_time
        ORDER BY published_at DESC
        LIMIT :limit;
        """)
        
        try:
            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(
                    query,
                    {"cutoff_time": cutoff_time, "limit": limit}
                )
                rows = result.fetchall()
            else:
                result = self.session.execute(
                    query,
                    {"cutoff_time": cutoff_time, "limit": limit}
                )
                rows = result.fetchall()
            
            news_items = [
                {
                    "id": row.id,
                    "symbol": row.symbol,
                    "title": row.title,
                    "summary": row.summary,
                    "published_at": row.published_at,
                    "sentiment": row.sentiment_score,
                }
                for row in rows
            ]
            
            logger.info(f"Fetched {len(news_items)} news items from last {hours_back}h")
            
            return news_items
        
        except Exception as e:
            logger.error(f"Failed to fetch news: {e}")
            return []
    
    async def get_portfolio_status(
        self,
        user_id: Optional[int] = None,
    ) -> str:
        """
        Get current portfolio status
        
        Args:
            user_id: User ID (optional)
            
        Returns:
            Formatted portfolio status string
        """
        query = text("""
        SELECT 
            p.symbol,
            p.quantity,
            p.average_price,
            p.current_price,
            (p.current_price - p.average_price) / NULLIF(p.average_price, 0) * 100 AS unrealized_pnl_pct
        FROM positions p
        JOIN accounts a ON a.id = p.account_id
        WHERE a.user_id = :user_id OR :user_id IS NULL
        ORDER BY (p.quantity * p.current_price) DESC;
        """)
        
        try:
            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(query, {"user_id": user_id})
                rows = result.fetchall()
            else:
                result = self.session.execute(query, {"user_id": user_id})
                rows = result.fetchall()
            
            # Format portfolio status
            status_parts = ["Portfolio Status:\n"]
            
            total_value = Decimal("0")
            for row in rows:
                position_value = row.quantity * row.current_price
                total_value += position_value
                
                status_parts.append(
                    f"  - {row.symbol}: {row.quantity} shares @ W{row.current_price:,.0f} "
                    f"(P&L: {row.unrealized_pnl_pct:+.2f}%)"
                )
            
            status_parts.insert(1, f"Total Value: W{total_value:,.0f}\n")
            
            return "\n".join(status_parts)
        
        except Exception as e:
            logger.error(f"Failed to fetch portfolio status: {e}")
            return "Portfolio data unavailable."
    
    async def generate_briefing(
        self,
        target_date: Optional[date] = None,
        user_id: Optional[int] = None,
        format: str = "markdown",
    ) -> Dict[str, Any]:
        """
        Generate complete daily briefing
        
        Args:
            target_date: Date for briefing (defaults to today)
            user_id: User ID for personalized portfolio status
            format: Output format ("markdown" or "pdf")
            
        Returns:
            Dict with briefing text and metadata
        """
        if target_date is None:
            target_date = date.today()
        
        # Gather all data
        market_summary = await self.get_market_summary(target_date)
        top_news = await self.get_top_news(limit=10, hours_back=24)
        portfolio_status = await self.get_portfolio_status(user_id)
        
        # Format top news (guard against None values)
        def _fmt_news(i: int, news: dict) -> str:
            sym = news.get('symbol', 'N/A')
            title = news.get('title', '')
            summary = news.get('summary', '')
            sent = news.get('sentiment')
            sent_str = f"{sent:.2f}" if sent is not None else "N/A"
            return f"{i+1}. [{sym}] {title}\n   {summary}\n   Sentiment: {sent_str}"

        news_text = "\n".join([
            _fmt_news(i, news) for i, news in enumerate(top_news[:5])
        ])

        # Fallback: if LLM not available, return data-driven briefing without AI
        if not self.llm:
            logger.warning("LLM not available -- returning data-driven fallback briefing")
            news_md = "\n".join(
                f"- **[{n.get('symbol', 'N/A')}]** {n.get('title', '제목 없음')}"
                for n in top_news[:5]
            ) or "- 최근 뉴스 없음"
            fallback = (
                f"# 📊 일일 시장 브리핑 ({target_date.isoformat()})\n\n"
                f"## 시장 개요\n{market_summary or '시장 데이터를 불러올 수 없습니다.'}\n\n"
                f"## 주요 뉴스 ({len(top_news)}건)\n{news_md}\n\n"
                f"## 포트폴리오 현황\n{portfolio_status or '포트폴리오 데이터 없음'}\n\n"
                f"---\n*이 브리핑은 데이터 기반으로 자동 생성되었습니다. "
                f"LLM API 연결 시 AI 분석이 추가됩니다.*"
            )
            return {
                "date": target_date.isoformat(),
                "briefing": fallback,
                "format": format,
                "generated_at": datetime.now(KST).isoformat(),
                "market_summary": market_summary,
                "top_news_count": len(top_news),
            }
        
        # Render daily briefing prompt
        rendered_prompt = self.prompt_manager.render(
            "daily_briefing",
            date=target_date.isoformat(),
            market_summary=market_summary,
            top_news=news_text,
            portfolio_status=portfolio_status,
        )
        
        if not rendered_prompt:
            logger.error("Failed to render daily_briefing prompt")
            return {
                "error": "Failed to generate prompt",
            }
        
        try:
            # Generate briefing
            briefing_text = await self.llm.generate(
                prompt=rendered_prompt,
                max_tokens=2000,
                temperature=0.4,
            )
            
            logger.info(f"Generated daily briefing for {target_date}")
            
            return {
                "date": target_date.isoformat(),
                "briefing": briefing_text.content.strip() if hasattr(briefing_text, 'content') else str(briefing_text).strip(),
                "format": format,
                "generated_at": datetime.now(KST).isoformat(),
                "market_summary": market_summary,
                "top_news_count": len(top_news),
            }
        
        except Exception as e:
            logger.error(f"Failed to generate briefing: {e}", exc_info=True)
            return {
                "error": str(e),
            }

    async def generate_briefing_fallback(
        self,
        target_date: Optional[date] = None,
        user_id: Optional[int] = None,
        format: str = "markdown",
    ) -> Dict[str, Any]:
        """Data-driven fallback briefing when LLM is unavailable."""
        if target_date is None:
            target_date = date.today()

        market_summary = await self.get_market_summary(target_date)
        top_news = await self.get_top_news(limit=10, hours_back=24)
        portfolio_status = await self.get_portfolio_status(user_id)

        news_md = "\n".join(
            f"- **[{n.get('symbol', 'N/A')}]** {n.get('title', '제목 없음')}"
            for n in top_news[:5]
        ) or "- 최근 뉴스 없음"

        fallback = (
            f"# 📊 일일 시장 브리핑 ({target_date.isoformat()})\n\n"
            f"## 시장 개요\n{market_summary or '시장 데이터를 불러올 수 없습니다.'}\n\n"
            f"## 주요 뉴스 ({len(top_news)}건)\n{news_md}\n\n"
            f"## 포트폴리오 현황\n{portfolio_status or '포트폴리오 데이터 없음'}\n\n"
            f"---\n*이 브리핑은 데이터 기반으로 자동 생성되었습니다. "
            f"LLM API 연결 시 AI 분석이 추가됩니다.*"
        )
        return {
            "date": target_date.isoformat(),
            "briefing": fallback,
            "format": format,
            "generated_at": datetime.now(KST).isoformat(),
            "market_summary": market_summary,
            "top_news_count": len(top_news),
        }
    
    async def save_to_file(
        self,
        briefing: Dict[str, Any],
        output_path: str,
    ) -> str:
        """
        Save briefing to file
        
        Args:
            briefing: Briefing dict from generate_briefing
            output_path: Output file path
            
        Returns:
            Saved file path
        """
        import aiofiles
        
        # Get briefing text
        briefing_text = briefing.get("briefing", "")
        target_date = briefing.get("date", "unknown")
        
        # Add header
        content = f"""# Daily Market Briefing
Date: {target_date}
Generated: {briefing.get("generated_at", "N/A")}

---

{briefing_text}
"""
        
        # Write to file
        try:
            async with aiofiles.open(output_path, 'w', encoding='utf-8') as f:
                await f.write(content)
            
            logger.info(f"Saved briefing to {output_path}")
            return output_path
        
        except Exception as e:
            logger.error(f"Failed to save briefing: {e}")
            return ""
    
    async def close(self):
        """Close resources"""
        if self.llm:
            await self.llm.close()
