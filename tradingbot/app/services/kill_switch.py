"""
Daily Loss Limit (Kill Switch)

?루 ?실 ?도???달 ??봇을 강제 종료?고 모든 ???을 ??는 Kill Switch 로직???공?니??

Kill Switch 목적:
- ?상?못한 ???실로???계좌 보호
- ?루 최? ?실 ?도 ?정 (?? 계좌??5%)
- 감정?????방? (?동 종료)

?작 ?리:
1. ?루 ?실 ?적 추적
2. ?실 ?도 ?달 ??
   - 모든 진행 중인 주문 취소
   - 모든 ?픈 ?????
   - ?강제 종료
   - ?림 발송
3. ?음 거래?까지 거래 ?개 불?
"""

from dataclasses import dataclass, field
from datetime import datetime, date, time, timezone
from typing import Optional, Callable, List, Dict, Any
from decimal import Decimal
from enum import Enum
import asyncio
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class KillSwitchStatus(Enum):
    """(docstring)"""
    ACTIVE = "active"  # ?상 ?영 ?
    TRIGGERED = "triggered"  # Kill Switch 발동
    COOLDOWN = "cooldown"  # ?각 기간


@dataclass
class DailyPnL:
    """(docstring)"""
    date: date
    realized_pnl: Decimal = Decimal("0")
    unrealized_pnl: Decimal = Decimal("0")
    
    def __setattr__(self, name, value):
        """(docstring)"""
        if name in ("realized_pnl", "unrealized_pnl") and not isinstance(value, Decimal):
            value = Decimal(str(value))
        super().__setattr__(name, value)
    
    @property
    def total_pnl(self) -> Decimal:
        """(docstring)"""
        return self.realized_pnl + self.unrealized_pnl
    
    def update_total(self):
        """(docstring)"""
        pass


@dataclass
class KillSwitchConfig:
    """(docstring)"""
    daily_loss_limit: float  # ?루 최? ?실 (??? USD)
    daily_loss_limit_percentage: Optional[float] = None  # 계좌 ??비율 (%)
    enable_kill_switch: bool = True  # Kill Switch ?성??
    cooldown_until_next_day: bool = True  # ?음 거래?까지 ??


@dataclass
class KillSwitchEvent:
    """(docstring)"""
    timestamp: datetime
    trigger_reason: str
    daily_loss: Decimal
    loss_limit: Decimal
    positions_closed: int
    orders_cancelled: int


