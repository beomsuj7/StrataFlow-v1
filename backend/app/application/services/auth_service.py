"""Authentication application service.

Orchestrates user authentication, token management, registration, and
password management through injected dependencies.  All infrastructure
concerns (password hashing, JWT creation, Redis revocation) are received
via constructor injection so the service remains testable.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Callable, List, Optional

from shared.core.exceptions import (
    AuthenticationError,
    DuplicateRecordError,
    RecordNotFoundError,
    ValidationError,
)
from shared.core.timezone import KST
from shared.core.logger import get_logger

from app.domain.entities.auth import (
    AuthUserData,
    RegistrationResult,
    TokenPairData,
    parse_scopes,
    validate_password_change,
    validate_user_active,
)
from app.infrastructure.cache.auth_revocation_keys import (
    REVOKE_ACCESS_PREFIX,
    REVOKE_REFRESH_PREFIX,
    build_revoke_key,
    build_user_revoke_key,
)
from app.domain.repositories.auth_user_repository import IAuthUserRepository

logger = get_logger(__name__)

# Redis key prefix for password-reset token revocation
REVOKE_RESET_PREFIX = "revoked:reset:"
# Redis key prefix for email verification token
VERIFY_TOKEN_PREFIX = "verify:token:"


class AuthService:
    """Application service for authentication operations.

    Args:
        repo: Auth-user repository.
        cache: Redis cache for token revocation (``setex`` / ``exists``).
        verify_password_fn: ``(plain, hashed) -> bool``.
        hash_password_fn: ``(password) -> hashed_str``.
        create_token_pair_fn: ``(username, user_id, scopes) -> token_obj``.
        create_access_token_fn: ``(data, expires_delta?) -> str``.
        decode_token_fn: ``(token, token_type?) -> token_data``.
        access_token_ttl: Access-token lifetime in seconds (for revocation).
        refresh_token_ttl: Refresh-token lifetime in seconds (for revocation).
    """

    def __init__(
        self,
        repo: IAuthUserRepository,
        cache: Any,
        verify_password_fn: Callable[..., bool],
        hash_password_fn: Callable[..., str],
        create_token_pair_fn: Callable[..., Any],
        create_access_token_fn: Callable[..., str],
        decode_token_fn: Callable[..., Any],
        access_token_ttl: int = 30 * 60,
        refresh_token_ttl: int = 7 * 24 * 60 * 60,
        email_service: Any = None,
        create_reset_token_fn: Optional[Callable[..., str]] = None,
        create_verification_token_fn: Optional[Callable[..., str]] = None,
        frontend_url: str = "",
    ) -> None:
        self._repo = repo
        self._cache = cache
        self._verify_password = verify_password_fn
        self._hash_password = hash_password_fn
        self._create_token_pair = create_token_pair_fn
        self._create_access_token = create_access_token_fn
        self._decode_token = decode_token_fn
        self._access_ttl = access_token_ttl
        self._refresh_ttl = refresh_token_ttl
        self._email_service = email_service
        self._create_reset_token = create_reset_token_fn
        self._create_verification_token = create_verification_token_fn
        self._frontend_url = frontend_url

    # -- helpers -------------------------------------------------------------

    async def _cache_setex_safe(
        self,
        key: str,
        ttl: int,
        value: str,
    ) -> None:
        """Set a cache key with TTL, swallowing errors."""
        try:
            if self._cache is not None:
                await self._cache.setex(key, ttl, value)
        except Exception:
            logger.warning("Cache setex failed for key=%s", key)

    async def _cache_exists_safe(self, key: str) -> bool:
        """Check cache key existence, returning False on error."""
        try:
            if self._cache is not None:
                return bool(await self._cache.exists(key))
        except Exception:
            logger.warning("Cache exists check failed for key=%s", key)
        return False

    async def _cache_get_safe(self, key: str) -> Optional[str]:
        """Get cache value, returning None on error."""
        try:
            if self._cache is not None:
                val = await self._cache.get(key)
                return str(val) if val is not None else None
        except Exception:
            logger.warning("Cache get failed for key=%s", key)
        return None

    # -- authentication (login) ---------------------------------------------

    async def login(
        self,
        username: str,
        password: str,
    ) -> TokenPairData:
        """Authenticate a user and return a token pair.

        Args:
            username: Login name.
            password: Plain-text password.

        Returns:
            :class:`TokenPairData` containing signed JWTs.

        Raises:
            AuthenticationError: Invalid credentials or inactive account.
        """
        user = await self._repo.get_by_username(username)
        if user is None:
            raise AuthenticationError("사용자 이름 또는 비밀번호가 올바르지 않습니다")

        if not self._verify_password(password, user.hashed_password):
            raise AuthenticationError("사용자 이름 또는 비밀번호가 올바르지 않습니다")

        validate_user_active(user)

        await self._repo.update_last_login(user.id)

        scopes = parse_scopes(user.scopes_raw)
        token_obj = self._create_token_pair(
            username=user.username,
            user_id=user.id,
            scopes=scopes,
        )

        logger.info("User authenticated: %s", username)
        return TokenPairData(
            access_token=token_obj.access_token,
            refresh_token=token_obj.refresh_token,
        )

    # -- token refresh ------------------------------------------------------

    async def refresh_access_token(
        self,
        refresh_token: str,
    ) -> str:
        """Issue a new access token from a valid refresh token.

        Args:
            refresh_token: Signed JWT refresh token.

        Returns:
            New signed JWT access-token string.

        Raises:
            AuthenticationError: Token invalid, expired, or revoked.
        """
        try:
            token_data = self._decode_token(refresh_token, token_type="refresh")
        except Exception as exc:
            raise AuthenticationError(
                "유효하지 않거나 만료된 리프레시 토큰입니다"
            ) from exc

        # Check individual-token revocation
        revoke_key = build_revoke_key(REVOKE_REFRESH_PREFIX, refresh_token)
        if await self._cache_exists_safe(revoke_key):
            raise AuthenticationError("리프레시 토큰이 폐기되었습니다")

        # Check user-level revocation (logout_all) -- Cycle 74
        if token_data.user_id is not None and token_data.iat is not None:
            user_key = build_user_revoke_key(token_data.user_id)
            ts_str = await self._cache_get_safe(user_key)
            if ts_str is not None:
                revoked_at = int(ts_str)
                if int(token_data.iat.timestamp()) <= revoked_at:
                    raise AuthenticationError(
                        "모든 세션이 폐기되었습니다 (logout_all)"
                    )

        new_access = self._create_access_token(
            data={
                "sub": token_data.username,
                "user_id": token_data.user_id,
                "scopes": token_data.scopes,
            }
        )
        logger.info("Access token refreshed for user: %s", token_data.username)
        return new_access

    # -- logout -------------------------------------------------------------

    async def logout(
        self,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
    ) -> None:
        """Revoke the given access and/or refresh tokens.

        Args:
            access_token: Current access token (from Authorization header).
            refresh_token: Optional refresh token to revoke.
        """
        if access_token:
            key = build_revoke_key(REVOKE_ACCESS_PREFIX, access_token)
            await self._cache_setex_safe(key, self._access_ttl, "1")

        if refresh_token:
            key = build_revoke_key(REVOKE_REFRESH_PREFIX, refresh_token)
            await self._cache_setex_safe(key, self._refresh_ttl, "1")

        logger.info("Token(s) revoked")

    async def logout_all(self, user_id: int) -> None:
        """Revoke all tokens for a user by setting a revocation timestamp.

        Args:
            user_id: User database PK.
        """
        key = build_user_revoke_key(user_id)
        ts = str(int(datetime.now(KST).timestamp()))
        await self._cache_setex_safe(key, self._refresh_ttl, ts)
        logger.info("All sessions revoked for user_id=%s", user_id)

    # -- registration -------------------------------------------------------

    async def register(
        self,
        username: str,
        email: str,
        password: str,
        full_name: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> RegistrationResult:
        """Register a new user account.

        Args:
            username: Desired login name.
            email: E-mail address.
            password: Plain-text password.
            full_name: Display name.
            phone: Phone number.

        Returns:
            :class:`RegistrationResult` on success.

        Raises:
            DuplicateRecordError: Username or e-mail already taken.
        """
        existing = await self._repo.get_by_username(username)
        if existing is not None:
            raise DuplicateRecordError(
                entity="User",
                identifier=username,
            )

        existing_email = await self._repo.get_by_email(email)
        if existing_email is not None:
            raise DuplicateRecordError(
                entity="User",
                identifier=email,
            )

        hashed = self._hash_password(password)
        user = await self._repo.create_user(
            username=username,
            email=email,
            hashed_password=hashed,
            full_name=full_name or username,
            phone=phone,
        )

        # Send verification email (fire-and-forget)
        try:
            await self._send_verification_email(user.id, email, username)
        except Exception:
            logger.warning("Failed to send verification email for %s", username)

        logger.info("New user registered: %s", username)
        return RegistrationResult(
            success=True,
            message="사용자 등록이 완료되었습니다. 이메일 인증을 완료해주세요.",
            username=username,
            email=email,
        )

    # -- password change ----------------------------------------------------

    async def change_password(
        self,
        user_id: int,
        current_password: str,
        new_password: str,
    ) -> None:
        """Change a user's password.

        Args:
            user_id: User database PK.
            current_password: Current plain-text password for verification.
            new_password: New plain-text password to set.

        Raises:
            RecordNotFoundError: User not found.
            ValidationError: Current password wrong or same as new.
        """
        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise RecordNotFoundError(entity="User", identifier=str(user_id))

        current_ok = self._verify_password(current_password, user.hashed_password)
        same_pw = self._verify_password(new_password, user.hashed_password)
        validate_password_change(current_matches=current_ok, same_as_new=same_pw)

        hashed = self._hash_password(new_password)
        await self._repo.update_password(user_id, hashed)
        logger.info("Password changed for user_id=%s", user_id)

    # -- forgot / reset password --------------------------------------------

    async def forgot_password(self, email: str) -> None:
        """Request a password-reset email.

        Always returns successfully to avoid leaking whether the e-mail
        exists.  If the e-mail matches a user, a reset token is sent.

        Args:
            email: The e-mail address supplied by the user.
        """
        user = await self._repo.get_by_email(email)
        if user is None:
            # Do not reveal that the e-mail doesn't exist
            logger.info("Password reset requested for unknown email: %s", email)
            return

        if not user.is_active:
            logger.info("Password reset requested for inactive user: %s", email)
            return

        if self._create_reset_token is None:
            logger.warning("create_reset_token_fn not injected -- cannot generate reset token")
            return

        token = self._create_reset_token(email=user.email, user_id=user.id)

        # Revoke any previously-issued reset token for this user
        revoke_key = f"{REVOKE_RESET_PREFIX}{user.id}"
        await self._cache_setex_safe(revoke_key, 3600, token)

        reset_url = f"{self._frontend_url}/reset-password?token={token}"
        html_body = self._render_reset_email_html(user.username, reset_url)

        if self._email_service is not None:
            try:
                await self._email_service.send_generic(
                    to=[user.email],
                    subject="[TradePro] 비밀번호 재설정",
                    html_body=html_body,
                )
                logger.info("Password reset email sent to %s", email)
            except Exception:
                logger.exception("Failed to send password reset email to %s", email)
        else:
            # No email service -- log the URL for development
            logger.info("Password reset URL (email disabled): %s", reset_url)

    async def reset_password(self, token: str, new_password: str) -> None:
        """Reset a user's password using a valid reset token.

        Args:
            token: Signed JWT reset token.
            new_password: New plain-text password.

        Raises:
            AuthenticationError: Token invalid, expired, or already used.
            RecordNotFoundError: User not found.
        """
        try:
            token_data = self._decode_token(token, token_type="reset")
        except Exception as exc:
            raise AuthenticationError(
                "유효하지 않거나 만료된 재설정 토큰입니다"
            ) from exc

        email: str = token_data.username  # 'sub' claim holds the email
        user_id: int = token_data.user_id

        # Verify the token matches the latest issued for this user
        revoke_key = f"{REVOKE_RESET_PREFIX}{user_id}"
        stored = await self._cache_get_safe(revoke_key)
        if stored is None or stored != token:
            raise AuthenticationError("재설정 토큰이 이미 사용되었거나 유효하지 않습니다")

        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise RecordNotFoundError(entity="User", identifier=str(user_id))

        hashed = self._hash_password(new_password)
        await self._repo.update_password(user_id, hashed)

        # Invalidate the token so it can't be reused
        try:
            if self._cache is not None:
                await self._cache.delete(revoke_key)
        except Exception:
            pass

        logger.info("Password reset completed for user_id=%s (email=%s)", user_id, email)

    # -- email templates ----------------------------------------------------

    @staticmethod
    def _render_reset_email_html(username: str, reset_url: str) -> str:
        """Render the password-reset email HTML."""
        return f"""\
