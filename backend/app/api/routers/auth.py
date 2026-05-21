"""Authentication router -- thin presentation layer.

Delegates all business logic to :class:`AuthService`.  No direct DB
access, no password hashing, no token creation.  The global error
handler converts domain exceptions (``AuthenticationError`` -> 401,
``DuplicateRecordError`` -> 409, ``ValidationError`` -> 422,
``RecordNotFoundError`` -> 404).
"""

from typing import Annotated, Optional

from fastapi import APIRouter, Body, Depends, Header, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from app.api.dependencies import get_auth_service
from app.application.services.auth_service import AuthService
from app.infrastructure.security.auth_dependencies import get_current_user, User
from app.infrastructure.security.jwt_auth import (
    Token,
    TokenWithRefresh,
    ACCESS_TOKEN_EXPIRE_MINUTES,
    REFRESH_TOKEN_EXPIRE_DAYS,
)
from shared.core.config import settings
from shared.core.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ============================================================================
# SCHEMAS  (presentation layer -- kept here intentionally)
# ============================================================================

class LoginRequest(BaseModel):
    """Login request body."""
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8)


class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str


class RegisterRequest(BaseModel):
    """User registration request."""
    username: str = Field(..., min_length=3, max_length=50, description="Username")
    email: str = Field(..., description="Email address")
    password: str = Field(..., min_length=8, description="Password (min 8 characters)")
    full_name: Optional[str] = Field(None, description="Full name")
    phone: Optional[str] = Field(None, description="Phone number")


class RegisterResponse(BaseModel):
    """Registration response."""
    success: bool = True
    message: str = "User registered successfully"
    username: str
    email: str


class ChangePasswordRequest(BaseModel):
    """Change password request body."""
    current_password: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    """Forgot password request body."""
    email: str = Field(..., description="Registered email address")


class ResetPasswordRequest(BaseModel):
    """Reset password request body."""
    token: str = Field(..., description="Password reset token")
    new_password: str = Field(..., min_length=8, max_length=128, description="New password")


class VerifyEmailRequest(BaseModel):
    """Email verification request body."""
    token: str = Field(..., description="Email verification token")


class ResendVerificationRequest(BaseModel):
    """Resend verification email request body."""
    email: str = Field(..., description="Registered email address")


# ============================================================================
# HELPERS  (presentation-only mapping)
# ============================================================================

def _to_token_with_refresh(pair) -> dict:
    """Map a :class:`TokenPairData` to a ``TokenWithRefresh``-compatible dict."""
    return {
        "access_token": pair.access_token,
        "refresh_token": pair.refresh_token,
        "token_type": pair.token_type,
    }


# ============================================================================
# ENDPOINTS
# ============================================================================

@router.post("/token", response_model=TokenWithRefresh)
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    service: AuthService = Depends(get_auth_service),
):
    """OAuth2 compatible token endpoint.

    Login with username and password to receive access and refresh tokens.
    """
    pair = await service.login(form_data.username, form_data.password)
    return _to_token_with_refresh(pair)