class KillSwitchManager:
    """Kill Switch 관리자"""
    
    def __init__(
        self,
        config: KillSwitchConfig,
        account_balance: Decimal,
        close_all_positions_func: Optional[Callable] = None,
        cancel_all_orders_func: Optional[Callable] = None,
        shutdown_bot_func: Optional[Callable] = None,
        alert_func: Optional[Callable] = None,
    ):
        """
        Args:
            config: Kill Switch 설정
            account_balance: 계좌 잔고 (Decimal)
            close_all_positions_func: 모든 포지션 청산 함수
            cancel_all_orders_func: 모든 주문 취소 함수
            shutdown_bot_func: 봇 종료 함수
            alert_func: 알림 함수
        """
        self.config = config
        self.account_balance = Decimal(str(account_balance)) if not isinstance(account_balance, Decimal) else account_balance
        self.close_all_positions_func = close_all_positions_func
        self.cancel_all_orders_func = cancel_all_orders_func
        self.shutdown_bot_func = shutdown_bot_func
        self.alert_func = alert_func
        
        self.status = KillSwitchStatus.ACTIVE
        self.daily_pnl: Dict[date, DailyPnL] = {}
        self.kill_switch_events: List[KillSwitchEvent] = []
        
        self.current_date = date.today()
        self._initialize_daily_pnl()
    
    def _initialize_daily_pnl(self):
        """(docstring)"""
        if self.current_date not in self.daily_pnl:
            self.daily_pnl[self.current_date] = DailyPnL(date=self.current_date)
    
    def _check_date_rollover(self):
        """(docstring)"""
        today = date.today()
        
        if today != self.current_date:
            logger.info(f"Date rollover: {self.current_date} -> {today}")
            
            self.current_date = today
            self._initialize_daily_pnl()
            
            # ?각 기간 종료
            if self.status == KillSwitchStatus.COOLDOWN:
                self.status = KillSwitchStatus.ACTIVE
                logger.info("Kill Switch cooldown period ended. Resuming normal operation.")
    
    def get_loss_limit(self) -> Decimal:
        """(docstring)"""
        if self.config.daily_loss_limit_percentage is not None:
            # 계좌 ?고 ??비율
            return Decimal(str(self.account_balance)) * (Decimal(str(self.config.daily_loss_limit_percentage)) / Decimal("100"))
        else:
            # ???
            return Decimal(str(self.config.daily_loss_limit))
    
    def update_realized_pnl(self, pnl: float):
        """(docstring)"""
        self._check_date_rollover()
        
        today_pnl = self.daily_pnl[self.current_date]
        today_pnl.realized_pnl += Decimal(str(pnl))
        
        logger.debug(
            f"Realized PnL updated: {pnl:+.2f} "
            f"(Total: {today_pnl.total_pnl:+.2f})"
        )
        
        self._check_loss_limit()
    
    def update_unrealized_pnl(self, pnl: float):
        """(docstring)"""
        self._check_date_rollover()
        
        today_pnl = self.daily_pnl[self.current_date]
        today_pnl.unrealized_pnl = Decimal(str(pnl))
        
        self._check_loss_limit()
    
    def _check_loss_limit(self):
        """(docstring)"""
        if not self.config.enable_kill_switch:
            return
        
        if self.status == KillSwitchStatus.TRIGGERED:
            return
        
        today_pnl = self.daily_pnl[self.current_date]
        loss_limit = self.get_loss_limit()
        
        # ?실 ?도 초과 (?실? ?수)
        if today_pnl.total_pnl < -loss_limit:
            logger.critical(
                f"KILL SWITCH TRIGGERED! "
                f"Daily loss: ${today_pnl.total_pnl:.2f} "
                f"(Limit: ${loss_limit:.2f})"
            )
            
            self._trigger_kill_switch(
                trigger_reason=f"Daily loss limit exceeded: ${today_pnl.total_pnl:.2f}",
                daily_loss=abs(today_pnl.total_pnl),
                loss_limit=loss_limit,
            )
    
    def _trigger_kill_switch(
        self,
        trigger_reason: str,
        daily_loss: Decimal,
        loss_limit: Decimal,
    ):
        """Kill Switch 발동"""
        self.status = KillSwitchStatus.TRIGGERED
        
        positions_closed = 0
        orders_cancelled = 0
        
        # 1. 모든 주문 취소
        if self.cancel_all_orders_func:
            try:
                orders_cancelled = self.cancel_all_orders_func()
                logger.info(f"Cancelled {orders_cancelled} orders")
            except Exception as e:
                logger.error(f"Error cancelling orders: {e}")
        
        # 2. 모든 ?????
        if self.close_all_positions_func:
            try:
                positions_closed = self.close_all_positions_func()
                logger.info(f"Closed {positions_closed} positions")
            except Exception as e:
                logger.error(f"Error closing positions: {e}")
        
        # 3. ?벤??기록
        event = KillSwitchEvent(
            timestamp=datetime.now(KST),
            trigger_reason=trigger_reason,
            daily_loss=daily_loss,
            loss_limit=loss_limit,
            positions_closed=positions_closed,
            orders_cancelled=orders_cancelled,
        )
        
        self.kill_switch_events.append(event)
        
        # 4. ?림 발송
        if self.alert_func:
            try:
                self.alert_func(
                    title="? KILL SWITCH ACTIVATED",
                    message=f"{trigger_reason}\n"
                            f"Loss: ${daily_loss:.2f}\n"
                            f"Limit: ${loss_limit:.2f}\n"
                            f"Positions closed: {positions_closed}\n"
                            f"Orders cancelled: {orders_cancelled}",
                )
            except Exception as e:
                logger.error(f"Error sending alert: {e}")
        
        # 5. ?각 기간 ?정
        if self.config.cooldown_until_next_day:
            self.status = KillSwitchStatus.COOLDOWN
        
        # 6. ?종료
        if self.shutdown_bot_func:
            try:
                self.shutdown_bot_func()
                logger.info("Bot shutdown initiated")
            except Exception as e:
                logger.error(f"Error shutting down bot: {e}")
    
    def is_trading_allowed(self) -> bool:
        """(docstring)"""
        self._check_date_rollover()
        
        return self.status == KillSwitchStatus.ACTIVE
    
    def get_daily_pnl(self, target_date: Optional[date] = None) -> Optional[DailyPnL]:
        """(docstring)"""
        target = target_date or self.current_date
        return self.daily_pnl.get(target)
    
    def get_remaining_loss_budget(self) -> Decimal:
        """(docstring)"""
        today_pnl = self.daily_pnl[self.current_date]
        loss_limit = self.get_loss_limit()
        
        # ?실 ?도 - ?재 ?실
        return loss_limit + today_pnl.total_pnl
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        today_pnl = self.daily_pnl[self.current_date]
        loss_limit = self.get_loss_limit()
        remaining_budget = self.get_remaining_loss_budget()
        
        return {
            "status": self.status.value,
            "trading_allowed": self.is_trading_allowed(),
            "daily_realized_pnl": today_pnl.realized_pnl,
            "daily_unrealized_pnl": today_pnl.unrealized_pnl,
            "daily_total_pnl": today_pnl.total_pnl,
            "loss_limit": loss_limit,
            "remaining_loss_budget": remaining_budget,
            "kill_switch_events_count": len(self.kill_switch_events),
        }