<!DOCTYPE html>
<html lang="ko">
<head><meta charset="UTF-8"></head>
<body style="font-family: 'Pretendard', -apple-system, sans-serif; background: #f8fafc; padding: 24px;">
  <div style="max-width: 600px; margin: 0 auto; background: #fff; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,.1); overflow: hidden;">
    <div style="background: linear-gradient(135deg, #1e293b 0%, #334155 100%); padding: 32px; color: #fff;">
      <h1 style="margin: 0; font-size: 20px;">🔐 비밀번호 재설정</h1>
      <p style="margin: 8px 0 0; opacity: .8; font-size: 14px;">TradePro Trading Platform</p>
    </div>
    <div style="padding: 24px;">
      <p style="color: #334155; font-size: 15px; line-height: 1.6;">
        안녕하세요, <strong>{username}</strong>님.<br>
        비밀번호 재설정 요청이 접수되었습니다.
      </p>
      <div style="text-align: center; margin: 32px 0;">
        <a href="{reset_url}"
           style="display: inline-block; background: #2563eb; color: #fff; padding: 14px 32px; border-radius: 8px; text-decoration: none; font-weight: 600; font-size: 15px;">
          비밀번호 재설정
        </a>
      </div>
      <p style="color: #64748b; font-size: 13px; line-height: 1.5;">
        이 링크는 1시간 동안 유효합니다.<br>
        본인이 요청하지 않았다면 이 이메일을 무시하세요.
      </p>
    </div>
    <div style="background: #f8fafc; padding: 16px 24px; border-top: 1px solid #e2e8f0;">
      <p style="margin: 0; color: #94a3b8; font-size: 12px; text-align: center;">
        &copy; TradePro. 이 이메일은 자동으로 발송되었습니다.
      </p>
    </div>
  </div>
