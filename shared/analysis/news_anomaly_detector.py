"""뉴스/커뮤니티 이상 탐지 모듈.

FinBERT 감성분석 위에 쌓는 비용효율적 시그널 확장:
1. 뉴스 볼륨 이상 탐지 - 특정 종목 뉴스가 평소 대비 급증 시 시그널
2. 감성 점수 변화율 감지 - 감성이 급변하는 순간 포착
3. 키워드 이벤트 감지 - TF-IDF 기반 호재/악재 패턴 매칭
4. 커뮤니티 반응 속도 분석 - 댓글/게시글 빈도 급변 감지
5. Isolation Forest 기반 다변량 이상 탐지
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)

try:
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    SKLEARN_AVAILABLE = True
except ImportError:
    IsolationForest = None  # type: ignore[assignment, misc]
    StandardScaler = None  # type: ignore[assignment, misc]
    SKLEARN_AVAILABLE = False


# ---------------------------------------------------------------------------
# 데이터 타입
# ---------------------------------------------------------------------------

class AnomalyType(str, Enum):
    """이상 탐지 유형."""

    VOLUME_SPIKE = "volume_spike"           # 뉴스 볼륨 급증
    SENTIMENT_SHIFT = "sentiment_shift"     # 감성 급변
    KEYWORD_EVENT = "keyword_event"         # 호재/악재 키워드 감지
    COMMUNITY_SURGE = "community_surge"     # 커뮤니티 반응 급증
    MULTIVARIATE = "multivariate"           # 다변량 이상 탐지


class EventSentiment(str, Enum):
    """이벤트 성격."""

    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


@dataclass
class AnomalyAlert:
    """이상 탐지 알림."""

    symbol: str
    anomaly_type: AnomalyType
    event_sentiment: EventSentiment
    severity: float                     # 0.0 ~ 1.0 (1.0 = 가장 심각)
    description: str
    score: float                        # 이상 점수
    detected_at: datetime = field(default_factory=lambda: datetime.now(KST))
    metadata: Dict[str, float] = field(default_factory=dict)


@dataclass
class NewsRecord:
    """뉴스/게시글 단일 레코드."""

    symbol: str
    title: str
    content: str = ""
    source: str = ""                    # naver_news, naver_discussion, daum 등
    positive_prob: float = 0.5
    published_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# 호재/악재 키워드 사전 (TF-IDF 대체용 규칙 기반)
# ---------------------------------------------------------------------------

BULLISH_KEYWORDS: Dict[str, float] = {
    "실적 서프라이즈": 0.9, "어닝 서프라이즈": 0.9,
    "영업이익 증가": 0.8, "매출 증가": 0.7,
    "대규모 계약": 0.85, "수주": 0.8,
    "자사주 매입": 0.85, "자사주 취득": 0.85,
    "무상증자": 0.9, "배당 증가": 0.75,
    "신약 승인": 0.9, "FDA 승인": 0.9, "임상 성공": 0.85,
    "인수합병": 0.7, "전략적 제휴": 0.7,
    "상향 조정": 0.8, "목표가 상향": 0.8,
    "흑자 전환": 0.85, "턴어라운드": 0.8,
    "신사업 진출": 0.7, "기관 매수": 0.65,
    "외국인 매수": 0.65, "공매도 금지": 0.6,
    "정부 정책 수혜": 0.7, "규제 완화": 0.65,
}

BEARISH_KEYWORDS: Dict[str, float] = {
    "실적 쇼크": 0.9, "어닝 쇼크": 0.9,
    "영업이익 감소": 0.8, "매출 감소": 0.7,
    "적자 전환": 0.85, "적자 확대": 0.8,
    "유상증자": 0.8, "CB 발행": 0.75,
    "감사의견 거절": 0.95, "상장폐지": 0.95,
    "횡령": 0.9, "분식회계": 0.95,
    "대표이사 구속": 0.85, "검찰 수사": 0.8,
    "하향 조정": 0.8, "목표가 하향": 0.8,
    "리콜": 0.75, "소송 패소": 0.75,
    "임상 실패": 0.85, "FDA 거절": 0.85,
    "외국인 매도": 0.65, "기관 매도": 0.65,
    "공매도 증가": 0.65, "신용등급 하향": 0.8,
}


# ---------------------------------------------------------------------------
# 뉴스 볼륨 이상 탐지
# ---------------------------------------------------------------------------

class NewsVolumeDetector:
    """뉴스 볼륨 기반 이상 탐지.

    최근 N일 평균 대비 현재 뉴스 수가 기준 배수 이상이면 Alert 발생.
    """

    def __init__(
        self,
        lookback_days: int = 7,
        spike_threshold: float = 3.0,
    ) -> None:
        self._lookback_days = lookback_days
        self._spike_threshold = spike_threshold

    def detect(
        self,
        symbol: str,
        daily_news_counts: Dict[str, int],
        today_key: Optional[str] = None,
    ) -> Optional[AnomalyAlert]:
        """일별 뉴스 건수에서 볼륨 스파이크를 감지한다.

        Args:
            symbol: 종목 코드.
            daily_news_counts: {날짜 문자열: 뉴스 수} 딕셔너리.
            today_key: 오늘 날짜 키. None이면 마지막 키 사용.

        Returns:
            이상 탐지 시 AnomalyAlert, 정상이면 None.
        """
        if len(daily_news_counts) < 3:
            return None

        sorted_dates = sorted(daily_news_counts.keys())
        if today_key is None:
            today_key = sorted_dates[-1]

        today_count = daily_news_counts.get(today_key, 0)
        if today_count == 0:
            return None

        # 이전 N일 평균
        past_dates = [
            d for d in sorted_dates
            if d != today_key
        ][-self._lookback_days:]

        if not past_dates:
            return None

        past_counts = [daily_news_counts.get(d, 0) for d in past_dates]
        avg_count = np.mean(past_counts) if past_counts else 1.0
        avg_count = max(avg_count, 0.5)  # 0 나눗셈 방지

        ratio = today_count / avg_count

        if ratio >= self._spike_threshold:
            severity = min(1.0, (ratio - self._spike_threshold) / self._spike_threshold + 0.5)
            return AnomalyAlert(
                symbol=symbol,
                anomaly_type=AnomalyType.VOLUME_SPIKE,
                event_sentiment=EventSentiment.NEUTRAL,
                severity=severity,
                description=(
                    f"뉴스 볼륨 {ratio:.1f}x 급증 "
                    f"(오늘 {today_count}건 / {self._lookback_days}일 평균 {avg_count:.1f}건)"
                ),
                score=ratio,
                metadata={"today_count": today_count, "avg_count": avg_count, "ratio": ratio},
            )

        return None


# ---------------------------------------------------------------------------
# 감성 변화율 감지
# ---------------------------------------------------------------------------

class SentimentShiftDetector:
    """감성 점수 시계열의 급변을 감지한다.

    FinBERT positive_prob의 일별 평균 변화가 임계값 초과 시 Alert.
    """

    def __init__(
        self,
        shift_threshold: float = 0.25,
        min_data_points: int = 3,
    ) -> None:
        self._shift_threshold = shift_threshold
        self._min_data_points = min_data_points

    def detect(
        self,
        symbol: str,
        daily_sentiment: List[Tuple[str, float]],
    ) -> Optional[AnomalyAlert]:
        """일별 감성 점수 리스트에서 급변을 감지한다.

        Args:
            symbol: 종목 코드.
            daily_sentiment: [(날짜, positive_prob)] 리스트 (시간순 정렬).

        Returns:
            급변 감지 시 AnomalyAlert, 정상이면 None.
        """
        if len(daily_sentiment) < self._min_data_points:
            return None

        scores = [s[1] for s in daily_sentiment]
        recent = scores[-1]
        prev_avg = float(np.mean(scores[:-1]))
        shift = recent - prev_avg

        if abs(shift) < self._shift_threshold:
            return None

        if shift > 0:
            event_sentiment = EventSentiment.BULLISH
            desc = f"감성 급등: {prev_avg:.2f} → {recent:.2f} (+{shift:.2f})"
        else:
            event_sentiment = EventSentiment.BEARISH
            desc = f"감성 급락: {prev_avg:.2f} → {recent:.2f} ({shift:.2f})"

        severity = min(1.0, abs(shift) / 0.5)

        return AnomalyAlert(
            symbol=symbol,
            anomaly_type=AnomalyType.SENTIMENT_SHIFT,
            event_sentiment=event_sentiment,
            severity=severity,
            description=desc,
            score=abs(shift),
            metadata={
                "recent_score": recent,
                "prev_avg": prev_avg,
                "shift": shift,
            },
        )


# ---------------------------------------------------------------------------
# 키워드 이벤트 감지
# ---------------------------------------------------------------------------

class KeywordEventDetector:
    """뉴스 제목/본문에서 호재/악재 키워드를 감지한다."""

    def __init__(
        self,
        bullish_keywords: Optional[Dict[str, float]] = None,
        bearish_keywords: Optional[Dict[str, float]] = None,
        min_keyword_score: float = 0.7,
    ) -> None:
        self._bullish = bullish_keywords or BULLISH_KEYWORDS
        self._bearish = bearish_keywords or BEARISH_KEYWORDS
        self._min_score = min_keyword_score

    def detect(
        self,
        symbol: str,
        news_records: Sequence[NewsRecord],
    ) -> List[AnomalyAlert]:
        """뉴스 레코드에서 키워드 이벤트를 감지한다.

        Args:
            symbol: 종목 코드.
            news_records: 최근 뉴스 레코드 리스트.

        Returns:
            감지된 AnomalyAlert 리스트.
        """
        alerts: List[AnomalyAlert] = []
        bullish_hits: List[Tuple[str, float]] = []
        bearish_hits: List[Tuple[str, float]] = []

        for record in news_records:
            text = f"{record.title} {record.content}".lower()

            for keyword, score in self._bullish.items():
                if keyword.lower() in text and score >= self._min_score:
                    bullish_hits.append((keyword, score))

            for keyword, score in self._bearish.items():
                if keyword.lower() in text and score >= self._min_score:
                    bearish_hits.append((keyword, score))

        # 호재 키워드 종합
        if bullish_hits:
            top_keywords = sorted(bullish_hits, key=lambda x: x[1], reverse=True)[:5]
            max_score = top_keywords[0][1]
            keyword_names = [k for k, _ in top_keywords]
            alerts.append(AnomalyAlert(
                symbol=symbol,
                anomaly_type=AnomalyType.KEYWORD_EVENT,
                event_sentiment=EventSentiment.BULLISH,
                severity=max_score,
                description=f"호재 키워드 감지: {', '.join(keyword_names)}",
                score=max_score,
                metadata={
                    "keyword_count": len(bullish_hits),
                    "top_score": max_score,
                },
            ))

        # 악재 키워드 종합
        if bearish_hits:
            top_keywords = sorted(bearish_hits, key=lambda x: x[1], reverse=True)[:5]
            max_score = top_keywords[0][1]
            keyword_names = [k for k, _ in top_keywords]
            alerts.append(AnomalyAlert(
                symbol=symbol,
                anomaly_type=AnomalyType.KEYWORD_EVENT,
                event_sentiment=EventSentiment.BEARISH,
                severity=max_score,
                description=f"악재 키워드 감지: {', '.join(keyword_names)}",
                score=max_score,
                metadata={
                    "keyword_count": len(bearish_hits),
                    "top_score": max_score,
                },
            ))

        return alerts


# ---------------------------------------------------------------------------
# 커뮤니티 반응 속도 분석
# ---------------------------------------------------------------------------

class CommunitySurgeDetector:
    """커뮤니티 게시글/댓글 빈도 급변을 감지한다.

    시간대별 게시글 수의 Z-score로 이상치를 판단한다.
    """

    def __init__(
        self,
        z_threshold: float = 2.5,
        min_hourly_posts: int = 5,
    ) -> None:
        self._z_threshold = z_threshold
        self._min_hourly = min_hourly_posts

    def detect(
        self,
        symbol: str,
        hourly_post_counts: Dict[str, int],
    ) -> Optional[AnomalyAlert]:
        """시간대별 게시글 수에서 급증을 감지한다.

        Args:
            symbol: 종목 코드.
            hourly_post_counts: {시간 키: 게시글 수} 딕셔너리.

        Returns:
            급증 감지 시 AnomalyAlert, 정상이면 None.
        """
        if len(hourly_post_counts) < 6:
            return None

        counts = np.array(list(hourly_post_counts.values()), dtype=float)
        latest_count = counts[-1]

        if latest_count < self._min_hourly:
            return None

        mean = float(np.mean(counts[:-1]))
        std = float(np.std(counts[:-1]))
        if std < 1.0:
            std = 1.0

        z_score = (latest_count - mean) / std

        if z_score >= self._z_threshold:
            severity = min(1.0, z_score / 5.0)
            return AnomalyAlert(
                symbol=symbol,
                anomaly_type=AnomalyType.COMMUNITY_SURGE,
                event_sentiment=EventSentiment.NEUTRAL,
                severity=severity,
                description=(
                    f"커뮤니티 반응 급증: Z-score {z_score:.1f} "
                    f"(최근 {latest_count:.0f}건 / 평균 {mean:.1f}건)"
                ),
                score=z_score,
                metadata={"latest": latest_count, "mean": mean, "z_score": z_score},
            )

        return None


# ---------------------------------------------------------------------------
# Isolation Forest 다변량 이상 탐지
# ---------------------------------------------------------------------------

class MultivariateAnomalyDetector:
    """Isolation Forest로 다변량 이상 탐지를 수행한다.

    뉴스볼륨, 감성점수, 가격변화율, 거래량변화율 등을 동시에 고려.
    """

    def __init__(
        self,
        contamination: float = 0.05,
    ) -> None:
        if not SKLEARN_AVAILABLE:
            raise ImportError(
                "scikit-learn is required. Install: pip install scikit-learn"
            )
        self._model = IsolationForest(
            contamination=contamination,
            random_state=42,
            n_jobs=-1,
        )
        self._scaler = StandardScaler()
        self._is_fitted = False

    def fit(self, feature_matrix: pd.DataFrame) -> None:
        """과거 데이터로 정상 범위를 학습한다.

        Args:
            feature_matrix: 컬럼 [news_volume, sentiment_score,
                price_change_pct, volume_change_pct, hype_score].
        """
        X = feature_matrix.fillna(0).values
        X_scaled = self._scaler.fit_transform(X)
        self._model.fit(X_scaled)
        self._is_fitted = True

    def detect(
        self,
        symbol: str,
        current_features: Dict[str, float],
    ) -> Optional[AnomalyAlert]:
        """현재 특성 벡터의 이상 여부를 판단한다.

        Args:
            symbol: 종목 코드.
            current_features: 현재 특성 딕셔너리.

        Returns:
            이상 탐지 시 AnomalyAlert, 정상이면 None.
        """
        if not self._is_fitted:
            return None

        X = np.array([[current_features.get(k, 0.0) for k in sorted(current_features.keys())]])
        X_scaled = self._scaler.transform(X)

        score = self._model.decision_function(X_scaled)[0]
        prediction = self._model.predict(X_scaled)[0]

        if prediction == -1:  # 이상치
            severity = min(1.0, max(0.0, -score))

            # 감성 기반으로 방향성 판단
            sentiment = current_features.get("sentiment_score", 0.5)
            if sentiment > 0.6:
                event_sentiment = EventSentiment.BULLISH
            elif sentiment < 0.4:
                event_sentiment = EventSentiment.BEARISH
            else:
                event_sentiment = EventSentiment.NEUTRAL

            return AnomalyAlert(
                symbol=symbol,
                anomaly_type=AnomalyType.MULTIVARIATE,
                event_sentiment=event_sentiment,
                severity=severity,
                description=f"다변량 이상 탐지 (IF score: {score:.3f})",
                score=float(score),
                metadata=current_features,
            )

        return None


# ---------------------------------------------------------------------------
# 통합 이상 탐지기
# ---------------------------------------------------------------------------

class NewsAnomalyDetector:
    """모든 이상 탐지기를 통합 실행하는 파사드.

    Args:
        volume_spike_threshold: 뉴스 볼륨 스파이크 임계 배수.
        sentiment_shift_threshold: 감성 변화 임계값 (0~1).
        community_z_threshold: 커뮤니티 Z-score 임계값.
        use_isolation_forest: Isolation Forest 사용 여부.
    """

    def __init__(
        self,
        volume_spike_threshold: float = 3.0,
        sentiment_shift_threshold: float = 0.25,
        community_z_threshold: float = 2.5,
        use_isolation_forest: bool = True,
    ) -> None:
        self._volume_detector = NewsVolumeDetector(
            spike_threshold=volume_spike_threshold,
        )
        self._sentiment_detector = SentimentShiftDetector(
            shift_threshold=sentiment_shift_threshold,
        )
        self._keyword_detector = KeywordEventDetector()
        self._community_detector = CommunitySurgeDetector(
            z_threshold=community_z_threshold,
        )
        self._multivariate_detector: Optional[MultivariateAnomalyDetector] = None
        if use_isolation_forest and SKLEARN_AVAILABLE:
            self._multivariate_detector = MultivariateAnomalyDetector()

    def fit_multivariate(self, historical_features: pd.DataFrame) -> None:
        """Isolation Forest 모델의 정상 범위를 학습한다.

        Args:
            historical_features: 과거 특성 DataFrame.
        """
        if self._multivariate_detector is not None:
            self._multivariate_detector.fit(historical_features)

    def detect_all(
        self,
        symbol: str,
        daily_news_counts: Optional[Dict[str, int]] = None,
        daily_sentiment: Optional[List[Tuple[str, float]]] = None,
        news_records: Optional[Sequence[NewsRecord]] = None,
        hourly_post_counts: Optional[Dict[str, int]] = None,
        current_features: Optional[Dict[str, float]] = None,
    ) -> List[AnomalyAlert]:
        """모든 탐지기를 실행하고 Alert를 통합 반환한다.

        Args:
            symbol: 종목 코드.
            daily_news_counts: 일별 뉴스 건수.
            daily_sentiment: 일별 감성 점수.
            news_records: 뉴스 레코드 리스트.
            hourly_post_counts: 시간별 게시글 수.
            current_features: 다변량 탐지용 현재 특성.

        Returns:
            감지된 Alert 리스트 (severity 내림차순).
        """
        alerts: List[AnomalyAlert] = []

        # 1. 뉴스 볼륨 스파이크
        if daily_news_counts:
            alert = self._volume_detector.detect(symbol, daily_news_counts)
            if alert:
                alerts.append(alert)

        # 2. 감성 급변
        if daily_sentiment:
            alert = self._sentiment_detector.detect(symbol, daily_sentiment)
            if alert:
                alerts.append(alert)

        # 3. 키워드 이벤트
        if news_records:
            keyword_alerts = self._keyword_detector.detect(symbol, news_records)
            alerts.extend(keyword_alerts)

        # 4. 커뮤니티 반응 급증
        if hourly_post_counts:
            alert = self._community_detector.detect(symbol, hourly_post_counts)
            if alert:
                alerts.append(alert)

        # 5. 다변량 이상 탐지
        if current_features and self._multivariate_detector is not None:
            alert = self._multivariate_detector.detect(symbol, current_features)
            if alert:
                alerts.append(alert)

        # severity 내림차순 정렬
        alerts.sort(key=lambda a: a.severity, reverse=True)

        if alerts:
            logger.info(
                "[%s] %d anomaly alerts detected (top: %s %.2f)",
                symbol,
                len(alerts),
                alerts[0].anomaly_type.value,
                alerts[0].severity,
            )

        return alerts