class AsyncKillSwitchManager(KillSwitchManager):
    """(docstring)"""
    
    def __init__(
        self,
        config: KillSwitchConfig,
        account_balance: Decimal,
        close_all_positions_func: Optional[Callable] = None,
        cancel_all_orders_func: Optional[Callable] = None,
        shutdown_bot_func: Optional[Callable] = None,
        alert_func: Optional[Callable] = None,
    ):
        super().__init__(
            config=config,
            account_balance=account_balance,
            close_all_positions_func=close_all_positions_func,
            cancel_all_orders_func=cancel_all_orders_func,
            shutdown_bot_func=shutdown_bot_func,
            alert_func=alert_func,
        )
    
    async def _trigger_kill_switch_async(
        self,
        trigger_reason: str,
        daily_loss: Decimal,
        loss_limit: Decimal,
    ):
        """(docstring)"""
        self.status = KillSwitchStatus.TRIGGERED
        
        positions_closed = 0
        orders_cancelled = 0
        
        # 1. 모든 주문 취소
        if self.cancel_all_orders_func:
            try:
                if asyncio.iscoroutinefunction(self.cancel_all_orders_func):
                    orders_cancelled = await self.cancel_all_orders_func()
                else:
                    orders_cancelled = self.cancel_all_orders_func()
                
                logger.info(f"Cancelled {orders_cancelled} orders")
            except Exception as e:
                logger.error(f"Error cancelling orders: {e}")
        
        # 2. 모든 ?????
        if self.close_all_positions_func:
            try:
                if asyncio.iscoroutinefunction(self.close_all_positions_func):
                    positions_closed = await self.close_all_positions_func()
                else:
                    positions_closed = self.close_all_positions_func()
                
                logger.info(f"Closed {positions_closed} positions")
            except Exception as e:
                logger.error(f"Error closing positions: {e}")
        
        # 3. ?벤??기록
        event = KillSwitchEvent(
            timestamp=datetime.now(KST),
            trigger_reason=trigger_reason,
            daily_loss=daily_loss,
            loss_limit=loss_limit,
            positions_closed=positions_closed,
            orders_cancelled=orders_cancelled,
        )
        
        self.kill_switch_events.append(event)
        
        # 4. ?림 발송
        if self.alert_func:
            try:
                if asyncio.iscoroutinefunction(self.alert_func):
                    await self.alert_func(
                        title="? KILL SWITCH ACTIVATED",
                        message=f"{trigger_reason}\n"
                                f"Loss: ${daily_loss:.2f}\n"
                                f"Limit: ${loss_limit:.2f}",
                    )
                else:
                    self.alert_func(
                        title="? KILL SWITCH ACTIVATED",
                        message=f"{trigger_reason}\n"
                                f"Loss: ${daily_loss:.2f}\n"
                                f"Limit: ${loss_limit:.2f}",
                    )
            except Exception as e:
                logger.error(f"Error sending alert: {e}")
        
        # 5. ?각 기간 ?정
        if self.config.cooldown_until_next_day:
            self.status = KillSwitchStatus.COOLDOWN
        
        # 6. ?종료
        if self.shutdown_bot_func:
            try:
                if asyncio.iscoroutinefunction(self.shutdown_bot_func):
                    await self.shutdown_bot_func()
                else:
                    self.shutdown_bot_func()
                
                logger.info("Bot shutdown initiated")
            except Exception as e:
                logger.error(f"Error shutting down bot: {e}")
    
    def _trigger_kill_switch(self, trigger_reason: str, daily_loss: Decimal, loss_limit: Decimal):
        """(docstring)"""
        # Set status synchronously to prevent duplicate triggers from rapid calls
        self.status = KillSwitchStatus.TRIGGERED
        
        task = asyncio.create_task(
            self._trigger_kill_switch_async(trigger_reason, daily_loss, loss_limit)
        )
        task.add_done_callback(
            lambda t: logger.error(f"Kill switch task failed: {t.exception()}") if t.exception() else None
        )


