"""
Stock Recommendation Pipeline (2-Stage Architecture)

장 마감 후 당일 발생한 경제 뉴스 및 DART 공시 데이터를 수집.분석하여
다음 날 상승 확률이 높은 핵심 종목 Top 30을 추출.

Pipeline Flow:
  Step 1: Data Collection (DART 공시 + 뉴스)
  Step 2: 1st Stage Filter -- KR-FinBert-SC positive_prob >= 0.85
  Step 3: 2nd Stage Deep Analysis -- LLM (Gemini/OpenAI/Claude)
  Step 4: Scoring + Risk Filtering
  Step 5: Top 30 -> DB 저장

Scoring Formula:
  Total = (DART점수 * 0.5) + (LLM호재강도 * 0.3) + (거래량증가비율 * 0.2)
"""

from __future__ import annotations

import asyncio
import json
import os
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from shared.core.logger import get_logger
from shared.core.config import settings
from shared.core.timezone import KST
from shared.analysis.ensemble_scoring import EnsembleScoringEngine, EnsembleScore
from shared.analysis.news_anomaly_detector import NewsAnomalyDetector, NewsRecord
from shared.analysis.time_series_predictor import TimeSeriesPredictor

logger = get_logger(__name__)

# --- Keyword set for 1st-pass news pre-filtering -----------------------
NEWS_KEYWORDS = {
    "특징주", "단독", "수주", "MOU", "임상", "흑자전환",
    "계약", "인수", "합병", "신약", "승인", "투자유치",
    "상장", "공모", "배당", "자사주", "무상증자", "유상증자",
    "신사업", "매출", "영업이익", "순이익", "호실적",
    "수혜", "급등", "신고가", "반등", "수출",
}

# --- DART Disclosure Scoring --------------------------------------------
# 공시 유형별 호재 점수 (0-10)
DART_DISCLOSURE_SCORE = {
    "free_capital_increase": 9.0,       # 무상증자
    "treasury_stock": 8.5,              # 자기주식취득결정
    "acquisition": 7.5,                 # 타법인주식취득
    "paid_capital_increase": 3.0,       # 유상증자 (희석 우려 -> 낮은 점수)
    "cash_dividend": 6.0,              # 현금배당
    "stock_dividend": 7.0,             # 주식배당
    "merger": 6.5,                     # 합병
    "spin_off": 5.5,                   # 분할
    "other": 4.0,                      # 기타
}

# 뉴스 제목에서 추출 가능한 호재 키워드 점수 (공시 없을 때 fallback)
NEWS_DART_FALLBACK_SCORE = {
    "단일판매": 8.0,
    "공급계약": 7.5,
    "수주": 7.5,
    "흑자전환": 8.0,
    "영업실적": 6.0,
    "자기주식취득": 8.5,
    "무상증자": 9.0,
}

# --- Scoring Weights ---------------------------------------------------
W_DART = 0.5
W_LLM = 0.3
W_VOLUME = 0.2

# --- Constants ----------------------------------------------------------
POSITIVE_PROB_THRESHOLD = 0.55
RISK_MIN_MARKET_CAP = 500  # 500억 (DB stores market_cap in 억원)
RISK_MAX_3DAY_SURGE_PCT = 30.0
TOP_N = 30

# --- LLM Prompt ---------------------------------------------------------
LLM_ANALYSIS_PROMPT = """당신은 한국 주식시장 전문 애널리스트입니다.
아래는 오늘 수집된 주요 금융 뉴스/공시 텍스트입니다.
각 텍스트를 분석하여 다음 JSON 배열로 반환하세요.

[분석 요구사항]
1. 관련 주식 종목명 및 종목코드 (6자리 숫자)
2. 3줄 핵심 요약
3. 상승 모멘텀을 나타내는 핵심 키워드 3개
4. 호재 강도 (1~10점, 10이 가장 강한 호재)

[출력 형식 - 반드시 유효한 JSON 배열]
[
  {{
    "symbol": "005930",
    "name": "삼성전자",
    "summary": "1) ... 2) ... 3) ...",
    "keywords": ["수주", "신사업", "흑자전환"],
    "catalyst_strength": 8
  }}
]

[주의사항]
- 종목코드를 특정할 수 없으면 해당 항목은 생략
- 여러 종목이 관련되면 각각 별도 항목으로 분리
- JSON만 출력 (설명 텍스트 금지)

===== 뉴스/공시 텍스트 =====
{texts}
"""


@dataclass
class ArticleCandidate:
    """1차 필터 통과 기사"""
    article_id: int
    title: str
    content: str
    source: str
    published_at: Optional[datetime]
    positive_prob: float
    weighted_score: float


@dataclass
class LLMResult:
    """LLM 분석 결과 (종목 단위)"""
    symbol: str
    name: str
    summary: str
    keywords: List[str]
    catalyst_strength: int  # 1-10
    source_article_ids: List[int] = field(default_factory=list)


@dataclass
class ScoredStock:
    """최종 스코어링 완료 종목 (모든 점수는 0-100, 50=중립)"""
    symbol: str
    name: str
    total_score: float          # 0-100 (50=neutral, weighted avg of sub-scores)
    dart_score: float           # 0-100 (50=no disclosure, 50+bonus when present)
    llm_strength: float         # 0-100 (50=average catalyst, 1→10, 10→100)
    volume_ratio: float         # 0-100 (50=normal vol, higher=more volume)
    summary: str
    keywords: List[str]
    catalyst_strength: int
    positive_prob: float
    market_cap: Optional[float] = None
    current_price: Optional[float] = None
    price_change_pct: Optional[float] = None
    dart_disclosure_ids: List[str] = field(default_factory=list)
    news_article_ids: List[int] = field(default_factory=list)
    passed_risk: bool = True
    # AI Ensemble fields
    ensemble_total: Optional[float] = None
    ensemble_action: Optional[str] = None
    ensemble_confidence: Optional[float] = None
    ensemble_risk_flags: List[str] = field(default_factory=list)
    # Individual component scores
    ensemble_ml_score: Optional[float] = None
    ensemble_ts_score: Optional[float] = None
    ensemble_anomaly_score: Optional[float] = None
    ensemble_tech_score: Optional[float] = None
    ensemble_sd_score: Optional[float] = None
    ensemble_sent_score: Optional[float] = None


