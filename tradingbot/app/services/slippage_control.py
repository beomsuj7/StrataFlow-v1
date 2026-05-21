"""
Slippage Control

?장가 주문 ???상 체결가? ?제 체결가 괴리(Slippage) ?어
- ?리?? ?계??정
- ?계?초과 ??주문 취소 ?는 지?? ?정
- ?리?? 모니?링 ??계
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Callable, List
from enum import Enum
import statistics
from shared.core.timezone import KST


class OrderType(Enum):
    """(docstring)"""
    MARKET = "MARKET"  # ?장가
    LIMIT = "LIMIT"    # 지??


class SlippageAction(Enum):
    """(docstring)"""
    CANCEL = "CANCEL"               # 주문 취소
    CONVERT_TO_LIMIT = "CONVERT_TO_LIMIT"  # 지????환
    ALLOW = "ALLOW"                 # 그??진행 (경고?


class OrderSide(Enum):
    """주문 방향"""
    BUY = "BUY"
    SELL = "SELL"


@dataclass
class OrderRequest:
    """(docstring)"""
    symbol: str
    side: OrderSide
    quantity: int
    order_type: OrderType
    expected_price: Decimal  # 예상 체결가
    limit_price: Optional[Decimal] = None  # 지정가 (LIMIT 주문 시)
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))


@dataclass
class OrderExecution:
    """주문 체결 결과"""
    order_id: str
    symbol: str
    side: OrderSide
    quantity: int
    filled_quantity: int
    expected_price: Decimal
    executed_price: Decimal
    slippage_amount: Decimal  # ?? ?리??
    slippage_pct: float     # ?리?? 비율 (%)
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))


@dataclass
class SlippageEvent:
    """(docstring)"""
    order_request: OrderRequest
    expected_price: Decimal
    actual_price: Decimal
    slippage_amount: Decimal
    slippage_pct: float
    action_taken: SlippageAction
    reason: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))


class SlippageCalculator:
    """
    ?리?? 계산?
    
    ?리?? = ?제 체결가 - ?상 체결가
    - BUY: ?수(좋음), ?수(?쁨)
    - SELL: ?수(좋음), ?수(?쁨)
    """
    
    @staticmethod
    def calculate_slippage(
        expected_price: float,
        executed_price: float,
        side: OrderSide,
    ) -> tuple[float, float]:
        """
        ?리?? 계산
        
        Args:
            expected_price: ?상 체결가
            executed_price: ?제 체결가
            side: 주문 방향
            
        Returns:
            (?리?? ??? ?리?? 비율 %)
        """
        if expected_price == 0:
            return 0.0, 0.0
        
        # ?? ?리??
        if side == OrderSide.BUY:
            # BUY: ?게 ??면 ?해 (?수)
            slippage_amount = executed_price - expected_price
        else:  # SELL
            # SELL: ?? ?았?면 ?해 (?수)
            slippage_amount = expected_price - executed_price
        
        # 비율
        slippage_pct = (slippage_amount / expected_price) * 100
        
        return slippage_amount, slippage_pct
    
    @staticmethod
    def is_favorable_slippage(slippage_amount: float) -> bool:
        """(docstring)"""
        return slippage_amount < 0


class SlippageController:
    """
    ?리?? ?어?
    
    주문 ?행 ?????리???모니?링?고 ?계?초과 ??조치
    """
    
    def __init__(
        self,
        max_slippage_pct: float = 0.5,  # 최? 0.5% ?리?? ?용
        action: SlippageAction = SlippageAction.CONVERT_TO_LIMIT,
        callback: Optional[Callable[[SlippageEvent], None]] = None,
    ):
        """
        Args:
            max_slippage_pct: 최? ?용 ?리?? 비율 (%)
            action: ?계?초과 ??조치
            callback: ?리?? ?벤??콜백
        """
        self.max_slippage_pct = max_slippage_pct
        self.action = action
        self.callback = callback
        
        # ?계
        self.total_orders: int = 0
        self.slippage_events: List[SlippageEvent] = []
        self.total_slippage_amount: Decimal = Decimal("0")
        
        # 최근 ?리?? 기록 (?동?균 계산??
        self.recent_slippages: List[float] = []
        self.max_history = 100
    
    def check_order(
        self,
        order: OrderRequest,
        current_market_price: Decimal,
    ) -> tuple[bool, Optional[OrderRequest], Optional[str]]:
        """
        주문 ???리?? 체크
        
        Args:
            order: 주문 ?청
            current_market_price: ?재 ?장가
            
        Returns:
            (?인 ??, ?정??주문 (?는 None), 거? ?유)
        """
        self.total_orders += 1
        
        # 지?? 주문? ?리?? 체크 불필??
        if order.order_type == OrderType.LIMIT:
            return True, order, None
        
        # ?리?? 계산
        slippage_amount, slippage_pct = SlippageCalculator.calculate_slippage(
            expected_price=order.expected_price,
            executed_price=current_market_price,
            side=order.side,
        )
        
        # ?리???리?????용
        if SlippageCalculator.is_favorable_slippage(slippage_amount):
            return True, order, None
        
        # ?계?체크
        if abs(slippage_pct) <= self.max_slippage_pct:
            return True, order, None
        
        # ?계?초과 - 조치 결정
        event = SlippageEvent(
            order_request=order,
            expected_price=order.expected_price,
            actual_price=current_market_price,
            slippage_amount=slippage_amount,
            slippage_pct=slippage_pct,
            action_taken=self.action,
            reason=f"Slippage {slippage_pct:.2f}% exceeds threshold {self.max_slippage_pct:.2f}%",
        )
        
        self.slippage_events.append(event)
        if len(self.slippage_events) > self.max_history:
            self.slippage_events = self.slippage_events[-self.max_history:]
        
        if self.callback:
            self.callback(event)
        
        # 조치 ?행
        if self.action == SlippageAction.CANCEL:
            return False, None, event.reason
        
        elif self.action == SlippageAction.CONVERT_TO_LIMIT:
            # 지????환 (?상 가격으?
            modified_order = OrderRequest(
                symbol=order.symbol,
                side=order.side,
                quantity=order.quantity,
                order_type=OrderType.LIMIT,
                expected_price=order.expected_price,
                limit_price=order.expected_price,
                timestamp=order.timestamp,
            )
            return True, modified_order, None
        
        else:  # ALLOW
            # 경고??고 진행
            return True, order, f"Warning: {event.reason}"
    
    def record_execution(
        self,
        execution: OrderExecution,
    ):
        """
        체결 결과 기록 (?후 ?리?? 분석)
        
        Args:
            execution: 체결 결과
        """
        _slippage_amt = execution.slippage_amount if isinstance(execution.slippage_amount, Decimal) else Decimal(str(execution.slippage_amount))
        self.total_slippage_amount += _slippage_amt
        
        self.recent_slippages.append(execution.slippage_pct)
        
        if len(self.recent_slippages) > self.max_history:
            self.recent_slippages.pop(0)
    
    def get_average_slippage(self) -> Optional[float]:
        """(docstring)"""
        if not self.recent_slippages:
            return None
        return statistics.mean(self.recent_slippages)
    
    def get_slippage_stdev(self) -> Optional[float]:
        """(docstring)"""
        if len(self.recent_slippages) < 2:
            return None
        return statistics.stdev(self.recent_slippages)
    
    def get_statistics(self) -> dict:
        """(docstring)"""
        avg_slippage = self.get_average_slippage()
        stdev_slippage = self.get_slippage_stdev()
        
        return {
            "total_orders": self.total_orders,
            "slippage_events_count": len(self.slippage_events),
            "slippage_event_rate": len(self.slippage_events) / self.total_orders if self.total_orders > 0 else 0.0,
            "total_slippage_amount": float(self.total_slippage_amount),
            "average_slippage_pct": avg_slippage,
            "slippage_stdev_pct": stdev_slippage,
            "max_slippage_threshold": self.max_slippage_pct,
            "action": self.action.value,
        }


class AdaptiveSlippageController(SlippageController):
    """
    ?응???리?? ?어?
    
    최근 ?리?? ?턴???라 ?계값을 ?적?로 조정
    """
    
    def __init__(
        self,
        base_max_slippage_pct: float = 0.5,
        min_slippage_pct: float = 0.1,
        max_slippage_pct: float = 2.0,
        adaptation_period: int = 50,  # 최근 N?주문 기?
        action: SlippageAction = SlippageAction.CONVERT_TO_LIMIT,
        callback: Optional[Callable[[SlippageEvent], None]] = None,
    ):
        """
        Args:
            base_max_slippage_pct: 기본 최? ?리??
            min_slippage_pct: 최소 ?계?
            max_slippage_pct: 최? ?계?
            adaptation_period: ?응 기간
            action: 초과 ??조치
            callback: 콜백
        """
        super().__init__(base_max_slippage_pct, action, callback)
        
        self.base_max_slippage_pct = base_max_slippage_pct
        self.min_slippage_pct = min_slippage_pct
        self.max_slippage_pct_limit = max_slippage_pct
        self.adaptation_period = adaptation_period
    
    def check_order(
        self,
        order: OrderRequest,
        current_market_price: Decimal,
    ) -> tuple[bool, Optional[OrderRequest], Optional[str]]:
        """(docstring)"""
        # ?계?조정
        self._adjust_threshold()
        
        # 부??래??로직 ?행
        return super().check_order(order, current_market_price)
    
    def _adjust_threshold(self):
        """(docstring)"""
        if len(self.recent_slippages) < self.adaptation_period:
            # ?이??부?- 기본???
            self.max_slippage_pct = self.base_max_slippage_pct
            return
        
        # 최근 ?리?? ?균 ????차
        recent = self.recent_slippages[-self.adaptation_period:]
        avg_slippage = statistics.mean([abs(s) for s in recent])
        stdev_slippage = statistics.stdev(recent) if len(recent) > 1 else 0
        
        # 변?성???으??계??향
        # 변?성??????계??향
        if stdev_slippage > 0.5:
            # ?? 변?성 - ?계?증?
            adjusted = self.base_max_slippage_pct * 1.5
        elif stdev_slippage < 0.1:
            # ??? 변?성 - ?계?감소
            adjusted = self.base_max_slippage_pct * 0.8
        else:
            # ?균 ?리?? 기? 조정
            adjusted = avg_slippage * 2.0  # ?균??2배? ?계값으?
        
        # 최소/최? ?한
        self.max_slippage_pct = max(
            self.min_slippage_pct,
            min(self.max_slippage_pct_limit, adjusted)
        )


def create_slippage_controller(
    max_slippage_pct: float = 0.5,
    action: SlippageAction = SlippageAction.CONVERT_TO_LIMIT,
    adaptive: bool = False,
    callback: Optional[Callable[[SlippageEvent], None]] = None,
) -> SlippageController:
    """
    ?리?? ?어??토??수
    
    Args:
        max_slippage_pct: 최? ?리?? 비율
        action: 초과 ??조치
        adaptive: ?응??모드
        callback: 콜백
        
    Returns:
        SlippageController ?는 AdaptiveSlippageController
    """
    if adaptive:
        return AdaptiveSlippageController(
            base_max_slippage_pct=max_slippage_pct,
            action=action,
            callback=callback,
        )
    else:
        return SlippageController(
            max_slippage_pct=max_slippage_pct,
            action=action,
            callback=callback,
        )


# ======================================================================
# KIS Asking-Price Helper for Slippage Estimation
# ======================================================================

async def fetch_kis_asking_price(symbol: str) -> dict | None:
    """Fetch KIS real-time asking price data to estimate slippage.

    Uses ``inquire_asking_price_exp_ccn`` (tr_id: FHKST01010200).
    Returns best bid/ask and depth info useful for pre-trade
    slippage estimation.
    """
    try:
        import asyncio as _aio
        from shared.clients.kis.functions import domestic_stock_functions as dsf
        from shared.clients.kis.functions import kis_auth as ka

        df = await _aio.to_thread(dsf.inquire_asking_price_exp_ccn, pdno=symbol)
        ka.smart_sleep()
        if df is not None and not df.empty:
            return df.to_dict(orient="records")[0]
    except Exception as exc:
        import logging
        logging.getLogger(__name__).warning("KIS asking_price failed for %s: %s", symbol, exc)
    return None