</body>
</html>"""

    # -- email verification -------------------------------------------------

    async def _send_verification_email(
        self,
        user_id: int,
        email: str,
        username: str,
    ) -> None:
        """Generate a verification token and send the verification email."""
        if self._create_verification_token is None:
            logger.warning("create_verification_token_fn not injected -- skipping")
            return

        token = self._create_verification_token(email=email, user_id=user_id)

        # Store the latest verification token (24h TTL)
        cache_key = f"{VERIFY_TOKEN_PREFIX}{user_id}"
        await self._cache_setex_safe(cache_key, 86400, token)

        verify_url = f"{self._frontend_url}/verify-email?token={token}"
        html_body = self._render_verification_email_html(username, verify_url)

        if self._email_service is not None:
            try:
                await self._email_service.send_generic(
                    to=[email],
                    subject="[TradePro] 이메일 인증",
                    html_body=html_body,
                )
                logger.info("Verification email sent to %s", email)
            except Exception:
                logger.exception("Failed to send verification email to %s", email)
        else:
            logger.info("Verification URL (email disabled): %s", verify_url)

    async def verify_email(self, token: str) -> None:
        """Verify a user's email address using a verification token.

        Args:
            token: Signed JWT verification token.

        Raises:
            AuthenticationError: Token invalid, expired, or already used.
            RecordNotFoundError: User not found.
        """
        try:
            token_data = self._decode_token(token, token_type="verify")
        except Exception as exc:
            raise AuthenticationError(
                "유효하지 않거나 만료된 인증 토큰입니다"
            ) from exc

        user_id: int = token_data.user_id

        # Verify the token matches the latest issued for this user
        cache_key = f"{VERIFY_TOKEN_PREFIX}{user_id}"
        stored = await self._cache_get_safe(cache_key)
        if stored is None or stored != token:
            raise AuthenticationError("인증 토큰이 이미 사용되었거나 유효하지 않습니다")

        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise RecordNotFoundError(entity="User", identifier=str(user_id))

        if user.is_verified:
            # Already verified -- clean up and return success silently
            try:
                if self._cache is not None:
                    await self._cache.delete(cache_key)
            except Exception:
                pass
            return

        await self._repo.update_is_verified(user_id, True)

        # Invalidate the token
        try:
            if self._cache is not None:
                await self._cache.delete(cache_key)
        except Exception:
            pass

        logger.info("Email verified for user_id=%s", user_id)

    async def resend_verification(self, email: str) -> None:
        """Resend the verification email.

        Always returns successfully to prevent user enumeration.

        Args:
            email: User's e-mail address.
        """
        user = await self._repo.get_by_email(email)
        if user is None:
            logger.info("Resend verification requested for unknown email: %s", email)
            return

        if user.is_verified:
            logger.info("Resend verification requested for already-verified user: %s", email)
            return

        if not user.is_active:
            logger.info("Resend verification requested for inactive user: %s", email)
            return

        await self._send_verification_email(user.id, user.email, user.username)

    @staticmethod
    def _render_verification_email_html(username: str, verify_url: str) -> str:
        """Render the email verification HTML."""
        return f"""\
