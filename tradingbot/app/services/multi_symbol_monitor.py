"""
Multi-Symbol Monitoring

?일 ??로?스가 ?십 ?종목???시??감시?????도?
Asyncio Task Group???용??병렬 모니?링 구현

- ?볼??립?인 Task ?행
- ?율?인 리소??관?
- ?러 격리 (???볼 ?러가 ?체???향 ?음)
- ?적 ?볼 추?/?거
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Dict, List, Optional, Callable, Any, Set
from enum import Enum
from shared.core.logger import get_logger
from shared.core.timezone import KST


logger = get_logger(__name__)


class SymbolStatus(Enum):
    """(docstring)"""
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


@dataclass
class SymbolData:
    """(docstring)"""
    symbol: str
    timestamp: datetime
    price: Decimal
    volume: int
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SymbolMonitorState:
    """(docstring)"""
    symbol: str
    status: SymbolStatus
    start_time: Optional[datetime] = None
    last_update_time: Optional[datetime] = None
    update_count: int = 0
    error_count: int = 0
    last_error: Optional[str] = None
    last_data: Optional[SymbolData] = None


@dataclass
class MonitoringStatistics:
    """(docstring)"""
    total_symbols: int
    active_symbols: int
    paused_symbols: int
    error_symbols: int
    total_updates: int
    total_errors: int
    uptime_seconds: float


class SymbolMonitor:
    """
    ?일 ?볼 모니??
    
    개별 ?볼??????립?인 모니?링 로직
    """
    
    def __init__(
        self,
        symbol: str,
        data_fetcher: Callable[[str], Any],
        data_handler: Callable[[SymbolData], None],
        error_handler: Optional[Callable[[str, Exception], None]] = None,
        update_interval: float = 1.0,
        max_retries: int = 3,
    ):
        """
        Args:
            symbol: ?볼 코드
            data_fetcher: ?이??가?오??수 (async)
            data_handler: ?이??처리 ?수
            error_handler: ?러 처리 ?수
            update_interval: ?데?트 주기 (?
            max_retries: 최? ?시???수
        """
        self.symbol = symbol
        self.data_fetcher = data_fetcher
        self.data_handler = data_handler
        self.error_handler = error_handler
        self.update_interval = update_interval
        self.max_retries = max_retries
        
        self.state = SymbolMonitorState(
            symbol=symbol,
            status=SymbolStatus.IDLE,
        )
        
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        self._pause_event = asyncio.Event()
        self._pause_event.set()  # 초기?는 ?시?? ?님
    
    async def start(self):
        """(docstring)"""
        if self.state.status == SymbolStatus.RUNNING:
            logger.warning(f"{self.symbol}: Already running")
            return
        
        self.state.status = SymbolStatus.RUNNING
        self.state.start_time = datetime.now(KST)
        self._stop_event.clear()
        
        self._task = asyncio.create_task(self._monitoring_loop())
        
        logger.info(f"{self.symbol}: Monitoring started")
    
    async def stop(self):
        """(docstring)"""
        if self.state.status == SymbolStatus.STOPPED:
            return
        
        self.state.status = SymbolStatus.STOPPED
        self._stop_event.set()
        
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
        
        logger.info(f"{self.symbol}: Monitoring stopped")
    
    def pause(self):
        """(docstring)"""
        if self.state.status == SymbolStatus.RUNNING:
            self.state.status = SymbolStatus.PAUSED
            self._pause_event.clear()
            logger.info(f"{self.symbol}: Monitoring paused")
    
    def resume(self):
        """(docstring)"""
        if self.state.status == SymbolStatus.PAUSED:
            self.state.status = SymbolStatus.RUNNING
            self._pause_event.set()
            logger.info(f"{self.symbol}: Monitoring resumed")
    
    async def _monitoring_loop(self):
        """(docstring)"""
        retry_count = 0
        
        while not self._stop_event.is_set():
            try:
                # ?시?? ?인
                await self._pause_event.wait()
                
                # ?이??가?오?
                raw_data = await self.data_fetcher(self.symbol)
                
                # ?이??변??
                symbol_data = self._convert_to_symbol_data(raw_data)
                
                # ?이??처리
                self.data_handler(symbol_data)
                
                # ?태 ?데?트
                self.state.last_update_time = datetime.now(KST)
                self.state.update_count += 1
                self.state.last_data = symbol_data
                
                # ?시??카운??리셋
                retry_count = 0
                
                # ?음 ?데?트까? ??
                await asyncio.sleep(self.update_interval)
            
            except asyncio.CancelledError:
                logger.info(f"{self.symbol}: Monitoring cancelled")
                break
            
            except Exception as e:
                self.state.error_count += 1
                self.state.last_error = str(e)
                
                logger.error(f"{self.symbol}: Error - {e}")
                
                if self.error_handler:
                    try:
                        self.error_handler(self.symbol, e)
                    except Exception as handler_error:
                        logger.error(f"{self.symbol}: Error handler failed - {handler_error}")
                
                retry_count += 1
                
                if retry_count >= self.max_retries:
                    self.state.status = SymbolStatus.ERROR
                    logger.error(f"{self.symbol}: Max retries reached, stopping")
                    break
                
                # ?시??????(exponential backoff)
                await asyncio.sleep(min(2 ** retry_count, 30))
    
    def _convert_to_symbol_data(self, raw_data: Any) -> SymbolData:
        """(docstring)"""
        # 기본 변??로직 (?제로는 ?이???식??맞게 구현)
        if isinstance(raw_data, dict):
            return SymbolData(
                symbol=self.symbol,
                timestamp=datetime.now(KST),
                price=Decimal(str(raw_data.get("price", 0))),
                volume=raw_data.get("volume", 0),
                metadata=raw_data.get("metadata", {}),
            )
        elif isinstance(raw_data, SymbolData):
            return raw_data
        else:
            raise ValueError(f"Unsupported data type: {type(raw_data)}")
    
    def get_state(self) -> SymbolMonitorState:
        """(docstring)"""
        return self.state


class MultiSymbolMonitor:
    """
    멀???볼 모니??
    
    ?러 ?볼???시??모니?링?는 메인 ?래??
    """
    
    def __init__(
        self,
        data_fetcher: Callable[[str], Any],
        data_handler: Callable[[SymbolData], None],
        error_handler: Optional[Callable[[str, Exception], None]] = None,
        default_update_interval: float = 1.0,
        max_concurrent_symbols: int = 100,
    ):
        """
        Args:
            data_fetcher: ?이??가?오??수
            data_handler: ?이??처리 ?수
            error_handler: ?러 처리 ?수
            default_update_interval: 기본 ?데?트 주기
            max_concurrent_symbols: 최? ?시 모니?링 ?볼 ??
        """
        self.data_fetcher = data_fetcher
        self.data_handler = data_handler
        self.error_handler = error_handler
        self.default_update_interval = default_update_interval
        self.max_concurrent_symbols = max_concurrent_symbols
        
        self.monitors: Dict[str, SymbolMonitor] = {}
        self.start_time: Optional[datetime] = None
    
    async def add_symbol(
        self,
        symbol: str,
        update_interval: Optional[float] = None,
        auto_start: bool = True,
    ) -> SymbolMonitor:
        """
        ?볼 추?
        
        Args:
            symbol: ?볼 코드
            update_interval: ?데?트 주기 (None?면 기본??용)
            auto_start: ?동 ?작 ??
            
        Returns:
            ?성??SymbolMonitor
        """
        if symbol in self.monitors:
            logger.warning(f"{symbol}: Already exists")
            return self.monitors[symbol]
        
        if len(self.monitors) >= self.max_concurrent_symbols:
            raise ValueError(f"Max concurrent symbols ({self.max_concurrent_symbols}) reached")
        
        interval = update_interval if update_interval is not None else self.default_update_interval
        
        monitor = SymbolMonitor(
            symbol=symbol,
            data_fetcher=self.data_fetcher,
            data_handler=self.data_handler,
            error_handler=self.error_handler,
            update_interval=interval,
        )
        
        self.monitors[symbol] = monitor
        
        if auto_start:
            await monitor.start()
        
        logger.info(f"{symbol}: Added to monitoring")
        
        return monitor
    
    async def remove_symbol(self, symbol: str):
        """(docstring)"""
        if symbol not in self.monitors:
            logger.warning(f"{symbol}: Not found")
            return
        
        monitor = self.monitors[symbol]
        await monitor.stop()
        
        del self.monitors[symbol]
        
        logger.info(f"{symbol}: Removed from monitoring")
    
    async def add_symbols(
        self,
        symbols: List[str],
        update_interval: Optional[float] = None,
    ):
        """(docstring)"""
        tasks = []
        
        for symbol in symbols:
            task = self.add_symbol(symbol, update_interval=update_interval)
            tasks.append(task)
        
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def remove_symbols(self, symbols: List[str]):
        """(docstring)"""
        tasks = []
        
        for symbol in symbols:
            task = self.remove_symbol(symbol)
            tasks.append(task)
        
        await asyncio.gather(*tasks, return_exceptions=True)
    
    async def start_all(self):
        """(docstring)"""
        if not self.start_time:
            self.start_time = datetime.now(KST)
        
        tasks = []
        
        for monitor in self.monitors.values():
            if monitor.state.status == SymbolStatus.IDLE:
                tasks.append(monitor.start())
        
        await asyncio.gather(*tasks, return_exceptions=True)
        
        logger.info(f"Started monitoring {len(tasks)} symbols")
    
    async def stop_all(self):
        """(docstring)"""
        tasks = []
        
        for monitor in self.monitors.values():
            if monitor.state.status in [SymbolStatus.RUNNING, SymbolStatus.PAUSED]:
                tasks.append(monitor.stop())
        
        await asyncio.gather(*tasks, return_exceptions=True)
        
        logger.info(f"Stopped monitoring {len(tasks)} symbols")
    
    def pause_symbol(self, symbol: str):
        """(docstring)"""
        if symbol in self.monitors:
            self.monitors[symbol].pause()
    
    def resume_symbol(self, symbol: str):
        """(docstring)"""
        if symbol in self.monitors:
            self.monitors[symbol].resume()
    
    def get_active_symbols(self) -> List[str]:
        """(docstring)"""
        return [
            symbol
            for symbol, monitor in self.monitors.items()
            if monitor.state.status == SymbolStatus.RUNNING
        ]
    
    def get_all_states(self) -> Dict[str, SymbolMonitorState]:
        """(docstring)"""
        return {
            symbol: monitor.get_state()
            for symbol, monitor in self.monitors.items()
        }
    
    def get_statistics(self) -> MonitoringStatistics:
        """(docstring)"""
        states = self.get_all_states()
        
        total_symbols = len(states)
        active_symbols = sum(1 for s in states.values() if s.status == SymbolStatus.RUNNING)
        paused_symbols = sum(1 for s in states.values() if s.status == SymbolStatus.PAUSED)
        error_symbols = sum(1 for s in states.values() if s.status == SymbolStatus.ERROR)
        
        total_updates = sum(s.update_count for s in states.values())
        total_errors = sum(s.error_count for s in states.values())
        
        uptime = 0.0
        if self.start_time:
            uptime = (datetime.now(KST) - self.start_time).total_seconds()
        
        return MonitoringStatistics(
            total_symbols=total_symbols,
            active_symbols=active_symbols,
            paused_symbols=paused_symbols,
            error_symbols=error_symbols,
            total_updates=total_updates,
            total_errors=total_errors,
            uptime_seconds=uptime,
        )
    
    async def health_check(self) -> Dict[str, bool]:
        """(docstring)"""
        health = {}
        
        for symbol, monitor in self.monitors.items():
            state = monitor.get_state()
            
            # ?상: RUNNING ?태?고 최근 ?데?트가 ?음
            is_healthy = (
                state.status == SymbolStatus.RUNNING
                and state.last_update_time is not None
                and (datetime.now(KST) - state.last_update_time).total_seconds() < 60
            )
            
            health[symbol] = is_healthy
        
        return health


class SymbolGroupMonitor:
    """
    ?볼 그룹 모니??
    
    ?볼??그룹?로 묶어??관?(?? ?종? ?장?
    """
    
    def __init__(
        self,
        multi_monitor: MultiSymbolMonitor,
    ):
        """
        Args:
            multi_monitor: MultiSymbolMonitor ?스?스
        """
        self.multi_monitor = multi_monitor
        self.groups: Dict[str, Set[str]] = {}
    
    def create_group(self, group_name: str, symbols: List[str]):
        """(docstring)"""
        self.groups[group_name] = set(symbols)
        logger.info(f"Group '{group_name}' created with {len(symbols)} symbols")
    
    async def start_group(self, group_name: str):
        """(docstring)"""
        if group_name not in self.groups:
            raise ValueError(f"Group '{group_name}' not found")
        
        symbols = list(self.groups[group_name])
        await self.multi_monitor.add_symbols(symbols)
        
        logger.info(f"Group '{group_name}' monitoring started")
    
    async def stop_group(self, group_name: str):
        """(docstring)"""
        if group_name not in self.groups:
            raise ValueError(f"Group '{group_name}' not found")
        
        symbols = list(self.groups[group_name])
        await self.multi_monitor.remove_symbols(symbols)
        
        logger.info(f"Group '{group_name}' monitoring stopped")
    
    def get_group_symbols(self, group_name: str) -> List[str]:
        """(docstring)"""
        if group_name not in self.groups:
            return []
        return list(self.groups[group_name])
    
    def get_all_groups(self) -> Dict[str, List[str]]:
        """모든 그룹 조회"""
        return {
            name: list(symbols)
            for name, symbols in self.groups.items()
        }


async def create_multi_symbol_monitor(
    data_fetcher: Callable[[str], Any],
    data_handler: Callable[[SymbolData], None],
    symbols: Optional[List[str]] = None,
    update_interval: float = 1.0,
    error_handler: Optional[Callable[[str, Exception], None]] = None,
) -> MultiSymbolMonitor:
    """
    멀???볼 모니???토??수
    
    Args:
        data_fetcher: ?이??가?오??수
        data_handler: ?이??처리 ?수
        symbols: 초기 ?볼 목록
        update_interval: ?데?트 주기
        error_handler: ?러 처리 ?수
        
    Returns:
        ?정??MultiSymbolMonitor ?스?스
    """
    monitor = MultiSymbolMonitor(
        data_fetcher=data_fetcher,
        data_handler=data_handler,
        error_handler=error_handler,
        default_update_interval=update_interval,
    )
    
    if symbols:
        await monitor.add_symbols(symbols, update_interval=update_interval)
    
    return monitor
