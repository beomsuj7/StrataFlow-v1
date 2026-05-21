"""주가 예측 모듈 통합 테스트.

ML 방향 예측, 뉴스 이상 탐지, 시계열 예측, 앙상블 스코어링 테스트.
"""

import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from shared.analysis.ml_stock_predictor import (
    StockDirectionPredictor,
    PredictionResult,
    PredictionSignal,
    engineer_features,
    create_labels,
    FEATURE_COLUMNS,
)
from shared.analysis.news_anomaly_detector import (
    NewsAnomalyDetector,
    NewsVolumeDetector,
    SentimentShiftDetector,
    KeywordEventDetector,
    CommunitySurgeDetector,
    AnomalyAlert,
    AnomalyType,
    EventSentiment,
    NewsRecord,
)
from shared.analysis.ensemble_scoring import (
    EnsembleScoringEngine,
    EnsembleScore,
    ScoringWeights,
    ActionRecommendation,
)


# ============================================================
# Fixtures
# ============================================================


def _make_ohlcv(days: int = 200) -> pd.DataFrame:
    """테스트용 OHLCV 데이터 생성."""
    np.random.seed(42)
    dates = pd.bdate_range(end=datetime(2026, 3, 17), periods=days)
    base_price = 50000.0
    returns = np.random.normal(0.001, 0.02, days)
    close = base_price * np.cumprod(1 + returns)
    high = close * (1 + np.abs(np.random.normal(0, 0.01, days)))
    low = close * (1 - np.abs(np.random.normal(0, 0.01, days)))
    open_ = (high + low) / 2
    volume = np.random.randint(100000, 1000000, days).astype(float)
    return pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"),
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": volume,
    })


# ============================================================
# ML Stock Predictor Tests
# ============================================================


class TestEngineerFeatures:
    """Feature 엔지니어링 테스트."""

    def test_basic_feature_generation(self) -> None:
        """OHLCV만으로 Feature가 정상 생성되는지 확인."""
        ohlcv = _make_ohlcv(200)
        features = engineer_features(ohlcv)

        assert not features.empty
        assert "rsi_14" in features.columns
        assert "macd_line" in features.columns
        assert "bb_width" in features.columns
        assert "adx" in features.columns
        assert "obv" in features.columns
        assert "volatility_20d" in features.columns

    def test_feature_with_supply_demand(self) -> None:
        """수급 데이터 포함 시 Feature 정상 병합."""
        ohlcv = _make_ohlcv(100)
        sd = pd.DataFrame({
            "date": ohlcv["date"],
            "foreign_net": np.random.uniform(-10000, 10000, 100),
            "institution_net": np.random.uniform(-10000, 10000, 100),
            "vol_power": np.random.uniform(80, 130, 100),
        })
        features = engineer_features(ohlcv, supply_demand=sd)

        assert "foreign_net" in features.columns
        assert "institution_net" in features.columns
        assert "vol_power" in features.columns
        assert features["foreign_net"].notna().all()

    def test_feature_with_sentiment(self) -> None:
        """감성 데이터 포함 시 Feature 정상 병합."""
        ohlcv = _make_ohlcv(100)
        sent = pd.DataFrame({
            "date": ohlcv["date"],
            "positive_prob": np.random.uniform(0.3, 0.9, 100),
            "news_volume_24h": np.random.randint(0, 50, 100),
            "news_volume_change_pct": np.random.uniform(-50, 200, 100),
            "hype_score": np.random.uniform(20, 80, 100),
        })
        features = engineer_features(ohlcv, sentiment=sent)

        assert "positive_prob" in features.columns
        assert "hype_score" in features.columns

    def test_no_nan_in_output(self) -> None:
        """결과에 NaN이 없어야 한다."""
        ohlcv = _make_ohlcv(200)
        features = engineer_features(ohlcv)
        assert features.isna().sum().sum() == 0


class TestCreateLabels:
    """레이블 생성 테스트."""

    def test_label_values(self) -> None:
        """레이블이 0, 1, 2 중 하나여야 한다."""
        prices = pd.Series([100, 102, 99, 105, 98, 101, 103])
        labels = create_labels(prices, threshold_pct=1.0)
        assert set(labels.dropna().unique()).issubset({0, 1, 2})

    def test_buy_label_for_increase(self) -> None:
        """큰 상승 시 BUY(2) 레이블."""
        prices = pd.Series([100.0, 110.0])  # +10%
        labels = create_labels(prices, threshold_pct=0.5, horizon=1)
        assert labels.iloc[0] == 2  # BUY