<!DOCTYPE html>
<html lang="ko">
<head><meta charset="UTF-8"></head>
<body style="font-family: 'Pretendard', -apple-system, sans-serif; background: #f8fafc; padding: 24px;">
  <div style="max-width: 600px; margin: 0 auto; background: #fff; border-radius: 12px; box-shadow: 0 1px 3px rgba(0,0,0,.1); overflow: hidden;">
    <div style="background: linear-gradient(135deg, #1e293b 0%, #334155 100%); padding: 32px; color: #fff;">
      <h1 style="margin: 0; font-size: 20px;">✉️ 이메일 인증</h1>
      <p style="margin: 8px 0 0; opacity: .8; font-size: 14px;">TradePro Trading Platform</p>
    </div>
    <div style="padding: 24px;">
      <p style="color: #334155; font-size: 15px; line-height: 1.6;">
        안녕하세요, <strong>{username}</strong>님!<br>
        TradePro에 가입해 주셔서 감사합니다.<br>
        아래 버튼을 클릭하여 이메일 인증을 완료해주세요.
      </p>
      <div style="text-align: center; margin: 32px 0;">
        <a href="{verify_url}"
           style="display: inline-block; background: #16a34a; color: #fff; padding: 14px 32px; border-radius: 8px; text-decoration: none; font-weight: 600; font-size: 15px;">
          이메일 인증하기
        </a>
      </div>
      <p style="color: #64748b; font-size: 13px; line-height: 1.5;">
        이 링크는 24시간 동안 유효합니다.<br>
        본인이 가입하지 않았다면 이 이메일을 무시하세요.
      </p>
    </div>
    <div style="background: #f8fafc; padding: 16px 24px; border-top: 1px solid #e2e8f0;">
      <p style="margin: 0; color: #94a3b8; font-size: 12px; text-align: center;">
        &copy; TradePro. 이 이메일은 자동으로 발송되었습니다.
      </p>
    </div>
  </div>
</body>
</html>"""
