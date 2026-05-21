"""
Watchlist Router -- Presentation Layer (Thin Controller)

사용자의 관심종목 CRUD 엔드포인트.
비즈니스 로직은 WatchlistService에 위임하고,
이 라우터는 HTTP 요청/응답 변환만 담당한다.

Endpoints:
  - GET    /api/v1/watchlist                              -> 기본 관심목록 조회
  - POST   /api/v1/watchlist                              -> 기본 관심목록에 종목 추가
  - DELETE /api/v1/watchlist/{symbol}                     -> 기본 관심목록에서 종목 제거
  - GET    /api/v1/watchlist/lists                        -> 전체 관심목록 그룹 조회
  - POST   /api/v1/watchlist/lists                        -> 새 관심목록 그룹 생성
  - DELETE /api/v1/watchlist/lists/{list_id}              -> 관심목록 그룹 삭제
  - POST   /api/v1/watchlist/lists/{list_id}/symbols      -> 특정 그룹에 종목 추가
  - DELETE /api/v1/watchlist/lists/{list_id}/symbols/{sym} -> 특정 그룹에서 종목 제거
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from shared.core.logger import get_logger
from app.infrastructure.security import RequireRead, RequireTrade, get_current_user, User
from app.api.dependencies import get_watchlist_service
from app.application.services.watchlist_service import WatchlistService
from app.domain.entities.watchlist import WatchlistGroup

logger = get_logger(__name__)

router = APIRouter(prefix="/watchlist", tags=["Watchlist"])


# ============================================================================
# SCHEMAS (Presentation Layer)
# ============================================================================

class AddSymbolRequest(BaseModel):
    """종목 추가 요청."""
    symbol: str = Field(..., min_length=1, max_length=20, description="종목 코드")


class WatchlistResponse(BaseModel):
    """기본 관심목록 응답."""
    symbols: List[str] = []
    count: int = 0


class WatchlistListCreate(BaseModel):
    """관심목록 그룹 생성 요청."""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    color: Optional[str] = Field(None, pattern=r'^#[0-9a-fA-F]{6}$')
    icon: Optional[str] = None


class WatchlistListResponse(BaseModel):
    """관심목록 그룹 응답."""
    list_id: str
    name: str
    description: Optional[str] = None
    color: str = "#6B7280"
    icon: Optional[str] = None
    symbols: List[str] = []
    count: int = 0


class SuccessResponse(BaseModel):
    """범용 성공 응답."""
    success: bool = True
    message: str = ""


# ============================================================================
# HELPERS
# ============================================================================

def _group_to_list_response(group: WatchlistGroup) -> WatchlistListResponse:
    """도메인 엔티티를 API 응답으로 변환한다."""
    return WatchlistListResponse(
        list_id=group.list_id,
        name=group.name,
        description=group.description,
        color=group.color,
        icon=group.icon,
        symbols=group.get_symbol_codes(),
        count=group.count,
    )


# ============================================================================
# DEFAULT WATCHLIST (프론트엔드 대시보드 FavoritesWidget에서 사용)
# ============================================================================

@router.get(
    "",
    response_model=WatchlistResponse,
    summary="기본 관심목록 조회",
    dependencies=[Depends(RequireRead())],
)
async def get_watchlist(
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """사용자의 기본 관심목록(즐겨찾기)을 조회한다."""
    group = await service.get_default_watchlist(current_user.id)
    symbols = group.get_symbol_codes()
    return WatchlistResponse(symbols=symbols, count=len(symbols))


@router.post(
    "",
    response_model=SuccessResponse,
    summary="기본 관심목록에 종목 추가",
    dependencies=[Depends(RequireTrade())],
)
async def add_to_watchlist(
    request: AddSymbolRequest,
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """기본 관심목록에 종목을 추가한다. 중복은 무시된다."""
    group, added = await service.add_symbol(current_user.id, request.symbol)
    symbol = request.symbol.strip().upper()

    if added:
        return SuccessResponse(
            success=True,
            message=f"{symbol}이(가) 관심목록에 추가되었습니다",
        )
    return SuccessResponse(
        success=True,
        message=f"{symbol}은(는) 이미 관심목록에 있습니다",
    )


@router.delete(
    "/{symbol}",
    response_model=SuccessResponse,
    summary="기본 관심목록에서 종목 제거",
    dependencies=[Depends(RequireTrade())],
)
async def remove_from_watchlist(
    symbol: str,
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """기본 관심목록에서 종목을 제거한다."""
    await service.remove_symbol(current_user.id, symbol)
    return SuccessResponse(
        success=True,
        message=f"관심목록에서 {symbol.strip().upper()}이(가) 제거되었습니다",
    )


# ============================================================================
# WATCHLIST GROUPS (Multi-watchlist support)
# ============================================================================

@router.get(
    "/lists",
    response_model=List[WatchlistListResponse],
    summary="전체 관심목록 그룹 조회",
    dependencies=[Depends(RequireRead())],
)
async def get_watchlist_lists(
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """사용자의 모든 관심목록 그룹을 조회한다."""
    groups = await service.get_all_lists(current_user.id)
    return [_group_to_list_response(g) for g in groups]


@router.post(
    "/lists",
    response_model=WatchlistListResponse,
    status_code=status.HTTP_201_CREATED,
    summary="새 관심목록 그룹 생성",
    dependencies=[Depends(RequireTrade())],
)
async def create_watchlist_list(
    request: WatchlistListCreate,
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """새 관심목록 그룹을 생성한다."""
    group = await service.create_list(
        user_id=current_user.id,
        name=request.name,
        description=request.description,
        color=request.color,
        icon=request.icon,
    )
    return _group_to_list_response(group)


@router.delete(
    "/lists/{list_id}",
    response_model=SuccessResponse,
    summary="관심목록 그룹 삭제",
    dependencies=[Depends(RequireTrade())],
)
async def delete_watchlist_list(
    list_id: str,
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """관심목록 그룹을 삭제한다. 기본(default) 관심목록은 삭제 불가."""
    await service.delete_list(current_user.id, list_id)
    return SuccessResponse(
        success=True,
        message=f"관심목록 {list_id}이(가) 삭제되었습니다",
    )


@router.post(
    "/lists/{list_id}/symbols",
    response_model=SuccessResponse,
    summary="특정 그룹에 종목 추가",
    dependencies=[Depends(RequireTrade())],
)
async def add_symbol_to_list(
    list_id: str,
    request: AddSymbolRequest,
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """특정 관심목록 그룹에 종목을 추가한다."""
    group, added = await service.add_symbol_to_list(
        current_user.id, list_id, request.symbol
    )
    symbol = request.symbol.strip().upper()
    if added:
        return SuccessResponse(
            success=True,
            message=f"{group.name}에 {symbol}이(가) 추가되었습니다",
        )
    return SuccessResponse(
        success=True,
        message=f"{symbol}은(는) 이미 {group.name}에 있습니다",
    )


@router.delete(
    "/lists/{list_id}/symbols/{symbol}",
    response_model=SuccessResponse,
    summary="특정 그룹에서 종목 제거",
    dependencies=[Depends(RequireTrade())],
)
async def remove_symbol_from_list(
    list_id: str,
    symbol: str,
    current_user: User = Depends(get_current_user),
    service: WatchlistService = Depends(get_watchlist_service),
):
    """특정 관심목록 그룹에서 종목을 제거한다."""
    await service.remove_symbol_from_list(current_user.id, list_id, symbol)
    return SuccessResponse(
        success=True,
        message=f"{symbol.strip().upper()}이(가) 제거되었습니다",
    )