class TestStockDirectionPredictor:
    """ML 예측 모델 테스트."""

    def test_train_and_predict(self) -> None:
        """학습 후 예측이 정상 작동."""
        ohlcv = _make_ohlcv(250)
        features = engineer_features(ohlcv)
        labels = create_labels(ohlcv["close"])

        predictor = StockDirectionPredictor(use_lightgbm=False)
        metrics = predictor.train(features, labels)

        assert predictor.is_trained
        assert 0.0 <= metrics.accuracy <= 1.0
        assert len(metrics.cv_scores) == 5
        assert len(metrics.best_features) > 0

    def test_predict_returns_result(self) -> None:
        """예측 결과가 PredictionResult 타입."""
        ohlcv = _make_ohlcv(250)
        features = engineer_features(ohlcv)
        labels = create_labels(ohlcv["close"])

        predictor = StockDirectionPredictor(use_lightgbm=False)
        predictor.train(features, labels)

        result = predictor.predict(features, symbol="005930")
        assert isinstance(result, PredictionResult)
        assert result.signal in (PredictionSignal.BUY, PredictionSignal.SELL, PredictionSignal.HOLD)
        assert 0.0 <= result.confidence <= 1.0
        assert "BUY" in result.probabilities
        assert "SELL" in result.probabilities
        assert "HOLD" in result.probabilities

    def test_untrained_returns_hold(self) -> None:
        """학습 전 예측은 HOLD 반환."""
        predictor = StockDirectionPredictor(use_lightgbm=False)
        ohlcv = _make_ohlcv(100)
        features = engineer_features(ohlcv)

        result = predictor.predict(features, symbol="005930")
        assert result.signal == PredictionSignal.HOLD
        assert result.confidence == 0.0

    def test_insufficient_data_raises(self) -> None:
        """데이터 부족 시 ValueError."""
        ohlcv = _make_ohlcv(30)
        features = engineer_features(ohlcv)
        labels = create_labels(ohlcv["close"])

        predictor = StockDirectionPredictor(use_lightgbm=False)
        with pytest.raises(ValueError, match="학습 데이터 부족"):
            predictor.train(features, labels)

    def test_batch_predict(self) -> None:
        """일괄 예측."""
        ohlcv = _make_ohlcv(250)
        features = engineer_features(ohlcv)
        labels = create_labels(ohlcv["close"])

        predictor = StockDirectionPredictor(use_lightgbm=False)
        predictor.train(features, labels)

        results = predictor.predict_batch({
            "005930": features,
            "000660": features,
        })
        assert len(results) == 2
        # 결과가 confidence 내림차순
        assert results[0].confidence >= results[1].confidence


# ============================================================
# News Anomaly Detector Tests
# ============================================================


class TestNewsVolumeDetector:
    """뉴스 볼륨 이상 탐지 테스트."""

    def test_spike_detected(self) -> None:
        """스파이크 감지."""
        detector = NewsVolumeDetector(spike_threshold=3.0)
        counts = {
            "2026-03-10": 5, "2026-03-11": 4, "2026-03-12": 6,
            "2026-03-13": 5, "2026-03-14": 3, "2026-03-15": 4,
            "2026-03-17": 25,  # 스파이크
        }
        alert = detector.detect("005930", counts)
        assert alert is not None
        assert alert.anomaly_type == AnomalyType.VOLUME_SPIKE
        assert alert.severity > 0.0

    def test_no_spike(self) -> None:
        """정상 범위는 None 반환."""
        detector = NewsVolumeDetector(spike_threshold=3.0)
        counts = {
            "2026-03-10": 5, "2026-03-11": 4, "2026-03-12": 6,
            "2026-03-13": 5, "2026-03-14": 5,
        }
        alert = detector.detect("005930", counts)
        assert alert is None


class TestSentimentShiftDetector:
    """감성 급변 감지 테스트."""

    def test_bullish_shift(self) -> None:
        """긍정 급변 감지."""
        detector = SentimentShiftDetector(shift_threshold=0.2)
        sentiments = [
            ("2026-03-10", 0.4), ("2026-03-11", 0.42),
            ("2026-03-12", 0.38), ("2026-03-13", 0.85),
        ]
        alert = detector.detect("005930", sentiments)
        assert alert is not None
        assert alert.event_sentiment == EventSentiment.BULLISH

    def test_bearish_shift(self) -> None:
        """부정 급변 감지."""
        detector = SentimentShiftDetector(shift_threshold=0.2)
        sentiments = [
            ("2026-03-10", 0.7), ("2026-03-11", 0.72),
            ("2026-03-12", 0.68), ("2026-03-13", 0.2),
        ]
        alert = detector.detect("005930", sentiments)
        assert alert is not None
        assert alert.event_sentiment == EventSentiment.BEARISH

    def test_stable_sentiment(self) -> None:
        """안정적 감성은 None."""
        detector = SentimentShiftDetector(shift_threshold=0.25)
        sentiments = [
            ("2026-03-10", 0.5), ("2026-03-11", 0.52),
            ("2026-03-12", 0.48), ("2026-03-13", 0.51),
        ]
        alert = detector.detect("005930", sentiments)
        assert alert is None


