"""
Account/User Domain Models

User authentication and profile models.
"""
from datetime import datetime
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime for TIMESTAMPTZ columns."""
    return datetime.now(KST)


from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    Text,
    Index,
)
from sqlalchemy.orm import relationship

from .base import Base


class UserModel(Base):
    """User ORM model - authentication and profile"""
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    uuid = Column(String(36), unique=True, index=True, nullable=False)
    
    # Authentication
    username = Column(String(100), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    
    # Profile
    full_name = Column(String(200))
    phone = Column(String(20))
    
    # Status
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    is_superuser = Column(Boolean, default=False, nullable=False)
    
    # Authorization - JSON array of permission scopes
    scopes = Column(Text, default='[]', nullable=False)  # JSON serialized list of scopes
    
    # Metadata
    last_login_at = Column(DateTime(timezone=True))
    last_login = Column(DateTime(timezone=True))  # Alias for compatibility
    created_at = Column(DateTime(timezone=True), default=_now_kst, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_now_kst, onupdate=_now_kst)
    
    # Optional: Settings (JSON or separate table)
    settings = Column(Text)  # JSON serialized user settings
    
    # Relationships
    accounts = relationship("AccountModel", back_populates="user")
    
    __table_args__ = (
        Index('idx_user_active', 'is_active'),
        Index('idx_user_email_active', 'email', 'is_active'),
    )
