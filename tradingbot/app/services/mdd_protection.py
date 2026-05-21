"""
Max Drawdown Protection

최? ?폭(MDD: Maximum Drawdown)???정 ?치??으??금 비중??100%??환?는 보호 로직???공?니??

최? ?폭(MDD):
- 고점 ??최? ?락??
- MDD = (Peak - Trough) / Peak * 100
- ?? 고점 $10,000 -> ???$7,000 = MDD 30%

MDD 보호 ?요??
- ???실 ???복???려? (50% ?실 -> 100% ?익 ?요)
- MDD ?도 초과 ??리스??축소
- ?리???정???보

보호 ?략:
1. MDD ?계??정 (?? 20%)
2. ?계?초과 ??
   - 모든 ?????
   - ?금 비중 100%
   - ?복 ??모드
3. ?복 조건:
   - 계좌 ?고가 고점??X% ?복
   - ?는 ?정 기간 ??
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional, List, Callable, Dict, Any
from enum import Enum
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class ProtectionStatus(Enum):
    """(docstring)"""
    NORMAL = "normal"  # ?상 거래
    WARNING = "warning"  # 경고 ??
    PROTECTED = "protected"  # 보호 모드 (?금 100%)
    RECOVERY = "recovery"  # ?복 ??


@dataclass
class DrawdownConfig:
    """(docstring)"""
    mdd_threshold_percentage: float = 20.0  # MDD ?계?(%)
    warning_threshold_percentage: float = 15.0  # 경고 ?계?(%)
    recovery_percentage: float = 10.0  # ?복 조건 (고점 ??%)
    cooldown_days: int = 7  # 최소 ?복 ??기간 (??
    enable_protection: bool = True  # 보호 ?성??


@dataclass
class DrawdownSnapshot:
    """(docstring)"""
    timestamp: datetime
    peak_balance: Decimal
    current_balance: Decimal
    trough_balance: Decimal
    current_drawdown: float  # ?재 ?폭 (%)
    max_drawdown: float  # 최? ?폭 (%)
    status: ProtectionStatus


@dataclass
class ProtectionEvent:
    """(docstring)"""
    timestamp: datetime
    event_type: str  # "protection_activated", "recovery_started", etc.
    peak_balance: Decimal
    current_balance: Decimal
    mdd: float
    positions_closed: int


class DrawdownTracker:
    """(docstring)"""
    
    def __init__(self, initial_balance: Decimal):
        """
        Args:
            initial_balance: 초기 ?고 (Decimal or numeric)
        """
        _balance = Decimal(str(initial_balance)) if not isinstance(initial_balance, Decimal) else initial_balance
        self.peak_balance: Decimal = _balance
        self.trough_balance: Decimal = _balance
        self.current_balance: Decimal = _balance
        self.all_time_max_drawdown: float = 0.0  # never resets on new peak
        
        self.balance_history: List[Dict[str, Any]] = []
        self._max_balance_history = 10000
        self.peak_updated_at = datetime.now(KST)
    
    def update_balance(self, balance: Decimal, timestamp: datetime):
        """
        ?고 ?데?트
        
        Args:
            balance: ?재 ?고 (Decimal or numeric)
            timestamp: ?간
        """
        _balance = Decimal(str(balance)) if not isinstance(balance, Decimal) else balance
        self.current_balance = _balance
        
        # 고점 갱신
        if _balance > self.peak_balance:
            self.peak_balance = _balance
            self.trough_balance = _balance  # 고점 갱신 시 저점도 리셋
            self.peak_updated_at = timestamp
            
            logger.info(f"New peak balance: ${_balance:.2f}")
        
        # 저점 갱신
        if _balance < self.trough_balance:
            self.trough_balance = _balance
            # Update all-time MDD
            current_dd = self.calculate_current_drawdown()
            if current_dd > self.all_time_max_drawdown:
                self.all_time_max_drawdown = current_dd
        
        # ?스?리 ???
        self.balance_history.append({
            "timestamp": timestamp,
            "balance": _balance,
            "peak": self.peak_balance,
            "trough": self.trough_balance,
            "drawdown": self.calculate_current_drawdown(),
        })
        if len(self.balance_history) > self._max_balance_history:
            self.balance_history = self.balance_history[-self._max_balance_history:]
    
    def calculate_current_drawdown(self) -> float:
        """
        ?재 ?폭 계산
        
        Returns:
            ?폭 (%)
        """
        if self.peak_balance == 0:
            return 0.0
        
        drawdown = float((self.peak_balance - self.current_balance) / self.peak_balance * 100)
        
        return max(0.0, drawdown)
    
    def calculate_max_drawdown(self) -> float:
        """
        최? ?폭 계산 (all-time, never resets on new peak)
        
        Returns:
            MDD (%)
        """
        # Compare current-period MDD with all-time record
        if self.peak_balance == 0:
            return self.all_time_max_drawdown
        
        current_period_mdd = float((self.peak_balance - self.trough_balance) / self.peak_balance * 100)
        current_period_mdd = max(0.0, current_period_mdd)
        
        return max(self.all_time_max_drawdown, current_period_mdd)
    
    def get_recovery_percentage(self) -> float:
        """
        ?복?계산
        
        Returns:
            고점 ???재 ?고 비율 (%)
        """
        if self.peak_balance == 0:
            return 100.0
        
        return float(self.current_balance / self.peak_balance * 100)


class MaxDrawdownProtection:
    """(docstring)"""
    
    def __init__(
        self,
        config: DrawdownConfig,
        initial_balance: Decimal,
        close_all_positions_func: Optional[Callable] = None,
        alert_func: Optional[Callable] = None,
    ):
        """
        Args:
            config: ?폭 보호 ?정
            initial_balance: 초기 ?고
            close_all_positions_func: 모든 ????? ?수
            alert_func: ?림 ?수
        """
        self.config = config
        self.tracker = DrawdownTracker(initial_balance)
        self.close_all_positions_func = close_all_positions_func
        self.alert_func = alert_func
        
        self.status = ProtectionStatus.NORMAL
        self.protection_activated_at: Optional[datetime] = None
        self.events: List[ProtectionEvent] = []
        self._max_events = 1000
    
    def update(self, current_balance: Decimal, timestamp: Optional[datetime] = None):
        """
        ?고 ?데?트 ?보호 체크
        
        Args:
            current_balance: ?재 ?고
            timestamp: ?간
        """
        if timestamp is None:
            timestamp = datetime.now(KST)
        
        self.tracker.update_balance(current_balance, timestamp)
        
        if not self.config.enable_protection:
            return
        
        current_dd = self.tracker.calculate_current_drawdown()
        
        # ?태?처리
        if self.status == ProtectionStatus.NORMAL:
            self._check_normal_state(current_dd, timestamp)
        elif self.status == ProtectionStatus.WARNING:
            self._check_warning_state(current_dd, timestamp)
        elif self.status == ProtectionStatus.PROTECTED:
            self._check_protected_state(timestamp)
    
    def _check_normal_state(self, current_dd: float, timestamp: datetime):
        """(docstring)"""
        if current_dd >= self.config.mdd_threshold_percentage:
            # MDD ?계?초과 -> 보호 모드
            self._activate_protection(timestamp)
        elif current_dd >= self.config.warning_threshold_percentage:
            # 경고 ??
            self.status = ProtectionStatus.WARNING
            
            logger.warning(
                f"Drawdown warning: {current_dd:.2f}% "
                f"(threshold: {self.config.warning_threshold_percentage}%)"
            )
            
            if self.alert_func:
                self.alert_func(
                    title="?️ Drawdown Warning",
                    message=f"Current drawdown: {current_dd:.2f}%\n"
                            f"Threshold: {self.config.mdd_threshold_percentage}%",
                )
    
    def _check_warning_state(self, current_dd: float, timestamp: datetime):
        """(docstring)"""
        if current_dd >= self.config.mdd_threshold_percentage:
            # MDD ?계?초과 -> 보호 모드
            self._activate_protection(timestamp)
        elif current_dd < self.config.warning_threshold_percentage:
            # ?복 -> ?상 복?
            self.status = ProtectionStatus.NORMAL
            
            logger.info("Drawdown recovered to normal level")
    
    def _check_protected_state(self, timestamp: datetime):
        """(docstring)"""
        if self.protection_activated_at is None:
            return
        
        # ?각 기간 체크
        cooldown_end = self.protection_activated_at + timedelta(days=self.config.cooldown_days)
        
        if timestamp < cooldown_end:
            # ?각 기간 ?
            return
        
        # ?복 체크
        recovery_pct = self.tracker.get_recovery_percentage()
        recovery_target = 100 - self.config.recovery_percentage
        
        if recovery_pct >= recovery_target:
            # ?복 ?료 -> ?상 복?
            self._deactivate_protection(timestamp)
    
    def _activate_protection(self, timestamp: datetime):
        """(docstring)"""
        self.status = ProtectionStatus.PROTECTED
        self.protection_activated_at = timestamp
        
        current_dd = self.tracker.calculate_current_drawdown()
        mdd = self.tracker.calculate_max_drawdown()
        
        logger.critical(
            f"MDD PROTECTION ACTIVATED! "
            f"Current DD: {current_dd:.2f}%, MDD: {mdd:.2f}%"
        )
        
        positions_closed = 0
        
        # 모든 ?????
        if self.close_all_positions_func:
            try:
                result = self.close_all_positions_func()
                # Await if coroutine
                if asyncio.iscoroutine(result) or asyncio.isfuture(result):
                    try:
                        loop = asyncio.get_running_loop()
                        if asyncio.iscoroutine(result):
                            task = loop.create_task(result)
                            # Store task reference to retrieve result later via callback
                            task.add_done_callback(
                                lambda t: logger.info(f"Emergency close completed: {t.result()} positions")
                                if not t.exception()
                                else logger.error(f"Emergency close failed: {t.exception()}")
                            )
                            # Cannot get exact count synchronously; will be logged via callback
                            positions_closed = -1  # Indicates async close in progress
                        else:
                            positions_closed = result
                    except RuntimeError:
                        # No running loop ??safe to create a new one
                        loop = asyncio.new_event_loop()
                        try:
                            positions_closed = loop.run_until_complete(result)
                        finally:
                            loop.close()
                else:
                    positions_closed = result
                logger.info(f"Closed {positions_closed} positions")
            except Exception as e:
                logger.error(f"Error closing positions: {e}")
        
        # ?벤??기록
        event = ProtectionEvent(
            timestamp=timestamp,
            event_type="protection_activated",
            peak_balance=self.tracker.peak_balance,
            current_balance=self.tracker.current_balance,
            mdd=mdd,
            positions_closed=positions_closed,
        )
        
        self.events.append(event)
        if len(self.events) > self._max_events:
            self.events = self.events[-self._max_events:]
        
        # ?림
        if self.alert_func:
            try:
                self.alert_func(
                    title="??MDD PROTECTION ACTIVATED",
                    message=f"Max Drawdown: {mdd:.2f}%\n"
                            f"Peak: ${self.tracker.peak_balance:.2f}\n"
                            f"Current: ${self.tracker.current_balance:.2f}\n"
                            f"Positions closed: {positions_closed}\n"
                            f"Cash protection mode activated.",
                )
            except Exception as e:
                logger.error(f"Error sending alert: {e}")
    
    def _deactivate_protection(self, timestamp: datetime):
        """(docstring)"""
        self.status = ProtectionStatus.NORMAL
        
        recovery_pct = self.tracker.get_recovery_percentage()
        
        logger.info(
            f"MDD protection deactivated. "
            f"Recovered to {recovery_pct:.2f}% of peak."
        )
        
        # ?벤??기록
        event = ProtectionEvent(
            timestamp=timestamp,
            event_type="protection_deactivated",
            peak_balance=self.tracker.peak_balance,
            current_balance=self.tracker.current_balance,
            mdd=self.tracker.calculate_max_drawdown(),
            positions_closed=0,
        )
        
        self.events.append(event)
        if len(self.events) > self._max_events:
            self.events = self.events[-self._max_events:]
        
        # ?림
        if self.alert_func:
            try:
                self.alert_func(
                    title="??MDD Protection Deactivated",
                    message=f"Account recovered to {recovery_pct:.2f}% of peak.\n"
                            f"Resuming normal trading.",
                )
            except Exception as e:
                logger.error(f"Error sending alert: {e}")
        
        self.protection_activated_at = None
    
    def is_trading_allowed(self) -> bool:
        """(docstring)"""
        return self.status in [ProtectionStatus.NORMAL, ProtectionStatus.WARNING]
    
    def get_snapshot(self) -> DrawdownSnapshot:
        """(docstring)"""
        return DrawdownSnapshot(
            timestamp=datetime.now(KST),
            peak_balance=self.tracker.peak_balance,
            current_balance=self.tracker.current_balance,
            trough_balance=self.tracker.trough_balance,
            current_drawdown=self.tracker.calculate_current_drawdown(),
            max_drawdown=self.tracker.calculate_max_drawdown(),
            status=self.status,
        )
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        snapshot = self.get_snapshot()
        
        return {
            "status": self.status.value,
            "trading_allowed": self.is_trading_allowed(),
            "peak_balance": snapshot.peak_balance,
            "current_balance": snapshot.current_balance,
            "current_drawdown": snapshot.current_drawdown,
            "max_drawdown": snapshot.max_drawdown,
            "recovery_percentage": self.tracker.get_recovery_percentage(),
            "protection_events": len(self.events),
        }


def create_mdd_protection(
    mdd_threshold_percentage: float = 20.0,
    warning_threshold_percentage: float = 15.0,
    recovery_percentage: float = 10.0,
    initial_balance: Decimal = Decimal("10000"),
    enable_protection: bool = True,
) -> MaxDrawdownProtection:
    """
    최? ?폭 보호 ?성 (?토??수)
    
    Args:
        mdd_threshold_percentage: MDD ?계?(%)
        warning_threshold_percentage: 경고 ?계?(%)
        recovery_percentage: ?복 조건 (%)
        initial_balance: 초기 ?고
        enable_protection: 보호 ?성??
    
    Returns:
        MaxDrawdownProtection
    """
    config = DrawdownConfig(
        mdd_threshold_percentage=mdd_threshold_percentage,
        warning_threshold_percentage=warning_threshold_percentage,
        recovery_percentage=recovery_percentage,
        enable_protection=enable_protection,
    )
    
    _balance = initial_balance if isinstance(initial_balance, Decimal) else Decimal(str(initial_balance))
    
    return MaxDrawdownProtection(
        config=config,
        initial_balance=_balance,
    )
