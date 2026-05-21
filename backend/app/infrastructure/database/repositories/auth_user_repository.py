"""SQLAlchemy implementation of the authentication user repository."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.auth import AuthUserData
from app.domain.repositories.auth_user_repository import IAuthUserRepository
from shared.database.models import UserModel
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class AuthUserRepository(IAuthUserRepository):
    """Concrete auth-user repository backed by SQLAlchemy.

    Args:
        session: Async database session.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- helpers -------------------------------------------------------------

    @staticmethod
    def _to_entity(m: UserModel) -> AuthUserData:
        """Map a UserModel row to a domain VO."""
        return AuthUserData(
            id=m.id,
            username=m.username or "",
            email=m.email or "",
            hashed_password=m.hashed_password or "",
            full_name=m.full_name,
            phone=getattr(m, "phone", None),
            is_active=bool(m.is_active),
            is_verified=bool(getattr(m, "is_verified", False)),
            is_superuser=bool(getattr(m, "is_superuser", False)),
            scopes_raw=m.scopes,
            last_login_at=getattr(m, "last_login_at", None) or getattr(m, "last_login", None),
            created_at=m.created_at,
        )

    # -- queries ------------------------------------------------------------

    async def get_by_username(self, username: str) -> Optional[AuthUserData]:
        result = await self._session.execute(
            select(UserModel).where(UserModel.username == username)
        )
        m = result.scalar_one_or_none()
        return self._to_entity(m) if m else None

    async def get_by_email(self, email: str) -> Optional[AuthUserData]:
        result = await self._session.execute(
            select(UserModel).where(UserModel.email == email)
        )
        m = result.scalar_one_or_none()
        return self._to_entity(m) if m else None

    async def get_by_id(self, user_id: int) -> Optional[AuthUserData]:
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == user_id)
        )
        m = result.scalar_one_or_none()
        return self._to_entity(m) if m else None

    # -- mutations ----------------------------------------------------------

    async def create_user(
        self,
        username: str,
        email: str,
        hashed_password: str,
        full_name: Optional[str] = None,
        phone: Optional[str] = None,
        scopes: Optional[list[str]] = None,
    ) -> AuthUserData:
        from app.domain.entities.auth import DEFAULT_USER_SCOPES
        model = UserModel(
            uuid=str(uuid.uuid4()),
            username=username,
            email=email,
            hashed_password=hashed_password,
            full_name=full_name or username,
            phone=phone,
            is_active=True,
            is_verified=False,
            is_superuser=False,
            scopes=json.dumps(scopes if scopes is not None else DEFAULT_USER_SCOPES),
        )
        self._session.add(model)
        await self._session.commit()
        await self._session.refresh(model)
        return self._to_entity(model)

    async def update_password(
        self,
        user_id: int,
        hashed_password: str,
    ) -> None:
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == user_id)
        )
        m = result.scalar_one_or_none()
        if m is not None:
            m.hashed_password = hashed_password
            await self._session.commit()

    async def update_last_login(self, user_id: int) -> None:
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == user_id)
        )
        m = result.scalar_one_or_none()
        if m is not None:
            now = _now_kst()
            if hasattr(m, "last_login_at"):
                m.last_login_at = now
            if hasattr(m, "last_login"):
                m.last_login = now
            await self._session.commit()

    async def update_is_verified(self, user_id: int, verified: bool) -> None:
        result = await self._session.execute(
            select(UserModel).where(UserModel.id == user_id)
        )
        m = result.scalar_one_or_none()
        if m is not None:
            m.is_verified = verified
            await self._session.commit()
