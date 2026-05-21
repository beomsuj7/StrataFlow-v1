"""
Watchlist Domain Entity

사용자의 관심종목 그룹을 표현하는 순수 도메인 엔티티.
외부 의존성 없이 비즈니스 불변식(invariants)을 보장한다.

Business Rules:
  - 사용자당 최대 MAX_WATCHLISTS개의 관심목록 그룹
  - 각 그룹은 최대 MAX_SYMBOLS_PER_LIST개의 종목을 포함
  - 종목 코드는 비어 있지 않고, 대문자로 정규화
  - 그룹 이름은 1~100자, 중복 불가(서비스 레벨에서 검증)
  - 기본 관심목록('default')은 삭제 불가
  - 색상은 #RRGGBB 형식이거나 None
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


# ============================================================================
# CONSTANTS
# ============================================================================

MAX_WATCHLISTS_PER_USER = 20
MAX_SYMBOLS_PER_LIST = 100
DEFAULT_LIST_ID = "default"
DEFAULT_COLOR = "#6B7280"
DEFAULT_SYMBOLS: List[str] = ["005930", "000660", "005380", "035720"]
COLOR_PATTERN = re.compile(r"^#[0-9a-fA-F]{6}$")


# ============================================================================
# VALUE OBJECTS
# ============================================================================

@dataclass(frozen=True)
class WatchlistSymbol:
    """관심목록 종목 -- 불변 값 객체."""

    symbol: str
    added_at: datetime = field(default_factory=_now_kst)
    sort_order: int = 0

    def __post_init__(self) -> None:
        if not self.symbol or not self.symbol.strip():
            raise ValueError("종목 코드는 비어 있을 수 없습니다")
        # Normalize uppercase via object.__setattr__ (frozen)
        object.__setattr__(self, "symbol", self.symbol.strip().upper())


# ============================================================================
# AGGREGATE ROOT
# ============================================================================

@dataclass
class WatchlistGroup:
    """사용자 관심목록 그룹 -- 종목 목록을 관리하는 Aggregate Root.

    Attributes:
        list_id: 고유 식별자 ('default' 또는 UUID 단축)
        user_id: 소유 사용자 ID
        name: 그룹 표시 이름
        description: 선택적 설명
        color: 16진수 색상 (#RRGGBB)
        icon: 아이콘 이름/이모지
        symbols: 종목 목록 (순서 유지)
        is_default: 기본 관심목록 여부
        created_at: 생성 시각
        updated_at: 최종 수정 시각
    """

    list_id: str
    user_id: int
    name: str
    description: Optional[str] = None
    color: str = DEFAULT_COLOR
    icon: Optional[str] = None
    symbols: List[WatchlistSymbol] = field(default_factory=list)
    is_default: bool = False
    created_at: datetime = field(default_factory=_now_kst)
    updated_at: datetime = field(default_factory=_now_kst)

    # ------------------------------------------------------------------
    # VALIDATION
    # ------------------------------------------------------------------

    def validate(self) -> None:
        """불변식을 검증하고 위반 시 ValueError를 발생시킨다."""
        if not self.list_id or not self.list_id.strip():
            raise ValueError("list_id는 비어 있을 수 없습니다")
        if not self.name or not self.name.strip():
            raise ValueError("관심목록 이름은 비어 있을 수 없습니다")
        if len(self.name) > 100:
            raise ValueError("관심목록 이름은 100자를 초과할 수 없습니다")
        if self.description and len(self.description) > 500:
            raise ValueError("설명은 500자를 초과할 수 없습니다")
        if self.color and not COLOR_PATTERN.match(self.color):
            raise ValueError(f"유효하지 않은 색상 형식: {self.color} (#RRGGBB)")
        if len(self.symbols) > MAX_SYMBOLS_PER_LIST:
            raise ValueError(
                f"관심목록에 최대 {MAX_SYMBOLS_PER_LIST}개 종목만 추가할 수 있습니다"
            )

    # ------------------------------------------------------------------
    # BUSINESS LOGIC
    # ------------------------------------------------------------------

    def add_symbol(self, symbol: str) -> bool:
        """종목을 추가한다. 중복이면 False, 성공이면 True.

        Args:
            symbol: 종목 코드 (자동 대문자 변환).

        Returns:
            추가 성공 여부.

        Raises:
            ValueError: 종목 수 초과 시.
        """
        normalized = symbol.strip().upper()
        if not normalized:
            raise ValueError("종목 코드는 비어 있을 수 없습니다")

        # Duplicate check
        if any(s.symbol == normalized for s in self.symbols):
            return False

        if len(self.symbols) >= MAX_SYMBOLS_PER_LIST:
            raise ValueError(
                f"관심목록에 최대 {MAX_SYMBOLS_PER_LIST}개 종목만 추가할 수 있습니다"
            )

        ws = WatchlistSymbol(symbol=normalized, sort_order=len(self.symbols))
        self.symbols.append(ws)
        self._touch()
        return True

    def remove_symbol(self, symbol: str) -> bool:
        """종목을 제거한다. 없으면 False.

        Args:
            symbol: 종목 코드.

        Returns:
            제거 성공 여부.
        """
        normalized = symbol.strip().upper()
        before = len(self.symbols)
        self.symbols = [s for s in self.symbols if s.symbol != normalized]
        if len(self.symbols) < before:
            self._touch()
            return True
        return False

    def has_symbol(self, symbol: str) -> bool:
        """특정 종목이 포함되어 있는지 확인한다."""
        normalized = symbol.strip().upper()
        return any(s.symbol == normalized for s in self.symbols)

    def get_symbol_codes(self) -> List[str]:
        """종목 코드 리스트를 반환한다 (순서 유지)."""
        return [s.symbol for s in sorted(self.symbols, key=lambda x: x.sort_order)]

    @property
    def count(self) -> int:
        """종목 수를 반환한다."""
        return len(self.symbols)

    def update_info(
        self,
        name: Optional[str] = None,
        description: Optional[str] = None,
        color: Optional[str] = None,
        icon: Optional[str] = None,
    ) -> None:
        """그룹 정보를 업데이트한다.

        Args:
            name: 새 이름 (None이면 유지).
            description: 새 설명.
            color: 새 색상 (#RRGGBB).
            icon: 새 아이콘.

        Raises:
            ValueError: 유효성 검증 실패 시.
        """
        if name is not None:
            if not name.strip():
                raise ValueError("관심목록 이름은 비어 있을 수 없습니다")
            if len(name) > 100:
                raise ValueError("관심목록 이름은 100자를 초과할 수 없습니다")
            self.name = name
        if description is not None:
            if len(description) > 500:
                raise ValueError("설명은 500자를 초과할 수 없습니다")
            self.description = description
        if color is not None:
            if not COLOR_PATTERN.match(color):
                raise ValueError(f"유효하지 않은 색상 형식: {color}")
            self.color = color
        if icon is not None:
            self.icon = icon
        self._touch()

    # ------------------------------------------------------------------
    # FACTORY
    # ------------------------------------------------------------------

    @staticmethod
    def create_default(user_id: int) -> "WatchlistGroup":
        """사용자의 기본 관심목록을 생성한다.

        Args:
            user_id: 사용자 ID.

        Returns:
            기본 종목이 포함된 WatchlistGroup.
        """
        now = _now_kst()
        symbols = [
            WatchlistSymbol(symbol=s, added_at=now, sort_order=i)
            for i, s in enumerate(DEFAULT_SYMBOLS)
        ]
        return WatchlistGroup(
            list_id=DEFAULT_LIST_ID,
            user_id=user_id,
            name="My Watchlist",
            description="Default watchlist",
            color="#3B82F6",
            icon="star",
            symbols=symbols,
            is_default=True,
            created_at=now,
            updated_at=now,
        )

    # ------------------------------------------------------------------
    # INTERNALS
    # ------------------------------------------------------------------

    def _touch(self) -> None:
        """updated_at 타임스탬프를 갱신한다."""
        self.updated_at = _now_kst()

    def __repr__(self) -> str:
        return (
            f"WatchlistGroup(list_id={self.list_id!r}, name={self.name!r}, "
            f"user_id={self.user_id}, count={self.count})"
        )