def create_kill_switch_manager(
    daily_loss_limit: Optional[Decimal] = None,
    daily_loss_limit_percentage: Optional[float] = 5.0,
    account_balance: Decimal = Decimal("10000"),
    enable_kill_switch: bool = True,
    async_mode: bool = False,
) -> KillSwitchManager:
    """
    Kill Switch 관리자 생성 (팩토리 함수)
    
    Args:
        daily_loss_limit: 하루 최대 손실 (절대값)
        daily_loss_limit_percentage: 하루 최대 손실 (계좌 대비 %)
        account_balance: 계좌 잔고
        enable_kill_switch: Kill Switch 활성화
        async_mode: 비동기 모드
    
    Returns:
        KillSwitchManager 또는 AsyncKillSwitchManager
    """
    _balance = Decimal(str(account_balance)) if not isinstance(account_balance, Decimal) else account_balance
    
    config = KillSwitchConfig(
        daily_loss_limit=daily_loss_limit or Decimal("0"),
        daily_loss_limit_percentage=daily_loss_limit_percentage,
        enable_kill_switch=enable_kill_switch,
    )
    
    if async_mode:
        return AsyncKillSwitchManager(
            config=config,
            account_balance=_balance,
        )
    else:
        return KillSwitchManager(
            config=config,
            account_balance=_balance,
        )


# ======================================================================
# KIS Broker-side Order Cancel / Revision Helpers
# ======================================================================

class KISOrderCancelHelper:
    """Cancel or revise outstanding orders via KIS OpenAPI.

    Designed to be called during kill-switch activation to ensure
    the real broker account is also cleaned up, not just the paper side.
    """

    @staticmethod
    async def cancel_all_orders_via_kis() -> int:
        """Cancel all outstanding orders via ``order_rvsecncl``.

        Returns the number of orders for which cancellation was requested.
        """
        cancelled = 0
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            # First, get cancellable orders
            df = await asyncio.to_thread(dsf.inquire_psbl_rvsecncl)
            ka.smart_sleep()

            if df is None or (hasattr(df, "empty") and df.empty):
                logger.info("No cancellable orders from KIS")
                return 0

            records = df.to_dict(orient="records") if hasattr(df, "to_dict") else []
            for rec in records:
                order_no = rec.get("odno", "")
                symbol = rec.get("pdno", "")
                qty = rec.get("psbl_qty", rec.get("ord_qty", "0"))
                if not order_no:
                    continue
                try:
                    await asyncio.to_thread(
                        dsf.order_rvsecncl,
                        ord_dvsn="00",
                        rvse_cncl_dvsn_cd="02",  # 02 = cancel
                        orgn_odno=order_no,
                        pdno=symbol,
                        qty=str(qty),
                        unpr="0",
                    )
                    ka.smart_sleep()
                    cancelled += 1
                except Exception as exc:
                    logger.warning("KIS cancel order %s failed: %s", order_no, exc)

            logger.info("KIS: cancelled %d orders via order_rvsecncl", cancelled)
        except Exception as exc:
            logger.error("KIS cancel all orders failed: %s", exc)
        return cancelled

    @staticmethod
    async def get_cancellable_orders() -> list:
        """List orders that can be cancelled/revised."""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.inquire_psbl_rvsecncl)
            ka.smart_sleep()
            if df is not None and hasattr(df, "to_dict") and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS inquire_psbl_rvsecncl failed: %s", exc)
        return []
