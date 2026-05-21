"""
Price Alert Repository Interface

리포지토리 계약 정의 -- 가격 알림의 영속성을 추상화한다.
Domain 계층이므로 인프라 의존성이 없다.
"""
from abc import ABC, abstractmethod
from typing import List, Optional

from ..entities.price_alert import PriceAlert


class IPriceAlertRepository(ABC):
    """가격 알림 영속성 인터페이스."""

    @abstractmethod
    async def create(self, alert: PriceAlert) -> PriceAlert:
        """새 가격 알림을 생성한다.

        Args:
            alert: 생성할 가격 알림 엔티티.

        Returns:
            ID가 할당된 가격 알림 엔티티.
        """
        ...

    @abstractmethod
    async def get_by_id(self, alert_id: int, user_id: int) -> Optional[PriceAlert]:
        """ID로 가격 알림을 조회한다.

        Args:
            alert_id: 알림 ID.
            user_id: 소유자 사용자 ID (권한 검증).

        Returns:
            가격 알림 엔티티 또는 None.
        """
        ...

    @abstractmethod
    async def list_by_user(
        self,
        user_id: int,
        *,
        filter_status: Optional[str] = None,
        symbol: Optional[str] = None,
    ) -> List[PriceAlert]:
        """사용자별 가격 알림 목록을 조회한다.

        Args:
            user_id: 사용자 ID.
            filter_status: 상태 필터 (active, triggered, inactive, all).
            symbol: 종목 코드 필터.

        Returns:
            가격 알림 엔티티 목록 (최신순 정렬).
        """
        ...

    @abstractmethod
    async def count_active_by_user(self, user_id: int) -> int:
        """사용자의 활성 알림 개수를 반환한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            활성 알림 개수.
        """
        ...

    @abstractmethod
    async def get_summary(self, user_id: int) -> dict:
        """사용자의 알림 상태별 카운트 요약을 반환한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            total, active, triggered, inactive 키를 가진 딕셔너리.
        """
        ...

    @abstractmethod
    async def update(self, alert: PriceAlert) -> PriceAlert:
        """기존 가격 알림을 갱신한다.

        Args:
            alert: 갱신된 가격 알림 엔티티.

        Returns:
            갱신 후의 가격 알림 엔티티.
        """
        ...

    @abstractmethod
    async def list_active_for_symbol(self, symbol: str) -> List[PriceAlert]:
        """특정 종목의 모든 활성(미트리거) 알림을 반환한다.

        Args:
            symbol: 종목 코드.

        Returns:
            해당 종목의 활성 PriceAlert 엔티티 목록 (전체 사용자 대상).
        """
        ...

    @abstractmethod
    async def delete(self, alert_id: int, user_id: int) -> bool:
        """가격 알림을 영구 삭제한다.

        Args:
            alert_id: 알림 ID.
            user_id: 소유자 사용자 ID (권한 검증).

        Returns:
            삭제 성공 여부.
        """
        ...