class TestKeywordEventDetector:
    """키워드 이벤트 감지 테스트."""

    def test_bullish_keyword(self) -> None:
        """호재 키워드 감지."""
        detector = KeywordEventDetector()
        records = [
            NewsRecord(symbol="005930", title="삼성전자 자사주 매입 결정"),
            NewsRecord(symbol="005930", title="실적 서프라이즈 기대"),
        ]
        alerts = detector.detect("005930", records)
        bullish = [a for a in alerts if a.event_sentiment == EventSentiment.BULLISH]
        assert len(bullish) > 0

    def test_bearish_keyword(self) -> None:
        """악재 키워드 감지."""
        detector = KeywordEventDetector()
        records = [
            NewsRecord(symbol="005930", title="회사 대표이사 구속, 주가 급락"),
        ]
        alerts = detector.detect("005930", records)
        bearish = [a for a in alerts if a.event_sentiment == EventSentiment.BEARISH]
        assert len(bearish) > 0

    def test_no_keywords(self) -> None:
        """일반 뉴스는 빈 리스트."""
        detector = KeywordEventDetector()
        records = [
            NewsRecord(symbol="005930", title="오늘의 날씨 맑음"),
        ]
        alerts = detector.detect("005930", records)
        assert len(alerts) == 0


class TestCommunitySurgeDetector:
    """커뮤니티 반응 급증 테스트."""

    def test_surge_detected(self) -> None:
        """급증 감지."""
        detector = CommunitySurgeDetector(z_threshold=2.0, min_hourly_posts=3)
        counts = {
            "09:00": 5, "10:00": 4, "11:00": 6,
            "12:00": 5, "13:00": 4, "14:00": 3, "15:00": 35,
        }
        alert = detector.detect("005930", counts)
        assert alert is not None
        assert alert.anomaly_type == AnomalyType.COMMUNITY_SURGE

    def test_normal_activity(self) -> None:
        """정상 활동은 None."""
        detector = CommunitySurgeDetector(z_threshold=2.5)
        counts = {
            "09:00": 5, "10:00": 6, "11:00": 5,
            "12:00": 4, "13:00": 5, "14:00": 6, "15:00": 7,
        }
        alert = detector.detect("005930", counts)
        assert alert is None


class TestNewsAnomalyDetectorIntegration:
    """통합 이상 탐지기 테스트."""

    def test_detect_all(self) -> None:
        """전체 탐지기 통합 실행."""
        detector = NewsAnomalyDetector(
            volume_spike_threshold=3.0,
            sentiment_shift_threshold=0.2,
            use_isolation_forest=False,
        )
        alerts = detector.detect_all(
            symbol="005930",
            daily_news_counts={
                "2026-03-10": 5, "2026-03-11": 4, "2026-03-12": 6,
                "2026-03-13": 5, "2026-03-17": 30,
            },
            daily_sentiment=[
                ("2026-03-10", 0.4), ("2026-03-11", 0.42),
                ("2026-03-12", 0.38), ("2026-03-13", 0.85),
            ],
            news_records=[
                NewsRecord(symbol="005930", title="자사주 매입 결정"),
            ],
        )
        # 볼륨 + 감성 + 키워드 3가지 이상 감지
        assert len(alerts) >= 2
        # severity 내림차순
        for i in range(len(alerts) - 1):
            assert alerts[i].severity >= alerts[i + 1].severity


# ============================================================
# Ensemble Scoring Tests
# ============================================================


