"""
Fat Finger Protection

주문 ?량/금액???정???계치? ?으?주문??거??여 ?수(Fat Finger)?방??는 로직???공?니??

Fat Finger Error:
- ?보???력 ?수?과도??주문 발생
- ?? 10???1000? $100 ??$10,000
- ?식간에 ???실 발생 가??

보호 기?:
1. ???기?: ?일 주문 금액 ?도
2. 비율 기?: 계좌 ?고 ??비율
3. ?량 기?: ?소 거래????배수
4. 빈도 기?: 짧? ?간 ??과도??주문

?용 ?략:
- ?계?초과 ??주문 거?
- 경고 메시지 출력
- 2?계 ?인 (?션)
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional, List, Dict, Any
from enum import Enum
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class OrderSide(Enum):
    """주문 방향"""
    BUY = "buy"
    SELL = "sell"


class ValidationResult(Enum):
    """(docstring)"""
    APPROVED = "approved"  # ?인
    REJECTED = "rejected"  # 거?
    WARNING = "warning"  # 경고 (?인 but 주의 ?요)


@dataclass
class OrderValidation:
    """(docstring)"""
    result: ValidationResult
    symbol: str
    side: OrderSide
    quantity: Decimal
    price: Optional[Decimal]
    total_value: Optional[Decimal]
    violations: List[str]  # ?반 ?항
    warnings: List[str]  # 경고 ?항


@dataclass
class FatFingerConfig:
    """(docstring)"""
    # ????도
    max_order_value: Decimal = Decimal("50000")  # ?일 주문 최? 금액 ($)
    max_order_quantity: Decimal = Decimal("1000")  # ?일 주문 최? ?량
    
    # 비율 ?도
    max_order_percentage: Decimal = Decimal("20")  # 계좌 ??최? 비율 (%)
    
    # 빈도 ?한
    max_orders_per_minute: int = 10  # 분당 최? 주문 ??
    max_total_value_per_minute: Decimal = Decimal("100000")  # 분당 최? 거래 금액
    
    # ?균 ??배수
    max_quantity_multiplier: Decimal = Decimal("10")  # ?균 ?량??X?
    
    # 경고 ?? (거? ??경고)
    warning_percentage: Decimal = Decimal("15")  # 계좌 ??경고 비율 (%)
    
    enable_protection: bool = True


@dataclass
class OrderRecord:
    """주문 기록"""
    timestamp: datetime
    symbol: str
    side: OrderSide
    quantity: Decimal
    price: Optional[Decimal]
    total_value: Optional[Decimal]


class OrderStatistics:
    """(docstring)"""
    
    def __init__(self):
        self.order_history: Dict[str, List[Decimal]] = {}  # {symbol: [quantities]}
    
    def record_order(self, symbol: str, quantity: Decimal):
        """주문 기록"""
        if symbol not in self.order_history:
            self.order_history[symbol] = []
        
        self.order_history[symbol].append(Decimal(str(quantity)))
    
    def get_average_quantity(self, symbol: str) -> Decimal:
        """(docstring)"""
        if symbol not in self.order_history or not self.order_history[symbol]:
            return Decimal("0")
        
        return sum(self.order_history[symbol]) / len(self.order_history[symbol])
    
    def get_max_quantity(self, symbol: str) -> Decimal:
        """(docstring)"""
        if symbol not in self.order_history or not self.order_history[symbol]:
            return Decimal("0")
        
        return max(self.order_history[symbol])


class FatFingerProtection:
    """Fat Finger 보호"""
    
    def __init__(
        self,
        config: FatFingerConfig,
        account_balance: Decimal,
    ):
        """
        Args:
            config: Fat Finger 보호 ?정
            account_balance: 계좌 ?고
        """
        self.config = config
        self.account_balance = Decimal(str(account_balance))
        self.statistics = OrderStatistics()
        
        self.recent_orders: List[OrderRecord] = []
        
        # ?계
        self.total_validations = 0
        self.approved_orders = 0
        self.rejected_orders = 0
        self.warning_orders = 0
    
    def validate_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        price: Optional[Decimal] = None,
    ) -> OrderValidation:
        """
        주문 검?
        
        Args:
            symbol: 종목 코드
            side: 주문 방향
            quantity: ?량
            price: 가?(?장가 주문 ??None)
        
        Returns:
            주문 검?결과
        """
        self.total_validations += 1
        
        violations = []
        warnings = []
        
        # Coerce inputs to Decimal for consistent arithmetic
        quantity = Decimal(str(quantity))
        if price is not None:
            price = Decimal(str(price))
        
        # ?금액 계산
        if price is not None:
            total_value = quantity * price
        else:
            # ?장가 주문 ?? 최근 거래가?기??로 추정
            # ?재가?가?올 ???으??량 기반 검증만 ?행
            total_value = Decimal("0")  # 가?미확????0?로 처리
        
        if not self.config.enable_protection:
            return OrderValidation(
                result=ValidationResult.APPROVED,
                symbol=symbol,
                side=side,
                quantity=quantity,
                price=price,
                total_value=total_value,
                violations=[],
                warnings=[],
            )
        
        # Zero balance check (can't buy with no money)
        if side == OrderSide.BUY and self.account_balance <= Decimal("0"):
            violations.append(
                "Cannot place buy order with zero account balance"
            )
        
        # 1. ????도 체크
        if total_value is not None and total_value > self.config.max_order_value:
            violations.append(
                f"Order value ${total_value:.2f} exceeds limit "
                f"${self.config.max_order_value:.2f}"
            )
        
        if quantity > self.config.max_order_quantity:
            violations.append(
                f"Order quantity {quantity} exceeds limit "
                f"{self.config.max_order_quantity}"
            )
        
        # 2. 비율 ?도 체크
        if total_value is not None and total_value > Decimal("0") and self.account_balance > Decimal("0"):  # Zero division 방?
            order_percentage = (total_value / self.account_balance) * Decimal("100")
            
            if order_percentage > self.config.max_order_percentage:
                violations.append(
                    f"Order {order_percentage:.2f}% of account exceeds limit "
                    f"{self.config.max_order_percentage}%"
                )
            elif order_percentage > self.config.warning_percentage:
                warnings.append(
                    f"Order {order_percentage:.2f}% of account exceeds warning level "
                    f"{self.config.warning_percentage}%"
                )
        
        # 3. ?균 ??배수 체크
        avg_quantity = self.statistics.get_average_quantity(symbol)
        
        if avg_quantity > Decimal("0"):
            multiplier = quantity / avg_quantity
            
            if multiplier > self.config.max_quantity_multiplier:
                violations.append(
                    f"Order quantity {quantity} is {multiplier:.1f}x average "
                    f"({avg_quantity:.2f}), exceeds limit {self.config.max_quantity_multiplier}x"
                )
        
        # 4. 빈도 ?한 체크
        now = datetime.now(KST)
        one_minute_ago = now - timedelta(minutes=1)
        
        recent_orders_in_minute = [
            order for order in self.recent_orders
            if order.timestamp > one_minute_ago
        ]
        
        if len(recent_orders_in_minute) >= self.config.max_orders_per_minute:
            violations.append(
                f"Too many orders in last minute: {len(recent_orders_in_minute)} "
                f">= {self.config.max_orders_per_minute}"
            )
        
        total_value_in_minute = sum(
            (order.total_value for order in recent_orders_in_minute if order.total_value is not None),
            Decimal("0"),
        )
        
        effective_total = total_value if total_value is not None else Decimal("0")
        if total_value_in_minute + effective_total > self.config.max_total_value_per_minute:
            violations.append(
                f"Total order value in last minute ${total_value_in_minute + effective_total:.2f} "
                f"exceeds limit ${self.config.max_total_value_per_minute:.2f}"
            )
        
        # 결과 결정
        if violations:
            result = ValidationResult.REJECTED
            self.rejected_orders += 1
            
            logger.warning(
                f"Order REJECTED: {symbol} {side.value} {quantity} @ ${price} - "
                f"Violations: {', '.join(violations)}"
            )
        elif warnings:
            result = ValidationResult.WARNING
            self.warning_orders += 1
            
            logger.warning(
                f"Order WARNING: {symbol} {side.value} {quantity} @ ${price} - "
                f"Warnings: {', '.join(warnings)}"
            )
        else:
            result = ValidationResult.APPROVED
            self.approved_orders += 1
        
        # ?인??주문 기록
        if result in [ValidationResult.APPROVED, ValidationResult.WARNING]:
            self._record_order(symbol, side, quantity, price, total_value, now)
        
        return OrderValidation(
            result=result,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            total_value=total_value,
            violations=violations,
            warnings=warnings,
        )
    
    def _record_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        price: Optional[Decimal],
        total_value: Optional[Decimal],
        timestamp: datetime,
    ):
        """주문 기록"""
        # ?계 ?데?트
        self.statistics.record_order(symbol, quantity)
        
        # 최근 주문 기록
        order = OrderRecord(
            timestamp=timestamp,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=price,
            total_value=total_value,
        )
        
        self.recent_orders.append(order)
        
        # ?래??기록 ?거 (1?간 ?상)
        one_hour_ago = timestamp - timedelta(hours=1)
        self.recent_orders = [
            order for order in self.recent_orders
            if order.timestamp > one_hour_ago
        ]
    
    def update_account_balance(self, balance: Decimal):
        """(docstring)"""
        self.account_balance = Decimal(str(balance))
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        approval_rate = (
            Decimal(str(self.approved_orders)) / Decimal(str(self.total_validations)) * Decimal("100")
            if self.total_validations > 0
            else Decimal("0")
        )
        
        rejection_rate = (
            Decimal(str(self.rejected_orders)) / Decimal(str(self.total_validations)) * Decimal("100")
            if self.total_validations > 0
            else Decimal("0")
        )
        
        return {
            "total_validations": self.total_validations,
            "approved_orders": self.approved_orders,
            "rejected_orders": self.rejected_orders,
            "warning_orders": self.warning_orders,
            "approval_rate": approval_rate,
            "rejection_rate": rejection_rate,
            "recent_orders_count": len(self.recent_orders),
        }


def create_fat_finger_protection(
    max_order_value: Decimal = Decimal("50000"),
    max_order_percentage: Decimal = Decimal("20"),
    max_orders_per_minute: int = 10,
    account_balance: Decimal = Decimal("100000"),
    enable_protection: bool = True,
) -> FatFingerProtection:
    """
    Fat Finger 보호 ?성 (?토??수)
    
    Args:
        max_order_value: ?일 주문 최? 금액
        max_order_percentage: 계좌 ??최? 비율
        max_orders_per_minute: 분당 최? 주문 ??
        account_balance: 계좌 ?고
        enable_protection: 보호 ?성??
    
    Returns:
        FatFingerProtection
    """
    config = FatFingerConfig(
        max_order_value=max_order_value,
        max_order_percentage=max_order_percentage,
        max_orders_per_minute=max_orders_per_minute,
        enable_protection=enable_protection,
    )
    
    return FatFingerProtection(
        config=config,
        account_balance=account_balance,
    )
