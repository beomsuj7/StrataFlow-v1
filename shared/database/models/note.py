"""
User Notes Model

Attach text notes to charts, stocks, orders, etc.

Users can add notes for:
- Stock analysis and research
- Chart patterns and levels
- Order explanations
- Trade journal entries

Features:
- Rich text support
- Tags for organization
- Search by content
- Attachments (future)

Example:
    # Create note
    note = UserNote(
        user_id=123,
        symbol="005930",
        note_type=NoteType.STOCK,
        title="Samsung Analysis",
        content="Strong support at 75K. Watch for breakout above 78K."
    )
"""

from sqlalchemy import Column, String, Integer, Text, DateTime, Boolean, Index, ForeignKey
from sqlalchemy.sql import func
from datetime import datetime
from enum import Enum
from typing import Optional

from shared.database.models.base import Base


class NoteType(str, Enum):
    """Type of note"""
    STOCK = "stock"  # General stock note
    CHART = "chart"  # Note on chart pattern
    ORDER = "order"  # Order explanation
    TRADE = "trade"  # Trade journal
    IDEA = "idea"  # Trade idea
    RESEARCH = "research"  # Research note
    ALERT = "alert"  # Alert configuration note
    OTHER = "other"


class UserNote(Base):
    """
    User notes on stocks, charts, orders
    
    Allows users to maintain trading journal and research notes
    """
    
    __tablename__ = "user_notes"
    
    # Primary key
    note_id = Column(Integer, primary_key=True, autoincrement=True)
    
    # User
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Target
    symbol = Column(String(20), nullable=True)  # Stock symbol (optional)
    order_id = Column(String(50), nullable=True)  # Related order
    trade_id = Column(String(50), nullable=True)  # Related trade
    
    # Note type
    note_type = Column(
        String(20),
        nullable=False,
        default=NoteType.OTHER.value,
        index=True
    )
    
    # Content
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    
    # Tags for organization
    tags = Column(String(500), nullable=True)  # Comma-separated tags
    
    # Metadata
    is_pinned = Column(Boolean, default=False)  # Pin important notes
    is_archived = Column(Boolean, default=False, index=True)
    
    # Timestamps
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
    
    # Indexes for fast queries
    __table_args__ = (
        Index('idx_user_symbol', 'user_id', 'symbol'),
        Index('idx_user_created', 'user_id', 'created_at'),
        Index('idx_symbol_type', 'symbol', 'note_type'),
    )
    
    def __repr__(self):
        return f"<UserNote(id={self.note_id}, user={self.user_id}, type={self.note_type}, title='{self.title}')>"
    
    def to_dict(self):
        """Convert to dictionary"""
        return {
            "note_id": self.note_id,
            "user_id": self.user_id,
            "symbol": self.symbol,
            "order_id": self.order_id,
            "trade_id": self.trade_id,
            "note_type": self.note_type.value if self.note_type else None,
            "title": self.title,
            "content": self.content,
            "tags": self.tags.split(",") if self.tags else [],
            "is_pinned": self.is_pinned,
            "is_archived": self.is_archived,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
    
    @property
    def tag_list(self):
        """Get tags as list"""
        return self.tags.split(",") if self.tags else []
    
    @tag_list.setter
    def tag_list(self, tags: list):
        """Set tags from list"""
        self.tags = ",".join(tags) if tags else None
