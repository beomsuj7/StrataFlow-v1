"""주가 예측 Application Service.

ML 앙상블, 시계열 예측, 뉴스 이상 탐지, 종합 스코어링을
오케스트레이션하는 서비스 계층.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from sqlalchemy import text as sa_text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.logger import get_logger
from shared.core.timezone import KST
from shared.analysis.ensemble_scoring import (
    ActionRecommendation,
    EnsembleScore,
    EnsembleScoringEngine,
    ScoringWeights,
)
from shared.analysis.ml_stock_predictor import (
    PredictionResult,
    StockDirectionPredictor,
    engineer_features,
    create_labels,
)
from shared.analysis.news_anomaly_detector import (
    AnomalyAlert,
    NewsAnomalyDetector,
    NewsRecord,
)
from shared.analysis.time_series_predictor import (
    ForecastResult,
    TimeSeriesPredictor,
)

logger = get_logger(__name__)


class StockPredictionService:
    """주가 예측 통합 서비스.

    Args:
        session: 비동기 DB 세션.
        weights: 앙상블 가중치 (None이면 기본값).
    """

    def __init__(
        self,
        session: AsyncSession,
        weights: Optional[ScoringWeights] = None,
    ) -> None:
        self._session = session
        self._ensemble_engine = EnsembleScoringEngine(weights)
        self._anomaly_detector = NewsAnomalyDetector(use_isolation_forest=False)
        self._ml_predictor: Optional[StockDirectionPredictor] = None
        self._ts_predictor = TimeSeriesPredictor(forecast_days=5)

    async def get_ensemble_score(
        self,
        symbol: str,
    ) -> EnsembleScore:
        """종목의 종합 AI 스코어를 산출한다.

        Crawler 파이프라인이 이미 계산한 앙상블 스코어가 DB에 있으면
        해당 값을 우선 사용하고, 없으면 실시간으로 계산한다.

        Args:
            symbol: 종목 코드.

        Returns:
            앙상블 스코어.
        """
        # DB에 캐싱된 앙상블 스코어 먼저 확인
        cached = await self._fetch_cached_ensemble(symbol)
        if cached is not None:
            return cached

        # 실시간 계산 fallback
        ohlcv = await self._fetch_ohlcv(symbol, days=120)
        sentiment = await self._fetch_sentiment(symbol)
        supply_demand = await self._fetch_supply_demand(symbol)
        tech = self._calculate_technical_indicators(ohlcv)
        anomaly_alerts = await self._detect_anomalies(symbol)

        ts_forecast: Optional[ForecastResult] = None
        if ohlcv is not None and len(ohlcv) >= 60:
            try:
                ts_forecast = self._ts_predictor.forecast(symbol, ohlcv)
            except Exception as exc:
                logger.debug("TimeSeries forecast failed for %s: %s", symbol, exc)

        return self._ensemble_engine.score(
            symbol=symbol,
            timeseries_forecast=ts_forecast,
            anomaly_alerts=anomaly_alerts,
            technical_indicators=tech,
            supply_demand_data=supply_demand,
            sentiment_data=sentiment,
        )

    async def _fetch_cached_ensemble(self, symbol: str) -> Optional[EnsembleScore]:
        """DB stock_recommendations에서 캐싱된 앙상블 스코어를 조회한다."""
        try:
            result = await self._session.execute(
                sa_text(
                    "SELECT ensemble_total, ensemble_action, ensemble_confidence, "
                    "ensemble_risk_flags, positive_prob, "
                    "ensemble_ml_score, ensemble_ts_score, ensemble_anomaly_score, "
                    "ensemble_tech_score, ensemble_sd_score, ensemble_sent_score "
                    "FROM stock_recommendations "
                    "WHERE symbol = :symbol "
                    "AND ensemble_total IS NOT NULL "
                    "AND run_date = (SELECT MAX(run_date) FROM stock_recommendations "
                    "WHERE ensemble_total IS NOT NULL) "
                    "LIMIT 1"
                ),
                {"symbol": symbol},
            )
            row = result.fetchone()
            if not row or row[0] is None:
                return None

            import json as _json
            total = float(row[0])
            action_str = str(row[1]) if row[1] else "hold"
            confidence = float(row[2]) if row[2] is not None else 0.0

            action = ActionRecommendation(action_str)

            ml_s = float(row[5]) if row[5] is not None else 50.0
            ts_s = float(row[6]) if row[6] is not None else 50.0
            anom_s = float(row[7]) if row[7] is not None else 50.0
            tech_s = float(row[8]) if row[8] is not None else 50.0
            sd_s = float(row[9]) if row[9] is not None else 50.0
            sent_s = float(row[10]) if row[10] is not None else (float(row[4]) * 100 if row[4] else 50.0)

            from shared.analysis.ensemble_scoring import SignalComponent, ScoringWeights
            w = ScoringWeights()
            components = [
                SignalComponent(name="ML 방향 예측", raw_score=ml_s, normalized_score=ml_s, weight=w.ml_prediction, weighted_score=ml_s * w.ml_prediction, confidence=0.5 if ml_s != 50.0 else 0.0, description="Kronos 가격예측"),
                SignalComponent(name="시계열 추세", raw_score=ts_s, normalized_score=ts_s, weight=w.time_series, weighted_score=ts_s * w.time_series, confidence=0.5 if ts_s != 50.0 else 0.0, description="Prophet/ARIMA"),
                SignalComponent(name="이벤트 탐지", raw_score=anom_s, normalized_score=anom_s, weight=w.anomaly_events, weighted_score=anom_s * w.anomaly_events, confidence=0.5 if anom_s != 50.0 else 0.0, description="뉴스 이상탐지"),
                SignalComponent(name="기술지표", raw_score=tech_s, normalized_score=tech_s, weight=w.technical, weighted_score=tech_s * w.technical, confidence=0.5 if tech_s != 50.0 else 0.0, description="RSI/MACD"),
                SignalComponent(name="수급", raw_score=sd_s, normalized_score=sd_s, weight=w.supply_demand, weighted_score=sd_s * w.supply_demand, confidence=0.5 if sd_s != 50.0 else 0.0, description="외인/기관"),
                SignalComponent(name="감성 분석", raw_score=sent_s, normalized_score=sent_s, weight=w.sentiment, weighted_score=sent_s * w.sentiment, confidence=0.5 if sent_s != 50.0 else 0.0, description="FinBERT"),
            ]

            # risk_flags를 현재 기준으로 재계산
            risk_flags = self._ensemble_engine._check_risk_flags(
                total, components, None,
                {"rsi": None},
                {"positive_prob": float(row[4]) if row[4] else 0.5, "hype_score": 50.0},
            )

            return EnsembleScore(
                symbol=symbol,
                total_score=total,
                action=action,
                confidence=confidence,
                components=components,
                ml_score=ml_s,
                timeseries_score=ts_s,
                anomaly_score=anom_s,
                technical_score=tech_s,
                supply_demand_score=sd_s,
                sentiment_score=sent_s,
                risk_flags=risk_flags,
            )
        except Exception as exc:
            await self._session.rollback()
            logger.debug("Cached ensemble fetch failed for %s: %s", symbol, exc)
            return None

    async def get_batch_scores(
        self,
        symbols: List[str],
        top_n: int = 30,
    ) -> List[EnsembleScore]:
        """여러 종목을 일괄 스코어링한다.

        Args:
            symbols: 종목 코드 리스트.
            top_n: 반환할 상위 종목 수.

        Returns:
            스코어 리스트 (total_score 내림차순).
        """
        results: List[EnsembleScore] = []
        for sym in symbols:
            try:
                score = await self.get_ensemble_score(sym)
                results.append(score)
            except Exception as exc:
                logger.warning("Scoring failed for %s: %s", sym, exc)

        results.sort(key=lambda s: s.total_score, reverse=True)
        return results[:top_n]

    async def detect_anomalies(
        self,
        symbol: str,
    ) -> List[AnomalyAlert]:
        """종목의 뉴스/감성 이상을 탐지한다.

        Args:
            symbol: 종목 코드.

        Returns:
            이상 탐지 알림 리스트.
        """
        return await self._detect_anomalies(symbol)

    async def get_forecast(
        self,
        symbol: str,
        days: int = 5,
    ) -> Optional[ForecastResult]:
        """종목의 시계열 예측을 수행한다.

        Args:
            symbol: 종목 코드.
            days: 예측 기간.

        Returns:
            예측 결과 또는 None.
        """
        ohlcv = await self._fetch_ohlcv(symbol, days=365)
        if ohlcv is None or len(ohlcv) < 20:
            return None

        predictor = TimeSeriesPredictor(forecast_days=days)
        try:
            return predictor.forecast(symbol, ohlcv)
        except Exception as exc:
            logger.warning("Forecast failed for %s: %s", symbol, exc)
            return None

    # ------------------------------------------------------------------
    # 데이터 수집 (DB 쿼리)
    # ------------------------------------------------------------------

    async def _fetch_ohlcv(
        self,
        symbol: str,
        days: int = 120,
    ) -> Optional[pd.DataFrame]:
        """DB에서 일봉 OHLCV 데이터를 가져온다 (일별 중복 제거)."""
        try:
            start_date = datetime.now(KST) - timedelta(days=days)
            result = await self._session.execute(
                sa_text(
                    "SELECT date, open, high, low, close, volume FROM ("
                    "  SELECT timestamp::date as date, open, high, low, close, volume,"
                    "  ROW_NUMBER() OVER (PARTITION BY timestamp::date ORDER BY timestamp DESC) as rn"
                    "  FROM market_data"
                    "  WHERE symbol = :symbol"
                    "  AND timeframe = '1d'"
                    "  AND timestamp >= :start_date"
                    ") sub WHERE rn = 1"
                    " ORDER BY date ASC"
                ),
                {
                    "symbol": symbol,
                    "start_date": start_date,
                },
            )
            rows = result.fetchall()
            if not rows:
                return None

            df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
            df["date"] = df["date"].astype(str)
            df["open"] = df["open"].astype(float)
            df["high"] = df["high"].astype(float)
            df["low"] = df["low"].astype(float)
            df["close"] = df["close"].astype(float)
            df["volume"] = df["volume"].astype(int)
            return df
        except Exception as exc:
            await self._session.rollback()
            logger.warning("OHLCV fetch failed for %s: %s", symbol, exc)
            return None

    async def _fetch_sentiment(self, symbol: str) -> Dict[str, float]:
        """DB에서 감성 데이터를 가져온다."""
        try:
            # news_sentiment 테이블에서 최근 7일 평균 감성 조회
            result = await self._session.execute(
                sa_text(
                    "SELECT AVG(sentiment_score) "
                    "FROM news_sentiment "
                    "WHERE symbol = :symbol "
                    "AND published_at >= CURRENT_DATE - INTERVAL '7 days'"
                ),
                {"symbol": symbol},
            )
            row = result.fetchone()
            if row and row[0] is not None:
                return {"positive_prob": float(row[0]), "hype_score": 50.0}

            # fallback: stock_recommendations
            result2 = await self._session.execute(
                sa_text(
                    "SELECT positive_prob "
                    "FROM stock_recommendations "
                    "WHERE symbol = :symbol "
                    "AND run_date = (SELECT MAX(run_date) FROM stock_recommendations) "
                    "LIMIT 1"
                ),
                {"symbol": symbol},
            )
            row2 = result2.fetchone()
            prob = float(row2[0]) if row2 and row2[0] is not None else 0.5
            return {"positive_prob": prob, "hype_score": 50.0}
        except Exception as exc:
            await self._session.rollback()
            logger.debug("Sentiment fetch failed for %s: %s", symbol, exc)
            return {"positive_prob": 0.5, "hype_score": 50.0}

    async def _fetch_supply_demand(self, symbol: str) -> Dict[str, float]:
        """DB에서 수급 데이터를 가져온다."""
        try:
            # stocks 테이블에서 volume_ratio 기반 체결강도 대체
            result = await self._session.execute(
                sa_text(
                    "SELECT average_volume FROM stocks WHERE symbol = :symbol LIMIT 1"
                ),
                {"symbol": symbol},
            )
            row = result.fetchone()
            avg_vol = float(row[0]) if row and row[0] is not None else None

            # 최근 거래량으로 체결강도 계산
            vol_result = await self._session.execute(
                sa_text(
                    "SELECT volume FROM market_data "
                    "WHERE symbol = :symbol ORDER BY timestamp DESC LIMIT 1"
                ),
                {"symbol": symbol},
            )
            vol_row = vol_result.fetchone()
            recent_vol = float(vol_row[0]) if vol_row and vol_row[0] else None

            vol_power = 100.0
            if avg_vol and recent_vol and avg_vol > 0:
                vol_power = (recent_vol / avg_vol) * 100.0

            return {"vol_power": vol_power}
        except Exception as exc:
            await self._session.rollback()
            logger.warning("Supply/demand fetch failed for %s: %s", symbol, exc)
            return {}

    async def _detect_anomalies(self, symbol: str) -> List[AnomalyAlert]:
        """뉴스/감성 이상을 탐지한다."""
        try:
            # 최근 7일 뉴스 볼륨
            result = await self._session.execute(
                sa_text(
                    "SELECT DATE(na.published_at) as d, COUNT(*) as cnt "
                    "FROM news_articles na "
                    "JOIN news_symbols ns ON ns.news_id = na.id "
                    "WHERE ns.symbol = :symbol "
                    "AND na.published_at >= :start_date "
                    "GROUP BY d ORDER BY d"
                ),
                {
                    "symbol": symbol,
                    "start_date": (datetime.now(KST) - timedelta(days=7)).isoformat(),
                },
            )
            news_rows = result.fetchall()
            daily_counts = {str(r[0]): int(r[1]) for r in news_rows} if news_rows else None

            # 최근 7일 감성 추이
            result2 = await self._session.execute(
                sa_text(
                    "SELECT DATE(na.published_at) as d, AVG(na.sentiment_score) as avg_s "
                    "FROM news_articles na "
                    "JOIN news_symbols ns ON ns.news_id = na.id "
                    "WHERE ns.symbol = :symbol "
                    "AND na.published_at >= :start_date "
                    "AND na.sentiment_score IS NOT NULL "
                    "GROUP BY d ORDER BY d"
                ),
                {
                    "symbol": symbol,
                    "start_date": (datetime.now(KST) - timedelta(days=7)).isoformat(),
                },
            )
            sent_rows = result2.fetchall()
            daily_sentiment = (
                [(str(r[0]), float(r[1])) for r in sent_rows]
                if sent_rows
                else None
            )

            return self._anomaly_detector.detect_all(
                symbol=symbol,
                daily_news_counts=daily_counts,
                daily_sentiment=daily_sentiment,
            )
        except Exception as exc:
            await self._session.rollback()
            logger.debug("Anomaly detection failed for %s: %s", symbol, exc)
            return []

    def _calculate_technical_indicators(
        self,
        ohlcv: Optional[pd.DataFrame],
    ) -> Dict[str, float]:
        """OHLCV에서 기술지표를 계산한다."""
        if ohlcv is None or len(ohlcv) < 20:
            return {}

        close = ohlcv["close"].astype(float)
        high = ohlcv["high"].astype(float) if "high" in ohlcv.columns else close
        low = ohlcv["low"].astype(float) if "low" in ohlcv.columns else close
        volume = ohlcv["volume"].astype(float) if "volume" in ohlcv.columns else None

        # RSI 14
        delta = close.diff()
        gain = delta.where(delta > 0, 0.0).rolling(14).mean()
        loss = (-delta.where(delta < 0, 0.0)).rolling(14).mean()
        rs = gain / loss.replace(0, np.nan)
        rsi = 100 - (100 / (1 + rs))

        # MACD
        ema12 = close.ewm(span=12, adjust=False).mean()
        ema26 = close.ewm(span=26, adjust=False).mean()
        macd_hist = (ema12 - ema26) - (ema12 - ema26).ewm(span=9, adjust=False).mean()

        # Bollinger %B
        sma20 = close.rolling(20).mean()
        std20 = close.rolling(20).std()
        bb_upper = sma20 + std20 * 2
        bb_lower = sma20 - std20 * 2
        bb_pct_b = (close - bb_lower) / (bb_upper - bb_lower)

        # MA cross
        sma5 = close.rolling(5).mean()
        sma60 = close.rolling(60).mean() if len(close) >= 60 else sma20

        # ADX (Average Directional Index) — 14-period
        adx_val = None
        if len(close) >= 30:
            tr1 = high - low
            tr2 = (high - close.shift(1)).abs()
            tr3 = (low - close.shift(1)).abs()
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            atr14 = tr.rolling(14).mean()

            plus_dm = high.diff()
            minus_dm = -low.diff()
            plus_dm = plus_dm.where((plus_dm > minus_dm) & (plus_dm > 0), 0.0)
            minus_dm = minus_dm.where((minus_dm > plus_dm) & (minus_dm > 0), 0.0)

            plus_di = 100 * (plus_dm.rolling(14).mean() / atr14.replace(0, np.nan))
            minus_di = 100 * (minus_dm.rolling(14).mean() / atr14.replace(0, np.nan))

            dx = 100 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan))
            adx = dx.rolling(14).mean()
            if adx.notna().any():
                adx_val = float(adx.iloc[-1])

        # Stochastic %K (14-period)
        stoch_k_val = None
        if len(close) >= 14:
            lowest14 = low.rolling(14).min()
            highest14 = high.rolling(14).max()
            stoch_k = 100 * (close - lowest14) / (highest14 - lowest14).replace(0, np.nan)
            if stoch_k.notna().any():
                stoch_k_val = float(stoch_k.iloc[-1])

        # OBV slope (On-Balance Volume trend over last 20 days)
        obv_slope_val = None
        if volume is not None and len(volume) >= 20:
            obv_direction = np.sign(close.diff())
            obv = (volume * obv_direction).cumsum()
            # Normalize OBV and compute slope of last 20 days
            obv_recent = obv.iloc[-20:]
            if obv_recent.notna().all():
                x = np.arange(len(obv_recent))
                slope = float(np.polyfit(x, obv_recent.values, 1)[0])
                # Normalize by mean volume to get a comparable scale
                mean_vol = float(volume.iloc[-20:].mean())
                if mean_vol > 0:
                    obv_slope_val = slope / mean_vol

        result: Dict[str, float] = {}
        if rsi.notna().any():
            result["rsi"] = float(rsi.iloc[-1])
        if macd_hist.notna().any():
            result["macd_histogram"] = float(macd_hist.iloc[-1])
        if bb_pct_b.notna().any():
            result["bb_pct_b"] = float(bb_pct_b.iloc[-1])
        if sma5.notna().any() and sma20.notna().any():
            result["ma_cross_5_20"] = 1 if float(sma5.iloc[-1]) > float(sma20.iloc[-1]) else 0
        if sma20.notna().any() and sma60.notna().any():
            result["ma_cross_20_60"] = 1 if float(sma20.iloc[-1]) > float(sma60.iloc[-1]) else 0
        if adx_val is not None:
            result["adx"] = adx_val
        if stoch_k_val is not None:
            result["stochastic_k"] = stoch_k_val
        if obv_slope_val is not None:
            result["obv_slope"] = obv_slope_val

        return result