class TestScoringWeights:
    """가중치 설정 테스트."""

    def test_default_weights_sum_to_one(self) -> None:
        """기본 가중치 합이 1.0."""
        w = ScoringWeights()
        total = (
            w.ml_prediction + w.time_series + w.anomaly_events
            + w.technical + w.supply_demand + w.sentiment
        )
        assert abs(total - 1.0) < 0.01

    def test_auto_normalization(self) -> None:
        """비정규 가중치가 자동 정규화."""
        w = ScoringWeights(
            ml_prediction=2, time_series=1, anomaly_events=1,
            technical=2, supply_demand=1, sentiment=1,
        )
        total = (
            w.ml_prediction + w.time_series + w.anomaly_events
            + w.technical + w.supply_demand + w.sentiment
        )
        assert abs(total - 1.0) < 0.01


class TestEnsembleScoringEngine:
    """종합 스코어링 엔진 테스트."""

    def test_neutral_score_with_no_data(self) -> None:
        """데이터 없이 중립 점수(~50)."""
        engine = EnsembleScoringEngine()
        score = engine.score(symbol="005930")
        assert 40 <= score.total_score <= 60
        assert score.action == ActionRecommendation.HOLD

    def test_bullish_signals(self) -> None:
        """전체 매수 시그널이면 높은 점수."""
        engine = EnsembleScoringEngine()

        ml_result = PredictionResult(
            symbol="005930",
            signal=PredictionSignal.BUY,
            confidence=0.85,
            probabilities={"BUY": 0.8, "SELL": 0.05, "HOLD": 0.15},
            feature_importance={},
        )

        score = engine.score(
            symbol="005930",
            ml_prediction=ml_result,
            technical_indicators={
                "rsi": 35.0,
                "macd_histogram": 2.0,
                "bb_pct_b": 0.15,
                "ma_cross_5_20": 1,
                "ma_cross_20_60": 1,
            },
            supply_demand_data={
                "foreign_net": 50000.0,
                "institution_net": 30000.0,
                "vol_power": 125.0,
            },
            sentiment_data={
                "positive_prob": 0.85,
                "hype_score": 65.0,
            },
        )
        assert score.total_score > 60
        assert score.is_bullish

    def test_bearish_signals(self) -> None:
        """전체 매도 시그널이면 낮은 점수."""
        engine = EnsembleScoringEngine()

        ml_result = PredictionResult(
            symbol="005930",
            signal=PredictionSignal.SELL,
            confidence=0.85,
            probabilities={"BUY": 0.05, "SELL": 0.8, "HOLD": 0.15},
            feature_importance={},
        )

        score = engine.score(
            symbol="005930",
            ml_prediction=ml_result,
            technical_indicators={
                "rsi": 78.0,
                "macd_histogram": -2.0,
                "bb_pct_b": 0.95,
                "ma_cross_5_20": 0,
                "ma_cross_20_60": 0,
            },
            supply_demand_data={
                "foreign_net": -50000.0,
                "institution_net": -30000.0,
                "vol_power": 75.0,
            },
            sentiment_data={
                "positive_prob": 0.15,
                "hype_score": 25.0,
            },
        )
        assert score.total_score < 40
        assert score.is_bearish

    def test_risk_flags_generated(self) -> None:
        """리스크 플래그가 생성되는지 확인."""
        engine = EnsembleScoringEngine()
        score = engine.score(
            symbol="005930",
            technical_indicators={"rsi": 85.0},
            sentiment_data={"hype_score": 90.0},
        )
        flag_texts = " ".join(score.risk_flags)
        assert "RSI_OVERBOUGHT" in flag_texts or "HYPE_EXTREME" in flag_texts

    def test_batch_scoring(self) -> None:
        """일괄 스코어링 (내림차순 정렬)."""
        engine = EnsembleScoringEngine()

        ml_buy = PredictionResult(
            symbol="A", signal=PredictionSignal.BUY,
            confidence=0.8,
            probabilities={"BUY": 0.8, "SELL": 0.05, "HOLD": 0.15},
            feature_importance={},
        )
        ml_sell = PredictionResult(
            symbol="B", signal=PredictionSignal.SELL,
            confidence=0.8,
            probabilities={"BUY": 0.05, "SELL": 0.8, "HOLD": 0.15},
            feature_importance={},
        )

        results = engine.score_batch({
            "A": {"ml_prediction": ml_buy},
            "B": {"ml_prediction": ml_sell},
        })

        assert len(results) == 2
        assert results[0].total_score >= results[1].total_score

    def test_component_breakdown(self) -> None:
        """구성 요소 상세정보 확인."""
        engine = EnsembleScoringEngine()
        score = engine.score(
            symbol="005930",
            technical_indicators={"rsi": 50.0},
        )
        assert len(score.components) == 6
        for comp in score.components:
            assert 0 <= comp.normalized_score <= 100
            assert 0 <= comp.weight <= 1
