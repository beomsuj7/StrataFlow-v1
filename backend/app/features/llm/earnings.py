"""
Earnings Summarizer

Fetch and summarize earnings call transcripts using LLM:
- Automatic transcript retrieval from financial data sources
- Structured summarization with key metrics
- Sentiment analysis of management tone
- Quarter-over-quarter comparison
"""
import os
from datetime import datetime, timezone
from typing import Dict, Optional, List, Any
from decimal import Decimal

from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession
import httpx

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


class EarningsSummarizer:
    """
    Earnings call transcript summarizer
    
    Fetches transcripts from various sources and generates
    structured summaries optimized for investor decision-making.
    """
    
    def __init__(
        self,
        session: Session,
        llm_adapter: Optional[LLMProvider] = None,
        api_key: Optional[str] = None,
    ):
        """
        Initialize earnings summarizer
        
        Args:
            session: Database session
            llm_adapter: LLM client adapter
            api_key: API key (ignored when _get_default_llm is used)
        """
        self.session = session
        
        # Initialize LLM
        if llm_adapter is None:
            self.llm = _get_default_llm()
        else:
            self.llm = llm_adapter
        
        # Initialize prompt manager
        self.prompt_manager = get_prompt_manager()
        
        # HTTP client for transcript fetching
        self.http_client = httpx.AsyncClient(timeout=30.0)
    
    async def fetch_transcript(
        self,
        symbol: str,
        year: int,
        quarter: int,
        source: str = "DART",
    ) -> Optional[str]:
        """
        Fetch earnings call transcript from data source
        
        Args:
            symbol: Stock symbol
            year: Fiscal year
            quarter: Fiscal quarter (1-4)
            source: Data source ("DART", "FinancialModelingPrep", "AlphaVantage")
            
        Returns:
            Transcript text or None if not available
        """
        if source == "DART":
            # Korean DART system (금융감독원 전자공시시스템)
            return await self._fetch_from_dart(symbol, year, quarter)
        
        elif source == "FinancialModelingPrep":
            # US stocks via FMP API
            return await self._fetch_from_fmp(symbol, year, quarter)
        
        elif source == "AlphaVantage":
            # US stocks via AlphaVantage
            return await self._fetch_from_alphavantage(symbol, year, quarter)
        
        else:
            logger.error(f"Unknown transcript source: {source}")
            return None
    
    async def _fetch_from_dart(
        self,
        symbol: str,
        year: int,
        quarter: int,
    ) -> Optional[str]:
        """
        Build a financial context string from stock_financials data.

        Korean companies do not publish earnings call transcripts publicly.
        Instead, we construct a structured text from the stored DART
        financial statements that the LLM can summarise.

        Args:
            symbol: Korean stock code (e.g., "005930")
            year: Fiscal year
            quarter: Fiscal quarter

        Returns:
            Financial context text or None
        """
        logger.info(f"Building financial context for {symbol} Q{quarter} {year}")

        try:
            from shared.database.models import StockFinancialsModel
            from sqlalchemy import select, and_

            query = (
                select(StockFinancialsModel)
                .where(
                    and_(
                        StockFinancialsModel.symbol == symbol,
                        StockFinancialsModel.fiscal_year == year,
                        StockFinancialsModel.fiscal_quarter == quarter,
                    )
                )
                .limit(1)
            )

            if isinstance(self.session, AsyncSession):
                result = await self.session.execute(query)
                row = result.scalars().first()
            else:
                result = self.session.execute(query)
                row = result.scalars().first()

            if not row:
                logger.warning(f"No financial data for {symbol} Q{quarter} {year}")
                return None

            def _fmt(v: Any) -> str:
                if v is None:
                    return "N/A"
                return f"{float(v):,.0f}"

            def _pct(v: Any) -> str:
                if v is None:
                    return "N/A"
                return f"{float(v) * 100:.2f}%"

            lines = [
                f"## {row.company_name or symbol} -- {year}년 {quarter}분기 재무제표",
                f"보고서 유형: {row.report_type}",
                f"통화: {row.currency or 'KRW'}",
                "",
                "### 손익계산서 (단위: 백만원)",
                f"- 매출액: {_fmt(row.revenue)}",
                f"- 영업이익: {_fmt(row.operating_income)}",
                f"- 당기순이익: {_fmt(row.net_income)}",
                f"- EBITDA: {_fmt(row.ebitda)}",
                f"- 매출총이익: {_fmt(row.gross_profit)}",
                "",
                "### 주당지표",
                f"- EPS: {_fmt(row.eps)} 원",
                f"- 희석 EPS: {_fmt(row.eps_diluted)} 원",
                f"- 발행주식수: {_fmt(row.shares_outstanding)}",
                "",
                "### 재무상태표",
                f"- 총자산: {_fmt(row.total_assets)}",
                f"- 총부채: {_fmt(row.total_liabilities)}",
                f"- 자기자본: {_fmt(row.total_equity)}",
                f"- 현금성 자산: {_fmt(row.cash_and_equivalents)}",
                f"- 총차입금: {_fmt(row.total_debt)}",
                "",
                "### 현금흐름",
                f"- 영업활동: {_fmt(row.operating_cash_flow)}",
                f"- 투자활동: {_fmt(row.investing_cash_flow)}",
                f"- 재무활동: {_fmt(row.financing_cash_flow)}",
                f"- 잉여현금흐름: {_fmt(row.free_cash_flow)}",
                f"- CAPEX: {_fmt(row.capital_expenditure)}",
                "",
                "### 주요 재무비율",
                f"- ROE: {_pct(row.roe)}",
                f"- ROA: {_pct(row.roa)}",
                f"- 부채비율: {_pct(row.debt_to_equity_ratio)}",
                f"- 영업이익률: {_pct(row.operating_margin)}",
                f"- 순이익률: {_pct(row.net_profit_margin)}",
                "",
                "### 성장률 (YoY)",
                f"- 매출 성장률: {_pct(row.revenue_growth_yoy)}",
                f"- 순이익 성장률: {_pct(row.net_income_growth_yoy)}",
                f"- EPS 성장률: {_pct(row.eps_growth_yoy)}",
            ]

            return "\n".join(lines)

        except Exception as e:
            logger.error(f"Failed to build financial context: {e}", exc_info=True)
            return None
    
    async def _fetch_from_fmp(
        self,
        symbol: str,
        year: int,
        quarter: int,
    ) -> Optional[str]:
        """
        Fetch earnings call transcript from Financial Modeling Prep.

        FMP endpoint:
          GET /v3/earning_call_transcript/{symbol}?quarter={q}&year={y}&apikey={key}

        Response is a JSON list. Each item contains:
          - date, symbol, quarter, year, content

        Requires FMP_API_KEY environment variable.

        Args:
            symbol: US stock ticker (e.g., "AAPL")
            year: Fiscal year
            quarter: Fiscal quarter (1-4)

        Returns:
            Transcript text or None
        """
        logger.info(f"Fetching FMP transcript for {symbol} Q{quarter} {year}")

        api_key = os.environ.get("FMP_API_KEY")
        if not api_key:
            logger.warning(
                "FMP_API_KEY not set -- cannot fetch transcript from "
                "FinancialModelingPrep. Set the environment variable to enable."
            )
            return None

        url = (
            f"https://financialmodelingprep.com/api/v3/"
            f"earning_call_transcript/{symbol}"
        )
        params = {"quarter": quarter, "year": year, "apikey": api_key}

        try:
            resp = await self.http_client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

            if not data or not isinstance(data, list):
                logger.warning(
                    f"FMP returned empty result for {symbol} Q{quarter} {year}"
                )
                return None

            # FMP returns a list; take the first matching transcript
            transcript_item = data[0]
            content = transcript_item.get("content", "")
            if not content:
                logger.warning(
                    f"FMP transcript content empty for {symbol} Q{quarter} {year}"
                )
                return None

            logger.info(
                f"FMP transcript fetched for {symbol} Q{quarter} {year} "
                f"({len(content)} chars)"
            )
            return content

        except httpx.HTTPStatusError as e:
            logger.error(
                f"FMP API HTTP error {e.response.status_code} "
                f"for {symbol} Q{quarter} {year}: {e}"
            )
            return None
        except httpx.RequestError as e:
            logger.error(
                f"FMP API request error for {symbol} Q{quarter} {year}: {e}"
            )
            return None
        except Exception as e:
            logger.error(
                f"Unexpected error fetching FMP transcript "
                f"for {symbol} Q{quarter} {year}: {e}",
                exc_info=True,
            )
            return None

    async def _fetch_from_alphavantage(
        self,
        symbol: str,
        year: int,
        quarter: int,
    ) -> Optional[str]:
        """
        Fetch earnings data from AlphaVantage and build a structured context.

        AlphaVantage endpoint:
          GET https://www.alphavantage.co/query
              ?function=EARNINGS&symbol={symbol}&apikey={key}

        Response JSON contains:
          - annualEarnings: [{fiscalDateEnding, reportedEPS}, ...]
          - quarterlyEarnings: [{fiscalDateEnding, reportedDate,
                reportedEPS, estimatedEPS, surprise, surprisePercentage}, ...]

        We filter quarterlyEarnings by year/quarter and compose a
        human-readable financial context string for LLM summarisation.

        Requires ALPHAVANTAGE_API_KEY environment variable.

        Args:
            symbol: US stock ticker (e.g., "AAPL")
            year: Fiscal year
            quarter: Fiscal quarter (1-4)

        Returns:
            Formatted earnings context or None
        """
        logger.info(
            f"Fetching AlphaVantage earnings for {symbol} Q{quarter} {year}"
        )

        api_key = os.environ.get("ALPHAVANTAGE_API_KEY")
        if not api_key:
            logger.warning(
                "ALPHAVANTAGE_API_KEY not set -- cannot fetch earnings data "
                "from AlphaVantage. Set the environment variable to enable."
            )
            return None

        url = "https://www.alphavantage.co/query"
        params = {
            "function": "EARNINGS",
            "symbol": symbol,
            "apikey": api_key,
        }

        try:
            resp = await self.http_client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

            # AlphaVantage returns {"Note": "..."} on rate-limit
            if "Note" in data or "Information" in data:
                msg = data.get("Note") or data.get("Information", "")
                logger.warning(f"AlphaVantage rate-limit/info: {msg}")
                return None

            quarterly = data.get("quarterlyEarnings", [])
            if not quarterly:
                logger.warning(
                    f"AlphaVantage returned no quarterly earnings for {symbol}"
                )
                return None

            # Quarter boundaries: Q1=01-03, Q2=04-06, Q3=07-09, Q4=10-12
            q_start_month = (quarter - 1) * 3 + 1
            q_end_month = quarter * 3

            matched = []
            for item in quarterly:
                fiscal_end = item.get("fiscalDateEnding", "")
                if not fiscal_end:
                    continue
                try:
                    dt = datetime.strptime(fiscal_end, "%Y-%m-%d")
                except ValueError:
                    continue
                if dt.year == year and q_start_month <= dt.month <= q_end_month:
                    matched.append(item)

            if not matched:
                logger.warning(
                    f"No AlphaVantage quarterly earnings match "
                    f"{symbol} Q{quarter} {year}"
                )
                return None

            # Build structured context from matched earnings data
            entry = matched[0]  # best match (closest to quarter end)
            reported_eps = entry.get("reportedEPS", "N/A")
            estimated_eps = entry.get("estimatedEPS", "N/A")
            surprise = entry.get("surprise", "N/A")
            surprise_pct = entry.get("surprisePercentage", "N/A")
            reported_date = entry.get("reportedDate", "N/A")
            fiscal_end = entry.get("fiscalDateEnding", "N/A")

            lines = [
                f"## {symbol} -- Q{quarter} {year} Earnings (AlphaVantage)",
                f"Fiscal Period Ending: {fiscal_end}",
                f"Report Date: {reported_date}",
                "",
                "### Earnings Per Share",
                f"- Reported EPS: ${reported_eps}",
                f"- Estimated EPS: ${estimated_eps}",
                f"- Surprise: ${surprise}",
                f"- Surprise %: {surprise_pct}%",
            ]

            # Optionally append annual context if available
            annual = data.get("annualEarnings", [])
            annual_match = [
                a for a in annual
                if a.get("fiscalDateEnding", "").startswith(str(year))
            ]
            if annual_match:
                a = annual_match[0]
                lines.extend([
                    "",
                    "### Annual EPS (full year estimate)",
                    f"- Annual Reported EPS: ${a.get('reportedEPS', 'N/A')}",
                ])

            text = "\n".join(lines)
            logger.info(
                f"AlphaVantage earnings context built for {symbol} "
                f"Q{quarter} {year} ({len(text)} chars)"
            )
            return text

        except httpx.HTTPStatusError as e:
            logger.error(
                f"AlphaVantage HTTP error {e.response.status_code} "
                f"for {symbol} Q{quarter} {year}: {e}"
            )
            return None
        except httpx.RequestError as e:
            logger.error(
                f"AlphaVantage request error for {symbol} Q{quarter} {year}: {e}"
            )
            return None
        except Exception as e:
            logger.error(
                f"Unexpected error fetching AlphaVantage earnings "
                f"for {symbol} Q{quarter} {year}: {e}",
                exc_info=True,
            )
            return None
    
    async def summarize_transcript(
        self,
        company: str,
        symbol: str,
        year: int,
        quarter: int,
        transcript: str,
        max_length: int = 8000,
    ) -> Dict[str, Any]:
        """
        Generate structured summary of earnings call transcript
        
        Args:
            company: Company name
            symbol: Stock symbol
            year: Fiscal year
            quarter: Fiscal quarter
            transcript: Full transcript text
            max_length: Maximum transcript length to process
            
        Returns:
            Dict with summary, metrics, highlights, risks, sentiment
        """
        if not self.llm:
            logger.error("LLM adapter not initialized")
            return {
                "error": "LLM not available",
            }
        
        # Truncate transcript if too long
        if len(transcript) > max_length:
            logger.warning(f"Transcript too long ({len(transcript)} chars), truncating to {max_length}")
            transcript = transcript[:max_length] + "\n\n[...truncated]"
        
        # Render earnings summary prompt
        rendered_prompt = self.prompt_manager.render(
            "earnings_summary",
            company=company,
            quarter=quarter,
            year=year,
            transcript=transcript,
        )
        
        if not rendered_prompt:
            logger.error("Failed to render earnings_summary prompt")
            return {
                "error": "Failed to generate prompt",
            }
        
        try:
            # Generate summary
            summary = await self.llm.generate(
                prompt=rendered_prompt,
                max_tokens=1000,
                temperature=0.3,
            )
            
            logger.info(
                f"Generated earnings summary for {company} ({symbol}) "
                f"Q{quarter} {year}"
            )
            
            return {
                "company": company,
                "symbol": symbol,
                "year": year,
                "quarter": quarter,
                "summary": summary.content.strip() if hasattr(summary, 'content') else str(summary).strip(),
                "generated_at": datetime.now(KST).isoformat(),
            }
        
        except Exception as e:
            logger.error(f"Failed to summarize transcript: {e}", exc_info=True)
            return {
                "error": str(e),
            }
    
    async def summarize_earnings_call(
        self,
        symbol: str,
        company: str,
        year: int,
        quarter: int,
        source: str = "DART",
    ) -> Dict[str, Any]:
        """
        End-to-end earnings call summarization
        
        Fetches transcript and generates summary in one call.
        
        Args:
            symbol: Stock symbol
            company: Company name
            year: Fiscal year
            quarter: Fiscal quarter
            source: Transcript data source
            
        Returns:
            Dict with summary and metadata
        """
        # Fetch transcript
        transcript = await self.fetch_transcript(
            symbol=symbol,
            year=year,
            quarter=quarter,
            source=source,
        )
        
        if not transcript:
            logger.error(f"Failed to fetch transcript for {symbol} Q{quarter} {year}")
            return {
                "error": "Transcript not available",
                "symbol": symbol,
                "year": year,
                "quarter": quarter,
            }

        # When LLM is not configured, return the raw financial context directly
        if not self.llm:
            logger.info(
                f"LLM not available -- returning raw financial context for "
                f"{company} ({symbol}) Q{quarter} {year}"
            )
            return {
                "company": company,
                "symbol": symbol,
                "year": year,
                "quarter": quarter,
                "summary": transcript,
                "source": "financial_data",
                "generated_at": datetime.now(KST).isoformat(),
            }

        # Generate summary via LLM
        result = await self.summarize_transcript(
            company=company,
            symbol=symbol,
            year=year,
            quarter=quarter,
            transcript=transcript,
        )
        
        return result
    
    async def compare_quarters(
        self,
        symbol: str,
        company: str,
        current_year: int,
        current_quarter: int,
        previous_year: int,
        previous_quarter: int,
    ) -> Dict[str, Any]:
        """
        Compare earnings across quarters
        
        Args:
            symbol: Stock symbol
            company: Company name
            current_year: Current fiscal year
            current_quarter: Current quarter
            previous_year: Previous fiscal year
            previous_quarter: Previous quarter
            
        Returns:
            Dict with comparison summary
        """
        # Fetch both transcripts
        current_transcript = await self.fetch_transcript(symbol, current_year, current_quarter)
        previous_transcript = await self.fetch_transcript(symbol, previous_year, previous_quarter)
        
        if not current_transcript or not previous_transcript:
            return {
                "error": "One or both transcripts not available",
            }
        
        # Summarize both
        current_summary = await self.summarize_transcript(
            company, symbol, current_year, current_quarter, current_transcript
        )
        previous_summary = await self.summarize_transcript(
            company, symbol, previous_year, previous_quarter, previous_transcript
        )
        
        # Generate comparison (simplified - would use dedicated prompt)
        return {
            "symbol": symbol,
            "company": company,
            "current": current_summary,
            "previous": previous_summary,
            "comparison_notes": "Quarter-over-quarter comparison available",
        }
    
    async def store_summary(
        self,
        summary: Dict[str, Any],
    ) -> int:
        """
        Store earnings summary in database via ``EarningsSummaryRepository``.

        Uses upsert semantics -- duplicate (symbol, fiscal_year, fiscal_quarter)
        updates the existing row.

        Args:
            summary: Summary dict from summarize_transcript

        Returns:
            Database record ID (-1 on failure)
        """
        try:
            from shared.database.models.analytics import EarningsSummaryModel
            from shared.database.repositories.earnings_summary_repo import EarningsSummaryRepository
        except ImportError:
            logger.error("EarningsSummaryModel/Repository not available -- cannot store summary")
            return -1

        symbol = summary.get("symbol")
        year = summary.get("year")
        quarter = summary.get("quarter")
        summary_text = summary.get("summary", "")
        generated_at_str = summary.get("generated_at")

        generated_at = None
        if generated_at_str:
            try:
                generated_at = datetime.fromisoformat(generated_at_str)
            except (ValueError, TypeError):
                generated_at = _now_kst()

        try:
            model = EarningsSummaryModel(
                symbol=symbol,
                company=summary.get("company"),
                fiscal_year=year,
                fiscal_quarter=quarter,
                summary_text=summary_text,
                source=summary.get("source"),
                generated_at=generated_at,
            )
            repo = EarningsSummaryRepository(self.session)
            saved = await repo.upsert(model)
            logger.info(f"Stored earnings summary with ID: {saved.id}")
            return saved.id
        except Exception as e:
            logger.error(f"Failed to store summary: {e}", exc_info=True)
            return -1
    
    async def close(self):
        """Close resources"""
        await self.http_client.aclose()
        if self.llm:
            await self.llm.close()
