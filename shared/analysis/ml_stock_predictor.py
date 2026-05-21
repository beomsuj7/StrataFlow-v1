"""LightGBM 앙상블 주가 방향 예측 모듈.

기술지표 + 수급 + 감성 Feature를 결합한 LightGBM/XGBoost 앙상블로
다음 거래일 주가 방향(상승/하락/보합)을 예측한다.

Features:
    - 기술지표: RSI, MACD, Bollinger Bands, 이격도, ADX, OBV
    - 수급: 외인/기관 순매수량, 체결강도
    - 감성: FinBERT positive_prob, 뉴스볼륨 변화율, Hype Score
    - 파생: 변화율, 모멘텀, 변동성, 추세 강도
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from shared.core.logger import get_logger

logger = get_logger(__name__)

try:
    from lightgbm import LGBMClassifier
    LIGHTGBM_AVAILABLE = True
except ImportError:
    LGBMClassifier = None  # type: ignore[assignment, misc]
    LIGHTGBM_AVAILABLE = False
    logger.debug("lightgbm not installed. LightGBM features disabled.")

try:
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import accuracy_score, classification_report
    SKLEARN_AVAILABLE = True
except ImportError:
    GradientBoostingClassifier = None  # type: ignore[assignment, misc]
    TimeSeriesSplit = None  # type: ignore[assignment, misc]
    StandardScaler = None  # type: ignore[assignment, misc]
    SKLEARN_AVAILABLE = False
    logger.debug("scikit-learn not installed. ML features disabled.")


class PredictionSignal(str, Enum):
    """예측 시그널."""

    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class PredictionResult:
    """단일 종목 예측 결과."""

    symbol: str
    signal: PredictionSignal
    confidence: float                   # 0.0 ~ 1.0
    probabilities: Dict[str, float]     # {BUY: p, SELL: p, HOLD: p}
    feature_importance: Dict[str, float]
    predicted_at: datetime = field(default_factory=datetime.now)


@dataclass
class ModelMetrics:
    """모델 학습 평가 지표."""

    accuracy: float
    classification_report: str
    cv_scores: List[float]
    best_features: List[Tuple[str, float]]  # (feature_name, importance)


# ---------------------------------------------------------------------------
# Feature 엔지니어링
# ---------------------------------------------------------------------------

FEATURE_COLUMNS = [
    # 기술지표
    "rsi_14", "macd_line", "macd_signal", "macd_histogram",
    "bb_upper", "bb_middle", "bb_lower", "bb_width", "bb_pct_b",
    "adx", "obv",
    # 가격 관련
    "price_change_1d", "price_change_5d", "price_change_20d",
    "volatility_10d", "volatility_20d",
    "disparity_5", "disparity_20", "disparity_60",
    # 이동평균
    "sma_5", "sma_20", "sma_60", "sma_120",
    "price_vs_sma20", "price_vs_sma60",
    "ma_cross_5_20", "ma_cross_20_60",
    # 거래량
    "volume_change_1d", "volume_ratio_20d",
    # 수급
    "foreign_net", "institution_net", "vol_power",
    # 감성
    "positive_prob", "news_volume_24h", "news_volume_change_pct",
    "hype_score",
    # 파생
    "rsi_momentum", "macd_momentum",
    "bb_squeeze", "trend_strength",
]


def engineer_features(
    ohlcv: pd.DataFrame,
    supply_demand: Optional[pd.DataFrame] = None,
    sentiment: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """OHLCV + 수급 + 감성 데이터로 Feature 행렬을 생성한다.

    Args:
        ohlcv: 컬럼 [date, open, high, low, close, volume] 필수.
        supply_demand: 컬럼 [date, foreign_net, institution_net, vol_power].
        sentiment: 컬럼 [date, positive_prob, news_volume_24h,
                   news_volume_change_pct, hype_score].

    Returns:
        Feature DataFrame (NaN 제거 완료).
    """
    df = ohlcv.copy()
    close = df["close"].astype(float)
    volume = df["volume"].astype(float)

    # --- 이동평균 ---
    for w in (5, 20, 60, 120):
        df[f"sma_{w}"] = close.rolling(w).mean()

    df["price_vs_sma20"] = (close - df["sma_20"]) / df["sma_20"]
    df["price_vs_sma60"] = (close - df["sma_60"]) / df["sma_60"]

    # 이동평균 크로스
    df["ma_cross_5_20"] = (df["sma_5"] > df["sma_20"]).astype(int)
    df["ma_cross_20_60"] = (df["sma_20"] > df["sma_60"]).astype(int)

    # --- 이격도 ---
    for w in (5, 20, 60):
        df[f"disparity_{w}"] = close / close.rolling(w).mean() * 100

    # --- 변화율 ---
    for w in (1, 5, 20):
        df[f"price_change_{w}d"] = close.pct_change(w)

    df["volume_change_1d"] = volume.pct_change()
    df["volume_ratio_20d"] = volume / volume.rolling(20).mean()

    # --- RSI (14) ---
    delta = close.diff()
    gain = delta.where(delta > 0, 0.0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi_14"] = 100 - (100 / (1 + rs))

    # --- MACD ---
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df["macd_line"] = ema12 - ema26
    df["macd_signal"] = df["macd_line"].ewm(span=9, adjust=False).mean()
    df["macd_histogram"] = df["macd_line"] - df["macd_signal"]

    # --- Bollinger Bands ---
    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    df["bb_upper"] = sma20 + (std20 * 2)
    df["bb_middle"] = sma20
    df["bb_lower"] = sma20 - (std20 * 2)
    df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / df["bb_middle"]
    df["bb_pct_b"] = (close - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"])

    # BB squeeze
    df["bb_squeeze"] = (df["bb_width"] < df["bb_width"].rolling(20).mean()).astype(int)

    # --- ADX (14) ---
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    plus_dm = high.diff()
    minus_dm = -low.diff()
    plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
    minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs(),
    ], axis=1).max(axis=1)
    atr14 = tr.rolling(14).mean()
    plus_di = 100 * (plus_dm.rolling(14).mean() / atr14)
    minus_di = 100 * (minus_dm.rolling(14).mean() / atr14)
    dx = (plus_di - minus_di).abs() / (plus_di + minus_di) * 100
    df["adx"] = dx.rolling(14).mean()

    # --- OBV ---
    obv = (np.sign(close.diff()) * volume).fillna(0).cumsum()
    df["obv"] = obv

    # --- 변동성 ---
    df["volatility_10d"] = close.pct_change().rolling(10).std()
    df["volatility_20d"] = close.pct_change().rolling(20).std()

    # --- 추세 강도 ---
    df["trend_strength"] = (df["adx"] / 100) * df["ma_cross_5_20"]

    # --- 모멘텀 ---
    df["rsi_momentum"] = df["rsi_14"].diff()
    df["macd_momentum"] = df["macd_histogram"].diff()

    # --- 수급 데이터 병합 ---
    if supply_demand is not None and not supply_demand.empty:
        sd = supply_demand[["date", "foreign_net", "institution_net", "vol_power"]].copy()
        df = df.merge(sd, on="date", how="left")
    else:
        df["foreign_net"] = 0.0
        df["institution_net"] = 0.0
        df["vol_power"] = 100.0

    # --- 감성 데이터 병합 ---
    if sentiment is not None and not sentiment.empty:
        sent = sentiment[
            ["date", "positive_prob", "news_volume_24h", "news_volume_change_pct", "hype_score"]
        ].copy()
        df = df.merge(sent, on="date", how="left")
    else:
        df["positive_prob"] = 0.5
        df["news_volume_24h"] = 0
        df["news_volume_change_pct"] = 0.0
        df["hype_score"] = 50.0

    # 결측치 처리
    df = df.ffill().bfill().fillna(0)

    return df


def create_labels(
    close_prices: pd.Series,
    threshold_pct: float = 0.5,
    horizon: int = 1,
) -> pd.Series:
    """다음 n 거래일 수익률 기반 레이블 생성.

    Args:
        close_prices: 종가 시리즈.
        threshold_pct: 상승/하락 판단 임계값(%).
        horizon: 예측 기간(거래일).

    Returns:
        레이블 시리즈 (0=SELL, 1=HOLD, 2=BUY).
    """
    future_return = close_prices.pct_change(horizon).shift(-horizon) * 100
    labels = pd.Series(1, index=close_prices.index, dtype=int)  # default HOLD
    labels[future_return >= threshold_pct] = 2   # BUY
    labels[future_return <= -threshold_pct] = 0  # SELL
    return labels


# ---------------------------------------------------------------------------
# 예측 모델
# ---------------------------------------------------------------------------

class StockDirectionPredictor:
    """LightGBM + GradientBoosting 앙상블 주가 방향 예측 모델.

    Args:
        use_lightgbm: LightGBM 사용 여부 (미설치 시 자동 비활성화).
        n_splits: TimeSeriesSplit fold 수.
    """

    def __init__(
        self,
        use_lightgbm: bool = True,
        n_splits: int = 5,
    ) -> None:
        if not SKLEARN_AVAILABLE:
            raise ImportError(
                "scikit-learn is required. Install: pip install scikit-learn"
            )

        self._scaler = StandardScaler()
        self._is_trained = False
        self._n_splits = n_splits
        self._feature_names: List[str] = []
        self._metrics: Optional[ModelMetrics] = None

        # LightGBM (primary)
        self._use_lgbm = use_lightgbm and LIGHTGBM_AVAILABLE
        if self._use_lgbm:
            self._lgbm = LGBMClassifier(
                n_estimators=300,
                max_depth=7,
                learning_rate=0.05,
                num_leaves=31,
                subsample=0.8,
                colsample_bytree=0.8,
                min_child_samples=20,
                reg_alpha=0.1,
                reg_lambda=0.1,
                random_state=42,
                n_jobs=-1,
                verbose=-1,
            )
        else:
            self._lgbm = None
            if use_lightgbm:
                logger.info("LightGBM not available. Using GradientBoosting only.")

        # GradientBoosting (secondary / fallback)
        self._gb = GradientBoostingClassifier(
            n_estimators=200,
            max_depth=5,
            learning_rate=0.05,
            subsample=0.8,
            random_state=42,
        )

    @property
    def is_trained(self) -> bool:
        """모델 학습 완료 여부."""
        return self._is_trained

    @property
    def metrics(self) -> Optional[ModelMetrics]:
        """마지막 학습 평가 지표."""
        return self._metrics

    def train(
        self,
        features: pd.DataFrame,
        labels: pd.Series,
    ) -> ModelMetrics:
        """모델을 학습하고 TimeSeriesSplit CV로 평가한다.

        Args:
            features: Feature DataFrame (engineer_features 결과).
            labels: 레이블 시리즈 (create_labels 결과).

        Returns:
            학습 평가 지표.
        """
        # 유효한 feature 컬럼만 선택
        available = [c for c in FEATURE_COLUMNS if c in features.columns]
        X = features[available].copy()
        y = labels.loc[X.index].copy()

        # NaN 행 제거
        valid_mask = X.notna().all(axis=1) & y.notna()
        X = X[valid_mask]
        y = y[valid_mask]

        if len(X) < 100:
            raise ValueError(
                f"학습 데이터 부족: {len(X)}행 (최소 100행 필요)"
            )

        self._feature_names = list(X.columns)

        # 정규화
        X_scaled = self._scaler.fit_transform(X)

        # TimeSeriesSplit CV
        tscv = TimeSeriesSplit(n_splits=self._n_splits)
        cv_scores: List[float] = []

        for train_idx, val_idx in tscv.split(X_scaled):
            X_train, X_val = X_scaled[train_idx], X_scaled[val_idx]
            y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]

            if self._lgbm is not None:
                self._lgbm.fit(X_train, y_train)
            self._gb.fit(X_train, y_train)

            # 앙상블 예측
            preds = self._ensemble_predict(X_val)
            cv_scores.append(accuracy_score(y_val, preds))

        # 전체 데이터로 최종 학습
        if self._lgbm is not None:
            self._lgbm.fit(X_scaled, y)
        self._gb.fit(X_scaled, y)
        self._is_trained = True

        # 최종 평가
        final_preds = self._ensemble_predict(X_scaled)
        report = classification_report(
            y, final_preds, target_names=["SELL", "HOLD", "BUY"]
        )

        # Feature importance
        importance = self._get_feature_importance()
        sorted_importance = sorted(importance.items(), key=lambda x: x[1], reverse=True)

        self._metrics = ModelMetrics(
            accuracy=float(np.mean(cv_scores)),
            classification_report=report,
            cv_scores=cv_scores,
            best_features=sorted_importance[:15],
        )

        logger.info(
            "Model trained. CV accuracy: %.3f (folds: %s)",
            self._metrics.accuracy,
            [f"{s:.3f}" for s in cv_scores],
        )

        return self._metrics

    def predict(
        self,
        features: pd.DataFrame,
        symbol: str = "",
    ) -> PredictionResult:
        """단일 종목 방향을 예측한다.

        Args:
            features: Feature DataFrame (최신 행을 사용).
            symbol: 종목 코드.

        Returns:
            예측 결과.
        """
        if not self._is_trained:
            return PredictionResult(
                symbol=symbol,
                signal=PredictionSignal.HOLD,
                confidence=0.0,
                probabilities={"BUY": 0.33, "SELL": 0.33, "HOLD": 0.34},
                feature_importance={},
            )

        available = [c for c in self._feature_names if c in features.columns]
        X = features[available].iloc[[-1]].fillna(0)
        X_scaled = self._scaler.transform(X)

        proba = self._ensemble_predict_proba(X_scaled)
        pred_idx = int(np.argmax(proba))
        confidence = float(np.max(proba))

        signal_map = {0: PredictionSignal.SELL, 1: PredictionSignal.HOLD, 2: PredictionSignal.BUY}

        return PredictionResult(
            symbol=symbol,
            signal=signal_map[pred_idx],
            confidence=confidence,
            probabilities={
                "SELL": float(proba[0, 0]),
                "HOLD": float(proba[0, 1]),
                "BUY": float(proba[0, 2]),
            },
            feature_importance=dict(self._get_feature_importance()),
        )

    def predict_batch(
        self,
        symbol_features: Dict[str, pd.DataFrame],
    ) -> List[PredictionResult]:
        """여러 종목을 일괄 예측한다.

        Args:
            symbol_features: {symbol: features_df} 딕셔너리.

        Returns:
            예측 결과 리스트 (confidence 내림차순).
        """
        results: List[PredictionResult] = []
        for symbol, features in symbol_features.items():
            try:
                result = self.predict(features, symbol)
                results.append(result)
            except Exception as exc:
                logger.warning("Prediction failed for %s: %s", symbol, exc)

        results.sort(key=lambda r: r.confidence, reverse=True)
        return results

    # --- 내부 메서드 ---

    def _ensemble_predict(self, X: np.ndarray) -> np.ndarray:
        """앙상블 예측 (hard voting)."""
        proba = self._ensemble_predict_proba(X)
        return np.argmax(proba, axis=1)

    def _ensemble_predict_proba(self, X: np.ndarray) -> np.ndarray:
        """앙상블 확률 예측."""
        gb_proba = self._gb.predict_proba(X)

        if self._lgbm is not None:
            lgbm_proba = self._lgbm.predict_proba(X)
            # LightGBM 60%, GradientBoosting 40% 가중 평균
            return lgbm_proba * 0.6 + gb_proba * 0.4

        return gb_proba

    def _get_feature_importance(self) -> Dict[str, float]:
        """Feature importance 조회."""
        if not self._is_trained or not self._feature_names:
            return {}

        if self._lgbm is not None:
            importance = self._lgbm.feature_importances_
        else:
            importance = self._gb.feature_importances_

        return {
            name: float(imp)
            for name, imp in zip(self._feature_names, importance)
        }
