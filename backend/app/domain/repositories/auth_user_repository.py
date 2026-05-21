"""Authentication user repository interface.

Defines the abstract contract for user data access required by the
authentication service.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from app.domain.entities.auth import AuthUserData


class IAuthUserRepository(ABC):
    """Abstract repository for authentication-related user access."""

    @abstractmethod
    async def get_by_username(self, username: str) -> Optional[AuthUserData]:
        """Fetch a user by username.

        Args:
            username: Unique login name.

        Returns:
            User data or ``None`` if not found.
        """

    @abstractmethod
    async def get_by_email(self, email: str) -> Optional[AuthUserData]:
        """Fetch a user by e-mail address.

        Args:
            email: E-mail address.

        Returns:
            User data or ``None`` if not found.
        """

    @abstractmethod
    async def get_by_id(self, user_id: int) -> Optional[AuthUserData]:
        """Fetch a user by database primary key.

        Args:
            user_id: Integer PK.

        Returns:
            User data or ``None`` if not found.
        """

    @abstractmethod
    async def create_user(
        self,
        username: str,
        email: str,
        hashed_password: str,
        full_name: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> AuthUserData:
        """Persist a new user and return the created record.

        Args:
            username: Unique login name.
            email: E-mail address.
            hashed_password: Bcrypt hash of the user's password.
            full_name: Display name.
            phone: Phone number.

        Returns:
            The newly-created :class:`AuthUserData`.
        """

    @abstractmethod
    async def update_password(
        self,
        user_id: int,
        hashed_password: str,
    ) -> None:
        """Update a user's password hash.

        Args:
            user_id: Database PK.
            hashed_password: New bcrypt hash.
        """

    @abstractmethod
    async def update_last_login(self, user_id: int) -> None:
        """Record the current timestamp as the user's last login.

        Args:
            user_id: Database PK.
        """

    @abstractmethod
    async def update_is_verified(self, user_id: int, verified: bool) -> None:
        """Update the e-mail verification flag for a user.

        Args:
            user_id: Database PK.
            verified: New verification status.
        """
