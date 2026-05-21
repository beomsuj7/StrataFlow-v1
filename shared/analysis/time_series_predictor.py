"""Prophet/NeuralProphet 기반 시계열 주가 예측 모듈.

OHLCV 데이터를 사용하여 향후 N 거래일 주가 추세를 예측한다.
외부 리그레서(수급, 감성)를 추가하여 예측 정확도를 높인다.

지원 모델:
    - Prophet: Facebook의 시계열 분해 모델 (추세 + 계절성 + 휴일)
    - NeuralProphet: Prophet + AR-Net 딥러닝 확장 (optional)
    - ARIMA: statsmodels 기반 전통 시계열 모델 (fallback)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from shared.core.logger import get_logger

logger = get_logger(__name__)

try:
    from prophet import Prophet
    PROPHET_AVAILABLE = True
except ImportError:
    Prophet = None  # type: ignore[assignment, misc]
    PROPHET_AVAILABLE = False
    logger.debug("prophet not installed. Prophet features disabled.")

try:
    from neuralprophet import NeuralProphet
    NEURALPROPHET_AVAILABLE = True
except ImportError:
    NeuralProphet = None  # type: ignore[assignment, misc]
    NEURALPROPHET_AVAILABLE = False

try:
    from statsmodels.tsa.arima.model import ARIMA
    ARIMA_AVAILABLE = True
except ImportError:
    ARIMA = None  # type: ignore[assignment, misc]
    ARIMA_AVAILABLE = False


# ---------------------------------------------------------------------------
# 데이터 타입
# ---------------------------------------------------------------------------

class TrendDirection(str, Enum):
    """예측 추세 방향."""

    STRONG_UP = "strong_up"       # 강한 상승 (>2%)
    UP = "up"                     # 상승 (0.5~2%)
    SIDEWAYS = "sideways"         # 보합 (-0.5~0.5%)
    DOWN = "down"                 # 하락 (-2~-0.5%)
    STRONG_DOWN = "strong_down"   # 강한 하락 (<-2%)


@dataclass
class ForecastPoint:
    """단일 예측 시점."""

    date: datetime
    predicted_price: float
    lower_bound: float              # 신뢰구간 하한
    upper_bound: float              # 신뢰구간 상한
    trend_component: float          # 추세 성분
    seasonal_component: float       # 계절성 성분 (주간/월간)


@dataclass
class HistoricalFitPoint:
    """과거 시점의 모델 적합값."""

    date: datetime
    actual_price: float
    fitted_price: float


@dataclass
class ForecastResult:
    """시계열 예측 결과."""

    symbol: str
    model_type: str                 # "prophet" / "neuralprophet" / "arima"
    forecast_points: List[ForecastPoint]
    trend_direction: TrendDirection
    predicted_return_pct: float     # 예측 기간 전체 수익률(%)
    confidence_score: float         # 모델 신뢰도 0.0~1.0
    mape: Optional[float] = None   # 백테스트 MAPE(%)
    historical_fit: List[HistoricalFitPoint] = field(default_factory=list)
    forecast_at: datetime = field(default_factory=datetime.now)

    @property
    def last_predicted_price(self) -> float:
        """마지막 예측 가격."""
        if self.forecast_points:
            return self.forecast_points[-1].predicted_price
        return 0.0


# ---------------------------------------------------------------------------
# 추세 방향 판단
# ---------------------------------------------------------------------------

def _classify_trend(return_pct: float) -> TrendDirection:
    """수익률(%)을 추세 방향으로 분류한다."""
    if return_pct > 2.0:
        return TrendDirection.STRONG_UP
    elif return_pct > 0.5:
        return TrendDirection.UP
    elif return_pct > -0.5:
        return TrendDirection.SIDEWAYS
    elif return_pct > -2.0:
        return TrendDirection.DOWN
    else:
        return TrendDirection.STRONG_DOWN


# ---------------------------------------------------------------------------
# Prophet 예측기
# ---------------------------------------------------------------------------

class ProphetForecaster:
    """Prophet 기반 주가 시계열 예측기.

    Args:
        forecast_days: 예측 기간 (거래일).
        changepoint_prior_scale: 추세 변화점 민감도.
        seasonality_mode: 계절성 모드 ("additive" / "multiplicative").
        include_regressors: 외부 리그레서 포함 여부.
    """

    def __init__(
        self,
        forecast_days: int = 5,
        changepoint_prior_scale: float = 0.05,
        seasonality_mode: str = "multiplicative",
        include_regressors: bool = True,
    ) -> None:
        if not PROPHET_AVAILABLE:
            raise ImportError(
                "prophet is required. Install: pip install prophet"
            )
        self._forecast_days = forecast_days
        self._changepoint_prior = changepoint_prior_scale
        self._seasonality_mode = seasonality_mode
        self._include_regressors = include_regressors

    def forecast(
        self,
        symbol: str,
        ohlcv: pd.DataFrame,
        regressors: Optional[pd.DataFrame] = None,
    ) -> ForecastResult:
        """주가를 예측한다.

        Args:
            symbol: 종목 코드.
            ohlcv: 컬럼 [date, close] 필수. 최소 60행 권장.
            regressors: 외부 리그레서 DataFrame [date, regressor_col1, ...].

        Returns:
            예측 결과.
        """
        # Prophet 입력 형식으로 변환 (로그 스케일로 안정화)
        raw_close = ohlcv["close"].astype(float)

        # Outlier filtering: IQR 방식으로 극단적 일별 변화를 제거
        log_close = np.log(raw_close)
        log_returns = log_close.diff().dropna()
        q1, q3 = log_returns.quantile(0.05), log_returns.quantile(0.95)
        iqr = q3 - q1
        lower_fence = q1 - 2.0 * iqr
        upper_fence = q3 + 2.0 * iqr
        outlier_mask = (log_returns < lower_fence) | (log_returns > upper_fence)
        # Replace outlier close values with interpolated values
        clean_close = raw_close.copy()
        outlier_indices = outlier_mask[outlier_mask].index
        if len(outlier_indices) > 0 and len(outlier_indices) < len(raw_close) * 0.1:
            clean_close.iloc[outlier_indices] = np.nan
            clean_close = clean_close.interpolate(method="linear").ffill().bfill()
            logger.debug(
                "%s: filtered %d outlier data points for Prophet",
                symbol, len(outlier_indices),
            )

        df = pd.DataFrame({
            "ds": pd.to_datetime(ohlcv["date"]),
            "y": np.log(clean_close),  # 로그 변환으로 스케일 안정화
        })

        # 데이터 기간에 따라 계절성 설정 조정
        date_range_days = (df["ds"].max() - df["ds"].min()).days
        use_yearly = date_range_days >= 300  # 1년 미만 데이터면 연간 계절성 비활성화

        # Adapt changepoint parameters to data length
        n_changepoints = min(25, max(5, len(df) // 20))

        model = Prophet(
            changepoint_prior_scale=self._changepoint_prior,
            seasonality_mode=self._seasonality_mode,
            daily_seasonality=False,
            weekly_seasonality=True,
            yearly_seasonality=use_yearly,
            n_changepoints=n_changepoints,
            changepoint_range=0.9,  # Allow changepoints in more recent data
        )

        # 한국 공휴일 추가 (주요 공휴일)
        model.add_country_holidays(country_name="KR")

        # 외부 리그레서 추가
        regressor_cols: List[str] = []
        if self._include_regressors and regressors is not None and not regressors.empty:
            reg_df = regressors.copy()
            reg_df["ds"] = pd.to_datetime(reg_df["date"])
            reg_cols = [c for c in reg_df.columns if c not in ("date", "ds")]
            for col in reg_cols:
                model.add_regressor(col)
                regressor_cols.append(col)
            df = df.merge(reg_df[["ds"] + reg_cols], on="ds", how="left")
            df[reg_cols] = df[reg_cols].ffill().fillna(0)

        # 모델 학습 (Prophet의 로그 출력을 억제)
        import logging
        prophet_logger = logging.getLogger("prophet")
        prev_level = prophet_logger.level
        prophet_logger.setLevel(logging.WARNING)
        try:
            model.fit(df)
        finally:
            prophet_logger.setLevel(prev_level)

        # 미래 데이터프레임 생성
        future = model.make_future_dataframe(periods=self._forecast_days, freq="B")

        # 리그레서가 있으면 미래 값도 설정 (마지막 값으로 forward fill)
        if regressor_cols:
            for col in regressor_cols:
                if col in df.columns:
                    last_value = df[col].iloc[-1]
                    future[col] = last_value
                    future.loc[future["ds"].isin(df["ds"]), col] = df.set_index("ds")[col]

        forecast = model.predict(future)

        # 과거 구간의 모델 적합값 추출 (최근 120일)
        hist_mask = forecast["ds"] <= df["ds"].max()
        hist_forecast = forecast[hist_mask].tail(120)
        historical_fit: List[HistoricalFitPoint] = []
        for _, row in hist_forecast.iterrows():
            actual_row = df[df["ds"] == row["ds"]]
            if not actual_row.empty:
                historical_fit.append(HistoricalFitPoint(
                    date=row["ds"].to_pydatetime(),
                    actual_price=float(np.exp(actual_row["y"].iloc[0])),
                    fitted_price=float(np.exp(row["yhat"])),
                ))

        # 예측 기간만 추출
        future_mask = forecast["ds"] > df["ds"].max()
        future_forecast = forecast[future_mask]

        # 로그 스케일 → 원래 가격으로 역변환
        forecast_points: List[ForecastPoint] = []
        for _, row in future_forecast.iterrows():
            pred_price = float(np.exp(row["yhat"]))
            raw_lower = float(np.exp(row["yhat_lower"]))
            raw_upper = float(np.exp(row["yhat_upper"]))
            # 신뢰구간을 예측가의 ±30% 이내로 제한 (차트 가독성)
            lower_bound = max(raw_lower, pred_price * 0.7)
            upper_bound = min(raw_upper, pred_price * 1.3)
            forecast_points.append(ForecastPoint(
                date=row["ds"].to_pydatetime(),
                predicted_price=pred_price,
                lower_bound=lower_bound,
                upper_bound=upper_bound,
                trend_component=float(np.exp(row["trend"])),
                seasonal_component=float(row.get("weekly", 0)) + float(row.get("yearly", 0)),
            ))

        # 현재가 기준 수익률 계산
        current_price = float(raw_close.iloc[-1])
        if forecast_points:
            predicted_price = forecast_points[-1].predicted_price
            predicted_return = (predicted_price - current_price) / current_price * 100
        else:
            predicted_return = 0.0

        # 예측 범위 sanity check: 예측가가 현재가의 ±50% 초과 시 이상 예측으로 판단
        if forecast_points and (predicted_return > 50 or predicted_return < -50):
            logger.info(
                "Prophet forecast unreasonable for %s (%.1f%%). Falling back to EMA.",
                symbol, predicted_return,
            )
            raise ValueError(f"Unreasonable forecast: {predicted_return:.1f}%")

        # 백테스트 MAPE
        mape = self._calculate_mape(model, df)

        # 신뢰도 산출
        confidence = self._calculate_confidence(mape, len(df))

        return ForecastResult(
            symbol=symbol,
            model_type="prophet",
            forecast_points=forecast_points,
            trend_direction=_classify_trend(predicted_return),
            predicted_return_pct=predicted_return,
            confidence_score=confidence,
            mape=mape,
            historical_fit=historical_fit,
        )

    def _calculate_mape(self, model: "Prophet", df: pd.DataFrame) -> Optional[float]:
        """최근 20일 예측 백테스트 MAPE를 계산한다."""
        try:
            # 마지막 20일을 검증용으로 사용
            if len(df) < 40:
                return None

            train = df.iloc[:-20].copy()
            test = df.iloc[-20:].copy()

            import logging
            prophet_logger = logging.getLogger("prophet")
            prev_level = prophet_logger.level
            prophet_logger.setLevel(logging.WARNING)
            try:
                bt_model = Prophet(
                    changepoint_prior_scale=self._changepoint_prior,
                    seasonality_mode=self._seasonality_mode,
                    daily_seasonality=False,
                )
                bt_model.add_country_holidays(country_name="KR")
                bt_model.fit(train)
            finally:
                prophet_logger.setLevel(prev_level)

            future = bt_model.make_future_dataframe(periods=20, freq="B")
            preds = bt_model.predict(future)

            merged = test.merge(preds[["ds", "yhat"]], on="ds", how="inner")
            if len(merged) < 5:
                return None

            # 로그 스케일 데이터이므로 원래 가격으로 역변환 후 MAPE 계산
            actual_prices = np.exp(merged["y"])
            predicted_prices = np.exp(merged["yhat"])
            mape = float(
                np.mean(np.abs((actual_prices - predicted_prices) / actual_prices)) * 100
            )
            return mape
        except Exception as exc:
            logger.debug("MAPE calculation failed: %s", exc)
            return None

    def _calculate_confidence(
        self,
        mape: Optional[float],
        data_points: int,
    ) -> float:
        """모델 신뢰도를 산출한다."""
        score = 0.4  # 기본

        # MAPE 기반 (낮을수록 좋음)
        if mape is not None:
            if mape < 3.0:
                score += 0.3
            elif mape < 7.0:
                score += 0.2
            elif mape < 15.0:
                score += 0.1
            else:
                # MAPE 15% 이상이면 신뢰도 감산
                score -= 0.2

        # 데이터 양 기반 (일봉 기준)
        if data_points >= 200:      # 충분한 일봉 데이터
            score += 0.2
        elif data_points >= 100:
            score += 0.1
        else:
            # 데이터 부족 — 신뢰도 감산
            score -= 0.1

        return min(1.0, score)


# ---------------------------------------------------------------------------
# ARIMA Fallback 예측기
# ---------------------------------------------------------------------------

class ARIMAForecaster:
    """ARIMA 기반 시계열 예측 (Prophet 미설치 시 fallback).

    Args:
        forecast_days: 예측 기간 (거래일).
        order: ARIMA 차수 (p, d, q).
    """

    def __init__(
        self,
        forecast_days: int = 5,
        order: Tuple[int, int, int] = (5, 1, 0),
    ) -> None:
        if not ARIMA_AVAILABLE:
            raise ImportError(
                "statsmodels is required. Install: pip install statsmodels"
            )
        self._forecast_days = forecast_days
        self._order = order

    def forecast(
        self,
        symbol: str,
        ohlcv: pd.DataFrame,
    ) -> ForecastResult:
        """ARIMA로 주가를 예측한다.

        Args:
            symbol: 종목 코드.
            ohlcv: 컬럼 [date, close] 필수.

        Returns:
            예측 결과.
        """
        close = ohlcv["close"].astype(float).values

        model = ARIMA(close, order=self._order)
        fit = model.fit()

        # 예측
        forecast_result = fit.get_forecast(steps=self._forecast_days)
        mean = forecast_result.predicted_mean
        conf_int = forecast_result.conf_int(alpha=0.05)

        dates = pd.bdate_range(
            start=pd.to_datetime(ohlcv["date"].iloc[-1]) + timedelta(days=1),
            periods=self._forecast_days,
        )

        forecast_points: List[ForecastPoint] = []
        for i in range(self._forecast_days):
            forecast_points.append(ForecastPoint(
                date=dates[i].to_pydatetime(),
                predicted_price=float(mean[i]),
                lower_bound=float(conf_int[i, 0]),
                upper_bound=float(conf_int[i, 1]),
                trend_component=float(mean[i]),
                seasonal_component=0.0,
            ))

        current_price = float(close[-1])

        if forecast_points:
            predicted_return = (forecast_points[-1].predicted_price - current_price) / current_price * 100
        else:
            predicted_return = 0.0

        # AIC/BIC 기반 신뢰도
        aic = fit.aic
        confidence = max(0.2, min(0.8, 1.0 - aic / 10000))

        return ForecastResult(
            symbol=symbol,
            model_type="arima",
            forecast_points=forecast_points,
            trend_direction=_classify_trend(predicted_return),
            predicted_return_pct=predicted_return,
            confidence_score=confidence,
        )


# ---------------------------------------------------------------------------
# 통합 시계열 예측기
# ---------------------------------------------------------------------------

class TimeSeriesPredictor:
    """Prophet → NeuralProphet → ARIMA 순서로 폴백하는 통합 예측기.

    Args:
        forecast_days: 예측 기간 (거래일).
    """

    def __init__(self, forecast_days: int = 5) -> None:
        self._forecast_days = forecast_days

    def _ema_forecast(
        self,
        symbol: str,
        ohlcv: pd.DataFrame,
    ) -> ForecastResult:
        """EMA 기반 단순 추세 예측 (데이터 부족 시 사용).

        최근 데이터의 지수이동평균 추세를 계산하고,
        이를 평균 회귀 경향과 결합하여 예측한다.
        실제 날짜 간격을 고려하여 일별 수익률로 정규화한다.
        """
        close = ohlcv["close"].astype(float).values
        dates = pd.to_datetime(ohlcv["date"])

        # 최근 20개(또는 전체) 데이터의 일별 수익률 계산
        # 실제 날짜 간격을 고려하여 annualize
        n = min(20, len(close) - 1)
        recent_close = close[-n-1:]
        recent_dates = dates.iloc[-n-1:]

        daily_returns = []
        for i in range(1, len(recent_close)):
            period_return = (recent_close[i] - recent_close[i-1]) / recent_close[i-1]
            # 실제 달력일 간격으로 나눠서 일일 수익률 추정
            day_gap = max(1, (recent_dates.iloc[i] - recent_dates.iloc[i-1]).days)
            daily_return = period_return / day_gap
            daily_returns.append(daily_return)

        daily_returns = np.array(daily_returns)

        # EMA 가중 평균 수익률 (최근에 더 가중)
        weights = np.exp(np.linspace(-1, 0, len(daily_returns)))
        weights /= weights.sum()
        avg_daily_return = float(np.sum(daily_returns * weights))

        # 일별 수익률을 ±0.5% 내로 제한 (비정상 추세 억제)
        avg_daily_return = max(-0.005, min(0.005, avg_daily_return))

        # 평균 회귀 적용: 추세를 점진적으로 0으로 수렴시킴
        # (mean reversion factor: 30일 후 추세가 50%로 감소)
        mean_reversion = 0.977  # 0.977^30 ≈ 0.5

        # 변동성 추정 (신뢰구간용)
        volatility = float(np.std(daily_returns)) if len(daily_returns) > 1 else 0.015
        # 변동성도 일별 기준으로 합리적 범위 제한
        volatility = min(volatility, 0.03)

        current_price = float(close[-1])
        last_date = dates.iloc[-1]

        forecast_points: List[ForecastPoint] = []
        price = current_price
        trend = avg_daily_return

        for i in range(self._forecast_days):
            trend *= mean_reversion  # 추세 감쇠
            price = price * (1 + trend)
            days_out = i + 1
            # 변동성 기반 신뢰구간 (시간에 따라 확대)
            band = current_price * volatility * np.sqrt(days_out) * 1.96
            forecast_date = last_date + pd.tseries.offsets.BDay(days_out)

            forecast_points.append(ForecastPoint(
                date=forecast_date.to_pydatetime(),
                predicted_price=price,
                lower_bound=price - band,
                upper_bound=price + band,
                trend_component=price,
                seasonal_component=0.0,
            ))

        predicted_return = (forecast_points[-1].predicted_price - current_price) / current_price * 100

        # 과거 데이터를 historical_fit으로 포함 (최근 120일)
        historical_fit: List[HistoricalFitPoint] = []
        hist_n = min(120, len(close))
        for i in range(-hist_n, 0):
            historical_fit.append(HistoricalFitPoint(
                date=dates.iloc[i].to_pydatetime(),
                actual_price=float(close[i]),
                fitted_price=float(close[i]),  # EMA는 적합값 없으므로 실제값과 동일
            ))

        # 데이터 포인트 수 기반 신뢰도
        data_pts = len(close)
        if data_pts >= 100:
            confidence = 0.55
        elif data_pts >= 60:
            confidence = 0.45
        else:
            confidence = 0.3

        return ForecastResult(
            symbol=symbol,
            model_type="ema_trend",
            forecast_points=forecast_points,
            trend_direction=_classify_trend(predicted_return),
            predicted_return_pct=predicted_return,
            confidence_score=confidence,
            mape=None,  # EMA는 백테스트 MAPE 없음
            historical_fit=historical_fit,
        )

    def _is_data_dense_enough(self, ohlcv: pd.DataFrame) -> bool:
        """데이터가 Prophet에 적합한지 판단한다 (일봉 밀도 확인)."""
        if len(ohlcv) < 50:
            return False
        dates = pd.to_datetime(ohlcv["date"])
        total_days = (dates.iloc[-1] - dates.iloc[0]).days
        if total_days <= 0:
            return False
        # 실제 데이터 수 / 달력일수 > 0.5면 충분히 조밀
        density = len(ohlcv) / total_days
        return density > 0.5

    def forecast(
        self,
        symbol: str,
        ohlcv: pd.DataFrame,
        regressors: Optional[pd.DataFrame] = None,
    ) -> ForecastResult:
        """가용한 최적 모델로 예측을 수행한다.

        데이터 밀도가 충분하면 Prophet, 부족하면 EMA 추세 모델을 사용한다.

        Args:
            symbol: 종목 코드.
            ohlcv: 컬럼 [date, close] 필수. 최소 60행 권장.
            regressors: 외부 리그레서 (Prophet 전용).

        Returns:
            예측 결과.
        """
        # 데이터 밀도 체크
        if not self._is_data_dense_enough(ohlcv):
            logger.info(
                "Data too sparse for Prophet (%s, %d pts). Using EMA trend model.",
                symbol, len(ohlcv),
            )
            return self._ema_forecast(symbol, ohlcv)

        # 1차: Prophet (밀도 충분한 경우)
        if PROPHET_AVAILABLE:
            try:
                forecaster = ProphetForecaster(
                    forecast_days=self._forecast_days,
                )
                result = forecaster.forecast(symbol, ohlcv, regressors)
                # Prophet 결과의 MAPE가 너무 높으면 EMA로 폴백
                if result.mape is not None and result.mape > 20.0:
                    logger.info(
                        "Prophet MAPE too high for %s (%.1f%%). Falling back to EMA.",
                        symbol, result.mape,
                    )
                    return self._ema_forecast(symbol, ohlcv)
                return result
            except Exception as exc:
                logger.warning("Prophet forecast failed for %s: %s", symbol, exc)

        # 2차: ARIMA (fallback)
        if ARIMA_AVAILABLE:
            try:
                forecaster = ARIMAForecaster(
                    forecast_days=self._forecast_days,
                )
                return forecaster.forecast(symbol, ohlcv)
            except Exception as exc:
                logger.warning("ARIMA forecast failed for %s: %s", symbol, exc)

        # 3차: EMA (최종 fallback)
        return self._ema_forecast(symbol, ohlcv)

    def forecast_batch(
        self,
        symbol_data: Dict[str, pd.DataFrame],
        regressors: Optional[Dict[str, pd.DataFrame]] = None,
    ) -> List[ForecastResult]:
        """여러 종목을 일괄 예측한다.

        Args:
            symbol_data: {symbol: ohlcv_df} 딕셔너리.
            regressors: {symbol: regressor_df} 딕셔너리 (optional).

        Returns:
            예측 결과 리스트 (predicted_return_pct 내림차순).
        """
        results: List[ForecastResult] = []
        for symbol, ohlcv in symbol_data.items():
            try:
                reg = regressors.get(symbol) if regressors else None
                result = self.forecast(symbol, ohlcv, reg)
                results.append(result)
            except Exception as exc:
                logger.warning("Forecast failed for %s: %s", symbol, exc)

        results.sort(key=lambda r: r.predicted_return_pct, reverse=True)
        return results
