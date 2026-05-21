"""
Price Alerts Router -- Presentation Layer

사용자 정의 가격 알림의 CRUD 엔드포인트.
비즈니스 로직은 Application Service에 위임하고, 이 라우터는
HTTP 요청/응답 변환만 담당한다 (Thin Controller).

Endpoints:
  - GET    /api/v1/alerts          -> 사용자 알림 목록 (상태/종목 필터)
  - POST   /api/v1/alerts          -> 새 가격 알림 생성
  - GET    /api/v1/alerts/summary  -> 상태별 알림 카운트
  - GET    /api/v1/alerts/{id}     -> 특정 알림 조회
  - PUT    /api/v1/alerts/{id}     -> 알림 수정
  - DELETE /api/v1/alerts/{id}     -> 알림 삭제
  - POST   /api/v1/alerts/{id}/deactivate -> 알림 비활성화
"""
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field, ConfigDict

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead, RequireTrade, get_current_user, User
from app.api.dependencies import get_price_alert_service
from app.application.services.price_alert_service import PriceAlertService
from app.domain.entities.price_alert import PriceAlert

logger = get_logger(__name__)

router = APIRouter(prefix="/alerts", tags=["Price Alerts"])


# ============================================================================
# SCHEMAS (Presentation Layer -- Pydantic Request/Response 모델)
# ============================================================================

class CreateAlertRequest(BaseModel):
    """새 가격 알림 생성 요청."""

    symbol: str = Field(
        ..., min_length=1, max_length=20, description="종목 코드 (예: 005930)"
    )
    condition: str = Field(
        ...,
        pattern=r"^(ABOVE|BELOW|PERCENT_UP|PERCENT_DOWN)$",
        description="알림 조건 유형",
    )
    target_price: Decimal = Field(
        ..., gt=0, description="목표 가격 임계값 (ABOVE/BELOW) 또는 목표 백분율 (PERCENT_UP/DOWN)"
    )
    reference_price: Optional[Decimal] = Field(
        None, gt=0, description="PERCENT_UP/DOWN 기준가 (생성 시점 시장가). PERCENT 조건 시 필수."
    )
    note: Optional[str] = Field(None, max_length=200, description="사용자 메모")


class UpdateAlertRequest(BaseModel):
    """알림 수정 요청."""

    target_price: Optional[Decimal] = Field(None, gt=0, description="새 목표 가격")
    note: Optional[str] = Field(None, max_length=200, description="새 메모")
    is_active: Optional[bool] = Field(None, description="활성 상태 변경")


class AlertResponse(BaseModel):
    """단일 알림 응답."""

    id: int
    symbol: str
    condition: str
    target_price: float
    reference_price: Optional[float] = None
    note: Optional[str] = None
    is_active: bool
    is_triggered: bool
    triggered_at: Optional[str] = None
    triggered_price: Optional[float] = None
    created_at: str
    updated_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class AlertListResponse(BaseModel):
    """알림 목록 응답."""

    alerts: List[AlertResponse]
    total: int


class AlertSummaryResponse(BaseModel):
    """알림 상태별 카운트 요약."""

    total: int = 0
    active: int = 0
    triggered: int = 0
    inactive: int = 0


# ============================================================================
# HELPERS -- 도메인 엔티티 -> HTTP 응답 변환
# ============================================================================

def _entity_to_response(entity: PriceAlert) -> AlertResponse:
    """도메인 엔티티를 API 응답 모델로 변환한다."""
    return AlertResponse(
        id=entity.id,
        symbol=entity.symbol,
        condition=entity.condition.value,
        target_price=float(entity.target_price),
        reference_price=float(entity.reference_price) if entity.reference_price else None,
        note=entity.note,
        is_active=entity.is_active,
        is_triggered=entity.is_triggered,
        triggered_at=entity.triggered_at.isoformat() if entity.triggered_at else None,
        triggered_price=float(entity.triggered_price) if entity.triggered_price else None,
        created_at=entity.created_at.isoformat() if entity.created_at else "",
        updated_at=entity.updated_at.isoformat() if entity.updated_at else None,
    )