class RecommendationPipeline:
    """
    일간 종목 추천 파이프라인 오케스트레이터

    Usage:
        pipeline = RecommendationPipeline()
        results = await pipeline.run()
    """

    def __init__(self):
        self._llm_provider = None  # lazy-loaded LLM adapter

    # ===============================================================
    # Public entry point
    # ===============================================================

    async def run(self, target_date: Optional[date] = None) -> Dict[str, Any]:
        """
        전체 파이프라인 실행

        Returns:
            {
                "run_date": date,
                "status": "completed" | "failed",
                "recommendations": int,
                "stats": {...},
            }
        """
        from shared.database.sync_session import get_sync_connection

        run_date = target_date or date.today()
        started_at = datetime.now(KST).replace(tzinfo=None)
        stats = {
            "total_news": 0,
            "total_dart": 0,
            "passed_sentiment": 0,
            "passed_risk": 0,
            "final_count": 0,
            "llm_calls": 0,
            "llm_tokens": 0,
        }

        # Log pipeline start
        log_id = self._log_run_start(run_date, started_at)

        try:
            # -- Step 1: Collect data ----------------------------
            logger.info("[Pipeline Step 1] Data collection")
            news_articles = self._fetch_recent_news(run_date)
            dart_disclosures = await self._fetch_dart_disclosures(run_date)
            stats["total_news"] = len(news_articles)
            stats["total_dart"] = len(dart_disclosures)
            logger.info(
                f"  Collected {len(news_articles)} news, "
                f"{len(dart_disclosures)} DART disclosures"
            )

            # -- Step 2: 1st Stage -- KR-FinBert-SC filter -------
            logger.info("[Pipeline Step 2] KR-FinBert-SC 1st stage filter")
            candidates = self._filter_by_sentiment(news_articles)
            stats["passed_sentiment"] = len(candidates)
            logger.info(
                f"  {len(candidates)} articles passed "
                f"positive_prob >= {POSITIVE_PROB_THRESHOLD}"
            )

            if not candidates and not dart_disclosures:
                logger.info("No candidates after 1st stage filter. Pipeline done.")
                self._log_run_finish(log_id, started_at, "completed", stats)
                return {
                    "run_date": run_date,
                    "status": "completed",
                    "recommendations": 0,
                    "stats": stats,
                }

            # -- Step 3: 2nd Stage -- LLM deep analysis ----------
            logger.info("[Pipeline Step 3] LLM deep analysis")
            llm_results, llm_calls, llm_tokens = await self._llm_deep_analysis(
                candidates, dart_disclosures
            )
            stats["llm_calls"] = llm_calls
            stats["llm_tokens"] = llm_tokens
            logger.info(
                f"  LLM extracted {len(llm_results)} stock recommendations "
                f"({llm_calls} API calls, {llm_tokens} tokens)"
            )

            # -- Step 3.5: Save sentiment per stock to DB --------
            self._save_sentiment_to_db(llm_results, candidates)

            # -- Step 4: Scoring + Risk filtering ----------------
            logger.info("[Pipeline Step 4] Scoring + Risk filtering")
            scored = self._score_stocks(
                llm_results, dart_disclosures, candidates
            )
            risk_passed = self._apply_risk_filter(scored)
            stats["passed_risk"] = len(risk_passed)
            logger.info(
                f"  {len(risk_passed)} stocks passed risk filter "
                f"(from {len(scored)} scored)"
            )

            # -- Step 4.5: Supplement to reach TOP_N if needed ----
            if len(risk_passed) < TOP_N:
                logger.info(
                    f"[Pipeline Step 4.5] Supplementing: "
                    f"{len(risk_passed)} < {TOP_N}"
                )
                risk_passed = self._supplement_stocks(
                    risk_passed, dart_disclosures, TOP_N
                )

            # -- Step 5.5: AI Ensemble Scoring --------------------
            logger.info("[Pipeline Step 5.5] AI Ensemble Scoring")
            self._apply_ensemble_scores(risk_passed, candidates)
            logger.info(
                f"  Ensemble scores applied to {len(risk_passed)} stocks"
            )

            # -- Step 5: Top 30 -> DB ----------------------------
            logger.info("[Pipeline Step 5] Selecting top 30 -> DB")
            # Blend original score (60%) with ensemble score (40%) for ranking
            # total_score and ensemble_total are both 0-100 scale
            # LLM/뉴스 분석 종목은 보충 종목보다 상위 랭킹
            def _blended_score(s: ScoredStock) -> float:
                base = s.total_score
                if s.ensemble_total is not None:
                    base = s.total_score * 0.6 + s.ensemble_total * 0.4
                if s.news_article_ids:
                    base += 5.0  # bonus in 0-100 scale
                return base

            top_n = sorted(
                risk_passed, key=_blended_score, reverse=True
            )[:TOP_N]
            stats["final_count"] = len(top_n)

            self._save_recommendations(run_date, top_n)
            logger.info(f"  Saved {len(top_n)} recommendations for {run_date}")

            self._log_run_finish(log_id, started_at, "completed", stats)

            return {
                "run_date": run_date,
                "status": "completed",
                "recommendations": len(top_n),
                "stats": stats,
            }

        except Exception as e:
            logger.error(f"Pipeline failed: {e}", exc_info=True)
            stats["error"] = str(e)
            self._log_run_finish(log_id, started_at, "failed", stats, str(e))
            return {
                "run_date": run_date,
                "status": "failed",
                "recommendations": 0,
                "stats": stats,
            }

    # ===============================================================
    # Step 1: Data collection
    # ===============================================================

    def _fetch_recent_news(self, run_date: date) -> List[Dict[str, Any]]:
        """DB에서 최근 24시간 뉴스 조회 + 키워드 프리필터"""
        from shared.database.sync_session import get_sync_connection

        since = datetime.combine(
            run_date - timedelta(days=1), datetime.min.time()
        )

        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, title, COALESCE(summary, '') as summary,
                       COALESCE(content, '') as content,
                       source, published_at, sentiment_score,
                       positive_prob, negative_prob, neutral_prob
                FROM news_articles
                WHERE published_at >= %s
                ORDER BY published_at DESC
                """,
                (since,),
            )
            rows = cursor.fetchall()

        articles = []
        for row in rows:
            art = {
                "id": row[0],
                "title": row[1],
                "summary": row[2],
                "content": row[3],
                "source": row[4],
                "published_at": row[5],
                "sentiment_score": row[6],
                "positive_prob": float(row[7]) if row[7] is not None else None,
                "negative_prob": float(row[8]) if row[8] is not None else None,
                "neutral_prob": float(row[9]) if row[9] is not None else None,
            }
            # 키워드 프리필터
            text = f"{art['title']} {art['summary']}"
            if any(kw in text for kw in NEWS_KEYWORDS):
                articles.append(art)

        logger.info(
            f"  Keyword pre-filter: {len(articles)}/{len(rows)} articles "
            f"matched NEWS_KEYWORDS"
        )
        return articles

    async def _fetch_dart_disclosures(
        self, run_date: date
    ) -> List[Dict[str, Any]]:
        """DART 공시 조회 (DB에 이미 저장된 것 + 라이브 API)"""
        from shared.database.sync_session import get_sync_connection

        since = datetime.combine(
            run_date - timedelta(days=7), datetime.min.time()
        )

        # DB에서 DART 소스 뉴스 조회
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, title, COALESCE(content, '') as content,
                       published_at, category, symbol
                FROM news_articles
                WHERE source = 'DART' AND published_at >= %s
                ORDER BY published_at DESC
                """,
                (since,),
            )
            rows = cursor.fetchall()

        disclosures = []
        for row in rows:
            disclosures.append({
                "id": row[0],
                "title": row[1],
                "content": row[2],
                "published_at": row[3],
                "category": row[4],
                "stock_code": row[5] or "",
            })

        # DART API 라이브 호출 (추가 수집)
        dart_api_key = os.environ.get("DART_API_KEY", "")
        if dart_api_key and len(dart_api_key) > 10:
            try:
                from crawler.app.collectors.dart_disclosure import (
                    DARTConfig,
                    DARTClient,
                    DisclosureType,
                )

                config = DARTConfig(
                    api_key=dart_api_key,
                    lookback_days=1,
                    target_disclosure_types=[
                        DisclosureType.CAPITAL_INCREASE_FREE,
                        DisclosureType.TREASURY_STOCK,
                        DisclosureType.ACQUISITION,
                        DisclosureType.CASH_DIVIDEND,
                        DisclosureType.STOCK_DIVIDEND,
                    ],
                )

                async with DARTClient(config) as client:
                    reports = await client.fetch_disclosures(
                        begin_date=(run_date - timedelta(days=1)).strftime("%Y%m%d"),
                        end_date=run_date.strftime("%Y%m%d"),
                    )
                    for r in reports:
                        disclosures.append({
                            "id": f"dart_{r.rcept_no}",
                            "title": r.report_nm,
                            "content": f"{r.corp_name} ({r.stock_code}) -- {r.report_nm}",
                            "published_at": None,
                            "category": r.disclosure_type.value
                            if r.disclosure_type
                            else "other",
                            "stock_code": r.stock_code,
                            "corp_name": r.corp_name,
                        })
                    logger.info(f"  DART API: {len(reports)} live disclosures")
            except Exception as e:
                logger.warning(f"DART API fetch failed: {e}")

        return disclosures

    # ===============================================================
    # Step 2: 1st Stage Filter (-- DB에 저장된 positive_prob 사용)
    # ===============================================================

    def _filter_by_sentiment(
        self, articles: List[Dict[str, Any]]
    ) -> List[ArticleCandidate]:
        """
        DB에 저장된 positive_prob 값으로 필터링.
        뉴스 수집 시 이미 KR-FinBert-SC로 분석하여 저장해두었으므로
        모델을 다시 로드할 필요 없음.
        """
        candidates = []

        for art in articles:
            positive_prob = art.get("positive_prob")
            sentiment_score = art.get("sentiment_score")

            if positive_prob is not None:
                # DB에 저장된 KR-FinBert-SC 결과 사용
                weighted_score = float(sentiment_score or 0.5) * 2.0 - 1.0
            else:
                # positive_prob가 없는 레거시 데이터 -> sentiment_score로 근사
                stored = float(sentiment_score or 0.5)
                weighted_score = stored * 2.0 - 1.0
                positive_prob = max(0.0, weighted_score)  # rough approximation

            if positive_prob >= POSITIVE_PROB_THRESHOLD:
                candidates.append(
                    ArticleCandidate(
                        article_id=art["id"],
                        title=art["title"],
                        content=art.get("content", ""),
                        source=art.get("source", ""),
                        published_at=art.get("published_at"),
                        positive_prob=positive_prob,
                        weighted_score=weighted_score,
                    )
                )

        return candidates

    # ===============================================================
    # Step 3: LLM Deep Analysis
    # ===============================================================

    async def _get_llm_provider(self):
        """Lazy-load LLM provider"""
        if self._llm_provider is not None:
            return self._llm_provider

        provider = settings.llm_provider or "openrouter"

        try:
            if provider == "openrouter" and settings.openrouter_api_key:
                from shared.clients.llm.openrouter_adapter import OpenRouterAdapter

                self._llm_provider = OpenRouterAdapter(
                    api_key=settings.openrouter_api_key,
                    models=settings.openrouter_models,
                )
            elif provider == "gemini" and settings.gemini_api_key:
                from shared.clients.llm.gemini_adapter import GeminiAdapter

                self._llm_provider = GeminiAdapter(
                    api_key=settings.gemini_api_key,
                    model=settings.llm_model or "gemini-2.0-flash",
                )
            elif provider == "openai" and settings.openai_api_key:
                from shared.clients.llm.openai_adapter import OpenAIAdapter

                self._llm_provider = OpenAIAdapter(
                    api_key=settings.openai_api_key,
                    model=settings.llm_model or "gpt-4",
                )
            elif provider == "claude" and settings.claude_api_key:
                from shared.clients.llm.claude_adapter import ClaudeAdapter

                self._llm_provider = ClaudeAdapter(
                    api_key=settings.claude_api_key,
                    model=settings.llm_model or "claude-3-sonnet-20240229",
                )
            else:
                logger.warning(
                    f"No valid LLM config for provider={provider}. "
                    "LLM step will be skipped."
                )
        except Exception as e:
            logger.error(f"Failed to init LLM provider ({provider}): {e}")

        return self._llm_provider

    async def _llm_deep_analysis(
        self,
        candidates: List[ArticleCandidate],
        dart_disclosures: List[Dict[str, Any]],
    ) -> Tuple[List[LLMResult], int, int]:
        """
        LLM에 후보 기사를 전달하여 심층 분석.
        비용 절감: 최대 20건씩 배치로 묶어서 전송.

        Returns:
            (llm_results, api_call_count, total_tokens)
        """
        llm = await self._get_llm_provider()
        if llm is None:
            logger.warning("LLM provider unavailable -- skipping Step 3")
            # Fallback: extract basic info from title keywords
            return self._fallback_no_llm(candidates, dart_disclosures), 0, 0

        # 텍스트 준비 (candidates + 최근 1일 DART만 LLM에 전달)
        text_items: List[Tuple[str, List[int]]] = []

        for c in candidates:
            text_items.append(
                (f"[뉴스] {c.title}\n{c.content[:300]}", [c.article_id])
            )

        # LLM에는 최근 1일 DART만 전달 (비용 절감, 나머지는 scoring용)
        llm_dart_cutoff = datetime.now() - timedelta(days=1)
        for d in dart_disclosures:
            pub = d.get("published_at")
            if pub is not None:
                # timezone-aware vs naive 비교 방지
                naive_pub = pub.replace(tzinfo=None) if hasattr(pub, 'tzinfo') and pub.tzinfo else pub
                if naive_pub < llm_dart_cutoff:
                    continue
            text_items.append(
                (f"[공시] {d['title']}\n{d.get('content', '')[:300]}", [])
            )

        if not text_items:
            return [], 0, 0

        # 배치 처리 (20건씩)
        BATCH_SIZE = 20
        all_results: List[LLMResult] = []
        total_calls = 0
        total_tokens = 0

        for i in range(0, len(text_items), BATCH_SIZE):
            batch = text_items[i : i + BATCH_SIZE]
            texts_str = "\n\n---\n\n".join(t for t, _ in batch)
            article_ids = []
            for _, ids in batch:
                article_ids.extend(ids)

            prompt = LLM_ANALYSIS_PROMPT.format(texts=texts_str)

            try:
                response = await llm.generate(
                    prompt=prompt,
                    max_tokens=3000,
                    temperature=0.3,
                )
                total_calls += 1
                total_tokens += response.tokens_used

                # Parse JSON response
                parsed = self._parse_llm_response(response.content)
                for item in parsed:
                    item.source_article_ids = article_ids
                all_results.extend(parsed)

            except Exception as e:
                logger.error(f"LLM batch {i // BATCH_SIZE} failed: {e}")

            # Rate limit courtesy
            await asyncio.sleep(1)

        # If LLM failed for all batches, fall back to keyword-based extraction
        if not all_results and (candidates or dart_disclosures):
            logger.warning(
                "LLM produced 0 results -- falling back to keyword extraction"
            )
            all_results = self._fallback_no_llm(candidates, dart_disclosures)

        return all_results, total_calls, total_tokens

    def _parse_llm_response(self, content: str) -> List[LLMResult]:
        """LLM JSON 응답 파싱"""
        results = []
        try:
            # Strip markdown code blocks if present
            clean = content.strip()
            if clean.startswith("```"):
                clean = clean.split("\n", 1)[1] if "\n" in clean else clean[3:]
                if clean.endswith("```"):
                    clean = clean[:-3]
                clean = clean.strip()
                if clean.startswith("json"):
                    clean = clean[4:].strip()

            items = json.loads(clean)
            if not isinstance(items, list):
                items = [items]

            for item in items:
                symbol = str(item.get("symbol", "")).strip()
                name = str(item.get("name", "")).strip()
                if not symbol or len(symbol) != 6 or not symbol.isdigit():
                    continue

                results.append(
                    LLMResult(
                        symbol=symbol,
                        name=name,
                        summary=str(item.get("summary", "")),
                        keywords=item.get("keywords", [])[:3],
                        catalyst_strength=min(
                            10, max(1, int(item.get("catalyst_strength", 5)))
                        ),
                    )
                )
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.warning(f"LLM response parse error: {e}")

        return results

    def _fallback_no_llm(
        self,
        candidates: List[ArticleCandidate],
        dart_disclosures: List[Dict[str, Any]],
    ) -> List[LLMResult]:
        """LLM 없이 종목명 사전 매칭으로 추출 (fallback)"""
        from shared.database.sync_session import get_sync_connection
        results: Dict[str, LLMResult] = {}

        # Build stock name → code dictionary from DB
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT symbol, name FROM stocks "
                "WHERE is_tradable = true AND stock_type = 'COMMON'"
            )
            stock_dict = {row[1]: row[0] for row in cursor.fetchall()}

        # Match stock names in news article titles
        for c in candidates:
            text = c.title
            for name, symbol in stock_dict.items():
                if len(name) < 2:
                    continue
                if name in text:
                    if symbol not in results:
                        # Estimate catalyst strength from positive_prob
                        strength = min(10, max(1, int(c.positive_prob * 10)))
                        results[symbol] = LLMResult(
                            symbol=symbol,
                            name=name,
                            summary=c.title,
                            keywords=[],
                            catalyst_strength=strength,
                            source_article_ids=[c.article_id],
                        )
                    else:
                        results[symbol].source_article_ids.append(c.article_id)
                        # More mentions → higher catalyst strength
                        results[symbol].catalyst_strength = min(
                            10, results[symbol].catalyst_strength + 1
                        )

        # DART disclosures with stock codes
        for d in dart_disclosures:
            stock_code = d.get("stock_code", "")
            corp_name = d.get("corp_name", "")
            if stock_code and len(stock_code) == 6:
                if stock_code not in results:
                    results[stock_code] = LLMResult(
                        symbol=stock_code,
                        name=corp_name,
                        summary=d["title"],
                        keywords=[],
                        catalyst_strength=5,
                    )
                else:
                    results[stock_code].catalyst_strength = min(
                        10, results[stock_code].catalyst_strength + 2
                    )

        logger.info(
            "Fallback extraction: %d stocks from %d articles + %d DART",
            len(results), len(candidates), len(dart_disclosures),
        )
        return list(results.values())

    # ===============================================================
    # Step 3.5: Save sentiment data per stock to DB
    # ===============================================================

    def _save_sentiment_to_db(
        self,
        llm_results: List[LLMResult],
        candidates: List[ArticleCandidate],
    ) -> None:
        """LLM 결과의 종목-기사 매핑 기반으로 news_sentiment에 저장"""
        from shared.database.sync_session import get_sync_connection

        # article_id -> candidate lookup
        cand_map = {c.article_id: c for c in candidates}

        # symbol -> article_ids mapping from LLM
        symbol_articles: Dict[str, List[int]] = {}
        for r in llm_results:
            if r.symbol and r.source_article_ids:
                symbol_articles.setdefault(r.symbol, []).extend(r.source_article_ids)

        if not symbol_articles:
            return

        saved = 0
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            for symbol, article_ids in symbol_articles.items():
                for aid in set(article_ids):
                    cand = cand_map.get(aid)
                    if not cand:
                        continue

                    pos = cand.positive_prob
                    score = pos * 2.0 - 1.0  # map 0-1 to -1..+1
                    label = (
                        "POSITIVE" if pos > 0.6
                        else "NEGATIVE" if pos < 0.4
                        else "NEUTRAL"
                    )

                    cursor.execute(
                        """
                        INSERT INTO news_sentiment
                            (symbol, article_id, article_title, published_at,
                             source, sentiment_score, sentiment_label,
                             confidence, model_version)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (symbol, article_id) DO UPDATE SET
                            sentiment_score = EXCLUDED.sentiment_score,
                            sentiment_label = EXCLUDED.sentiment_label,
                            confidence      = EXCLUDED.confidence
                        """,
                        (
                            symbol,
                            str(aid),
                            cand.title[:500],
                            cand.published_at or datetime.now(),
                            cand.source or "news",
                            round(score, 4),
                            label,
                            round(pos, 4),
                            "KR-FinBert-SC",
                        ),
                    )
                    saved += 1

            conn.commit()

        if saved:
            logger.info(f"  Saved {saved} sentiment records to news_sentiment")

    # ===============================================================
    # Step 4: Scoring + Risk Filtering
    # ===============================================================

    def _score_stocks(
        self,
        llm_results: List[LLMResult],
        dart_disclosures: List[Dict[str, Any]],
        candidates: List[ArticleCandidate],
    ) -> List[ScoredStock]:
        """
        Total Score = (DART * 0.5) + (LLM강도 * 0.3) + (거래량비율 * 0.2)
        """
        from shared.database.sync_session import get_sync_connection

        # 종목별 LLM 결과 merge
        symbol_data: Dict[str, LLMResult] = {}
        for r in llm_results:
            if r.symbol not in symbol_data:
                symbol_data[r.symbol] = r
            else:
                # 동일 종목 여러 결과 -> 더 높은 strength 사용
                if r.catalyst_strength > symbol_data[r.symbol].catalyst_strength:
                    symbol_data[r.symbol] = r

        if not symbol_data:
            return []

        # 종목별 DART 공시 점수 계산
        dart_scores: Dict[str, float] = {}
        for d in dart_disclosures:
            stock_code = d.get("stock_code", "")
            if not stock_code:
                continue
            category = d.get("category", "other")
            score = DART_DISCLOSURE_SCORE.get(category, 4.0)
            if stock_code in dart_scores:
                dart_scores[stock_code] = max(dart_scores[stock_code], score)
            else:
                dart_scores[stock_code] = score

        # DB에서 종목 정보 조회 (시가총액, 거래량, 가격 등)
        symbols = list(symbol_data.keys())
        stock_info = self._fetch_stock_info(symbols)

        # 후보별 positive_prob (최고값 사용)
        candidate_prob: Dict[int, float] = {}
        for c in candidates:
            candidate_prob[c.article_id] = c.positive_prob

        scored = []
        for symbol, llm_r in symbol_data.items():
            info = stock_info.get(symbol, {})

            # DART 점수 → 50-centered (50=중립, 공시 없음=50, 최대=86)
            raw_dart = dart_scores.get(symbol, 0.0)
            dart_50 = 50.0 + (raw_dart / 10.0) * 40.0 if raw_dart > 0 else 50.0

            # LLM 호재 강도 → 50-centered (1→10, 5→50, 10→100)
            l_strength = float(llm_r.catalyst_strength)
            llm_50 = l_strength * 10.0

            # 거래량 비율 → 50-centered (1x=50, 3x=80, 0.5x=42.5)
            vol = float(info.get("volume", 0) or 0)
            avg_vol = float(info.get("average_volume", 0) or 1)
            vol_ratio = min(vol / max(avg_vol, 1), 10.0)  # cap at 10x
            vol_50 = 50.0 + max(min((vol_ratio - 1.0) * 15.0, 30.0), -30.0)

            # Total Score (50-centered 0-100)
            total = (
                W_DART * dart_50
                + W_LLM * llm_50
                + W_VOLUME * vol_50
            )

            # positive_prob: source articles에서 최고값
            best_prob = 0.0
            for aid in llm_r.source_article_ids:
                best_prob = max(best_prob, candidate_prob.get(aid, 0.0))

            market_cap = float(info.get("market_cap", 0) or 0)
            current_price = float(info.get("current_price", 0) or 0)
            prev_close = float(info.get("previous_close", 0) or 0)
            price_change_pct = (
                ((current_price - prev_close) / prev_close * 100.0)
                if prev_close > 0
                else 0.0
            )

            scored.append(
                ScoredStock(
                    symbol=symbol,
                    name=llm_r.name,
                    total_score=round(total, 2),
                    dart_score=round(dart_50, 1),
                    llm_strength=round(llm_50, 1),
                    volume_ratio=round(vol_50, 1),
                    summary=llm_r.summary,
                    keywords=llm_r.keywords,
                    catalyst_strength=llm_r.catalyst_strength,
                    positive_prob=best_prob,
                    market_cap=market_cap,
                    current_price=current_price,
                    price_change_pct=round(price_change_pct, 2),
                    dart_disclosure_ids=[],
                    news_article_ids=llm_r.source_article_ids,
                )
            )

        return scored

    def _fetch_stock_info(
        self, symbols: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """DB에서 종목 정보 조회"""
        if not symbols:
            return {}

        from shared.database.sync_session import get_sync_connection

        placeholders = ",".join(["%s"] * len(symbols))
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                f"""
                SELECT symbol, name, current_price, previous_close,
                       volume, average_volume, market_cap,
                       is_halted, is_tradable
                FROM stocks
                WHERE symbol IN ({placeholders})
                """,
                symbols,
            )
            rows = cursor.fetchall()

        result = {}
        for row in rows:
            result[row[0]] = {
                "name": row[1],
                "current_price": row[2],
                "previous_close": row[3],
                "volume": row[4],
                "average_volume": row[5],
                "market_cap": row[6],
                "is_halted": row[7],
                "is_tradable": row[8],
            }
        return result

    def _apply_risk_filter(self, scored: List[ScoredStock]) -> List[ScoredStock]:
        """
        리스크 필터:
        1. 관리종목/환기종목 제외
        2. 시가총액 500억 미만 제외
        3. 당일 상한가(+29.9%) 제외
        4. 최근 3일간 30% 이상 급등 종목 제외
        """
        from shared.database.sync_session import get_sync_connection

        # 종목별 stock info 로드 (is_halted, is_tradable, market_cap)
        symbols = [s.symbol for s in scored]
        stock_info = self._fetch_stock_info(symbols)

        # 최근 3일 가격 변동 조회
        three_day_changes = self._fetch_3day_changes(symbols)

        passed = []
        for s in scored:
            info = stock_info.get(s.symbol, {})

            # 1. 관리종목/거래정지
            if info.get("is_halted", False):
                logger.info(f"  Risk: {s.symbol} ({s.name}) halted -> excluded")
                s.passed_risk = False
                continue
            if not info.get("is_tradable", True):
                logger.info(f"  Risk: {s.symbol} ({s.name}) not tradable -> excluded")
                s.passed_risk = False
                continue

            # 2. 시가총액 500억 미만
            mkt_cap = float(info.get("market_cap", 0) or 0)
            if mkt_cap < RISK_MIN_MARKET_CAP:
                logger.info(
                    f"  Risk: {s.symbol} ({s.name}) market_cap "
                    f"{mkt_cap:.0f}억 < {RISK_MIN_MARKET_CAP}억 -> excluded"
                )
                s.passed_risk = False
                continue

            # 3. 당일 상한가 (+29.9%)
            # Korean market daily limit is ±30%. If change > 35%, previous_close
            # is likely stale → skip this check to avoid false exclusions.
            if (
                s.price_change_pct
                and 29.9 <= s.price_change_pct <= 35.0
            ):
                logger.info(
                    f"  Risk: {s.symbol} ({s.name}) limit-up "
                    f"{s.price_change_pct:.1f}% -> excluded"
                )
                s.passed_risk = False
                continue

            # 4. 최근 3일 30% 이상 급등
            change_3d = three_day_changes.get(s.symbol, 0.0)
            if change_3d >= RISK_MAX_3DAY_SURGE_PCT:
                logger.info(
                    f"  Risk: {s.symbol} ({s.name}) 3-day surge "
                    f"{change_3d:.1f}% -> excluded"
                )
                s.passed_risk = False
                continue

            passed.append(s)

        return passed

    def _supplement_stocks(
        self,
        existing: List[ScoredStock],
        dart_disclosures: List[Dict[str, Any]],
        target_n: int,
    ) -> List[ScoredStock]:
        """
        추천 종목이 target_n 미만일 경우 보충:
        1) 기술적 분석 스크리닝 (RSI/MACD/MA/거래량 신호)
        2) DART 공시에 등장한 종목 (뉴스에 없었던 것)
        """
        from shared.database.sync_session import get_sync_connection

        if len(existing) >= target_n:
            return existing

        existing_symbols = {s.symbol for s in existing}
        supplemented = list(existing)

        # --- Phase 1: 기술적 분석 기반 종목 스크리닝 (우선) ---
        need = target_n - len(supplemented)
        tech_stocks = self._screen_by_technicals(existing_symbols, need)
        supplemented.extend(tech_stocks)
        for s in tech_stocks:
            existing_symbols.add(s.symbol)

        # --- Phase 2: DART 공시 종목 추가 (부족분 보충) ---
        if len(supplemented) < target_n:
            dart_symbols: Dict[str, float] = {}
            for d in dart_disclosures:
                sym = d.get("stock_code", "")
                if not sym or sym in existing_symbols or sym in dart_symbols:
                    continue
                category = d.get("category", "other")
                dart_symbols[sym] = DART_DISCLOSURE_SCORE.get(category, 4.0)

            if dart_symbols:
                sorted_dart = sorted(
                    dart_symbols.items(), key=lambda x: x[1], reverse=True
                )
                dart_syms_to_add = [s for s, _ in sorted_dart]
                dart_info = self._fetch_stock_info(dart_syms_to_add)

                for sym, d_score in sorted_dart:
                    if len(supplemented) >= target_n:
                        break
                    info = dart_info.get(sym, {})
                    mkt_cap = float(info.get("market_cap", 0) or 0)
                    if mkt_cap < RISK_MIN_MARKET_CAP:
                        continue
                    if info.get("is_halted", False) or not info.get("is_tradable", True):
                        continue
                    name = info.get("name", sym)
                    current_price = float(info.get("current_price", 0) or 0)
                    prev_close = float(info.get("previous_close", 0) or 0)
                    vol = float(info.get("volume", 0) or 0)
                    avg_vol = float(info.get("average_volume", 0) or 1)
                    vol_ratio = min(vol / max(avg_vol, 1), 10.0)
                    pct = ((current_price - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0
                    # 50-centered scores
                    dart_50 = 50.0 + (d_score / 10.0) * 40.0
                    llm_50 = 50.0  # neutral (no LLM analysis)
                    vol_50 = 50.0 + max(min((vol_ratio - 1.0) * 15.0, 30.0), -30.0)
                    total = W_DART * dart_50 + W_LLM * llm_50 + W_VOLUME * vol_50
                    supplemented.append(
                        ScoredStock(
                            symbol=sym,
                            name=name,
                            total_score=round(total, 2),
                            dart_score=round(dart_50, 1),
                            llm_strength=llm_50,
                            volume_ratio=round(vol_50, 1),
                            summary="DART 공시 기반 자동 추가",
                            keywords=["DART"],
                            catalyst_strength=0,
                            positive_prob=0.0,
                            market_cap=mkt_cap,
                            current_price=current_price,
                            price_change_pct=round(pct, 2),
                        )
                    )
                    existing_symbols.add(sym)
                    logger.info(f"  Supplement(DART): {sym} ({name}) dart={d_score}")
            tech_stocks = self._screen_by_technicals(existing_symbols, need)
            supplemented.extend(tech_stocks)

        logger.info(
            f"  Supplemented: {len(existing)} -> {len(supplemented)} stocks"
        )
        return supplemented

    def _screen_by_technicals(
        self, exclude_symbols: set, limit: int
    ) -> List[ScoredStock]:
        """
        기술적 지표 기반 종목 스크리닝:
        - RSI(14) 과매도 반등 (30-50 구간 선호)
        - MACD 히스토그램 양전환
        - MA5 > MA20 골든크로스
        - 거래량 급증 (평균 대비 1.5x 이상)
        → 복합 기술 점수로 상위 N개 선별
        """
        from shared.database.sync_session import get_sync_connection

        logger.info(f"  TechScreen: scanning all stocks for top {limit}...")

        # 1) 거래 가능 + 시총 500억 이상 종목 정보 로드
        with get_sync_connection() as conn:
            cursor = conn.cursor()
            ex_placeholders = ",".join(["%s"] * len(exclude_symbols)) if exclude_symbols else "'___'"
            cursor.execute(
                f"""
                SELECT symbol, name, current_price, previous_close,
                       volume, average_volume, market_cap
                FROM stocks
                WHERE market_cap >= %s
                  AND COALESCE(is_halted, false) = false
                  AND COALESCE(is_tradable, true) = true
                  AND symbol NOT IN ({ex_placeholders})
                """,
                [RISK_MIN_MARKET_CAP] + list(exclude_symbols),
            )
            stock_rows = {r[0]: r for r in cursor.fetchall()}

        if not stock_rows:
            return []

        # 2) 최근 30일 OHLCV 일괄 조회 (심볼 기준)
        symbols = list(stock_rows.keys())
        ohlcv_map: Dict[str, list] = {}

        # 배치로 쿼리 (한번에 너무 많으면 분할)
        batch_size = 500
        for i in range(0, len(symbols), batch_size):
            batch = symbols[i:i + batch_size]
            ph = ",".join(["%s"] * len(batch))
            with get_sync_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    f"""
                    SET timescaledb.enable_vectorized_aggregation = off;
                    SELECT symbol, timestamp, close, volume
                    FROM market_data
                    WHERE symbol IN ({ph})
                      AND timestamp >= NOW() - INTERVAL '60 days'
                    ORDER BY symbol, timestamp ASC
                    """,
                    batch,
                )
                for row in cursor.fetchall():
                    sym = row[0]
                    if sym not in ohlcv_map:
                        ohlcv_map[sym] = []
                    ohlcv_map[sym].append({
                        "close": float(row[2] or 0),
                        "volume": int(row[3] or 0),
                    })

        # 3) 각 종목 기술적 점수 계산
        scored_candidates = []
        for sym, candles in ohlcv_map.items():
            if len(candles) < 20 or sym not in stock_rows:
                continue

            closes = [c["close"] for c in candles]
            volumes = [c["volume"] for c in candles]

            if closes[-1] <= 0:
                continue

            # RSI(14)
            rsi = self._calc_rsi(closes)

            # MACD histogram
            macd_hist = self._calc_macd_histogram(closes)

            # MA5 vs MA20
            ma5 = sum(closes[-5:]) / 5
            ma20 = sum(closes[-20:]) / 20
            ma_cross = 1 if ma5 > ma20 else -1

            # 거래량 급증 (최근 5일 평균 vs 전체 평균)
            avg_vol_recent = sum(volumes[-5:]) / max(len(volumes[-5:]), 1)
            avg_vol_all = sum(volumes) / max(len(volumes), 1)
            vol_surge = avg_vol_recent / max(avg_vol_all, 1)

            # --- 복합 기술 점수 (0~100) ---
            score = 0.0

            # RSI: 과매도 반등 (30-50 최고, 50-70 보통, <30 or >70 감점)
            if 30 <= rsi <= 50:
                score += 30.0  # 과매도 반등 신호
            elif 50 < rsi <= 65:
                score += 20.0  # 적정 구간
            elif 20 <= rsi < 30:
                score += 15.0  # 과매도 (반등 기대)
            elif rsi > 70:
                score += 5.0   # 과매수 (약세 전환 가능)

            # MACD: 양전환 (+) = 상승 추세
            if macd_hist > 0:
                score += 25.0
            elif macd_hist > -0.5:
                score += 10.0  # 양전환 임박

            # MA 크로스: 골든크로스
            if ma_cross > 0:
                score += 20.0
                # 최근 크로스 (MA5가 MA20 근접) → 초기 추세 보너스
                if abs(ma5 - ma20) / ma20 < 0.02:
                    score += 5.0

            # 거래량 급증
            if vol_surge >= 2.0:
                score += 20.0
            elif vol_surge >= 1.5:
                score += 15.0
            elif vol_surge >= 1.2:
                score += 10.0

            # 최근 모멘텀 (5일 수익률)
            ret_5d = (closes[-1] - closes[-5]) / closes[-5] * 100 if closes[-5] > 0 else 0
            if 1.0 <= ret_5d <= 10.0:
                score += 5.0  # 완만한 상승
            elif ret_5d > 10.0:
                score += 0.0  # 급등 후 과열 가능

            score = min(score, 100.0)
            scored_candidates.append((sym, score, rsi, macd_hist, vol_surge))

        # 4) 점수순 정렬 → 상위 N개 선택
        scored_candidates.sort(key=lambda x: x[1], reverse=True)
        top_candidates = scored_candidates[:limit]

        results = []
        for sym, tech_score, rsi, macd_hist, vol_surge in top_candidates:
            row = stock_rows[sym]
            name = row[1]
            current_price = float(row[2] or 0)
            prev_close = float(row[3] or 0)
            vol = float(row[4] or 0)
            avg_vol = float(row[5] or 1)
            mkt_cap = float(row[6] or 0)
            vol_ratio = min(vol / max(avg_vol, 1), 10.0)
            pct = ((current_price - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0

            # 50-centered scores: tech supplement stocks
            dart_50 = 50.0  # neutral (no DART disclosure)
            llm_50 = 50.0   # neutral (no LLM analysis)
            vol_50 = 50.0 + max(min((vol_ratio - 1.0) * 15.0, 30.0), -30.0)
            # Blend tech_score into total (tech_score 0-100, use it as main signal)
            base_total = W_DART * dart_50 + W_LLM * llm_50 + W_VOLUME * vol_50
            # Adjust by tech_score: ±10 from neutral, capped to keep below main stocks
            total = base_total + (tech_score / 100.0 - 0.5) * 10.0

            results.append(
                ScoredStock(
                    symbol=sym,
                    name=name,
                    total_score=round(total, 2),
                    dart_score=dart_50,
                    llm_strength=llm_50,
                    volume_ratio=round(vol_50, 1),
                    summary=f"기술적 분석 기반 (RSI={rsi:.0f}, MACD={'↑' if macd_hist > 0 else '↓'}, 거래량={vol_surge:.1f}x)",
                    keywords=["기술적분석"],
                    catalyst_strength=0,
                    positive_prob=0.0,
                    market_cap=mkt_cap,
                    current_price=current_price,
                    price_change_pct=round(pct, 2),
                )
            )
            logger.info(
                f"  TechScreen: {sym} ({name}) "
                f"score={tech_score:.0f} RSI={rsi:.0f} "
                f"MACD={'↑' if macd_hist > 0 else '↓'} vol={vol_surge:.1f}x"
            )

        return results

    def _apply_ensemble_scores(
        self,
        stocks: List[ScoredStock],
        candidates: List[ArticleCandidate],
    ) -> None:
        """AI 앙상블 스코어를 각 ScoredStock에 부착"""
        from shared.database.sync_session import get_sync_connection

        if not stocks:
            return

        engine = EnsembleScoringEngine()
        anomaly_detector = NewsAnomalyDetector()

        symbols = [s.symbol for s in stocks]

        # ---- OHLCV 데이터 수집 ----
        ohlcv_map: Dict[str, list] = {}
        try:
            with get_sync_connection() as conn:
                cursor = conn.cursor()
                placeholders = ",".join(["%s"] * len(symbols))
                cursor.execute(
                    f"""
                    SELECT symbol, timestamp, open, high, low, close, volume
                    FROM market_data
                    WHERE symbol IN ({placeholders})
                    ORDER BY symbol, timestamp DESC
                    LIMIT 6000
                    """,
                    symbols,
                )
                for row in cursor.fetchall():
                    sym = row[0]
                    if sym not in ohlcv_map:
                        ohlcv_map[sym] = []
                    ohlcv_map[sym].append({
                        "date": row[1],
                        "open": float(row[2] or 0),
                        "high": float(row[3] or 0),
                        "low": float(row[4] or 0),
                        "close": float(row[5] or 0),
                        "volume": int(row[6] or 0),
                    })
        except Exception as e:
            logger.warning(f"Ensemble: OHLCV fetch failed: {e}")

        # ---- 뉴스 이상탐지 ----
        news_records: List[NewsRecord] = []
        for c in candidates:
            news_records.append(
                NewsRecord(
                    symbol="000000",
                    published_at=c.published_at or datetime.now(),
                    title=c.title,
                    content=c.content,
                    source=c.source,
                    positive_prob=c.positive_prob,
                )
            )

        anomaly_results = anomaly_detector.detect_all(news_records) if news_records else []

        # ---- 시계열 예측 ----
        ts_predictor = TimeSeriesPredictor(forecast_days=5)
        ts_forecast_map: Dict[str, Any] = {}
        for sym, ohlcv_list in ohlcv_map.items():
            if len(ohlcv_list) < 30:
                continue
            try:
                import pandas as _pd
                sorted_ohlcv = list(reversed(ohlcv_list[:250]))
                df = _pd.DataFrame(sorted_ohlcv)
                # Remove timezone info for Prophet compatibility
                if hasattr(df["date"].iloc[0], "tzinfo") and df["date"].iloc[0].tzinfo is not None:
                    df["date"] = df["date"].dt.tz_localize(None)
                result = ts_predictor.forecast(sym, df)
                # Clamp extreme predictions to ±5% to avoid unrealistic scores
                if abs(result.predicted_return_pct) > 5.0:
                    logger.info(f"  TS forecast {sym}: clamped {result.predicted_return_pct:.2f}% -> ±5%")
                    result.predicted_return_pct = max(-5.0, min(5.0, result.predicted_return_pct))
                    from shared.analysis.time_series_predictor import _classify_trend
                    result.trend_direction = _classify_trend(result.predicted_return_pct)
                ts_forecast_map[sym] = result
                logger.info(f"  TS forecast {sym}: {result.trend_direction.value} return={result.predicted_return_pct:.2f}%")
            except Exception as e:
                logger.debug(f"  TS forecast failed for {sym}: {e}")

        # ---- Kronos 가격 예측 (ML 시그널) ----
        kronos_predictions: Dict[str, Any] = {}
        try:
            from shared.analysis.kronos_price_predictor import predict_batch as kronos_predict_batch
            # Kronos needs: open, high, low, close, volume, timestamp
            kronos_ohlcv_map: Dict[str, list] = {}
            for sym, ohlcv_list in ohlcv_map.items():
                if len(ohlcv_list) < 30:
                    continue
                sorted_ohlcv = list(reversed(ohlcv_list[:120]))
                kronos_ohlcv_map[sym] = [
                    {
                        "timestamp": d["date"],
                        "open": d["open"],
                        "high": d["high"],
                        "low": d["low"],
                        "close": d["close"],
                        "volume": d["volume"],
                    }
                    for d in sorted_ohlcv
                ]
            if kronos_ohlcv_map:
                kronos_predictions = kronos_predict_batch(kronos_ohlcv_map)
                logger.info(
                    "Kronos predictions: %d symbols",
                    len(kronos_predictions),
                )
        except Exception as e:
            logger.warning("Kronos prediction phase failed (non-fatal): %s", e)

        for stock in stocks:
            try:
                ohlcv = ohlcv_map.get(stock.symbol, [])
                if len(ohlcv) < 5:
                    continue

                sorted_closes = [d["close"] for d in reversed(ohlcv[:60])]

                # ---- 기술지표: RSI(14) + MACD Histogram ----
                rsi = self._calc_rsi(sorted_closes)
                macd_hist = self._calc_macd_histogram(sorted_closes)

                # MA cross signals
                ma_cross_5_20 = None
                if len(sorted_closes) >= 20:
                    ma5 = sum(sorted_closes[-5:]) / 5
                    ma20 = sum(sorted_closes[-20:]) / 20
                    ma_cross_5_20 = 1 if ma5 > ma20 else -1

                # ---- 수급 ----
                vol_power = stock.volume_ratio * 100.0 if stock.volume_ratio else 100.0
                sd = {"vol_power": vol_power}

                # ---- Kronos ML 예측 ----
                ml_pred = None
                kronos_result = kronos_predictions.get(stock.symbol)
                if kronos_result:
                    from shared.analysis.ml_stock_predictor import PredictionResult, PredictionSignal
                    signal_map = {"BUY": PredictionSignal.BUY, "SELL": PredictionSignal.SELL, "HOLD": PredictionSignal.HOLD}
                    ml_pred = PredictionResult(
                        symbol=stock.symbol,
                        signal=signal_map.get(kronos_result["signal"], PredictionSignal.HOLD),
                        confidence=kronos_result["confidence"],
                        probabilities={
                            "BUY": kronos_result["score"] / 100.0,
                            "SELL": (100.0 - kronos_result["score"]) / 100.0,
                            "HOLD": 0.0,
                        },
                        feature_importance={"kronos_return": kronos_result["predicted_return"]},
                    )

                result = engine.score(
                    symbol=stock.symbol,
                    ml_prediction=ml_pred,
                    timeseries_forecast=ts_forecast_map.get(stock.symbol),
                    anomaly_alerts=anomaly_results,
                    technical_indicators={
                        "rsi": rsi,
                        "macd_histogram": macd_hist,
                        "ma_cross_5_20": ma_cross_5_20,
                    },
                    supply_demand_data=sd,
                    sentiment_data={
                        "positive_prob": stock.positive_prob if stock.positive_prob else None,
                    },
                )

                stock.ensemble_total = result.total_score
                stock.ensemble_action = result.action.value
                stock.ensemble_confidence = result.confidence
                stock.ensemble_risk_flags = result.risk_flags
                stock.ensemble_ml_score = result.ml_score
                stock.ensemble_ts_score = result.timeseries_score
                stock.ensemble_anomaly_score = result.anomaly_score
                stock.ensemble_tech_score = result.technical_score
                stock.ensemble_sd_score = result.supply_demand_score
                stock.ensemble_sent_score = result.sentiment_score

            except Exception as e:
                logger.warning(
                    f"Ensemble scoring failed for {stock.symbol}: {e}"
                )

    @staticmethod
    def _calc_simple_technical_score(closes: list) -> float:
        """RSI + 이동평균 기반 기술 점수 (0-100)"""
        if len(closes) < 14:
            return 50.0

        # RSI(14)
        gains, losses = [], []
        for i in range(1, min(15, len(closes))):
            diff = closes[i] - closes[i - 1]
            gains.append(max(0, diff))
            losses.append(max(0, -diff))
        avg_gain = sum(gains) / len(gains) if gains else 0
        avg_loss = sum(losses) / len(losses) if losses else 1
        rs = avg_gain / max(avg_loss, 0.0001)
        rsi = 100 - (100 / (1 + rs))

        # MA cross score
        if len(closes) >= 20:
            ma5 = sum(closes[-5:]) / 5
            ma20 = sum(closes[-20:]) / 20
            ma_score = 70.0 if ma5 > ma20 else 30.0
        else:
            ma_score = 50.0

        # Blend: RSI 50%, MA 50%
        return (rsi * 0.5) + (ma_score * 0.5)

    @staticmethod
    def _calc_rsi(closes: list, period: int = 14) -> float:
        """RSI(14) 계산 (0-100)"""
        if len(closes) < period + 1:
            return 50.0
        gains, losses = [], []
        for i in range(1, period + 1):
            diff = closes[i] - closes[i - 1]
            gains.append(max(0, diff))
            losses.append(max(0, -diff))
        avg_gain = sum(gains) / len(gains) if gains else 0
        avg_loss = sum(losses) / len(losses) if losses else 1
        rs = avg_gain / max(avg_loss, 0.0001)
        return 100 - (100 / (1 + rs))

    @staticmethod
    def _calc_macd_histogram(closes: list) -> float:
        """MACD Histogram 계산 (EMA12 - EMA26 - Signal9)"""
        if len(closes) < 26:
            return 0.0

        def ema(data: list, span: int) -> list:
            mult = 2.0 / (span + 1)
            result = [data[0]]
            for price in data[1:]:
                result.append(price * mult + result[-1] * (1 - mult))
            return result

        ema12 = ema(closes, 12)
        ema26 = ema(closes, 26)
        macd_line = [a - b for a, b in zip(ema12, ema26)]
        signal = ema(macd_line[25:], 9) if len(macd_line) > 25 else [0.0]
        if signal:
            return macd_line[-1] - signal[-1]
        return 0.0

    def _fetch_3day_changes(
        self, symbols: List[str]
    ) -> Dict[str, float]:
        """최근 3일 종가 변동률 조회"""
        if not symbols:
            return {}

        from shared.database.sync_session import get_sync_connection

        # OHLCV 캔들에서 3일 전 종가 vs 현재가 비교
        placeholders = ",".join(["%s"] * len(symbols))
        result: Dict[str, float] = {}

        try:
            with get_sync_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    f"""
                    SELECT s.symbol, s.current_price,
                           (SELECT md.close
                            FROM market_data md
                            WHERE md.symbol = s.symbol
                            ORDER BY md.timestamp DESC
                            OFFSET 2 LIMIT 1) as close_3d_ago
                    FROM stocks s
                    WHERE s.symbol IN ({placeholders})
                    """,
                    symbols,
                )
                for row in cursor.fetchall():
                    symbol, current, old_close = row
                    if current and old_close and float(old_close) > 0:
                        change = (
                            (float(current) - float(old_close))
                            / float(old_close)
                            * 100.0
                        )
                        result[symbol] = change
        except Exception as e:
            logger.warning(f"3-day change query failed: {e}")

        return result

    # ===============================================================
    # Step 5: Save to DB
    # ===============================================================

    def _save_recommendations(
        self, run_date: date, stocks: List[ScoredStock]
    ) -> None:
        """결과를 stock_recommendations 테이블에 저장"""
        from shared.database.sync_session import get_sync_connection

        with get_sync_connection() as conn:
            cursor = conn.cursor()

            # 같은 날짜 기존 결과 삭제 (재실행 지원)
            cursor.execute(
                "DELETE FROM stock_recommendations WHERE run_date = %s",
                (run_date,),
            )

            for rank, s in enumerate(stocks, 1):
                cursor.execute(
                    """
                    INSERT INTO stock_recommendations (
                        run_date, rank, symbol, name,
                        total_score, dart_score, llm_strength, volume_ratio,
                        summary, keywords, catalyst_strength,
                        dart_disclosure_ids, news_article_ids,
                        market_cap, current_price, price_change_pct,
                        positive_prob, passed_risk_filter,
                        ensemble_total, ensemble_action,
                        ensemble_confidence, ensemble_risk_flags,
                        ensemble_ml_score, ensemble_ts_score,
                        ensemble_anomaly_score, ensemble_tech_score,
                        ensemble_sd_score, ensemble_sent_score
                    ) VALUES (
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s,
                        %s, %s
                    )
                    """,
                    (
                        run_date,
                        rank,
                        s.symbol,
                        s.name,
                        s.total_score,
                        s.dart_score,
                        s.llm_strength,
                        s.volume_ratio,
                        s.summary,
                        json.dumps(s.keywords, ensure_ascii=False),
                        s.catalyst_strength,
                        json.dumps(s.dart_disclosure_ids),
                        json.dumps(s.news_article_ids),
                        s.market_cap,
                        s.current_price,
                        s.price_change_pct,
                        s.positive_prob,
                        s.passed_risk,
                        s.ensemble_total,
                        s.ensemble_action,
                        s.ensemble_confidence,
                        json.dumps(s.ensemble_risk_flags),
                        s.ensemble_ml_score,
                        s.ensemble_ts_score,
                        s.ensemble_anomaly_score,
                        s.ensemble_tech_score,
                        s.ensemble_sd_score,
                        s.ensemble_sent_score,
                    ),
                )
            conn.commit()

    # ===============================================================
    # Pipeline run logging
    # ===============================================================

    def _log_run_start(
        self, run_date: date, started_at: datetime
    ) -> Optional[int]:
        """파이프라인 실행 시작 기록"""
        try:
            from shared.database.sync_session import get_sync_connection

            with get_sync_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    INSERT INTO pipeline_run_logs (run_date, started_at, status)
                    VALUES (%s, %s, 'running')
                    RETURNING id
                    """,
                    (run_date, started_at),
                )
                row = cursor.fetchone()
                conn.commit()
                return row[0] if row else None
        except Exception as e:
            logger.warning(f"Failed to log pipeline start: {e}")
            return None

    def _log_run_finish(
        self,
        log_id: Optional[int],
        started_at: datetime,
        status: str,
        stats: Dict[str, Any],
        error_msg: Optional[str] = None,
    ) -> None:
        """파이프라인 실행 완료 기록"""
        if log_id is None:
            return

        try:
            from shared.database.sync_session import get_sync_connection

            finished_at = datetime.now(KST).replace(tzinfo=None)

            with get_sync_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    """
                    UPDATE pipeline_run_logs
                    SET finished_at = %s, status = %s,
                        total_news_collected = %s, total_dart_collected = %s,
                        passed_sentiment_filter = %s, passed_risk_filter = %s,
                        final_recommendations = %s,
                        llm_calls = %s, llm_tokens_used = %s,
                        error_message = %s
                    WHERE id = %s
                    """,
                    (
                        finished_at,
                        status,
                        stats.get("total_news", 0),
                        stats.get("total_dart", 0),
                        stats.get("passed_sentiment", 0),
                        stats.get("passed_risk", 0),
                        stats.get("final_count", 0),
                        stats.get("llm_calls", 0),
                        stats.get("llm_tokens", 0),
                        error_msg,
                        log_id,
                    ),
                )
                conn.commit()
        except Exception as e:
            logger.warning(f"Failed to log pipeline finish: {e}")


# ===================================================================
# Module-level functions for scheduler integration
# ===================================================================

async def run_recommendation_pipeline(
    target_date: Optional[date] = None,
) -> Dict[str, Any]:
    """
    스케줄러에서 호출되는 함수.
    장 마감 후 1회 실행 또는 수동 트리거.
    """
    pipeline = RecommendationPipeline()
    return await pipeline.run(target_date=target_date)
