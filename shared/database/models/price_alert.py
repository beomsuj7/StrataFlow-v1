"""
Price Alert Model

User-defined price condition notifications.
Each alert monitors a specific symbol and triggers when price crosses
the target threshold (above or below).

Conditions:
- ABOVE: trigger when price >= target_price
- BELOW: trigger when price <= target_price
- PERCENT_UP: trigger when price rises by target_price percent from creation
- PERCENT_DOWN: trigger when price drops by target_price percent from creation

Example:
    alert = PriceAlertModel(
        user_id=1,
        symbol="005930",
        condition="ABOVE",
        target_price=80000,
        note="Samsung breaking resistance"
    )
"""

from sqlalchemy import Column, String, Integer, DateTime, Boolean, Index, ForeignKey, NUMERIC
from sqlalchemy.sql import func

from shared.database.models.base import Base


class PriceAlertModel(Base):
    __tablename__ = "price_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    symbol = Column(String(20), nullable=False)
    condition = Column(String(20), nullable=False)  # ABOVE / BELOW / PERCENT_UP / PERCENT_DOWN
    target_price = Column(NUMERIC(18, 4), nullable=False)
    reference_price = Column(NUMERIC(18, 4), nullable=True)  # PERCENT_UP/DOWN 기준가 (생성 시점 시장가)
    note = Column(String(200), nullable=True)

    # State
    is_active = Column(Boolean, server_default="true", nullable=False)
    is_triggered = Column(Boolean, server_default="false", nullable=False)
    triggered_at = Column(DateTime(timezone=True), nullable=True)
    triggered_price = Column(NUMERIC(18, 4), nullable=True)

    # Timestamps
    created_at = Column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        Index("idx_price_alert_user", "user_id", "is_active"),
        Index("idx_price_alert_symbol", "symbol", "is_active"),
    )

    def __repr__(self) -> str:
        return (
            f"<PriceAlert(id={self.id}, symbol={self.symbol}, "
            f"condition={self.condition}, target={self.target_price}, "
            f"active={self.is_active}, triggered={self.is_triggered})>"
        )
