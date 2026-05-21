"""주가 예측 API Router.

종합 AI 스코어, 시계열 예측, 이상 탐지, 일괄 스코어링 엔드포인트.
"""

from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session
from app.application.services.stock_prediction_service import StockPredictionService
from app.infrastructure.security import RequireRead
from shared.core.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(
    prefix="/prediction",
    tags=["Prediction"],
    dependencies=[Depends(RequireRead())],
)


# =====================================
# Response Schemas
# =====================================

class SignalComponentResponse(BaseModel):
    """개별 시그널 구성요소."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    normalized_score: float
    weight: float
    weighted_score: float
    confidence: float
    description: str = ""


class EnsembleScoreResponse(BaseModel):
    """종합 앙상블 스코어 응답."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "total_score": 72.5,
                "action": "buy",
                "confidence": 0.78,
                "ml_score": 75.0,
                "timeseries_score": 65.0,
                "anomaly_score": 55.0,
                "technical_score": 80.0,
                "supply_demand_score": 70.0,
                "sentiment_score": 68.0,
                "risk_flags": [],
                "components": [],
                "scored_at": "2026-03-18T10:00:00+09:00",
            }
        },
    )

    symbol: str
    total_score: float = Field(..., ge=0, le=100, description="종합 점수 (0~100)")
    action: str = Field(..., description="투자 추천: strong_buy, buy, hold, sell, strong_sell")
    confidence: float = Field(..., ge=0, le=1, description="신뢰도 (0~1)")
    ml_score: float = Field(50.0, description="ML 방향 예측 점수")
    timeseries_score: float = Field(50.0, description="시계열 추세 점수")
    anomaly_score: float = Field(50.0, description="이벤트 탐지 점수")
    technical_score: float = Field(50.0, description="기술지표 점수")
    supply_demand_score: float = Field(50.0, description="수급 점수")
    sentiment_score: float = Field(50.0, description="감성 분석 점수")
    risk_flags: List[str] = Field(default_factory=list, description="리스크 플래그")
    components: List[SignalComponentResponse] = Field(default_factory=list)
    scored_at: str = Field(..., description="스코어링 시각")


class ForecastPointResponse(BaseModel):
    """예측 시점."""

    date: str
    predicted_price: float
    lower_bound: float
    upper_bound: float


class HistoricalFitPointResponse(BaseModel):
    """과거 모델 적합값."""

    date: str
    actual_price: float
    fitted_price: float


