"""
Sentiment Analysis Data Crawler

?이?종목 ?론? ?스 ??비정???스???이?? ?집?여 감성 분석???천 ?이?? ?공?니??

?이???스:
- ?이?금융 종목 ?론?
- ?이?금융 ?스
- ?음 금융 ?스
- ?국경제, 매일경제 ??주요 ?론??

감성 분석:
- 긍정/부??중립 분류
- ?워??추출
- ?급 빈도 분석
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from enum import Enum
from urllib.parse import quote
from shared.core.timezone import KST

try:
    import aiohttp
    from bs4 import BeautifulSoup
except ImportError:
    aiohttp = None
    BeautifulSoup = None

try:
    import torch
    from transformers import AutoTokenizer, AutoModelForSequenceClassification, AutoModel
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    torch = None
    AutoTokenizer = None
    AutoModelForSequenceClassification = None
    AutoModel = None
    TRANSFORMERS_AVAILABLE = False


def _no_grad(func):
    """torch.no_grad() wrapper that falls back to identity when torch is unavailable."""
    if torch is not None:
        return torch.no_grad()(func)
    return func

from shared.core.logger import get_logger

logger = get_logger(__name__)


class SentimentType(Enum):
    """(docstring)"""
    POSITIVE = "positive"  # 긍정
    NEGATIVE = "negative"  # 부??
    NEUTRAL = "neutral"  # 중립


class SourceType(Enum):
    """(docstring)"""
    NAVER_DISCUSSION = "naver_discussion"  # ?이??론?
    NAVER_NEWS = "naver_news"  # ?이??스
    DAUM_NEWS = "daum_news"  # ?음 ?스
    GENERAL_NEWS = "general_news"  # ?반 ?스


@dataclass
class SentimentData:
    """(docstring)"""
    source_type: SourceType
    symbol: str  # 종목 코드
    stock_name: str  # 종목?
    
    # ?스??
    title: str
    content: str
    
    # 메??이??
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    url: Optional[str] = None
    
    # 감성 ?수 (분석 ???정)
    sentiment: Optional[SentimentType] = None
    sentiment_score: Optional[float] = None  # -1.0 ~ 1.0
    
    # ?집 ?간
    collected_at: Optional[datetime] = None
    
    def __post_init__(self):
        if self.collected_at is None:
            self.collected_at = datetime.now(KST)


@dataclass
class SentimentCrawlerConfig:
    """(docstring)"""
    # ?집 ???종목
    target_symbols: List[str] = None
    
    # ?집 ?스
    enable_naver_discussion: bool = True
    enable_naver_news: bool = True
    enable_daum_news: bool = False
    
    # ?집 주기
    check_interval_seconds: int = 300  # 5?
    
    # ?집 개수 ?한
    max_items_per_check: int = 50
    
    # ?청 ?정
    request_timeout: int = 30
    request_delay: float = 1.0  # ?청 ??레??(?
    
    def __post_init__(self):
        if self.target_symbols is None:
            self.target_symbols = []


class NaverDiscussionCrawler:
    """(docstring)"""
    
    BASE_URL = "https://finance.naver.com/item/board.naver"
    
    def __init__(self, session: aiohttp.ClientSession, config: SentimentCrawlerConfig):
        """
        Args:
            session: aiohttp ?션
            config: ?정
        """
        self.session = session
        self.config = config
    
    async def fetch_discussions(
        self,
        symbol: str,
        stock_name: str,
        page: int = 1,
    ) -> List[SentimentData]:
        """
        ?론?게시글 ?집
        
        Args:
            symbol: 종목 코드
            stock_name: 종목?
            page: ?이지 번호
        
        Returns:
            감성 ?이??리스??
        """
        url = f"{self.BASE_URL}?code={symbol}&page={page}"
        
        try:
            async with self.session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
            ) as response:
                if response.status != 200:
                    logger.error(f"Naver discussion error: status={response.status}")
                    return []
                
                html = await response.text()
                soup = BeautifulSoup(html, "html.parser")
                
                # 게시글 ?싱
                discussions = []
                
                table = soup.find("table", class_="type2")
                if not table:
                    return []
                
                rows = table.find_all("tr")
                
                for row in rows:
                    try:
                        # ?목 링크
                        title_link = row.find("td", class_="title")
                        if not title_link:
                            continue
                        
                        a_tag = title_link.find("a")
                        if not a_tag:
                            continue
                        
                        title = a_tag.get_text(strip=True)
                        
                        # URL 추출
                        href = a_tag.get("href")
                        post_url = f"https://finance.naver.com{href}" if href else None
                        
                        # ?성??
                        author_tag = row.find("td", class_="name")
                        author = author_tag.get_text(strip=True) if author_tag else None
                        
                        # ?짜
                        date_tag = row.find("td", class_="date")
                        date_text = date_tag.get_text(strip=True) if date_tag else None
                        
                        # 간단???짜 ?싱
                        published_at = self._parse_date(date_text)
                        
                        discussions.append(
                            SentimentData(
                                source_type=SourceType.NAVER_DISCUSSION,
                                symbol=symbol,
                                stock_name=stock_name,
                                title=title,
                                content="",  # ?세 ?용? 별도 ?롤??요
                                author=author,
                                published_at=published_at,
                                url=post_url,
                            )
                        )
                        
                        if len(discussions) >= self.config.max_items_per_check:
                            break
                    
                    except Exception as e:
                        logger.warning(f"Parse discussion row error: {e}")
                        continue
                
                logger.info(f"Fetched {len(discussions)} discussions for {symbol}")
                
                return discussions
        
        except asyncio.TimeoutError:
            logger.error(f"Naver discussion timeout for {symbol}")
            return []
        
        except Exception as e:
            logger.error(f"Naver discussion error for {symbol}: {e}")
            return []
    
    def _parse_date(self, date_text: Optional[str]) -> Optional[datetime]:
        """(docstring)"""
        if not date_text:
            return None
        
        try:
            # "2024.02.06" ?식
            if "." in date_text and len(date_text) == 10:
                return datetime.strptime(date_text, "%Y.%m.%d")
            
            # "02.06" ?식 (?해?도)
            if "." in date_text and len(date_text) == 5:
                year = datetime.now(KST).year
                return datetime.strptime(f"{year}.{date_text}", "%Y.%m.%d")
        
        except Exception as e:
            logger.warning(f"Date parse error: {date_text}, {e}")
        
        return None


class NaverNewsCrawler:
    """(docstring)"""
    
    SEARCH_URL = "https://search.naver.com/search.naver"
    
    def __init__(self, session: aiohttp.ClientSession, config: SentimentCrawlerConfig):
        """
        Args:
            session: aiohttp ?션
            config: ?정
        """
        self.session = session
        self.config = config
    
    async def fetch_news(
        self,
        symbol: str,
        stock_name: str,
    ) -> List[SentimentData]:
        """
        ?스 ?집
        
        Args:
            symbol: 종목 코드
            stock_name: 종목?
        
        Returns:
            감성 ?이??리스??
        """
        # 검?어: 종목?
        query = stock_name
        
        params = {
            "where": "news",
            "query": query,
            "sm": "tab_opt",
            "sort": "1",  # 최신??
            "photo": "0",
            "field": "0",
            "pd": "0",
            "ds": "",
            "de": "",
            "docid": "",
            "related": "0",
            "mynews": "0",
            "office_type": "0",
            "office_section_code": "0",
            "news_office_checked": "",
            "nso": "so:dd,p:all",
        }
        
        try:
            async with self.session.get(
                self.SEARCH_URL,
                params=params,
                timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
            ) as response:
                if response.status != 200:
                    logger.error(f"Naver news error: status={response.status}")
                    return []
                
                html = await response.text()
                soup = BeautifulSoup(html, "html.parser")
                
                # ?스 ?싱
                news_list = []
                
                articles = soup.find_all("div", class_="news_area")
                
                for article in articles[:self.config.max_items_per_check]:
                    try:
                        # ?목
                        title_tag = article.find("a", class_="news_tit")
                        if not title_tag:
                            continue
                        
                        title = title_tag.get_text(strip=True)
                        url = title_tag.get("href")
                        
                        # ?약
                        content_tag = article.find("div", class_="news_dsc")
                        content = content_tag.get_text(strip=True) if content_tag else ""
                        
                        # ?론??
                        info_tag = article.find("div", class_="info_group")
                        author = None
                        if info_tag:
                            press_tag = info_tag.find("a", class_="info press")
                            author = press_tag.get_text(strip=True) if press_tag else None
                        
                        news_list.append(
                            SentimentData(
                                source_type=SourceType.NAVER_NEWS,
                                symbol=symbol,
                                stock_name=stock_name,
                                title=title,
                                content=content,
                                author=author,
                                url=url,
                            )
                        )
                    
                    except Exception as e:
                        logger.warning(f"Parse news error: {e}")
                        continue
                
                logger.info(f"Fetched {len(news_list)} news for {stock_name}")
                
                return news_list
        
        except asyncio.TimeoutError:
            logger.error(f"Naver news timeout for {stock_name}")
            return []
        
        except Exception as e:
            logger.error(f"Naver news error for {stock_name}: {e}")
            return []


class TransformerSentimentAnalyzer:
    """
    Transformer 기반 한국어 금융 감성 분석기

    Model: snunlp/KR-FinBert-SC
      - 서울대 NLP 연구실의 한국어 금융 특화 BERT
      - 3-class: negative(0), neutral(1), positive(2)
      - Output: sentiment score -1.0 (very negative) ~ +1.0 (very positive)
    """

    DEFAULT_MODEL = "snunlp/KR-FinBert-SC"

    # KR-FinBert-SC label indices -> score
    # 0 = negative, 1 = neutral, 2 = positive
    LABEL_SCORE = {0: -1.0, 1: 0.0, 2: 1.0}

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        device: Optional[str] = None,
        max_length: int = 512,
    ):
        if not TRANSFORMERS_AVAILABLE:
            raise ImportError(
                "transformers and torch required. "
                "Install with: pip install transformers torch"
            )

        self.model_name = model_name
        self.max_length = max_length

        # Device selection
        if device is None:
            self.device = "cuda" if torch and torch.cuda.is_available() else "cpu"
        else:
            self.device = device

        # Load model and tokenizer
        logger.info(f"Loading sentiment model: {model_name} on {self.device}")

        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model_name)
            self.model = AutoModelForSequenceClassification.from_pretrained(model_name)
            self.model.to(self.device)
            self.model.eval()

            logger.info(f"Model loaded successfully: {model_name}")

        except Exception as e:
            logger.error(f"Failed to load model {model_name}: {e}")
            raise
    
    def predict_score(self, text: str) -> float:
        """
        KR-FinBert-SC로 감성 점수 예측

        Returns:
            Sentiment score (-1.0 ~ +1.0)  weighted by softmax probabilities
        """
        details = self.predict_with_details(text)
        return details["weighted_score"]

    def predict_with_details(self, text: str) -> Dict[str, float]:
        """
        KR-FinBert-SC 3-class 확률 + 가중 점수 반환

        Returns:
            {
                "weighted_score": float,       # -1.0 ~ +1.0
                "negative_prob": float,        # class 0 probability
                "neutral_prob": float,         # class 1 probability
                "positive_prob": float,        # class 2 probability
            }
        """
        if not text or len(text.strip()) == 0:
            return {
                "weighted_score": 0.0,
                "negative_prob": 0.0,
                "neutral_prob": 1.0,
                "positive_prob": 0.0,
            }

        # Tokenize
        inputs = self.tokenizer(
            text,
            return_tensors="pt",
            max_length=self.max_length,
            truncation=True,
            padding=True,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        with torch.no_grad():
            logits = self.model(**inputs).logits
            probs = torch.softmax(logits, dim=1).cpu().numpy()[0]

            # Weighted score: neg(-1)*p0 + neu(0)*p1 + pos(+1)*p2
            weighted_score = sum(
                self.LABEL_SCORE.get(i, 0.0) * float(p)
                for i, p in enumerate(probs)
            )
            return {
                "weighted_score": float(weighted_score),
                "negative_prob": float(probs[0]),
                "neutral_prob": float(probs[1]),
                "positive_prob": float(probs[2]),
            }
    
    def analyze(self, data: SentimentData) -> SentimentData:
        """
        Analyze sentiment for SentimentData

        Args:
            data: Sentiment data object

        Returns:
            Analyzed SentimentData with score and type filled
        """
        # Combine title and content
        text = f"{data.title} {data.content}".strip()
        
        # Predict score
        score = self.predict_score(text)
        
        # Set sentiment score
        data.sentiment_score = score
        
        # Set sentiment type
        if score > 0.2:
            data.sentiment = SentimentType.POSITIVE
        elif score < -0.2:
            data.sentiment = SentimentType.NEGATIVE
        else:
            data.sentiment = SentimentType.NEUTRAL
        
        return data
    
    def batch_predict(self, texts: List[str]) -> List[float]:
        """
        Batch prediction for multiple texts

        Returns:
            List of sentiment scores (-1.0 ~ +1.0)
        """
        if not texts:
            return []

        inputs = self.tokenizer(
            texts,
            return_tensors="pt",
            max_length=self.max_length,
            truncation=True,
            padding=True,
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        with torch.no_grad():
            logits = self.model(**inputs).logits
            probs = torch.softmax(logits, dim=1).cpu().numpy()

            scores = [
                sum(self.LABEL_SCORE.get(i, 0.0) * float(p) for i, p in enumerate(row))
                for row in probs
            ]
            return scores


class SimpleSentimentAnalyzer:
    """
    간단???워??기반 감성 분석?(Fallback)
    
    Transformer 모델???을 ???용
    """
    
    # 긍정 키워드
    POSITIVE_KEYWORDS = [
        "상승", "급등", "호재", "개선", "증가", "성장", "호전", "돌파",
        "실적", "호조", "유리", "강세", "매수", "긍정", "호", "상향",
        "전망", "기대", "투자", "수혜", "흑자", "신고가", "반등",
    ]
    
    # 부정 키워드
    NEGATIVE_KEYWORDS = [
        "하락", "급락", "악재", "감소", "축소", "부진", "약세", "손실",
        "적자", "하향", "매도", "부정적", "나쁜", "위험", "우려", "경고",
        "불안", "신저가", "악화", "절망", "리스크", "충격", "위기",
    ]
    
    @classmethod
    def analyze(cls, data: SentimentData) -> SentimentData:
        """
        감성 분석
        
        Args:
            data: 감성 ?이??
        
        Returns:
            분석??추???감성 ?이??
        """
        text = f"{data.title} {data.content}".lower()
        
        # ?워??카운??
        positive_count = sum(1 for kw in cls.POSITIVE_KEYWORDS if kw in text)
        negative_count = sum(1 for kw in cls.NEGATIVE_KEYWORDS if kw in text)
        
        # ?수 계산
        if positive_count == 0 and negative_count == 0:
            data.sentiment = SentimentType.NEUTRAL
            data.sentiment_score = 0.0
        else:
            score = (positive_count - negative_count) / (positive_count + negative_count)
            data.sentiment_score = score
            
            if score > 0.2:
                data.sentiment = SentimentType.POSITIVE
            elif score < -0.2:
                data.sentiment = SentimentType.NEGATIVE
            else:
                data.sentiment = SentimentType.NEUTRAL
        
        return data


class KcELECTRASentimentAnalyzer:
    """
    KcELECTRA 기반 감성 분석기 (Sentiment Direction 방식)

    beomi/KcELECTRA-base-v2022 모델의 CLS 토큰 임베딩을 추출한 뒤,
    금융 긍정/부정 앵커 문장의 centroid 차이로 만든 '감성 방향 벡터'에
    텍스트를 투영(projection)하여 감성 점수를 산출합니다.

    - 분류 헤드 없이 base 모델만 사용 -> AutoModel
    - Singleton 패턴: get_instance()로 재사용하여 중복 로딩 방지
    """

    DEFAULT_MODEL = "beomi/KcELECTRA-base-v2022"
    _instance: Optional["KcELECTRASentimentAnalyzer"] = None

    # 금융 앵커 문장
    POSITIVE_ANCHORS = [
        "주가 상승 호재 긍정적 전망",
        "실적 호조 매출 증가 영업이익 성장",
        "신고가 돌파 강세 매수 추천",
        "배당금 인상 주주환원 확대",
        "수출 호조 경기 회복 성장세",
    ]
    NEGATIVE_ANCHORS = [
        "주가 하락 악재 부정적 전망",
        "실적 부진 매출 감소 영업손실",
        "신저가 약세 매도 경고",
        "적자 전환 구조조정 감원",
        "경제 위기 침체 불황 리스크",
    ]

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or self.DEFAULT_MODEL
        self.tokenizer = None
        self.model = None
        self._sentiment_direction = None  # 감성 방향 벡터
        self._baseline = 0.0  # 중립 기준점 (projection offset)
        self._scale = 1.0  # 스케일링 팩터
        self._load_model()

    def _load_model(self):
        """모델과 감성 방향 벡터를 계산합니다."""
        if not TRANSFORMERS_AVAILABLE:
            raise RuntimeError("transformers / torch 가 설치되어 있지 않습니다.")

        logger.info(f"KcELECTRA 모델 로딩 중: {self.model_name}")
        self.tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self.model = AutoModel.from_pretrained(self.model_name)
        self.model.eval()

        # 앵커 임베딩 미리 계산 후 감성 방향 벡터(sentiment axis) 산출
        pos_embeddings = self._encode_texts(self.POSITIVE_ANCHORS)  # (5, H)
        neg_embeddings = self._encode_texts(self.NEGATIVE_ANCHORS)  # (5, H)

        pos_centroid = pos_embeddings.mean(dim=0)  # (H,)
        neg_centroid = neg_embeddings.mean(dim=0)  # (H,)

        direction = pos_centroid - neg_centroid  # 긍정 방향 벡터
        self._sentiment_direction = direction / direction.norm()  # L2 정규화

        # 중립 기준점(baseline)과 스케일 팩터 계산
        # positive centroid와 negative centroid의 중간점이 0이 되도록 보정
        pos_proj = torch.dot(pos_centroid, self._sentiment_direction).item()
        neg_proj = torch.dot(neg_centroid, self._sentiment_direction).item()
        self._baseline = (pos_proj + neg_proj) / 2.0
        spread = pos_proj - neg_proj  # 양극 간 거리
        self._scale = 2.0 / spread if spread > 1e-6 else 1.0  # ±1 범위로 매핑

        logger.info(
            f"KcELECTRA 로딩 완료 (baseline={self._baseline:.4f}, "
            f"scale={self._scale:.4f}, spread={spread:.4f})"
        )

    @classmethod
    def get_instance(cls) -> "KcELECTRASentimentAnalyzer":
        """싱글턴 인스턴스 반환"""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @_no_grad
    def _encode_texts(self, texts: list[str]) -> torch.Tensor:
        """텍스트 리스트를 CLS 임베딩 텐서로 변환 (N, hidden_size)"""
        inputs = self.tokenizer(
            texts, return_tensors="pt", padding=True, truncation=True, max_length=128
        )
        outputs = self.model(**inputs)
        cls_embeddings = outputs.last_hidden_state[:, 0, :]  # CLS token
        # L2 정규화
        return cls_embeddings / cls_embeddings.norm(dim=1, keepdim=True)

    @_no_grad
    def predict_score(self, text: str) -> float:
        """
        텍스트의 감성 점수를 반환합니다.

        감성 방향 벡터 위에 텍스트를 투영(projection)한 뒤,
        앵커 centroid 중간점(baseline)을 빼고 스케일링하여 점수를 산출합니다.
        positive centroid -> +1.0, negative centroid -> -1.0 으로 매핑됩니다.

        Returns:
            float: -1.0 (매우 부정) ~ +1.0 (매우 긍정)
        """
        text_emb = self._encode_texts([text])  # (1, hidden_size)

        # 감성 축에 투영 -> 스칼라 값
        projection = torch.mm(
            text_emb, self._sentiment_direction.unsqueeze(1)
        ).item()

        # 중립 기준점 보정 + 스케일링
        centered = projection - self._baseline
        score = max(-1.0, min(1.0, centered * self._scale))
        return score

    def analyze(self, data: SentimentData) -> SentimentData:
        """SentimentData 호환 분석 인터페이스"""
        text = f"{data.title} {data.content}"
        score = self.predict_score(text)
        data.sentiment_score = score

        if score > 0.15:
            data.sentiment = SentimentType.POSITIVE
        elif score < -0.15:
            data.sentiment = SentimentType.NEGATIVE
        else:
            data.sentiment = SentimentType.NEUTRAL

        return data


class HybridSentimentAnalyzer:
    """
    Hybrid sentiment analyzer (KR-FinBert-SC primary -> Keyword fallback)

    1순위: KR-FinBert-SC (snunlp/KR-FinBert-SC, 3-class 분류)
    2순위: 키워드 기반 (폴백)

    Note: KcELECTRA was previously loaded as primary but never used by
    predict_with_details() (the method used by news_aggregator). Removed
    to save ~25s model loading time per initialization.
    """

    def __init__(
        self,
        model_name: str = TransformerSentimentAnalyzer.DEFAULT_MODEL,
        use_transformer: bool = True,
    ):
        self.kcelectra_analyzer = None
        self.transformer_analyzer = None

        if use_transformer and TRANSFORMERS_AVAILABLE:
            # KR-FinBert-SC (primary -- used by both analyze() and predict_with_details())
            try:
                self.transformer_analyzer = TransformerSentimentAnalyzer(
                    model_name=model_name
                )
                logger.info(f"Primary analyzer: KR-FinBert-SC ({model_name})")
            except Exception as e:
                logger.warning(f"KR-FinBert-SC 로딩 실패: {e}")

            if self.transformer_analyzer is None:
                logger.info("Falling back to keyword-based analyzer")
        else:
            logger.info("Using keyword-based sentiment analyzer")

    def analyze(self, data: SentimentData) -> SentimentData:
        """Analyze sentiment (KR-FinBert-SC -> keyword fallback)"""
        if self.transformer_analyzer is not None:
            return self.transformer_analyzer.analyze(data)
        elif self.kcelectra_analyzer is not None:
            return self.kcelectra_analyzer.analyze(data)
        else:
            return SimpleSentimentAnalyzer.analyze(data)

    def predict_with_details(self, text: str) -> Dict[str, float]:
        """predict_with_details 위임 (TransformerSentimentAnalyzer -> 키워드 폴백)"""
        if self.transformer_analyzer is not None:
            return self.transformer_analyzer.predict_with_details(text)
        # 키워드 폴백: 간단한 확률 추정
        _t = text.lower()
        _pos_words = ["상승", "급등", "호재", "성장", "수혜", "강세", "신고가", "돌파"]
        _neg_words = ["하락", "급락", "악재", "위기", "리스크", "약세", "폭락"]
        _pos = any(w in _t for w in _pos_words)
        _neg = any(w in _t for w in _neg_words)
        if _pos and not _neg:
            return {"weighted_score": 0.5, "negative_prob": 0.1, "neutral_prob": 0.3, "positive_prob": 0.6}
        elif _neg and not _pos:
            return {"weighted_score": -0.5, "negative_prob": 0.6, "neutral_prob": 0.3, "positive_prob": 0.1}
        return {"weighted_score": 0.0, "negative_prob": 0.2, "neutral_prob": 0.6, "positive_prob": 0.2}


def create_sentiment_analyzer(
    use_transformer: bool = True,
    model_name: str = "snunlp/KR-FinBert-SC",
) -> HybridSentimentAnalyzer:
    """
    Factory: 감성 분석기 생성

    1순위: KR-FinBert-SC (snunlp/KR-FinBert-SC, 3-class 분류)
    폴백: 키워드 기반
    """
    return HybridSentimentAnalyzer(
        model_name=model_name,
        use_transformer=use_transformer,
    )


class SentimentCrawler:
    """(docstring)"""
    
    def __init__(
        self,
        config: SentimentCrawlerConfig,
        callback: Optional[callable] = None,
    ):
        """
        Args:
            config: ?정
            callback: ?이???집 콜백
        """
        if aiohttp is None or BeautifulSoup is None:
            raise ImportError(
                "aiohttp and beautifulsoup4 required. "
                "Install with: pip install aiohttp beautifulsoup4"
            )
        
        self.config = config
        self.callback = callback
        
        # ?롤??태
        self.is_running = False
        self.last_check_time: Optional[datetime] = None
        
        # ?계
        self.total_checks = 0
        self.total_data_collected = 0
        
        # 감성 분석기 (한 번만 로딩)
        self._analyzer = create_sentiment_analyzer(use_transformer=True)
    
    async def start(self):
        """(docstring)"""
        self.is_running = True
        
        logger.info("Sentiment Crawler started")
        
        async with aiohttp.ClientSession() as session:
            naver_discussion = NaverDiscussionCrawler(session, self.config)
            naver_news = NaverNewsCrawler(session, self.config)
            
            while self.is_running:
                try:
                    for symbol in self.config.target_symbols:
                        # 종목?조회 (?제로는 DB?서 가??????
                        stock_name = self._get_stock_name(symbol)
                        
                        if self.config.enable_naver_discussion:
                            discussions = await naver_discussion.fetch_discussions(
                                symbol, stock_name
                            )
                            await self._process_data(discussions)
                            await asyncio.sleep(self.config.request_delay)
                        
                        if self.config.enable_naver_news:
                            news = await naver_news.fetch_news(symbol, stock_name)
                            await self._process_data(news)
                            await asyncio.sleep(self.config.request_delay)
                    
                    self.total_checks += 1
                    self.last_check_time = datetime.now(KST)
                    
                    # ??
                    await asyncio.sleep(self.config.check_interval_seconds)
                
                except Exception as e:
                    logger.error(f"Crawler error: {e}")
                    await asyncio.sleep(60)
    
    async def stop(self):
        """(docstring)"""
        self.is_running = False
        logger.info("Sentiment Crawler stopped")
    
    async def _process_data(self, data_list: List[SentimentData]):
        """데이터 처리 -- 배치 분석 후 콜백 호출"""
        if not data_list:
            return

        analyzer = self._analyzer

        # Batch analyse: use batch_predict if available for transformer acceleration
        BATCH_SIZE = 100
        analyzed_batch: List[SentimentData] = []
        for i in range(0, len(data_list), BATCH_SIZE):
            chunk = data_list[i:i + BATCH_SIZE]
            for data in chunk:
                analyzed_data = analyzer.analyze(data)
                analyzed_batch.append(analyzed_data)

        self.total_data_collected += len(analyzed_batch)

        # 콜백 호출 (batch or individual)
        if self.callback:
            # If callback accepts a list, send the entire batch
            try:
                if asyncio.iscoroutinefunction(self.callback):
                    for item in analyzed_batch:
                        await self.callback(item)
                else:
                    for item in analyzed_batch:
                        self.callback(item)
            except Exception as e:
                logger.error(f"Callback error: {e}")
    
    def _get_stock_name(self, symbol: str) -> str:
        """(docstring)"""
        # ?제로는 DB?서 조회
        stock_names = {
            "005930": "삼성전자",
            "000660": "SK하이닉스",
            "035720": "카카오",
            "035420": "NAVER",
        }
        
        return stock_names.get(symbol, symbol)
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        return {
            "is_running": self.is_running,
            "last_check_time": self.last_check_time,
            "total_checks": self.total_checks,
            "total_data_collected": self.total_data_collected,
        }


def create_sentiment_crawler(
    target_symbols: List[str],
    enable_naver_discussion: bool = True,
    enable_naver_news: bool = True,
    check_interval_seconds: int = 300,
    callback: Optional[callable] = None,
) -> SentimentCrawler:
    """
    감성 분석 ?롤???성 (?토??수)
    
    Args:
        target_symbols: ?집 ???종목
        enable_naver_discussion: ?이??론??성??
        enable_naver_news: ?이??스 ?성??
        check_interval_seconds: 체크 주기
        callback: ?이???집 콜백
    
    Returns:
        SentimentCrawler
    """
    config = SentimentCrawlerConfig(
        target_symbols=target_symbols,
        enable_naver_discussion=enable_naver_discussion,
        enable_naver_news=enable_naver_news,
        check_interval_seconds=check_interval_seconds,
    )
    
    return SentimentCrawler(
        config=config,
        callback=callback,
    )
