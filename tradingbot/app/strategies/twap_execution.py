"""
TWAP (Time-Weighted Average Price) Execution Algorithm

???주문 ???장 충격??줄이??해 ?간??쪼개 주문?는 ?고리즘 구현.
?정???간 ?안 균등?게 주문??분산?여 ?균 체결 가격을 최적?합?다.
"""

import asyncio
import logging
from typing import List, Optional, Callable, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
import math
from shared.core.timezone import KST

logger = logging.getLogger(__name__)


class OrderStatus(Enum):
    """(docstring)"""
    PENDING = "pending"
    SUBMITTED = "submitted"
    FILLED = "filled"
    PARTIALLY_FILLED = "partially_filled"
    CANCELLED = "cancelled"
    FAILED = "failed"


class TWAPStatus(Enum):
    """(docstring)"""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass
class SliceOrder:
    """(docstring)"""
    slice_id: int
    quantity: int
    scheduled_time: datetime
    submitted_time: Optional[datetime] = None
    filled_time: Optional[datetime] = None
    filled_quantity: int = 0
    filled_price: Decimal = Decimal("0")
    status: OrderStatus = OrderStatus.PENDING
    order_id: Optional[str] = None
    error: Optional[str] = None


@dataclass
class TWAPExecution:
    """(docstring)"""
    total_quantity: int
    target_duration_seconds: float
    num_slices: int
    slices: List[SliceOrder] = field(default_factory=list)
    status: TWAPStatus = TWAPStatus.IDLE
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    total_filled_quantity: int = 0
    average_price: Decimal = Decimal("0")
    total_cost: Decimal = Decimal("0")


