"""
Order Batching

?러 ?략?서 ?시??매수 ?호 발생 ?? 주문???나??쳐???송 (?수??감)
- ?일 ?볼/방향 주문 병합
- ?간 ?도??기반 배치 처리
- 배치 최적??(?수?최소??
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Callable, Set
from enum import Enum
from shared.core.logger import get_logger
from shared.core.timezone import KST


logger = get_logger(__name__)


class OrderSide(Enum):
    """주문 방향"""
    BUY = "BUY"
    SELL = "SELL"


class BatchStatus(Enum):
    """(docstring)"""
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


@dataclass
class OrderItem:
    """(docstring)"""
    order_id: str
    symbol: str
    side: OrderSide
    quantity: int
    price: Optional[Decimal] = None  # 지?? (None?면 ?장가)
    strategy_id: str = "default"
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))
    metadata: Dict = field(default_factory=dict)


@dataclass
class BatchedOrder:
    """(docstring)"""
    batch_id: str
    symbol: str
    side: OrderSide
    total_quantity: int
    average_price: Optional[Decimal]  # 지?? ?균
    source_orders: List[OrderItem]
    created_at: datetime = field(default_factory=lambda: datetime.now(KST))
    status: BatchStatus = BatchStatus.PENDING
    executed_at: Optional[datetime] = None
    execution_result: Optional[Dict] = None


@dataclass
class BatchStatistics:
    """(docstring)"""
    total_batches: int
    total_orders: int
    orders_saved: int  # 배치??해 ?약??주문 ??
    fee_saved_estimate: Decimal  # ?상 ?수??감??
    average_batch_size: float
    largest_batch_size: int


class OrderBatcher:
    """
    주문 배치 처리?
    
    ?일 ?볼/방향??주문???간 ?도???에??병합?여
    거래???송 ?수 ??수??감
    """
    
    def __init__(
        self,
        batch_window_seconds: float = 1.0,  # 배치 ?도??(1?
        min_batch_size: int = 2,  # 최소 배치 ?기
        max_batch_size: int = 100,  # 최? 배치 ?기
        order_executor: Optional[Callable] = None,
        fee_per_order: Decimal = Decimal("0"),  # 주문???수?
    ):
        """
        Args:
            batch_window_seconds: 배치 ?집 ?간 ?도??
            min_batch_size: 최소 배치 ?기 (?하?배치 ????
            max_batch_size: 최? 배치 ?기
            order_executor: ?제 주문 ?행 ?수
            fee_per_order: 주문??고정 ?수?(?감??계산??
        """
        self.batch_window_seconds = batch_window_seconds
        self.min_batch_size = min_batch_size
        self.max_batch_size = max_batch_size
        self.order_executor = order_executor
        self.fee_per_order = fee_per_order if isinstance(fee_per_order, Decimal) else Decimal(str(fee_per_order))
        
        # 주문 ??(symbol + side?
        self.pending_orders: Dict[str, List[OrderItem]] = {}
        
        # 배치 처리 ?스??
        self.batch_tasks: Dict[str, asyncio.Task] = {}
        
        # ?계
        self.total_batches: int = 0
        self.total_orders: int = 0
        self.total_orders_saved: int = 0
        self.batched_orders_history: List[BatchedOrder] = []
        self._max_batch_history = 5000
        
        self._running = False
    
    def _get_queue_key(self, symbol: str, side: OrderSide) -> str:
        """(docstring)"""
        return f"{symbol}:{side.value}"
    
    async def add_order(self, order: OrderItem) -> str:
        """
        주문 추? (배치 ?에 ?재)
        
        Args:
            order: 주문 ??
            
        Returns:
            배치 ID (배치가 ?성?면) ?는 "queued"
        """
        queue_key = self._get_queue_key(order.symbol, order.side)
        
        # ?에 추?
        if queue_key not in self.pending_orders:
            self.pending_orders[queue_key] = []
        
        self.pending_orders[queue_key].append(order)
        self.total_orders += 1
        
        logger.info(f"Order {order.order_id} queued for {queue_key}")
        
        # 배치 ?스?? ?으??작
        if queue_key not in self.batch_tasks or self.batch_tasks[queue_key].done():
            self.batch_tasks[queue_key] = asyncio.create_task(
                self._batch_processor(queue_key)
            )
        
        return "queued"
    
    def _get_batch_window(self, queue_key: str) -> float:
        """Get batch window for the given queue key (overridden by SmartOrderBatcher)."""
        return self.batch_window_seconds

    async def _batch_processor(self, queue_key: str):
        """
        배치 처리 ?스??
        
        ?정 ?간 ?안 주문???집????병합?여 ?행.
        실행 완료 후 큐에 새 주문이 있으면 재처리 (stranding 방지).
        """
        try:
            while True:
                # 배치 ?도?만????
                await asyncio.sleep(self._get_batch_window(queue_key))
                
                # ?에??주문 ?집
                if queue_key not in self.pending_orders or not self.pending_orders[queue_key]:
                    return
                
                orders = self.pending_orders[queue_key]
                self.pending_orders[queue_key] = []  # ??비우?
                
                # 배치 ?기 ?인
                if len(orders) < self.min_batch_size:
                    # 배치 ?기 미달 - 개별 ?행
                    logger.info(f"{queue_key}: Batch size {len(orders)} < min {self.min_batch_size}, executing individually")
                    
                    for order in orders:
                        await self._execute_single_order(order)
                else:
                    # 배치 ?기 초과 ??분할
                    batches = self._split_into_batches(orders, self.max_batch_size)
                    
                    for batch_orders in batches:
                        await self._execute_batch(batch_orders)
                
                # Re-check: if more orders arrived during execution, loop again
                if queue_key not in self.pending_orders or not self.pending_orders[queue_key]:
                    return
                # else: continue while loop
        
        except Exception as e:
            logger.error(f"Batch processor error for {queue_key}: {e}")
    
    def _split_into_batches(self, orders: List[OrderItem], max_size: int) -> List[List[OrderItem]]:
        """(docstring)"""
        batches = []
        
        for i in range(0, len(orders), max_size):
            batches.append(orders[i:i + max_size])
        
        return batches
    
    async def _execute_batch(self, orders: List[OrderItem]):
        """
        배치 ?행
        
        Args:
            orders: 병합??주문 리스??
        """
        if not orders:
            return
        
        # 배치 ?성
        batch = self._create_batched_order(orders)
        
        self.total_batches += 1
        self.total_orders_saved += len(orders) - 1  # N?주문 -> 1?주문
        
        logger.info(
            f"Executing batch {batch.batch_id}: {batch.symbol} {batch.side.value} "
            f"{batch.total_quantity} (merged {len(orders)} orders)"
        )
        
        # ?제 주문 ?행
        if self.order_executor:
            try:
                batch.status = BatchStatus.PROCESSING
                
                result = await self.order_executor(
                    symbol=batch.symbol,
                    side=batch.side,
                    quantity=batch.total_quantity,
                    price=batch.average_price,
                )
                
                batch.status = BatchStatus.COMPLETED
                batch.executed_at = datetime.now(KST)
                batch.execution_result = result
                
                logger.info(f"Batch {batch.batch_id} executed successfully")
            
            except Exception as e:
                batch.status = BatchStatus.FAILED
                batch.execution_result = {"error": str(e)}
                
                logger.error(f"Batch {batch.batch_id} execution failed: {e}")
        
        self.batched_orders_history.append(batch)
        if len(self.batched_orders_history) > self._max_batch_history:
            self.batched_orders_history = self.batched_orders_history[-self._max_batch_history:]
    
    async def _execute_single_order(self, order: OrderItem):
        """(docstring)"""
        logger.info(f"Executing single order {order.order_id}: {order.symbol} {order.side.value} {order.quantity}")
        
        if self.order_executor:
            try:
                await self.order_executor(
                    symbol=order.symbol,
                    side=order.side,
                    quantity=order.quantity,
                    price=order.price,
                )
            except Exception as e:
                logger.error(f"Single order {order.order_id} execution failed: {e}")
    
    def _create_batched_order(self, orders: List[OrderItem]) -> BatchedOrder:
        """(docstring)"""
        if not orders:
            raise ValueError("Cannot create batch from empty order list")
        
        # 모든 주문???일 ?볼/방향?어????
        symbol = orders[0].symbol
        side = orders[0].side
        
        # ??량
        total_quantity = sum(o.quantity for o in orders)
        
        # ?균 가?(지???
        limit_orders = [o for o in orders if o.price is not None]
        
        if limit_orders:
            weighted_sum = sum(o.price * o.quantity for o in limit_orders)
            total_limit_qty = sum(o.quantity for o in limit_orders)
            average_price = weighted_sum / total_limit_qty if total_limit_qty > 0 else None
        else:
            average_price = None
        
        # 배치 ID
        batch_id = f"BATCH-{datetime.now(KST).strftime('%Y%m%d%H%M%S')}-{symbol}-{side.value}"
        
        return BatchedOrder(
            batch_id=batch_id,
            symbol=symbol,
            side=side,
            total_quantity=total_quantity,
            average_price=average_price,
            source_orders=orders,
        )
    
    def get_statistics(self) -> BatchStatistics:
        """(docstring)"""
        avg_batch_size = 0.0
        largest_batch = 0
        
        if self.batched_orders_history:
            total_orders_in_batches = sum(len(b.source_orders) for b in self.batched_orders_history)
            avg_batch_size = total_orders_in_batches / len(self.batched_orders_history)
            
            largest_batch = max(len(b.source_orders) for b in self.batched_orders_history)
        
        # ?수??감??추정
        fee_saved = self.total_orders_saved * self.fee_per_order
        
        return BatchStatistics(
            total_batches=self.total_batches,
            total_orders=self.total_orders,
            orders_saved=self.total_orders_saved,
            fee_saved_estimate=fee_saved,
            average_batch_size=avg_batch_size,
            largest_batch_size=largest_batch,
        )
    
    def get_pending_count(self) -> Dict[str, int]:
        """(docstring)"""
        return {
            queue_key: len(orders)
            for queue_key, orders in self.pending_orders.items()
            if orders
        }
    
    async def flush_all(self):
        """(docstring)"""
        logger.info("Flushing all pending orders")
        
        tasks = []
        
        for queue_key, orders in list(self.pending_orders.items()):
            if orders:
                # 배치 ?행
                batches = self._split_into_batches(orders, self.max_batch_size)
                
                for batch_orders in batches:
                    tasks.append(self._execute_batch(batch_orders))
                
                self.pending_orders[queue_key] = []
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


class SmartOrderBatcher(OrderBatcher):
    """
    ?마??주문 배처
    
    ?적 배치 ?도??조정:
    - 주문 빈도가 ?을 ?? ?도??축소 (빠른 ?행)
    - 주문 빈도가 ?? ?? ?도???? (??많? 병합)
    """
    
    def __init__(
        self,
        base_batch_window: float = 1.0,
        min_window: float = 0.5,
        max_window: float = 5.0,
        min_batch_size: int = 2,
        max_batch_size: int = 100,
        order_executor: Optional[Callable] = None,
        fee_per_order: Decimal = Decimal("0"),
    ):
        super().__init__(
            batch_window_seconds=base_batch_window,
            min_batch_size=min_batch_size,
            max_batch_size=max_batch_size,
            order_executor=order_executor,
            fee_per_order=fee_per_order,
        )
        
        self.base_batch_window = base_batch_window
        self.min_window = min_window
        self.max_window = max_window
        
        # Per-key batch windows (fixes shared-window bug)
        self.batch_windows: Dict[str, float] = {}
        
        # 주문 빈도 추적
        self.recent_order_times: Dict[str, List[datetime]] = {}
        self.order_frequency_window = 60.0  # 최근 60?
    
    async def add_order(self, order: OrderItem) -> str:
        """(docstring)"""
        queue_key = self._get_queue_key(order.symbol, order.side)
        
        # 주문 빈도 기록
        if queue_key not in self.recent_order_times:
            self.recent_order_times[queue_key] = []
        
        self.recent_order_times[queue_key].append(datetime.now(KST))
        
        # ?래??기록 ?거
        cutoff = datetime.now(KST) - timedelta(seconds=self.order_frequency_window)
        self.recent_order_times[queue_key] = [
            t for t in self.recent_order_times[queue_key]
            if t > cutoff
        ]
        
        # ?도??조정
        self._adjust_batch_window(queue_key)
        
        return await super().add_order(order)
    
    def _get_batch_window(self, queue_key: str) -> float:
        """Per-key batch window override."""
        return self.batch_windows.get(queue_key, self.base_batch_window)

    def _adjust_batch_window(self, queue_key: str):
        """(docstring)"""
        if queue_key not in self.recent_order_times:
            return
        
        # 최근 주문 빈도 계산
        order_count = len(self.recent_order_times[queue_key])
        
        if order_count < 2:
            # 주문???음 - 기본 ?도??
            self.batch_windows[queue_key] = self.base_batch_window
            return
        
        # 초당 주문 ??
        orders_per_second = order_count / self.order_frequency_window
        
        if orders_per_second > 5:
            # 주문??많음 - ?도??축소 (빠른 ?행)
            self.batch_windows[queue_key] = self.min_window
        elif orders_per_second < 0.5:
            # 주문???음 - ?도???? (??많? 병합)
            self.batch_windows[queue_key] = self.max_window
        else:
            # ?절??빈도 - 기본 ?도??
            self.batch_windows[queue_key] = self.base_batch_window


async def create_order_batcher(
    batch_window: float = 1.0,
    min_batch_size: int = 2,
    order_executor: Optional[Callable] = None,
    smart: bool = False,
    fee_per_order: Decimal = Decimal("0"),
) -> OrderBatcher:
    """
    주문 배처 ?토??수
    
    Args:
        batch_window: 배치 ?도??(?
        min_batch_size: 최소 배치 ?기
        order_executor: 주문 ?행 ?수
        smart: ?마??모드 (?적 ?도??조정)
        fee_per_order: 주문???수?
        
    Returns:
        OrderBatcher ?는 SmartOrderBatcher
    """
    if smart:
        return SmartOrderBatcher(
            base_batch_window=batch_window,
            min_batch_size=min_batch_size,
            order_executor=order_executor,
            fee_per_order=fee_per_order,
        )
    else:
        return OrderBatcher(
            batch_window_seconds=batch_window,
            min_batch_size=min_batch_size,
            order_executor=order_executor,
            fee_per_order=fee_per_order,
        )