class ForecastResponse(BaseModel):
    """시계열 예측 응답."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "symbol": "005930",
                "model_type": "prophet",
                "trend_direction": "up",
                "predicted_return_pct": 1.5,
                "confidence_score": 0.72,
                "mape": 3.2,
                "forecast_points": [],
                "historical_fit": [],
            }
        },
    )

    symbol: str
    model_type: str
    trend_direction: str
    predicted_return_pct: float
    confidence_score: float
    mape: Optional[float] = None
    forecast_points: List[ForecastPointResponse]
    historical_fit: List[HistoricalFitPointResponse] = []


class AnomalyAlertResponse(BaseModel):
    """이상 탐지 알림 응답."""

    symbol: str
    anomaly_type: str
    event_sentiment: str
    severity: float
    description: str
    score: float
    detected_at: str
    metadata: Dict[str, float] = Field(default_factory=dict)


class BatchScoreRequest(BaseModel):
    """일괄 스코어링 요청."""

    symbols: List[str] = Field(
        ...,
        min_length=1,
        max_length=50,
        description="종목 코드 리스트 (최대 50개)",
    )
    top_n: int = Field(30, ge=1, le=50, description="반환할 상위 종목 수")


# =====================================
# Helpers
# =====================================

def _score_to_response(score) -> EnsembleScoreResponse:
    """EnsembleScore → response 변환."""
    return EnsembleScoreResponse(
        symbol=score.symbol,
        total_score=score.total_score,
        action=score.action.value,
        confidence=score.confidence,
        ml_score=score.ml_score,
        timeseries_score=score.timeseries_score,
        anomaly_score=score.anomaly_score,
        technical_score=score.technical_score,
        supply_demand_score=score.supply_demand_score,
        sentiment_score=score.sentiment_score,
        risk_flags=score.risk_flags,
        components=[
            SignalComponentResponse(
                name=c.name,
                normalized_score=c.normalized_score,
                weight=c.weight,
                weighted_score=c.weighted_score,
                confidence=c.confidence,
                description=c.description,
            )
            for c in score.components
        ],
        scored_at=score.scored_at.isoformat(),
    )


# =====================================
# Endpoints
# =====================================

@router.get(
    "/score/{symbol}",
    response_model=EnsembleScoreResponse,
    summary="종목 종합 AI 스코어 조회",
)
async def get_prediction_score(
    symbol: str,
    session: AsyncSession = Depends(get_db_session),
) -> EnsembleScoreResponse:
    """종목의 종합 AI 스코어를 산출한다.

    ML 예측, 시계열, 이상 탐지, 기술지표, 수급, 감성 6개 시그널을 통합.
    """
    service = StockPredictionService(session)
    score = await service.get_ensemble_score(symbol)
    return _score_to_response(score)


@router.post(
    "/score/batch",
    response_model=List[EnsembleScoreResponse],
    summary="일괄 종합 AI 스코어 조회",
)
async def get_batch_prediction_scores(
    request: BatchScoreRequest,
    session: AsyncSession = Depends(get_db_session),
) -> List[EnsembleScoreResponse]:
    """여러 종목의 종합 AI 스코어를 일괄 산출한다."""
    service = StockPredictionService(session)
    scores = await service.get_batch_scores(request.symbols, request.top_n)
    return [_score_to_response(s) for s in scores]


@router.get(
    "/forecast/{symbol}",
    response_model=ForecastResponse,
    summary="종목 시계열 주가 예측",
)
async def get_price_forecast(
    symbol: str,
    days: int = Query(5, ge=1, le=30, description="예측 기간(거래일)"),
    session: AsyncSession = Depends(get_db_session),
) -> ForecastResponse:
    """Prophet/ARIMA로 주가 시계열 예측을 수행한다."""
    service = StockPredictionService(session)
    result = await service.get_forecast(symbol, days)

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"예측 데이터 부족: {symbol} (최소 60일 OHLCV 필요)",
        )

    return ForecastResponse(
        symbol=result.symbol,
        model_type=result.model_type,
        trend_direction=result.trend_direction.value,
        predicted_return_pct=result.predicted_return_pct,
        confidence_score=result.confidence_score,
        mape=result.mape,
        forecast_points=[
            ForecastPointResponse(
                date=fp.date.isoformat(),
                predicted_price=fp.predicted_price,
                lower_bound=fp.lower_bound,
                upper_bound=fp.upper_bound,
            )
            for fp in result.forecast_points
        ],
        historical_fit=[
            HistoricalFitPointResponse(
                date=hp.date.isoformat(),
                actual_price=hp.actual_price,
                fitted_price=hp.fitted_price,
            )
            for hp in (result.historical_fit or [])
        ],
    )


@router.get(
    "/anomalies/{symbol}",
    response_model=List[AnomalyAlertResponse],
    summary="종목 뉴스/감성 이상 탐지",
)
async def get_anomaly_alerts(
    symbol: str,
    session: AsyncSession = Depends(get_db_session),
) -> List[AnomalyAlertResponse]:
    """뉴스 볼륨, 감성 급변, 키워드 이벤트, 커뮤니티 반응 이상을 탐지한다."""
    service = StockPredictionService(session)
    alerts = await service.detect_anomalies(symbol)

    return [
        AnomalyAlertResponse(
            symbol=a.symbol,
            anomaly_type=a.anomaly_type.value,
            event_sentiment=a.event_sentiment.value,
            severity=a.severity,
            description=a.description,
            score=a.score,
            detected_at=a.detected_at.isoformat(),
            metadata=a.metadata,
        )
        for a in alerts
    ]
