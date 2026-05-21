"""
Watchlist Groups Model

Multiple custom watchlists for organizing stocks

Users can create watchlists like:
- "Growth Stocks"
- "Dividend Stocks"
- "Tech Sector"
- "High Volatility"
- "Buy Candidates"

Features:
- Multiple watchlists per user
- Color coding
- Drag-and-drop reordering
- Shared watchlists (future)

Example:
    # Create watchlist
    watchlist = Watchlist(
        user_id=123,
        name="Tech Leaders",
        description="Large-cap tech stocks",
        color="#3B82F6"
    )
    
    # Add stocks
    watchlist.add_symbol("005930")  # Samsung
    watchlist.add_symbol("035420")  # NAVER
"""

from sqlalchemy import Column, String, Integer, DateTime, Boolean, Index, ForeignKey, Table
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from shared.database.models.base import Base


# Association table for watchlist-stock many-to-many relationship
watchlist_items = Table(
    'watchlist_items',
    Base.metadata,
    Column('watchlist_id', Integer, ForeignKey('watchlists.watchlist_id', ondelete='CASCADE'), primary_key=True),
    Column('symbol', String(20), primary_key=True),
    Column('added_at', DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column('sort_order', Integer, default=0),  # For manual ordering
    Index('idx_watchlist_symbol', 'watchlist_id', 'symbol'),
)


class Watchlist(Base):
    """
    User watchlist for organizing stocks
    
    Allows users to create multiple custom watchlists
    """
    
    __tablename__ = "watchlists"
    
    # Primary key
    watchlist_id = Column(Integer, primary_key=True, autoincrement=True)
    
    # User
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Watchlist info
    name = Column(String(100), nullable=False)
    description = Column(String(500), nullable=True)
    color = Column(String(7), nullable=True)  # Hex color code #RRGGBB
    icon = Column(String(50), nullable=True)  # Icon name or emoji
    
    # Display order
    sort_order = Column(Integer, default=0)
    
    # Metadata
    is_default = Column(Boolean, default=False)  # Default watchlist
    is_public = Column(Boolean, default=False)  # Shared with other users
    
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
    
    # Indexes
    __table_args__ = (
        Index('idx_user_watchlists', 'user_id', 'sort_order'),
    )
    
    def __repr__(self):
        return f"<Watchlist(id={self.watchlist_id}, user={self.user_id}, name='{self.name}')>"
    
    def to_dict(self, include_items: bool = False):
        """Convert to dictionary"""
        result = {
            "watchlist_id": self.watchlist_id,
            "user_id": self.user_id,
            "name": self.name,
            "description": self.description,
            "color": self.color,
            "icon": self.icon,
            "sort_order": self.sort_order,
            "is_default": self.is_default,
            "is_public": self.is_public,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        
        if include_items:
            # Would need to query watchlist_items table
            result["symbols"] = []
            result["item_count"] = 0
        
        return result



