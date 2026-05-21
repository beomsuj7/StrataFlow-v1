"""
Cancel-Replace Logic

미체?주문???정????기존 주문 취소 ?인 ???규 주문???????서 보장
(Race Condition 방?)

- ?자??취소-?주?처리
- 취소 ?인 ??
- ??아????시??로직
- 부?체결 ??처리
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional, Callable, Dict
from enum import Enum
from shared.core.logger import get_logger
from shared.core.timezone import KST


logger = get_logger(__name__)


class OrderStatus(Enum):
    """(docstring)"""
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLING = "CANCELLING"
    CANCELLED = "CANCELLED"
    CANCEL_FAILED = "CANCEL_FAILED"
    REJECTED = "REJECTED"


class OrderSide(Enum):
    """주문 방향"""
    BUY = "BUY"
    SELL = "SELL"


class ReplaceStrategy(Enum):
    """(docstring)"""
    WAIT_FOR_CANCEL = "WAIT_FOR_CANCEL"  # 취소 ?료 ?????주?
    CANCEL_AND_REPLACE = "CANCEL_AND_REPLACE"  # ?시 취소-?주?(거래??지????
    IMMEDIATE_REPLACE = "IMMEDIATE_REPLACE"  # 즉시 ?주?(?험)


@dataclass
class Order:
    """(docstring)"""
    order_id: str
    symbol: str
    side: OrderSide
    quantity: int
    price: Decimal
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: int = 0
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))


@dataclass
class CancelReplaceRequest:
    """(docstring)"""
    original_order_id: str
    new_price: Optional[Decimal] = None
    new_quantity: Optional[int] = None
    strategy: ReplaceStrategy = ReplaceStrategy.WAIT_FOR_CANCEL
    timeout_seconds: float = 30.0
    max_retries: int = 3


@dataclass
class CancelReplaceResult:
    """(docstring)"""
    success: bool
    original_order: Optional[Order]
    cancelled: bool
    new_order: Optional[Order] = None
    error: Optional[str] = None
    elapsed_seconds: float = 0.0
    retries: int = 0


class CancelReplaceError(Exception):
    """(docstring)"""
    pass


class OrderManager:
    """
    주문 관리자
    
    주문 추적 ??태 관?
    """
    
    def __init__(self):
        self.orders: Dict[str, Order] = {}
    
    def add_order(self, order: Order):
        """(docstring)"""
        self.orders[order.order_id] = order
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """주문 조회"""
        return self.orders.get(order_id)
    
    def update_order_status(self, order_id: str, status: OrderStatus, filled_quantity: Optional[int] = None):
        """(docstring)"""
        if order_id in self.orders:
            self.orders[order_id].status = status
            
            if filled_quantity is not None:
                self.orders[order_id].filled_quantity = filled_quantity


class CancelReplaceHandler:
    """
    Cancel-Replace 처리?
    
    ?전??주문 ?정 로직
    """
    
    def __init__(
        self,
        order_manager: OrderManager,
        cancel_order_func: Callable[[str], bool],
        submit_order_func: Callable[[Order], str],
        check_order_status_func: Callable[[str], OrderStatus],
        cancel_confirmation_interval: float = 0.5,  # 취소 ?인 주기 (?
    ):
        """
        Args:
            order_manager: 주문 관리자
            cancel_order_func: 주문 취소 ?수 (async)
            submit_order_func: 주문 ?출 ?수 (async)
            check_order_status_func: 주문 ?태 조회 ?수 (async)
            cancel_confirmation_interval: 취소 ?인 주기
        """
        self.order_manager = order_manager
        self.cancel_order_func = cancel_order_func
        self.submit_order_func = submit_order_func
        self.check_order_status_func = check_order_status_func
        self.cancel_confirmation_interval = cancel_confirmation_interval
        
        # ?계
        self.total_requests: int = 0
        self.successful_replacements: int = 0
        self.failed_replacements: int = 0
    
    async def cancel_and_replace(
        self,
        request: CancelReplaceRequest,
    ) -> CancelReplaceResult:
        """
        주문 취소 ???주?
        
        Args:
            request: 취소-?주??청
            
        Returns:
            처리 결과
        """
        self.total_requests += 1
        start_time = datetime.now(KST)
        
        # ?본 주문 조회
        original_order = self.order_manager.get_order(request.original_order_id)
        
        if not original_order:
            self.failed_replacements += 1
            return CancelReplaceResult(
                success=False,
                original_order=None,
                cancelled=False,
                error=f"Order {request.original_order_id} not found",
            )
        
        # ?? 체결/취소??주문? ?정 불?
        if original_order.status in [OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED]:
            self.failed_replacements += 1
            return CancelReplaceResult(
                success=False,
                original_order=original_order,
                cancelled=False,
                error=f"Order already in terminal state: {original_order.status.value}",
            )
        
        # ?략???라 처리
        if request.strategy == ReplaceStrategy.WAIT_FOR_CANCEL:
            result = await self._wait_for_cancel_strategy(request, original_order)
        elif request.strategy == ReplaceStrategy.CANCEL_AND_REPLACE:
            result = await self._cancel_and_replace_strategy(request, original_order)
        else:  # IMMEDIATE_REPLACE
            result = await self._immediate_replace_strategy(request, original_order)
        
        # 경과 ?간
        result.elapsed_seconds = (datetime.now(KST) - start_time).total_seconds()
        
        # ?계 갱신
        if result.success:
            self.successful_replacements += 1
        else:
            self.failed_replacements += 1
        
        return result
    
    async def _wait_for_cancel_strategy(
        self,
        request: CancelReplaceRequest,
        original_order: Order,
    ) -> CancelReplaceResult:
        """
        ?전??취소 ???략
        
        1. 주문 취소 ?청
        2. 취소 ?료 ?인 (?링)
        3. 취소 ?인 ???규 주문
        """
        retries = 0
        
        while retries < request.max_retries:
            try:
                # 1. 주문 취소 ?청
                logger.info(f"Cancelling order {original_order.order_id} (attempt {retries + 1})")
                
                original_order.status = OrderStatus.CANCELLING
                
                cancel_success = await self.cancel_order_func(original_order.order_id)
                
                if not cancel_success:
                    retries += 1
                    await asyncio.sleep(1.0)
                    continue
                
                # 2. 취소 ?료 ?인 (??아?까지 ?링)
                timeout = datetime.now(KST) + timedelta(seconds=request.timeout_seconds)
                
                while datetime.now(KST) < timeout:
                    status = await self.check_order_status_func(original_order.order_id)
                    
                    if status == OrderStatus.CANCELLED:
                        # 취소 ?료
                        original_order.status = OrderStatus.CANCELLED
                        logger.info(f"Order {original_order.order_id} cancelled successfully")
                        break
                    
                    elif status == OrderStatus.FILLED:
                        # 취소 ?체결??
                        original_order.status = OrderStatus.FILLED
                        
                        return CancelReplaceResult(
                            success=False,
                            original_order=original_order,
                            cancelled=False,
                            error="Order filled before cancellation",
                            retries=retries,
                        )
                    
                    elif status == OrderStatus.PARTIALLY_FILLED:
                        # 부?체결 - ?? ?량??주?
                        logger.warning(f"Order {original_order.order_id} partially filled")
                        # 계속 취소 ??
                    
                    await asyncio.sleep(self.cancel_confirmation_interval)
                else:
                    # ??아??
                    logger.error(f"Cancel confirmation timeout for {original_order.order_id}")
                    retries += 1
                    continue
                
                # 3. ?규 주문 ?출
                new_order = self._create_replacement_order(original_order, request)
                
                new_order_id = await self.submit_order_func(new_order)
                
                new_order.order_id = new_order_id
                new_order.status = OrderStatus.SUBMITTED
                
                self.order_manager.add_order(new_order)
                
                logger.info(f"Replacement order {new_order_id} submitted successfully")
                
                return CancelReplaceResult(
                    success=True,
                    original_order=original_order,
                    cancelled=True,
                    new_order=new_order,
                    retries=retries,
                )
            
            except Exception as e:
                logger.error(f"Cancel-replace error (attempt {retries + 1}): {e}")
                retries += 1
                
                if retries < request.max_retries:
                    await asyncio.sleep(2.0 ** retries)  # Exponential backoff
        
        # 최? ?시??초과
        return CancelReplaceResult(
            success=False,
            original_order=original_order,
            cancelled=False,
            error=f"Max retries ({request.max_retries}) exceeded",
            retries=retries,
        )
    
    async def _cancel_and_replace_strategy(
        self,
        request: CancelReplaceRequest,
        original_order: Order,
    ) -> CancelReplaceResult:
        """
        ?시 취소-?주??략 (거래??지???요)
        
        ?? 거래?는 atomic cancel-replace?지??
        """
        # ?제로는 거래??API??cancel_replace ?드?인???출
        # ?기?는 ???이??
        
        try:
            logger.info(f"Atomic cancel-replace for {original_order.order_id}")
            
            # 취소
            await self.cancel_order_func(original_order.order_id)
            original_order.status = OrderStatus.CANCELLED
            
            # 즉시 ?주?
            new_order = self._create_replacement_order(original_order, request)
            new_order_id = await self.submit_order_func(new_order)
            
            new_order.order_id = new_order_id
            new_order.status = OrderStatus.SUBMITTED
            
            self.order_manager.add_order(new_order)
            
            return CancelReplaceResult(
                success=True,
                original_order=original_order,
                cancelled=True,
                new_order=new_order,
            )
        
        except Exception as e:
            return CancelReplaceResult(
                success=False,
                original_order=original_order,
                cancelled=False,
                error=str(e),
            )
    
    async def _immediate_replace_strategy(
        self,
        request: CancelReplaceRequest,
        original_order: Order,
    ) -> CancelReplaceResult:
        """
        즉시 ?주??략 (?험)
        
        취소 ?인 ?이 즉시 ?주?
        - 중복 체결 ?험 ?음
        """
        logger.warning(f"Immediate replace (risky) for {original_order.order_id}")
        
        try:
            # ?주?먼?
            new_order = self._create_replacement_order(original_order, request)
            new_order_id = await self.submit_order_func(new_order)
            
            new_order.order_id = new_order_id
            new_order.status = OrderStatus.SUBMITTED
            
            self.order_manager.add_order(new_order)
            
            # ??음 취소
            await self.cancel_order_func(original_order.order_id)
            original_order.status = OrderStatus.CANCELLED
            
            return CancelReplaceResult(
                success=True,
                original_order=original_order,
                cancelled=True,
                new_order=new_order,
            )
        
        except Exception as e:
            return CancelReplaceResult(
                success=False,
                original_order=original_order,
                cancelled=False,
                error=str(e),
            )
    
    def _create_replacement_order(
        self,
        original_order: Order,
        request: CancelReplaceRequest,
    ) -> Order:
        """(docstring)"""
        # 부?체결???량 고려
        remaining_quantity = original_order.quantity - original_order.filled_quantity
        
        new_price = request.new_price if request.new_price is not None else original_order.price
        new_quantity = request.new_quantity if request.new_quantity is not None else remaining_quantity
        
        return Order(
            order_id="",  # ?출 ???당
            symbol=original_order.symbol,
            side=original_order.side,
            quantity=new_quantity,
            price=new_price,
        )
    
    def get_statistics(self) -> dict:
        """(docstring)"""
        success_rate = 0.0
        
        if self.total_requests > 0:
            success_rate = self.successful_replacements / self.total_requests
        
        return {
            "total_requests": self.total_requests,
            "successful_replacements": self.successful_replacements,
            "failed_replacements": self.failed_replacements,
            "success_rate": success_rate,
        }


def create_cancel_replace_handler(
    order_manager: OrderManager,
    cancel_order_func: Callable,
    submit_order_func: Callable,
    check_order_status_func: Callable,
) -> CancelReplaceHandler:
    """
    Cancel-Replace ?들???토??수
    
    Args:
        order_manager: 주문 관리자
        cancel_order_func: 취소 ?수
        submit_order_func: ?출 ?수
        check_order_status_func: ?태 조회 ?수
        
    Returns:
        CancelReplaceHandler ?스?스
    """
    return CancelReplaceHandler(
        order_manager=order_manager,
        cancel_order_func=cancel_order_func,
        submit_order_func=submit_order_func,
        check_order_status_func=check_order_status_func,
    )
