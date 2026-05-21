"""
Price Alert Repository -- SQLAlchemy 구현

Infrastructure 계층: IPriceAlertRepository 인터페이스의 DB 구현체.
"""
from decimal import Decimal
from typing import List, Optional

from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.core.exceptions import DatabaseError
from shared.core.logger import get_logger
from shared.database.models.price_alert import PriceAlertModel
from app.domain.entities.price_alert import AlertCondition, PriceAlert
from app.domain.repositories.price_alert_repository import IPriceAlertRepository

logger = get_logger(__name__)


class PriceAlertRepository(IPriceAlertRepository):
    """IPriceAlertRepository의 SQLAlchemy 구현체.

    Args:
        session: 비동기 SQLAlchemy 세션.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, alert: PriceAlert) -> PriceAlert:
        """새 가격 알림을 DB에 생성한다."""
        try:
            model = PriceAlertModel(
                user_id=alert.user_id,
                symbol=alert.symbol.upper(),
                condition=alert.condition.value,
                target_price=alert.target_price,
                reference_price=alert.reference_price,
                note=alert.note,
                is_active=alert.is_active,
                is_triggered=alert.is_triggered,
            )
            self._session.add(model)
            await self._session.commit()
            await self._session.refresh(model)

            logger.info(
                "가격 알림 생성 완료",
                alert_id=model.id,
                symbol=model.symbol,
                condition=model.condition,
            )
            return self._to_entity(model)

        except Exception as e:
            await self._session.rollback()
            logger.error("가격 알림 생성 실패", error=str(e))
            raise DatabaseError(f"가격 알림 생성 실패: {e}") from e

    async def get_by_id(self, alert_id: int, user_id: int) -> Optional[PriceAlert]:
        """ID와 사용자로 가격 알림을 조회한다."""
        result = await self._session.execute(
            select(PriceAlertModel).where(
                and_(
                    PriceAlertModel.id == alert_id,
                    PriceAlertModel.user_id == user_id,
                )
            )
        )
        model = result.scalar_one_or_none()
        return self._to_entity(model) if model else None

    async def list_by_user(
        self,
        user_id: int,
        *,
        filter_status: Optional[str] = None,
        symbol: Optional[str] = None,
    ) -> List[PriceAlert]:
        """사용자별 가격 알림 목록을 조회한다."""
        query = select(PriceAlertModel).where(
            PriceAlertModel.user_id == user_id
        )

        if filter_status == "active":
            query = query.where(
                and_(
                    PriceAlertModel.is_active == True,  # noqa: E712
                    PriceAlertModel.is_triggered == False,  # noqa: E712
                )
            )
        elif filter_status == "triggered":
            query = query.where(PriceAlertModel.is_triggered == True)  # noqa: E712
        elif filter_status == "inactive":
            query = query.where(PriceAlertModel.is_active == False)  # noqa: E712

        if symbol:
            query = query.where(PriceAlertModel.symbol == symbol.upper())

        query = query.order_by(desc(PriceAlertModel.created_at))

        result = await self._session.execute(query)
        models = result.scalars().all()
        return [self._to_entity(m) for m in models]

    async def count_active_by_user(self, user_id: int) -> int:
        """사용자의 활성 알림 개수를 반환한다."""
        result = await self._session.execute(
            select(func.count(PriceAlertModel.id)).where(
                and_(
                    PriceAlertModel.user_id == user_id,
                    PriceAlertModel.is_active == True,  # noqa: E712
                )
            )
        )
        return result.scalar() or 0

    async def get_summary(self, user_id: int) -> dict:
        """사용자의 알림 상태별 카운트 요약을 반환한다."""
        result = await self._session.execute(
            select(
                func.count(PriceAlertModel.id).label("total"),
                func.count(PriceAlertModel.id)
                .filter(
                    and_(
                        PriceAlertModel.is_active == True,  # noqa: E712
                        PriceAlertModel.is_triggered == False,  # noqa: E712
                    )
                )
                .label("active"),
                func.count(PriceAlertModel.id)
                .filter(PriceAlertModel.is_triggered == True)  # noqa: E712
                .label("triggered"),
                func.count(PriceAlertModel.id)
                .filter(PriceAlertModel.is_active == False)  # noqa: E712
                .label("inactive"),
            ).where(PriceAlertModel.user_id == user_id)
        )
        row = result.first()
        return {
            "total": row.total if row else 0,
            "active": row.active if row else 0,
            "triggered": row.triggered if row else 0,
            "inactive": row.inactive if row else 0,
        }

    async def update(self, alert: PriceAlert) -> PriceAlert:
        """기존 가격 알림을 갱신한다."""
        try:
            result = await self._session.execute(
                select(PriceAlertModel).where(
                    and_(
                        PriceAlertModel.id == alert.id,
                        PriceAlertModel.user_id == alert.user_id,
                    )
                )
            )
            model = result.scalar_one_or_none()
            if not model:
                raise DatabaseError(f"알림을 찾을 수 없습니다: {alert.id}")

            model.target_price = alert.target_price
            model.note = alert.note
            model.is_active = alert.is_active
            model.is_triggered = alert.is_triggered
            model.triggered_at = alert.triggered_at
            model.triggered_price = alert.triggered_price

            await self._session.commit()
            await self._session.refresh(model)
            return self._to_entity(model)

        except DatabaseError:
            raise
        except Exception as e:
            await self._session.rollback()
            logger.error("가격 알림 갱신 실패", error=str(e))
            raise DatabaseError(f"가격 알림 갱신 실패: {e}") from e

    async def list_active_for_symbol(self, symbol: str) -> List[PriceAlert]:
        """특정 종목의 모든 활성(미트리거) 알림을 반환한다 (전체 사용자 대상)."""
        result = await self._session.execute(
            select(PriceAlertModel).where(
                and_(
                    PriceAlertModel.symbol == symbol.upper(),
                    PriceAlertModel.is_active == True,  # noqa: E712
                    PriceAlertModel.is_triggered == False,  # noqa: E712
                )
            )
        )
        models = result.scalars().all()
        return [self._to_entity(m) for m in models]

    async def delete(self, alert_id: int, user_id: int) -> bool:
        """가격 알림을 영구 삭제한다."""
        try:
            result = await self._session.execute(
                select(PriceAlertModel).where(
                    and_(
                        PriceAlertModel.id == alert_id,
                        PriceAlertModel.user_id == user_id,
                    )
                )
            )
            model = result.scalar_one_or_none()
            if not model:
                return False

            await self._session.delete(model)
            await self._session.commit()

            logger.info("가격 알림 삭제 완료", alert_id=alert_id, user_id=user_id)
            return True

        except Exception as e:
            await self._session.rollback()
            logger.error("가격 알림 삭제 실패", error=str(e))
            raise DatabaseError(f"가격 알림 삭제 실패: {e}") from e

    @staticmethod
    def _to_entity(model: PriceAlertModel) -> PriceAlert:
        """ORM 모델을 도메인 엔티티로 변환한다."""
        return PriceAlert(
            id=model.id,
            user_id=model.user_id,
            symbol=model.symbol,
            condition=AlertCondition(model.condition),
            target_price=Decimal(str(model.target_price)) if model.target_price else Decimal("0"),
            reference_price=(
                Decimal(str(model.reference_price)) if model.reference_price else None
            ),
            note=model.note,
            is_active=model.is_active,
            is_triggered=model.is_triggered,
            triggered_at=model.triggered_at,
            triggered_price=(
                Decimal(str(model.triggered_price)) if model.triggered_price else None
            ),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )
