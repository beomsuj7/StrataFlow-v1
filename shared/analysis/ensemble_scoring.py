"""종합 앙상블 스코어링 시스템.

모든 분석 시그널을 통합하여 종목별 종합 AI 스코어를 산출한다.

통합 시그널:
    1. ML 예측 (Kronos 가격예측) - 방향 + 확률
    2. 시계열 예측 (Prophet/ARIMA) - 추세 방향 + 예측 수익률
    3. 이상 탐지 (뉴스/감성/키워드/커뮤니티) - 이벤트 시그널
    4. 기술지표 (RSI, MACD, BB 등) - 모멘텀 시그널
    5. 수급 (외인/기관 순매수, 체결강도) - 유동성 시그널
    6. 감성 (FinBERT positive_prob, Hype Score) - 심리 시그널

최종 점수: 0 ~ 100 (50 = 중립, >65 = 매수 고려, <35 = 매도 고려)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

from shared.core.logger import get_logger
from shared.core.timezone import KST

from .ml_stock_predictor import PredictionResult, PredictionSignal
from .news_anomaly_detector import AnomalyAlert, AnomalyType, EventSentiment
from .time_series_predictor import ForecastResult, TrendDirection

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# 데이터 타입
# ---------------------------------------------------------------------------

class ActionRecommendation(str, Enum):
    """투자 행동 추천."""

    STRONG_BUY = "strong_buy"       # 80+
    BUY = "buy"                     # 65-80
    HOLD = "hold"                   # 35-65
    SELL = "sell"                   # 20-35
    STRONG_SELL = "strong_sell"     # 0-20


@dataclass
class SignalComponent:
    """개별 시그널 구성요소."""

    name: str
    raw_score: float                # 원시 점수 (각 시그널마다 스케일 다름)
    normalized_score: float         # 정규화 점수 (0~100)
    weight: float                   # 가중치 (0~1)
    weighted_score: float           # 가중 점수
    confidence: float               # 시그널 신뢰도 (0~1)
    description: str = ""


@dataclass
class EnsembleScore:
    """종합 앙상블 스코어."""

    symbol: str
    total_score: float              # 0~100
    action: ActionRecommendation
    confidence: float               # 종합 신뢰도 (0~1)

    # 구성 요소 상세
    components: List[SignalComponent]

    # 개별 시그널 점수 (정규화 전)
    ml_score: float = 50.0
    timeseries_score: float = 50.0
    anomaly_score: float = 50.0
    technical_score: float = 50.0
    supply_demand_score: float = 50.0
    sentiment_score: float = 50.0

    # 메타데이터
    scored_at: datetime = field(default_factory=lambda: datetime.now(KST))
    risk_flags: List[str] = field(default_factory=list)

    @property
    def is_bullish(self) -> bool:
        """매수 시그널 여부."""
        return self.total_score >= 65.0

    @property
    def is_bearish(self) -> bool:
        """매도 시그널 여부."""
        return self.total_score <= 35.0


# ---------------------------------------------------------------------------
# 가중치 설정
# ---------------------------------------------------------------------------

@dataclass
class ScoringWeights:
    """시그널 가중치 설정.

    Args:
        ml_prediction: ML 방향 예측 가중치.
        time_series: 시계열 추세 예측 가중치.
        anomaly_events: 이상 탐지 이벤트 가중치.
        technical: 기술지표 가중치.
        supply_demand: 수급 가중치.
        sentiment: 감성 분석 가중치.
    """

    ml_prediction: float = 0.25
    time_series: float = 0.15
    anomaly_events: float = 0.0
    technical: float = 0.25
    supply_demand: float = 0.15
    sentiment: float = 0.20

    def __post_init__(self) -> None:
        total = (
            self.ml_prediction + self.time_series + self.anomaly_events
            + self.technical + self.supply_demand + self.sentiment
        )
        if abs(total - 1.0) > 0.01:
            # 자동 정규화
            self.ml_prediction /= total
            self.time_series /= total
            self.anomaly_events /= total
            self.technical /= total
            self.supply_demand /= total
            self.sentiment /= total


def _adapt_weights_for_regime(
    base_weights: ScoringWeights,
    technical_indicators: Optional[Dict[str, float]] = None,
) -> ScoringWeights:
    """시장 레짐에 따라 가중치를 동적으로 조정한다.

    Regime detection:
      - ADX > 30: 강한 추세 → ML/시계열 가중치 증가
      - ADX < 15: 무추세/횡보 → 기술지표/수급 가중치 증가
      - RSI extreme (>80 or <20): 반전 가능 → 기술지표 가중치 증가
    """
    if not technical_indicators:
        return base_weights

    adx = technical_indicators.get("adx")
    rsi = technical_indicators.get("rsi")

    # Start from base weights
    ml_w = base_weights.ml_prediction
    ts_w = base_weights.time_series
    anom_w = base_weights.anomaly_events
    tech_w = base_weights.technical
    sd_w = base_weights.supply_demand
    sent_w = base_weights.sentiment

    # ADX-based regime adjustment
    if adx is not None:
        if adx > 30:
            # Strong trend: ML and timeseries are more reliable
            ml_w *= 1.3
            ts_w *= 1.2
            tech_w *= 0.8
        elif adx < 15:
            # Range-bound: technical oscillators and supply/demand more useful
            ml_w *= 0.7
            ts_w *= 0.8
            tech_w *= 1.3
            sd_w *= 1.2

    # RSI extreme → increase technical weight for reversal signals
    if rsi is not None and (rsi > 80 or rsi < 20):
        tech_w *= 1.2
        ml_w *= 0.9

    # Normalize back to sum=1
    total = ml_w + ts_w + anom_w + tech_w + sd_w + sent_w
    if total > 0:
        return ScoringWeights(
            ml_prediction=ml_w / total,
            time_series=ts_w / total,
            anomaly_events=anom_w / total,
            technical=tech_w / total,
            supply_demand=sd_w / total,
            sentiment=sent_w / total,
        )

    return base_weights


# ---------------------------------------------------------------------------
# 개별 시그널 → 점수 변환
# ---------------------------------------------------------------------------

def _normalize_ml_prediction(result: Optional[PredictionResult]) -> Tuple[float, float]:
    """ML 예측 결과를 0~100 점수로 변환한다.

    Returns:
        (normalized_score, confidence)
    """
    if result is None:
        return 50.0, 0.0

    buy_prob = result.probabilities.get("BUY", 0.33)
    sell_prob = result.probabilities.get("SELL", 0.33)

    # BUY=100, SELL=0, HOLD=50 기반 보간
    score = buy_prob * 100 + (1 - buy_prob - sell_prob) * 50
    return float(np.clip(score, 0, 100)), result.confidence


def _normalize_timeseries(result: Optional[ForecastResult]) -> Tuple[float, float]:
    """시계열 예측 결과를 0~100 점수로 변환한다."""
    if result is None:
        return 50.0, 0.0

    ret = result.predicted_return_pct

    # sigmoidal 매핑: ±5%를 0~100으로
    score = 50.0 + 50.0 * np.tanh(ret / 3.0)
    return float(np.clip(score, 0, 100)), result.confidence_score


def _normalize_anomalies(alerts: Optional[List[AnomalyAlert]]) -> Tuple[float, float]:
    """이상 탐지 알림을 0~100 점수로 변환한다."""
    if not alerts:
        return 50.0, 0.0

    bullish_score = 0.0
    bearish_score = 0.0
    total_severity = 0.0

    for alert in alerts:
        if alert.event_sentiment == EventSentiment.BULLISH:
            bullish_score += alert.severity * 20
        elif alert.event_sentiment == EventSentiment.BEARISH:
            bearish_score += alert.severity * 20
        total_severity += alert.severity

    net = bullish_score - bearish_score
    score = 50.0 + net
    confidence = min(1.0, total_severity / len(alerts)) if alerts else 0.0

    return float(np.clip(score, 0, 100)), confidence


def _normalize_technical(
    rsi: Optional[float] = None,
    macd_histogram: Optional[float] = None,
    bb_pct_b: Optional[float] = None,
    adx: Optional[float] = None,
    ma_cross_5_20: Optional[int] = None,
    ma_cross_20_60: Optional[int] = None,
    stochastic_k: Optional[float] = None,
    obv_slope: Optional[float] = None,
) -> Tuple[float, float]:
    """기술지표를 0~100 점수로 변환한다."""
    signals: List[float] = []
    confidences: List[float] = []

    # ADX → 추세 강도 (confidences에 곱할 multiplier)
    trend_multiplier = 1.0
    if adx is not None:
        if adx > 30:
            trend_multiplier = 1.3  # Strong trend → trust trend-following signals more
        elif adx < 15:
            trend_multiplier = 0.7  # No trend → trust oscillators more

    # RSI → 과매도(30↓)=매수 시그널, 과매수(70↑)=매도 시그널
    if rsi is not None:
        if rsi < 20:
            signals.append(85.0)
            confidences.append(0.8)
        elif rsi < 30:
            signals.append(75.0)
            confidences.append(0.7)
        elif rsi < 40:
            signals.append(60.0)
            confidences.append(0.5)
        elif rsi > 80:
            signals.append(15.0)
            confidences.append(0.8)
        elif rsi > 70:
            signals.append(25.0)
            confidences.append(0.7)
        elif rsi > 60:
            signals.append(40.0)
            confidences.append(0.5)
        else:
            signals.append(50.0)
            confidences.append(0.3)

    # MACD Histogram → 양수=매수, 음수=매도
    if macd_histogram is not None:
        score = 50.0 + np.clip(macd_histogram * 10, -30, 30)
        signals.append(float(score))
        # MACD is a trend-following indicator → scale by trend strength
        confidences.append(0.6 * trend_multiplier)

    # Bollinger %B → 0= 하단 터치(매수), 1= 상단 터치(매도)
    if bb_pct_b is not None:
        if bb_pct_b < 0.1:
            signals.append(80.0)
            confidences.append(0.7)
        elif bb_pct_b < 0.2:
            signals.append(70.0)
            confidences.append(0.5)
        elif bb_pct_b > 0.9:
            signals.append(20.0)
            confidences.append(0.7)
        elif bb_pct_b > 0.8:
            signals.append(30.0)
            confidences.append(0.5)
        else:
            signals.append(50.0)
            confidences.append(0.3)

    # Stochastic %K → 0~100, oversold <20 / overbought >80
    if stochastic_k is not None:
        if stochastic_k < 20:
            signals.append(75.0)
            confidences.append(0.6)
        elif stochastic_k > 80:
            signals.append(25.0)
            confidences.append(0.6)
        else:
            signals.append(50.0)
            confidences.append(0.3)

    # OBV slope → positive=accumulation, negative=distribution
    if obv_slope is not None:
        if obv_slope > 0:
            signals.append(60.0 + min(15.0, obv_slope * 100))
        else:
            signals.append(40.0 + max(-15.0, obv_slope * 100))
        confidences.append(0.5)

    # 이동평균 크로스
    if ma_cross_5_20 is not None:
        signals.append(65.0 if ma_cross_5_20 == 1 else 35.0)
        confidences.append(0.6 * trend_multiplier)

    if ma_cross_20_60 is not None:
        signals.append(70.0 if ma_cross_20_60 == 1 else 30.0)
        confidences.append(0.5 * trend_multiplier)

    if not signals:
        return 50.0, 0.0

    avg_score = float(np.mean(signals))
    avg_conf = float(np.mean(confidences))

    return float(np.clip(avg_score, 0, 100)), min(1.0, avg_conf)


def _normalize_supply_demand(
    foreign_net: Optional[float] = None,
    institution_net: Optional[float] = None,
    vol_power: Optional[float] = None,
) -> Tuple[float, float]:
    """수급 데이터를 0~100 점수로 변환한다."""
    signals: List[float] = []
    confidences: List[float] = []

    # 외국인 순매수
    if foreign_net is not None:
        if foreign_net > 0:
            score = 50.0 + min(30.0, foreign_net / 10000 * 10)
        else:
            score = 50.0 - min(30.0, abs(foreign_net) / 10000 * 10)
        signals.append(float(score))
        confidences.append(0.7)

    # 기관 순매수
    if institution_net is not None:
        if institution_net > 0:
            score = 50.0 + min(30.0, institution_net / 10000 * 10)
        else:
            score = 50.0 - min(30.0, abs(institution_net) / 10000 * 10)
        signals.append(float(score))
        confidences.append(0.7)

    # 체결강도
    if vol_power is not None:
        if vol_power > 120:
            signals.append(75.0)
            confidences.append(0.6)
        elif vol_power > 105:
            signals.append(60.0)
            confidences.append(0.4)
        elif vol_power < 80:
            signals.append(25.0)
            confidences.append(0.6)
        elif vol_power < 95:
            signals.append(40.0)
            confidences.append(0.4)
        else:
            signals.append(50.0)
            confidences.append(0.3)

    if not signals:
        return 50.0, 0.0

    return float(np.clip(np.mean(signals), 0, 100)), float(np.mean(confidences))


def _normalize_sentiment(
    positive_prob: Optional[float] = None,
    hype_score: Optional[float] = None,
    news_volume_change_pct: Optional[float] = None,
) -> Tuple[float, float]:
    """감성 데이터를 0~100 점수로 변환한다."""
    signals: List[float] = []
    confidences: List[float] = []

    # FinBERT positive_prob (0~1)
    if positive_prob is not None:
        score = positive_prob * 100
        signals.append(float(score))
        confidences.append(0.7 if abs(positive_prob - 0.5) > 0.2 else 0.3)

    # Hype Score (0~100)
    if hype_score is not None:
        # 높은 Hype는 양면적: 너무 높으면 과열 주의
        if hype_score > 80:
            signals.append(55.0)  # 약간 긍정이지만 과열 경고
            confidences.append(0.5)
        elif hype_score > 60:
            signals.append(65.0)
            confidences.append(0.6)
        elif hype_score > 40:
            signals.append(55.0)
            confidences.append(0.4)
        else:
            signals.append(45.0)
            confidences.append(0.3)

    # 뉴스 볼륨 변화율
    if news_volume_change_pct is not None and abs(news_volume_change_pct) > 50:
        # 급증 자체는 방향 중립이지만 주목도 상승
        signals.append(55.0 if news_volume_change_pct > 0 else 45.0)
        confidences.append(0.3)

    if not signals:
        return 50.0, 0.0

    return float(np.clip(np.mean(signals), 0, 100)), float(np.mean(confidences))


def _classify_action(score: float) -> ActionRecommendation:
    """총합 점수를 행동 추천으로 변환한다."""
    if score >= 80:
        return ActionRecommendation.STRONG_BUY
    elif score >= 65:
        return ActionRecommendation.BUY
    elif score >= 35:
        return ActionRecommendation.HOLD
    elif score >= 20:
        return ActionRecommendation.SELL
    else:
        return ActionRecommendation.STRONG_SELL


# ---------------------------------------------------------------------------
# 앙상블 스코어링 엔진
# ---------------------------------------------------------------------------

class EnsembleScoringEngine:
    """모든 시그널을 통합하는 종합 스코어링 엔진.

    Args:
        weights: 시그널 가중치 설정. None이면 기본값 사용.
    """

    def __init__(self, weights: Optional[ScoringWeights] = None) -> None:
        self._weights = weights or ScoringWeights()

    @property
    def weights(self) -> ScoringWeights:
        """현재 가중치 설정."""
        return self._weights

    def score(
        self,
        symbol: str,
        ml_prediction: Optional[PredictionResult] = None,
        timeseries_forecast: Optional[ForecastResult] = None,
        anomaly_alerts: Optional[List[AnomalyAlert]] = None,
        technical_indicators: Optional[Dict[str, float]] = None,
        supply_demand_data: Optional[Dict[str, float]] = None,
        sentiment_data: Optional[Dict[str, float]] = None,
    ) -> EnsembleScore:
        """종목의 종합 AI 스코어를 산출한다.

        Args:
            symbol: 종목 코드.
            ml_prediction: ML 방향 예측 결과.
            timeseries_forecast: 시계열 예측 결과.
            anomaly_alerts: 이상 탐지 알림 리스트.
            technical_indicators: 기술지표 딕셔너리
                (rsi, macd_histogram, bb_pct_b, adx, ma_cross_5_20, ma_cross_20_60).
            supply_demand_data: 수급 딕셔너리
                (foreign_net, institution_net, vol_power).
            sentiment_data: 감성 딕셔너리
                (positive_prob, hype_score, news_volume_change_pct).

        Returns:
            종합 앙상블 스코어.
        """
        tech = technical_indicators or {}
        sd = supply_demand_data or {}
        sent = sentiment_data or {}

        # 각 시그널 정규화
        ml_score, ml_conf = _normalize_ml_prediction(ml_prediction)
        ts_score, ts_conf = _normalize_timeseries(timeseries_forecast)
        anom_score, anom_conf = _normalize_anomalies(anomaly_alerts)
        tech_score, tech_conf = _normalize_technical(
            rsi=tech.get("rsi"),
            macd_histogram=tech.get("macd_histogram"),
            bb_pct_b=tech.get("bb_pct_b"),
            adx=tech.get("adx"),
            ma_cross_5_20=tech.get("ma_cross_5_20"),
            ma_cross_20_60=tech.get("ma_cross_20_60"),
            stochastic_k=tech.get("stochastic_k"),
            obv_slope=tech.get("obv_slope"),
        )
        sd_score, sd_conf = _normalize_supply_demand(
            foreign_net=sd.get("foreign_net"),
            institution_net=sd.get("institution_net"),
            vol_power=sd.get("vol_power"),
        )
        sent_score, sent_conf = _normalize_sentiment(
            positive_prob=sent.get("positive_prob"),
            hype_score=sent.get("hype_score"),
            news_volume_change_pct=sent.get("news_volume_change_pct"),
        )

        # 가중 평균 계산 (시장 레짐에 따라 동적 가중치 적용)
        w = _adapt_weights_for_regime(self._weights, technical_indicators)
        components = [
            SignalComponent(
                name="ML 방향 예측",
                raw_score=ml_score,
                normalized_score=ml_score,
                weight=w.ml_prediction,
                weighted_score=ml_score * w.ml_prediction,
                confidence=ml_conf,
                description=f"Kronos 가격예측 ({ml_prediction.signal.value if ml_prediction else 'N/A'})",
            ),
            SignalComponent(
                name="시계열 추세",
                raw_score=ts_score,
                normalized_score=ts_score,
                weight=w.time_series,
                weighted_score=ts_score * w.time_series,
                confidence=ts_conf,
                description=f"Prophet/ARIMA ({timeseries_forecast.trend_direction.value if timeseries_forecast else 'N/A'})",
            ),
            SignalComponent(
                name="이벤트 탐지",
                raw_score=anom_score,
                normalized_score=anom_score,
                weight=w.anomaly_events,
                weighted_score=anom_score * w.anomaly_events,
                confidence=anom_conf,
                description=f"{len(anomaly_alerts or [])}건 이벤트 감지",
            ),
            SignalComponent(
                name="기술지표",
                raw_score=tech_score,
                normalized_score=tech_score,
                weight=w.technical,
                weighted_score=tech_score * w.technical,
                confidence=tech_conf,
                description=f"RSI={tech.get('rsi', 'N/A')}",
            ),
            SignalComponent(
                name="수급",
                raw_score=sd_score,
                normalized_score=sd_score,
                weight=w.supply_demand,
                weighted_score=sd_score * w.supply_demand,
                confidence=sd_conf,
                description=f"외인={sd.get('foreign_net', 'N/A')}, 기관={sd.get('institution_net', 'N/A')}",
            ),
            SignalComponent(
                name="감성 분석",
                raw_score=sent_score,
                normalized_score=sent_score,
                weight=w.sentiment,
                weighted_score=sent_score * w.sentiment,
                confidence=sent_conf,
                description=f"FinBERT={sent.get('positive_prob', 'N/A')}",
            ),
        ]

        total_score = sum(c.weighted_score for c in components)

        # 신뢰도 가중 평균 (데이터가 있는 시그널만)
        conf_weights = [(c.confidence, c.weight) for c in components if c.confidence > 0 and c.weight > 0]
        total_w = sum(w for _, w in conf_weights)
        if conf_weights and total_w > 0:
            total_confidence = sum(c * w for c, w in conf_weights) / total_w
        else:
            total_confidence = 0.0

        # 리스크 플래그
        risk_flags = self._check_risk_flags(
            total_score, components, anomaly_alerts, tech, sent
        )

        score = EnsembleScore(
            symbol=symbol,
            total_score=float(np.clip(total_score, 0, 100)),
            action=_classify_action(total_score),
            confidence=float(np.clip(total_confidence, 0, 1)),
            components=components,
            ml_score=ml_score,
            timeseries_score=ts_score,
            anomaly_score=anom_score,
            technical_score=tech_score,
            supply_demand_score=sd_score,
            sentiment_score=sent_score,
            risk_flags=risk_flags,
        )

        logger.info(
            "[%s] Ensemble score: %.1f (%s) confidence: %.2f | "
            "ML=%.0f TS=%.0f Anom=%.0f Tech=%.0f SD=%.0f Sent=%.0f",
            symbol, total_score, score.action.value, total_confidence,
            ml_score, ts_score, anom_score, tech_score, sd_score, sent_score,
        )

        return score

    def score_batch(
        self,
        symbol_inputs: Dict[str, Dict],
    ) -> List[EnsembleScore]:
        """여러 종목을 일괄 스코어링한다.

        Args:
            symbol_inputs: {symbol: {ml_prediction, timeseries_forecast, ...}} 딕셔너리.
                각 value는 score() 메서드의 kwargs와 동일한 키.

        Returns:
            스코어 리스트 (total_score 내림차순).
        """
        results: List[EnsembleScore] = []
        for symbol, inputs in symbol_inputs.items():
            try:
                result = self.score(symbol=symbol, **inputs)
                results.append(result)
            except Exception as exc:
                logger.warning("Scoring failed for %s: %s", symbol, exc)

        results.sort(key=lambda s: s.total_score, reverse=True)
        return results

    def _check_risk_flags(
        self,
        total_score: float,
        components: List[SignalComponent],
        anomaly_alerts: Optional[List[AnomalyAlert]],
        tech: Dict[str, float],
        sent: Dict[str, float],
    ) -> List[str]:
        """리스크 플래그를 검사한다."""
        flags: List[str] = []

        # 시그널 불일치 경고 (실제 데이터 기반 시그널만 대상: confidence > 0.5)
        scores = [c.normalized_score for c in components if c.confidence > 0.5]
        if len(scores) >= 3 and (max(scores) - min(scores)) > 70:
            flags.append("SIGNAL_DIVERGENCE: 시그널 간 큰 불일치 감지")

        # RSI 과열 경고
        rsi = tech.get("rsi")
        if rsi is not None:
            if rsi > 80:
                flags.append("RSI_OVERBOUGHT: RSI 과매수 영역 (>80)")
            elif rsi < 20:
                flags.append("RSI_OVERSOLD: RSI 과매도 영역 (<20)")

        # Hype 과열 경고
        hype = sent.get("hype_score")
        if hype is not None and hype > 80:
            flags.append("HYPE_EXTREME: Hype Score 극단적 과열 (>80)")

        # 악재 키워드 감지
        if anomaly_alerts:
            bearish_events = [
                a for a in anomaly_alerts
                if a.event_sentiment == EventSentiment.BEARISH and a.severity > 0.7
            ]
            if bearish_events:
                flags.append(
                    f"BEARISH_EVENT: {len(bearish_events)}건 고위험 악재 감지"
                )

        # 낮은 신뢰도 경고
        active_components = [c for c in components if c.confidence > 0.1]
        if len(active_components) < 3:
            flags.append("LOW_DATA: 활성 시그널 부족 (데이터 수집 필요)")

        return flags