# ============================================================================
# ENDPOINTS -- 비즈니스 로직은 PriceAlertService에 위임
# ============================================================================

@router.get(
    "/summary",
    response_model=AlertSummaryResponse,
    dependencies=[Depends(RequireRead())],
    summary="상태별 알림 카운트 요약",
)
async def get_alert_summary(
    current_user: User = Depends(get_current_user),
    service: PriceAlertService = Depends(get_price_alert_service),
) -> AlertSummaryResponse:
    """현재 사용자의 전체/활성/트리거/비활성 알림 수를 반환한다."""
    summary = await service.get_summary(current_user.id)
    return AlertSummaryResponse(**summary)


@router.get(
    "",
    response_model=AlertListResponse,
    dependencies=[Depends(RequireRead())],
    summary="사용자 가격 알림 목록",
)
async def list_alerts(
    filter_status: Optional[str] = Query(
        None, description="상태 필터: active, triggered, inactive, all"
    ),
    symbol: Optional[str] = Query(None, description="종목 코드 필터"),
    current_user: User = Depends(get_current_user),
    service: PriceAlertService = Depends(get_price_alert_service),
) -> AlertListResponse:
    """현재 사용자의 가격 알림 목록을 조회한다 (상태/종목 필터 지원)."""
    alerts = await service.list_alerts(
        user_id=current_user.id,
        filter_status=filter_status,
        symbol=symbol,
    )
    return AlertListResponse(
        alerts=[_entity_to_response(a) for a in alerts],
        total=len(alerts),
    )


@router.post(
    "",
    response_model=AlertResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(RequireTrade())],
    summary="새 가격 알림 생성",
)
async def create_alert(
    request: CreateAlertRequest,
    current_user: User = Depends(get_current_user),
    service: PriceAlertService = Depends(get_price_alert_service),
) -> AlertResponse:
    """현재 사용자에 대해 새 가격 알림을 생성한다."""
    alert = await service.create_alert(
        user_id=current_user.id,
        symbol=request.symbol,
        condition=request.condition,
        target_price=request.target_price,
        note=request.note,
        reference_price=request.reference_price,
    )
    return _entity_to_response(alert)


@router.get(
    "/{alert_id}",
    response_model=AlertResponse,
    dependencies=[Depends(RequireRead())],
    summary="특정 알림 조회",
)
async def get_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    service: PriceAlertService = Depends(get_price_alert_service),
) -> AlertResponse:
    """ID로 특정 가격 알림을 조회한다."""
    alert = await service.get_alert(alert_id, current_user.id)
    return _entity_to_response(alert)


@router.put(
    "/{alert_id}",
    response_model=AlertResponse,
    dependencies=[Depends(RequireTrade())],
    summary="알림 수정",
)
async def update_alert(
    alert_id: int,
    request: UpdateAlertRequest,
    current_user: User = Depends(get_current_user),
    service: PriceAlertService = Depends(get_price_alert_service),
) -> AlertResponse:
    """기존 가격 알림을 수정한다."""
    alert = await service.update_alert(
        alert_id=alert_id,
        user_id=current_user.id,
        target_price=request.target_price,
        note=request.note,
        is_active=request.is_active,
    )
    return _entity_to_response(alert)


@router.delete(
    "/{alert_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(RequireTrade())],
    summary="알림 삭제",
)
async def delete_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    service: PriceAlertService = Depends(get_price_alert_service),
) -> None:
    """가격 알림을 영구 삭제한다."""
    await service.delete_alert(alert_id, current_user.id)


@router.post(
    "/{alert_id}/deactivate",
    response_model=AlertResponse,
    dependencies=[Depends(RequireTrade())],
    summary="알림 비활성화",
)
async def deactivate_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    service: PriceAlertService = Depends(get_price_alert_service),
) -> AlertResponse:
    """알림을 비활성화한다 (삭제하지 않고)."""
    alert = await service.deactivate_alert(alert_id, current_user.id)
    return _entity_to_response(alert)