@router.post("/login", response_model=TokenWithRefresh)
async def login(
    login_data: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
):
    """Alternative login endpoint with JSON body.

    Same functionality as ``/token`` but accepts JSON and sets HttpOnly
    cookies for enhanced XSS security.
    """
    pair = await service.login(login_data.username, login_data.password)

    _is_secure = settings.environment == "production"

    # Set HttpOnly cookies (presentation concern)
    response.set_cookie(
        key="access_token",
        value=pair.access_token,
        httponly=True,
        secure=_is_secure,
        samesite="lax",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    response.set_cookie(
        key="refresh_token",
        value=pair.refresh_token,
        httponly=True,
        secure=_is_secure,
        samesite="lax",
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        path="/api/v1/auth/refresh",
    )

    return _to_token_with_refresh(pair)


@router.post("/refresh", response_model=Token)
async def refresh_access_token(
    refresh_data: RefreshTokenRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Refresh access token using a valid refresh token."""
    new_access = await service.refresh_access_token(refresh_data.refresh_token)
    return Token(access_token=new_access)


@router.get("/me", response_model=User)
async def read_users_me(current_user: User = Depends(get_current_user)):
    """Get current authenticated user information."""
    return current_user


@router.post("/logout")
async def logout(
    current_user: User = Depends(get_current_user),
    authorization: Optional[str] = Header(None),
    refresh_token: Optional[str] = Body(None, description="Refresh token to revoke"),
    service: AuthService = Depends(get_auth_service),
):
    """Logout current user and revoke tokens.

    Adds the current access/refresh tokens to the Redis blacklist.
    Uses a fail-open approach -- always returns success.
    """
    access_token = None
    if authorization and authorization.startswith("Bearer "):
        access_token = authorization.split(" ")[1]

    await service.logout(access_token=access_token, refresh_token=refresh_token)

    return {
        "message": "로그아웃되었습니다",
        "detail": "토큰이 폐기되어 블랙리스트에 추가되었습니다",
    }


@router.post("/logout/all")
async def logout_all_sessions(
    current_user: User = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
):
    """Logout user from all sessions (revoke all tokens).

    Sets a user-level revocation timestamp so all previously issued
    tokens are invalidated.
    """
    await service.logout_all(current_user.id)

    return {
        "message": "모든 세션이 종료되었습니다",
        "detail": "계속하려면 다시 로그인하세요",
    }


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register New User",
)
async def register(
    request: RegisterRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Register a new user account.

    Creates a new user with hashed password and default READ scope.
    """
    result = await service.register(
        username=request.username,
        email=request.email,
        password=request.password,
        full_name=request.full_name,
        phone=request.phone,
    )

    return RegisterResponse(
        success=result.success,
        message=result.message,
        username=result.username,
        email=result.email,
    )


@router.post(
    "/change-password",
    status_code=status.HTTP_200_OK,
    summary="Change current user's password",
)
async def change_password(
    request: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
):
    """Change the authenticated user's password.

    Requires current password verification.  Raises ``ValidationError``
    if current password is incorrect or new password is the same.
    """
    await service.change_password(
        user_id=current_user.id,
        current_password=request.current_password,
        new_password=request.new_password,
    )

    return {"message": "비밀번호가 변경되었습니다"}


@router.post(
    "/forgot-password",
    status_code=status.HTTP_200_OK,
    summary="Request password reset email",
)
async def forgot_password(
    request: ForgotPasswordRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Request a password reset link via email.

    Always returns 200 regardless of whether the email exists to
    prevent user enumeration attacks.
    """
    await service.forgot_password(email=request.email)

    return {
        "message": "비밀번호 재설정 이메일이 발송되었습니다",
        "detail": "등록된 이메일이라면 재설정 링크가 전송됩니다",
    }


@router.post(
    "/reset-password",
    status_code=status.HTTP_200_OK,
    summary="Reset password with token",
)
async def reset_password(
    request: ResetPasswordRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Reset a user's password using a valid reset token.

    The token is obtained from the password-reset email link.
    """
    await service.reset_password(
        token=request.token,
        new_password=request.new_password,
    )

    return {"message": "비밀번호가 성공적으로 재설정되었습니다"}


@router.post(
    "/verify-email",
    status_code=status.HTTP_200_OK,
    summary="Verify email address",
)
async def verify_email(
    request: VerifyEmailRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Verify a user's email address using a verification token.

    The token is sent to the user's email during registration.
    """
    await service.verify_email(token=request.token)

    return {
        "message": "이메일 인증이 완료되었습니다",
        "detail": "이제 모든 기능을 이용할 수 있습니다",
    }


@router.post(
    "/resend-verification",
    status_code=status.HTTP_200_OK,
    summary="Resend verification email",
)
async def resend_verification(
    request: ResendVerificationRequest,
    service: AuthService = Depends(get_auth_service),
):
    """Resend the email verification link.

    Always returns 200 to prevent user enumeration attacks.
    """
    await service.resend_verification(email=request.email)

    return {
        "message": "인증 이메일이 재발송되었습니다",
        "detail": "등록된 이메일이라면 인증 링크가 전송됩니다",
    }