class TWAPExecutor:
    """
    TWAP ?행?
    
    ???주문???러 개의 ?? 주문(?라?스)?로 ?누??
    ?정 ?간 간격?로 집행?여 ?장 충격??최소?합?다.
    """
    
    def __init__(
        self,
        order_submission_callback: Callable[[int, float], asyncio.Future],
        min_slice_quantity: int = 1,
        max_slices: int = 100,
        randomize_timing: bool = False,
        randomize_quantity: bool = False,
        timing_variance_ratio: float = 0.1,
        quantity_variance_ratio: float = 0.1,
    ):
        """
        Args:
            order_submission_callback: 주문 ?송 콜백 ?수 (quantity, price) -> order_id
            min_slice_quantity: 최소 ?라?스 ?량
            max_slices: 최? ?라?스 개수
            randomize_timing: ??밍 ?덤????
            randomize_quantity: ?량 ?덤????
            timing_variance_ratio: ??밍 변??비율 (0.1 = 10%)
            quantity_variance_ratio: ?량 변??비율 (0.1 = 10%)
        """
        self.order_submission_callback = order_submission_callback
        self.min_slice_quantity = min_slice_quantity
        self.max_slices = max_slices
        self.randomize_timing = randomize_timing
        self.randomize_quantity = randomize_quantity
        self.timing_variance_ratio = timing_variance_ratio
        self.quantity_variance_ratio = quantity_variance_ratio
        
        self.current_execution: Optional[TWAPExecution] = None
        self._execution_task: Optional[asyncio.Task] = None
    
    def calculate_slices(
        self,
        total_quantity: int,
        duration_seconds: float,
        num_slices: Optional[int] = None,
    ) -> TWAPExecution:
        """
        TWAP ?라?스 계산
        
        Args:
            total_quantity: ?주문 ?량
            duration_seconds: ?행 기간 (?
            num_slices: ?라?스 개수 (None?면 ?동 계산)
            
        Returns:
            TWAP ?행 객체
        """
        if num_slices is None:
            # ?동 ?라?스 개수 계산
            # 기본: 1분당 1?라?스, 최소 2? 최? max_slices
            num_slices = max(2, min(self.max_slices, int(duration_seconds / 60)))
        
        # ?라?스??기본 ?량
        base_quantity_per_slice = total_quantity // num_slices
        remainder = total_quantity % num_slices
        
        # ?라?스가 최소 ?량보다 ?으?조정
        if base_quantity_per_slice < self.min_slice_quantity:
            num_slices = max(1, total_quantity // self.min_slice_quantity)
            base_quantity_per_slice = min(self.min_slice_quantity, total_quantity)
            remainder = total_quantity - (base_quantity_per_slice * num_slices)
        
        # ?라?스 간격 계산
        interval = duration_seconds / num_slices
        
        # ?라?스 ?성
        slices: List[SliceOrder] = []
        start_time = datetime.now(KST)
        accumulated_quantity = 0
        
        for i in range(num_slices):
            # 기본 ?량
            slice_quantity = base_quantity_per_slice
            
            # ?머지 ?량 분배
            if i < remainder:
                slice_quantity += 1
            
            # ?량 ?덤??
            if self.randomize_quantity and i < num_slices - 1:
                variance = int(slice_quantity * self.quantity_variance_ratio)
                import random
                slice_quantity += random.randint(-variance, variance)
                slice_quantity = max(self.min_slice_quantity, slice_quantity)
            
            # 마???라?스???? ?량 ??
            if i == num_slices - 1:
                slice_quantity = total_quantity - accumulated_quantity
            
            # ?정 ?간 계산
            base_scheduled_time = start_time + timedelta(seconds=interval * i)
            
            # ??밍 ?덤??
            if self.randomize_timing and i < num_slices - 1:
                variance = interval * self.timing_variance_ratio
                import random
                time_offset = random.uniform(-variance, variance)
                scheduled_time = base_scheduled_time + timedelta(seconds=time_offset)
            else:
                scheduled_time = base_scheduled_time
            
            slices.append(SliceOrder(
                slice_id=i,
                quantity=slice_quantity,
                scheduled_time=scheduled_time,
            ))
            
            accumulated_quantity += slice_quantity
        
        return TWAPExecution(
            total_quantity=total_quantity,
            target_duration_seconds=duration_seconds,
            num_slices=num_slices,
            slices=slices,
        )
    
    async def execute(
        self,
        total_quantity: int,
        duration_seconds: float,
        price: Optional[Decimal] = None,
        num_slices: Optional[int] = None,
        on_slice_filled: Optional[Callable[[SliceOrder], None]] = None,
        on_progress: Optional[Callable[[float], None]] = None,
    ) -> TWAPExecution:
        """
        TWAP ?행
        
        Args:
            total_quantity: ?주문 ?량
            duration_seconds: ?행 기간 (?
            price: 지?? (None?면 ?장가)
            num_slices: ?라?스 개수
            on_slice_filled: ?라?스 체결 콜백
            on_progress: 진행?콜백
            
        Returns:
            TWAP ?행 결과
        """
        # auto-convert price to Decimal
        _price: Optional[Decimal] = None
        if price is not None:
            _price = price if isinstance(price, Decimal) else Decimal(str(price))
        
        # ?라?스 계산
        execution = self.calculate_slices(total_quantity, duration_seconds, num_slices)
        execution.status = TWAPStatus.RUNNING
        execution.start_time = datetime.now(KST)
        
        self.current_execution = execution
        
        try:
            for slice_order in execution.slices:
                # ?정 ?간까? ??
                now = datetime.now(KST)
                wait_seconds = (slice_order.scheduled_time - now).total_seconds()
                
                if wait_seconds > 0:
                    await asyncio.sleep(wait_seconds)
                
                # ?시?? ?인 ???개???까지 ??
                while execution.status == TWAPStatus.PAUSED:
                    await asyncio.sleep(0.5)
                
                # 취소 ?인
                if execution.status == TWAPStatus.CANCELLED:
                    slice_order.status = OrderStatus.CANCELLED
                    continue
                
                # 주문 ?출
                try:
                    slice_order.status = OrderStatus.SUBMITTED
                    slice_order.submitted_time = datetime.now(KST)
                    
                    # 주문 ?송 (콜백 ?용)
                    order_id = await self.order_submission_callback(
                        slice_order.quantity,
                        _price if _price else Decimal("0")
                    )
                    
                    slice_order.order_id = order_id
                    
                    # 체결 데이터 (실제 환경에서는 체결 확인 로직 필요)
                    # 여기서는 간단히 즉시 체결 가정
                    slice_order.status = OrderStatus.FILLED
                    slice_order.filled_time = datetime.now(KST)
                    slice_order.filled_quantity = slice_order.quantity
                    slice_order.filled_price = _price if _price else Decimal("0")
                    
                    # ?계 ?데?트
                    execution.total_filled_quantity += slice_order.filled_quantity
                    execution.total_cost += slice_order.filled_quantity * slice_order.filled_price
                    
                    # ?균 체결 가?계산
                    if execution.total_filled_quantity > 0:
                        execution.average_price = execution.total_cost / execution.total_filled_quantity
                    
                    # 콜백 ?출
                    if on_slice_filled:
                        on_slice_filled(slice_order)
                    
                    if on_progress:
                        progress = execution.total_filled_quantity / execution.total_quantity
                        on_progress(progress)
                
                except Exception as e:
                    slice_order.status = OrderStatus.FAILED
                    slice_order.error = str(e)
                    # ?패?도 계속 진행 (?택?으?중단 가??
            
            # ?행 ?료
            execution.status = TWAPStatus.COMPLETED
            execution.end_time = datetime.now(KST)
        
        except Exception as e:
            execution.status = TWAPStatus.FAILED
            execution.end_time = datetime.now(KST)
            raise
        
        return execution
    
    async def execute_async(
        self,
        total_quantity: int,
        duration_seconds: float,
        price: Optional[Decimal] = None,
        num_slices: Optional[int] = None,
        on_slice_filled: Optional[Callable[[SliceOrder], None]] = None,
        on_progress: Optional[Callable[[float], None]] = None,
    ) -> asyncio.Task:
        """
        비동?TWAP ?행 (백그?운???스??
        
        Args:
            total_quantity: ?주문 ?량
            duration_seconds: ?행 기간 (?
            price: 지??
            num_slices: ?라?스 개수
            on_slice_filled: ?라?스 체결 콜백
            on_progress: 진행?콜백
            
        Returns:
            asyncio.Task
        """
        self._execution_task = asyncio.create_task(
            self.execute(
                total_quantity,
                duration_seconds,
                price,
                num_slices,
                on_slice_filled,
                on_progress,
            )
        )
        return self._execution_task
    
    def cancel(self) -> None:
        """(docstring)"""
        if self.current_execution and self.current_execution.status == TWAPStatus.RUNNING:
            self.current_execution.status = TWAPStatus.CANCELLED
    
    def pause(self) -> None:
        """(docstring)"""
        if self.current_execution and self.current_execution.status == TWAPStatus.RUNNING:
            self.current_execution.status = TWAPStatus.PAUSED
    
    def resume(self) -> None:
        """(docstring)"""
        if self.current_execution and self.current_execution.status == TWAPStatus.PAUSED:
            self.current_execution.status = TWAPStatus.RUNNING
    
    def get_execution_summary(self) -> Dict[str, Any]:
        """
        ?행 ?약 ?보 반환
        
        Returns:
            ?약 ?셔?리
        """
        if not self.current_execution:
            return {}
        
        exec = self.current_execution
        
        filled_slices = sum(1 for s in exec.slices if s.status == OrderStatus.FILLED)
        failed_slices = sum(1 for s in exec.slices if s.status == OrderStatus.FAILED)
        
        elapsed = None
        if exec.start_time:
            end = exec.end_time if exec.end_time else datetime.now(KST)
            elapsed = (end - exec.start_time).total_seconds()
        
        return {
            "status": exec.status.value,
            "total_quantity": exec.total_quantity,
            "filled_quantity": exec.total_filled_quantity,
            "fill_rate": exec.total_filled_quantity / exec.total_quantity if exec.total_quantity > 0 else 0,
            "average_price": float(exec.average_price),
            "total_cost": float(exec.total_cost),
            "num_slices": exec.num_slices,
            "filled_slices": filled_slices,
            "failed_slices": failed_slices,
            "elapsed_seconds": elapsed,
            "target_duration_seconds": exec.target_duration_seconds,
        }


class AdaptiveTWAPExecutor(TWAPExecutor):
    """
    ?응??TWAP ?행?
    
    ?장 ?황???라 ?라?스 ?기? 간격???적?로 조정?니??
    거래?이 많을 ?는 ?????라?스? ?을 ?는 ???? ?라?스?집행?니??
    """
    
    def __init__(
        self,
        order_submission_callback: Callable[[int, float], asyncio.Future],
        volume_monitor: Optional[Callable[[], int]] = None,
        target_participation_rate: float = 0.1,
        **kwargs
    ):
        """
        Args:
            order_submission_callback: 주문 ?송 콜백
            volume_monitor: ?시?거래??모니??콜백
            target_participation_rate: 목표 ?장 참여??(0.1 = 10%)
        """
        super().__init__(order_submission_callback, **kwargs)
        self.volume_monitor = volume_monitor
        self.target_participation_rate = target_participation_rate
    
    async def adjust_slice_quantity(self, base_quantity: int) -> int:
        """
        ?장 거래?에 ?라 ?라?스 ?량 조정
        
        Args:
            base_quantity: 기본 ?라?스 ?량
            
        Returns:
            조정???량
        """
        if not self.volume_monitor:
            return base_quantity
        
        try:
            current_volume = self.volume_monitor()
            
            if current_volume == 0:
                return base_quantity
            
            # 목표 참여?에 ?른 최? ?용 ?량
            max_allowed = int(current_volume * self.target_participation_rate)
            
            # 기본 ?량?최? ?용 ?량 ??? ??택
            adjusted = min(base_quantity, max(self.min_slice_quantity, max_allowed))
            
            return adjusted
        
        except Exception as exc:
            logger.warning("Volume-adjusted quantity calculation failed, using base: %s", exc)
            return base_quantity


def create_twap_executor(
    order_callback: Callable[[int, float], asyncio.Future],
    adaptive: bool = False,
    **kwargs
) -> TWAPExecutor:
    """
    TWAP ?행??토??수
    
    Args:
        order_callback: 주문 ?송 콜백
        adaptive: ?응???행??용 ??
        **kwargs: 추? ?라미터
        
    Returns:
        TWAP ?행??스?스
    """
    if adaptive:
        return AdaptiveTWAPExecutor(order_callback, **kwargs)
    else:
        return TWAPExecutor(order_callback, **kwargs)
