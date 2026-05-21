"""
Pyramiding Logic

?익 발생 ??불??Pyramiding) ?용 ?수 ?비중 조절 로직???공?니??

불??Pyramiding)?:
- ?익??발생?????에 추??진입?여 ???을 ???는 ?략
- ?렌?? 지?될 ???익??극??하??방법
- 리스?? 추? 진입 ??반전 ???실 ??

불??규칙:
1. 추? 진입? 기존 ???이 ?익 ?태???만 ?용
2. 추? 진입 ?수 ?한 (?? 최? 3??
3. 추? 진입 ???????기 감소 (?? 100% -> 75% -> 50%)
4. ?균 진입가?추적?여 ?체 ?익?계산
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, List, Dict
from enum import Enum
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class PositionSide(Enum):
    """(docstring)"""
    LONG = "long"
    SHORT = "short"


@dataclass
class PyramidEntry:
    """(docstring)"""
    entry_id: str
    timestamp: datetime
    price: Decimal
    quantity: float
    entry_number: int  # 1, 2, 3, ...


@dataclass
class Position:
    """(docstring)"""
    symbol: str
    side: PositionSide
    total_quantity: float
    average_price: Decimal
    entries: List[PyramidEntry] = field(default_factory=list)
    current_price: Optional[Decimal] = None
    
    def __post_init__(self):
        if not isinstance(self.average_price, Decimal):
            self.average_price = Decimal(str(self.average_price))
        if self.current_price is not None and not isinstance(self.current_price, Decimal):
            self.current_price = Decimal(str(self.current_price))
        for entry in self.entries:
            if not isinstance(entry.price, Decimal):
                entry.price = Decimal(str(entry.price))
    
    @property
    def unrealized_pnl(self) -> Decimal:
        """(docstring)"""
        if self.current_price is None:
            return Decimal("0")
        
        _qty = Decimal(str(self.total_quantity))
        if self.side == PositionSide.LONG:
            return (self.current_price - self.average_price) * _qty
        else:  # SHORT
            return (self.average_price - self.current_price) * _qty
    
    @property
    def unrealized_pnl_percentage(self) -> float:
        """(docstring)"""
        if self.current_price is None:
            return 0.0
        if self.average_price == 0:
            return 0.0
        
        if self.side == PositionSide.LONG:
            return float(((self.current_price - self.average_price) / self.average_price) * 100)
        else:  # SHORT
            return float(((self.average_price - self.current_price) / self.average_price) * 100)


@dataclass
class PyramidingConfig:
    """(docstring)"""
    max_entries: int = 3  # 최? 진입 ?수
    min_profit_percentage: float = 2.0  # 추? 진입 최소 ?익?(%)
    size_reduction_factor: float = 0.75  # ?????기 감소 비율
    price_gap_percentage: float = 1.0  # 추? 진입 가??(%)


class PyramidingManager:
    """(docstring)"""
    
    def __init__(
        self,
        config: Optional[PyramidingConfig] = None,
    ):
        """
        Args:
            config: 불???정
        """
        self.config = config or PyramidingConfig()
        self.positions: Dict[str, Position] = {}
        self.entry_counter = 0
        
        # ?계
        self.total_pyramid_entries = 0
        self.successful_pyramids = 0  # ?체 ?익?로 ?
        self.failed_pyramids = 0  # ?체 ?실??
    
    def can_add_position(
        self,
        symbol: str,
        current_price: Decimal,
    ) -> bool:
        """
        추? 진입 가????
        
        Args:
            symbol: 종목 코드
            current_price: ?재 가?
        
        Returns:
            추? 진입 가????
        """
        if symbol not in self.positions:
            return False
        
        _price = current_price if isinstance(current_price, Decimal) else Decimal(str(current_price))
        position = self.positions[symbol]
        position.current_price = _price
        
        # 최? 진입 ?수 초과
        if len(position.entries) >= self.config.max_entries:
            logger.debug(f"{symbol}: Max entries reached ({self.config.max_entries})")
            return False
        
        # ?익 체크
        if position.unrealized_pnl_percentage < self.config.min_profit_percentage:
            logger.debug(
                f"{symbol}: Insufficient profit "
                f"({position.unrealized_pnl_percentage:.2f}% < "
                f"{self.config.min_profit_percentage}%)"
            )
            return False
        
        # 가??체크 (마??진입가 ??
        if position.entries:
            last_entry = position.entries[-1]
            price_change_pct = abs((_price - last_entry.price) / last_entry.price) * 100
            
            if price_change_pct < self.config.price_gap_percentage:
                logger.debug(
                    f"{symbol}: Insufficient price gap "
                    f"({price_change_pct:.2f}% < {self.config.price_gap_percentage}%)"
                )
                return False
        
        return True
    
    def add_initial_position(
        self,
        symbol: str,
        side: PositionSide,
        price: Decimal,
        quantity: float,
    ) -> Position:
        """
        초기 ????진입
        
        Args:
            symbol: 종목 코드
            side: ????방향
            price: 진입 가?
            quantity: ?량
        
        Returns:
            ?성??????
        """
        self.entry_counter += 1
        
        _price = price if isinstance(price, Decimal) else Decimal(str(price))
        
        entry = PyramidEntry(
            entry_id=f"ENTRY{self.entry_counter}",
            timestamp=datetime.now(KST),
            price=_price,
            quantity=quantity,
            entry_number=1,
        )
        
        position = Position(
            symbol=symbol,
            side=side,
            total_quantity=quantity,
            average_price=_price,
            entries=[entry],
            current_price=_price,
        )
        
        self.positions[symbol] = position
        
        logger.info(
            f"Initial position: {symbol} {side.value} "
            f"{quantity} @ ${price:.2f}"
        )
        
        return position
    
    def add_pyramid_position(
        self,
        symbol: str,
        current_price: Decimal,
    ) -> Optional[PyramidEntry]:
        """
        불??추? 진입
        
        Args:
            symbol: 종목 코드
            current_price: ?재 가?
        
        Returns:
            추? 진입 ?보 (?패 ??None)
        """
        if not self.can_add_position(symbol, current_price):
            return None
        
        _price = current_price if isinstance(current_price, Decimal) else Decimal(str(current_price))
        position = self.positions[symbol]
        entry_number = len(position.entries) + 1
        
        # ?????기 계산 (감소)
        initial_quantity = position.entries[0].quantity
        reduction_factor = self.config.size_reduction_factor ** (entry_number - 1)
        new_quantity = initial_quantity * reduction_factor
        
        self.entry_counter += 1
        
        entry = PyramidEntry(
            entry_id=f"ENTRY{self.entry_counter}",
            timestamp=datetime.now(KST),
            price=_price,
            quantity=new_quantity,
            entry_number=entry_number,
        )
        
        # ?????데?트
        position.entries.append(entry)
        
        # ?균 진입가 ?계??
        total_cost = sum((e.price * Decimal(str(e.quantity)) for e in position.entries), Decimal("0"))
        position.total_quantity = sum(e.quantity for e in position.entries)
        position.average_price = total_cost / Decimal(str(position.total_quantity))
        position.current_price = _price
        
        self.total_pyramid_entries += 1
        
        logger.info(
            f"Pyramid entry #{entry_number}: {symbol} "
            f"{new_quantity:.2f} @ ${current_price:.2f} "
            f"(Avg: ${position.average_price:.2f})"
        )
        
        return entry
    
    def update_position_price(
        self,
        symbol: str,
        current_price: Decimal,
    ) -> None:
        """(docstring)"""
        if symbol in self.positions:
            self.positions[symbol].current_price = current_price if isinstance(current_price, Decimal) else Decimal(str(current_price))
    
    def close_position(
        self,
        symbol: str,
        exit_price: Decimal,
    ) -> Optional[Position]:
        """
        ?????
        
        Args:
            symbol: 종목 코드
            exit_price: ? 가?
        
        Returns:
            ???????
        """
        if symbol not in self.positions:
            return None
        
        position = self.positions.pop(symbol)
        position.current_price = exit_price if isinstance(exit_price, Decimal) else Decimal(str(exit_price))
        
        # 최종 ?익 계산
        final_pnl = position.unrealized_pnl
        final_pnl_pct = position.unrealized_pnl_percentage
        
        # ?계 ?데?트
        if len(position.entries) > 1:  # 불???용??경우?
            if final_pnl > 0:
                self.successful_pyramids += 1
            else:
                self.failed_pyramids += 1
        
        logger.info(
            f"Position closed: {symbol} @ ${exit_price:.2f} "
            f"(PnL: ${final_pnl:.2f}, {final_pnl_pct:.2f}%)"
        )
        
        return position
    
    def get_position(self, symbol: str) -> Optional[Position]:
        """(docstring)"""
        return self.positions.get(symbol)
    
    def get_all_positions(self) -> List[Position]:
        """(docstring)"""
        return list(self.positions.values())
    
    def get_statistics(self) -> Dict[str, any]:
        """(docstring)"""
        total_pyramids = self.successful_pyramids + self.failed_pyramids
        success_rate = (
            (self.successful_pyramids / total_pyramids * 100)
            if total_pyramids > 0
            else 0.0
        )
        
        return {
            "total_pyramid_entries": self.total_pyramid_entries,
            "successful_pyramids": self.successful_pyramids,
            "failed_pyramids": self.failed_pyramids,
            "success_rate": success_rate,
            "active_positions": len(self.positions),
        }


class FixedSizePyramidingManager(PyramidingManager):
    """(docstring)"""
    
    def add_pyramid_position(
        self,
        symbol: str,
        current_price: Decimal,
    ) -> Optional[PyramidEntry]:
        """(docstring)"""
        if not self.can_add_position(symbol, current_price):
            return None
        
        _price = current_price if isinstance(current_price, Decimal) else Decimal(str(current_price))
        position = self.positions[symbol]
        entry_number = len(position.entries) + 1
        
        # ?????기 고정 (?진입??일)
        initial_quantity = position.entries[0].quantity
        new_quantity = initial_quantity
        
        self.entry_counter += 1
        
        entry = PyramidEntry(
            entry_id=f"ENTRY{self.entry_counter}",
            timestamp=datetime.now(KST),
            price=_price,
            quantity=new_quantity,
            entry_number=entry_number,
        )
        
        # ?????데?트
        position.entries.append(entry)
        
        total_cost = sum((e.price * Decimal(str(e.quantity)) for e in position.entries), Decimal("0"))
        position.total_quantity = sum(e.quantity for e in position.entries)
        position.average_price = total_cost / Decimal(str(position.total_quantity))
        position.current_price = _price
        
        self.total_pyramid_entries += 1
        
        logger.info(
            f"Fixed-size pyramid entry #{entry_number}: {symbol} "
            f"{new_quantity:.2f} @ ${current_price:.2f}"
        )
        
        return entry


def create_pyramiding_manager(
    max_entries: int = 3,
    min_profit_percentage: float = 2.0,
    size_reduction_factor: float = 0.75,
    fixed_size: bool = False,
) -> PyramidingManager:
    """
    불??관리자 ?성 (?토??수)
    
    Args:
        max_entries: 최? 진입 ?수
        min_profit_percentage: 추? 진입 최소 ?익?
        size_reduction_factor: ?????기 감소 비율
        fixed_size: 고정 ?기 ?용 ??
    
    Returns:
        PyramidingManager ?는 FixedSizePyramidingManager
    """
    config = PyramidingConfig(
        max_entries=max_entries,
        min_profit_percentage=min_profit_percentage,
        size_reduction_factor=size_reduction_factor,
    )
    
    if fixed_size:
        return FixedSizePyramidingManager(config=config)
    else:
        return PyramidingManager(config=config)
