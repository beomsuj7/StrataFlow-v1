"""
User Router -- Thin Presentation Controller

모든 비즈니스 로직은 UserProfileService(Application Layer)에 위임한다.

Endpoints:
  GET  /users/profile      -> Get current user profile
  PUT  /users/profile      -> Update profile fields
  GET  /users/preferences  -> Get user preferences (JSON settings)
  PUT  /users/preferences  -> Update user preferences (partial merge)
"""
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from shared.core.logger import get_logger
from app.api.dependencies import get_user_profile_service
from app.application.services.user_profile_service import UserProfileService
from app.infrastructure.security import RequireRead, get_current_user, User

logger = get_logger(__name__)

router = APIRouter(prefix="/users", tags=["Users"])


# ============================================================================
# SCHEMAS
# ============================================================================

class UserProfileResponse(BaseModel):
    """User profile data."""
    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    phone: Optional[str] = None
    is_active: bool = True
    is_verified: bool = False
    created_at: Optional[str] = None


class UserProfileUpdateRequest(BaseModel):
    """Profile update payload."""
    email: Optional[str] = Field(None, max_length=255, description="Email address")
    full_name: Optional[str] = Field(None, max_length=200, description="Display name")
    phone: Optional[str] = Field(None, max_length=20, description="Phone number")


class UserPreferencesResponse(BaseModel):
    """User preferences (stored as JSON in settings column)."""
    # Account
    kisAccountNumber: str = ""
    # Trading
    oneClickTrading: bool = False
    oneClickTradingConfirmation: bool = True
    defaultOrderQuantity: int = 100
    defaultOrderType: str = "LIMIT"
    slippageTolerance: float = 0.5
    # Notifications
    enableNotifications: bool = True
    notifyOnOrderFill: bool = True
    notifyOnPriceAlert: bool = True
    notifyOnNews: bool = False
    soundEnabled: bool = True
    # Risk Management
    enableStopLoss: bool = False
    defaultStopLossPercent: float = 2.0
    enableTakeProfit: bool = False
    defaultTakeProfitPercent: float = 5.0
    maxPositionSize: float = 10.0
    # UI
    compactMode: bool = False
    showAdvancedMetrics: bool = False
    chartDefaultInterval: str = "1D"
    # Security
    sessionTimeout: int = 30
    twoFactorAuth: bool = False


class UserPreferencesUpdateRequest(BaseModel):
    """Partial update for user preferences."""
    kisAccountNumber: Optional[str] = None
    oneClickTrading: Optional[bool] = None
    oneClickTradingConfirmation: Optional[bool] = None
    defaultOrderQuantity: Optional[int] = None
    defaultOrderType: Optional[str] = None
    slippageTolerance: Optional[float] = None
    enableNotifications: Optional[bool] = None
    notifyOnOrderFill: Optional[bool] = None
    notifyOnPriceAlert: Optional[bool] = None
    notifyOnNews: Optional[bool] = None
    soundEnabled: Optional[bool] = None
    enableStopLoss: Optional[bool] = None
    defaultStopLossPercent: Optional[float] = None
    enableTakeProfit: Optional[bool] = None
    defaultTakeProfitPercent: Optional[float] = None
    maxPositionSize: Optional[float] = None
    compactMode: Optional[bool] = None
    showAdvancedMetrics: Optional[bool] = None
    chartDefaultInterval: Optional[str] = None
    sessionTimeout: Optional[int] = None
    twoFactorAuth: Optional[bool] = None


# ============================================================================
# PROFILE ENDPOINTS
# ============================================================================

@router.get(
    "/profile",
    response_model=UserProfileResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get current user profile",
)
async def get_profile(
    service: UserProfileService = Depends(get_user_profile_service),
    current_user: User = Depends(get_current_user),
) -> UserProfileResponse:
    """Retrieve the authenticated user's profile."""
    profile = await service.get_profile(current_user.id)
    return UserProfileResponse(
        id=profile.user_id,
        username=profile.username,
        email=profile.email,
        full_name=profile.full_name,
        phone=profile.phone,
        is_active=profile.is_active,
        is_verified=profile.is_verified,
        created_at=profile.created_at,
    )


@router.put(
    "/profile",
    response_model=UserProfileResponse,
    dependencies=[Depends(RequireRead())],
    summary="Update current user profile",
)
async def update_profile(
    request: UserProfileUpdateRequest,
    service: UserProfileService = Depends(get_user_profile_service),
    current_user: User = Depends(get_current_user),
) -> UserProfileResponse:
    """Update the authenticated user's profile fields."""
    profile = await service.update_profile(
        user_id=current_user.id,
        email=request.email,
        full_name=request.full_name,
        phone=request.phone,
    )
    return UserProfileResponse(
        id=profile.user_id,
        username=profile.username,
        email=profile.email,
        full_name=profile.full_name,
        phone=profile.phone,
        is_active=profile.is_active,
        is_verified=profile.is_verified,
        created_at=profile.created_at,
    )


# ============================================================================
# PREFERENCES ENDPOINTS
# ============================================================================

@router.get(
    "/preferences",
    response_model=UserPreferencesResponse,
    dependencies=[Depends(RequireRead())],
    summary="Get user preferences",
)
async def get_preferences(
    service: UserProfileService = Depends(get_user_profile_service),
    current_user: User = Depends(get_current_user),
) -> UserPreferencesResponse:
    """Get the authenticated user's preferences."""
    prefs = await service.get_preferences(current_user.id)
    return UserPreferencesResponse(**prefs.to_dict())


@router.put(
    "/preferences",
    response_model=UserPreferencesResponse,
    dependencies=[Depends(RequireRead())],
    summary="Update user preferences",
)
async def update_preferences(
    request: UserPreferencesUpdateRequest,
    service: UserProfileService = Depends(get_user_profile_service),
    current_user: User = Depends(get_current_user),
) -> UserPreferencesResponse:
    """Partially update user preferences (merge into settings JSON)."""
    updates = request.model_dump(exclude_none=True)
    prefs = await service.update_preferences(current_user.id, updates)
    return UserPreferencesResponse(**prefs.to_dict())

