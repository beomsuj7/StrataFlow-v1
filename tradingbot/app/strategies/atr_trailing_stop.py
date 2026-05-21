"""
ATR-Based Trailing Stop

단순 고정 % 기반이 아닌, ATR(Average True Range, 평균 진폭) 기반의
동적 트레일링 스탑 구현

- ATR: 변동성 측정 지표
- 변동성이 높을 때는 스탑을 넓게, 낮을 때는 좁게 설정
- 시장 상황에 맞춰 자동 조정
"""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Optional, List, Callable
from enum import Enum
from collections import deque
import statistics


class PositionSide(Enum):
    """포지션 방향"""
    LONG = "LONG"
    SHORT = "SHORT"


@dataclass
class OHLC:
    """OHLC (Open, High, Low, Close) 데이터"""
    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int = 0

    def __post_init__(self):
        """auto-convert float -> Decimal"""
        for fld in ("open", "high", "low", "close"):
            val = getattr(self, fld)
            if not isinstance(val, Decimal):
                object.__setattr__(self, fld, Decimal(str(val)))


@dataclass
class ATRCalculation:
    """ATR 계산 결과"""
    atr: Decimal
    true_ranges: List[Decimal]
    period: int
    timestamp: datetime


@dataclass
class TrailingStopState:
    """트레일링 스탑 상태"""
    position_side: PositionSide
    entry_price: Decimal
    entry_time: datetime
    
    current_price: Decimal
    stop_price: Decimal
    
    highest_price: Decimal  # LONG 포지션의 최고가
    lowest_price: Decimal   # SHORT 포지션의 최저가
    
    atr_value: Decimal
    multiplier: float
    
    triggered: bool = False
    trigger_time: Optional[datetime] = None
    trigger_price: Optional[Decimal] = None
    
    profit_loss: Decimal = Decimal("0")
    profit_loss_pct: float = 0.0
    
    update_count: int = 0
    last_update_time: Optional[datetime] = None


class ATRCalculator:
    """
    ATR (Average True Range) 계산기
    
    True Range = max(
        High - Low,
        abs(High - Previous Close),
        abs(Low - Previous Close)
    )
    
    ATR = True Range의 이동평균 (일반적으로 14일)
    """
    
    def __init__(
        self,
        period: int = 14,
        smoothing_method: str = "ema",  # "sma" or "ema"
    ):
        """
        Args:
            period: ATR 계산 기간
            smoothing_method: 평활화 방법 ("sma": 단순이동평균, "ema": 지수이동평균)
        """
        self.period = period
        self.smoothing_method = smoothing_method
        
        self.bars: deque = deque(maxlen=period + 1)  # +1 for previous close
        self.atr_value: Optional[Decimal] = None
        
        # EMA용 이전 ATR
        self.previous_atr: Optional[Decimal] = None
    
    def add_bar(self, bar: OHLC) -> Optional[ATRCalculation]:
        """
        새로운 바 추가 및 ATR 계산
        
        Args:
            bar: OHLC 바
            
        Returns:
            ATR 계산 결과 (데이터 부족 시 None)
        """
        self.bars.append(bar)
        
        if len(self.bars) < 2:
            # True Range 계산 불가
            return None
        
        # True Range 계산
        true_ranges = []
        
        for i in range(1, len(self.bars)):
            prev_bar = self.bars[i - 1]
            curr_bar = self.bars[i]
            
            tr = self._calculate_true_range(
                high=curr_bar.high,
                low=curr_bar.low,
                prev_close=prev_bar.close,
            )
            true_ranges.append(tr)
        
        if len(true_ranges) < self.period:
            # 아직 ATR 계산 불가
            return None
        
        # ATR 계산
        if self.smoothing_method == "sma":
            atr = statistics.mean(true_ranges[-self.period:])
        else:  # ema
            if self.previous_atr is None:
                # 첫 ATR은 SMA로 시작
                atr = statistics.mean(true_ranges[-self.period:])
            else:
                # EMA: ATR = (Previous ATR * (period - 1) + Current TR) / period
                current_tr = true_ranges[-1]
                atr = (self.previous_atr * (self.period - 1) + current_tr) / self.period
            
            self.previous_atr = atr
        
        self.atr_value = atr
        
        return ATRCalculation(
            atr=atr,
            true_ranges=true_ranges,
            period=self.period,
            timestamp=bar.timestamp,
        )
    
    def _calculate_true_range(
        self,
        high: Decimal,
        low: Decimal,
        prev_close: Decimal,
    ) -> Decimal:
        """True Range 계산"""
        return max(
            high - low,
            abs(high - prev_close),
            abs(low - prev_close),
        )
    
    def get_current_atr(self) -> Optional[Decimal]:
        """현재 ATR 값 조회"""
        return self.atr_value
    
    def reset(self):
        """계산기 리셋"""
        self.bars.clear()
        self.atr_value = None
        self.previous_atr = None


class ATRTrailingStop:
    """
    ATR 기반 트레일링 스탑
    
    스탑 로스 거리 = ATR × multiplier
    
    - LONG: Stop Price = Highest Price - (ATR × multiplier)
    - SHORT: Stop Price = Lowest Price + (ATR × multiplier)
    """
    
    def __init__(
        self,
        atr_calculator: ATRCalculator,
        multiplier: float = 2.0,
        callback_on_trigger: Optional[Callable[[TrailingStopState], None]] = None,
    ):
        """
        Args:
            atr_calculator: ATR 계산기
            multiplier: ATR 배수 (일반적으로 2~3)
            callback_on_trigger: 스탑 트리거 시 콜백
        """
        self.atr_calculator = atr_calculator
        self.multiplier = multiplier
        self.callback_on_trigger = callback_on_trigger
        
        self.state: Optional[TrailingStopState] = None
    
    def start(
        self,
        position_side: PositionSide,
        entry_price: Decimal,
        entry_time: datetime,
        initial_atr: Optional[Decimal] = None,
    ) -> TrailingStopState:
        """
        트레일링 스탑 시작
        
        Args:
            position_side: 포지션 방향
            entry_price: 진입 가격
            entry_time: 진입 시간
            initial_atr: 초기 ATR (None이면 현재 ATR 사용)
            
        Returns:
            초기 상태
        """
        atr = initial_atr if initial_atr is not None else self.atr_calculator.get_current_atr()
        
        _entry = entry_price if isinstance(entry_price, Decimal) else Decimal(str(entry_price))
        
        if atr is None:
            raise ValueError("ATR not available. Add bars to calculator first.")
        
        _mult = Decimal(str(self.multiplier))
        
        # 초기 스탑 가격 계산
        if position_side == PositionSide.LONG:
            stop_price = _entry - (atr * _mult)
            highest_price = _entry
            lowest_price = _entry
        else:  # SHORT
            stop_price = _entry + (atr * _mult)
            highest_price = _entry
            lowest_price = _entry
        
        self.state = TrailingStopState(
            position_side=position_side,
            entry_price=_entry,
            entry_time=entry_time,
            current_price=_entry,
            stop_price=stop_price,
            highest_price=highest_price,
            lowest_price=lowest_price,
            atr_value=atr,
            multiplier=self.multiplier,
        )
        
        return self.state
    
    def update(
        self,
        current_price: Decimal,
        current_time: datetime,
        current_atr: Optional[Decimal] = None,
    ) -> TrailingStopState:
        """
        현재가 업데이트 및 스탑 조정
        
        Args:
            current_price: 현재 가격
            current_time: 현재 시간
            current_atr: 현재 ATR (None이면 계산기의 ATR 사용)
            
        Returns:
            업데이트된 상태
        """
        if self.state is None:
            raise ValueError("Trailing stop not started. Call start() first.")
        
        if self.state.triggered:
            # 이미 트리거됨
            return self.state
        
        # ATR 갱신
        atr = current_atr if current_atr is not None else self.atr_calculator.get_current_atr()
        
        if atr is not None:
            self.state.atr_value = atr
        
        # 현재가 갱신
        _price = current_price if isinstance(current_price, Decimal) else Decimal(str(current_price))
        self.state.current_price = _price
        self.state.last_update_time = current_time
        self.state.update_count += 1
        
        # 포지션별 로직
        if self.state.position_side == PositionSide.LONG:
            self._update_long_position(_price)
        else:  # SHORT
            self._update_short_position(_price)
        
        # 트리거 확인
        self._check_trigger(_price, current_time)
        
        return self.state
    
    def _update_long_position(self, current_price: Decimal):
        """LONG 포지션 스탑 갱신"""
        # 최고가 갱신
        if current_price > self.state.highest_price:
            self.state.highest_price = current_price
            
            # 스탑 가격 상향 조정
            _mult = Decimal(str(self.state.multiplier))
            new_stop = self.state.highest_price - (self.state.atr_value * _mult)
            
            # 스탑은 올라가기만 함 (내려가지 않음)
            if new_stop > self.state.stop_price:
                self.state.stop_price = new_stop
    
    def _update_short_position(self, current_price: Decimal):
        """SHORT 포지션 스탑 갱신"""
        # 최저가 갱신
        if current_price < self.state.lowest_price:
            self.state.lowest_price = current_price
            
            # 스탑 가격 하향 조정
            _mult = Decimal(str(self.state.multiplier))
            new_stop = self.state.lowest_price + (self.state.atr_value * _mult)
            
            # 스탑은 내려가기만 함 (올라가지 않음)
            if new_stop < self.state.stop_price:
                self.state.stop_price = new_stop
    
    def _check_trigger(self, current_price: Decimal, current_time: datetime):
        """스탑 트리거 확인"""
        triggered = False
        
        if self.state.position_side == PositionSide.LONG:
            # LONG: 현재가가 스탑 가격 이하로 하락
            if current_price <= self.state.stop_price:
                triggered = True
        else:  # SHORT
            # SHORT: 현재가가 스탑 가격 이상으로 상승
            if current_price >= self.state.stop_price:
                triggered = True
        
        if triggered:
            self.state.triggered = True
            self.state.trigger_time = current_time
            self.state.trigger_price = current_price
            
            # 손익 계산
            if self.state.position_side == PositionSide.LONG:
                self.state.profit_loss = current_price - self.state.entry_price
            else:  # SHORT
                self.state.profit_loss = self.state.entry_price - current_price
            
            self.state.profit_loss_pct = float((self.state.profit_loss / self.state.entry_price) * 100)
            
            # 콜백 호출
            if self.callback_on_trigger:
                self.callback_on_trigger(self.state)
    
    def get_state(self) -> Optional[TrailingStopState]:
        """현재 상태 조회"""
        return self.state
    
    def is_triggered(self) -> bool:
        """트리거 여부 확인"""
        return self.state is not None and self.state.triggered
    
    def reset(self):
        """스탑 리셋"""
        self.state = None


class AdaptiveATRTrailingStop(ATRTrailingStop):
    """
    적응형 ATR 트레일링 스탑
    
    시장 상황에 따라 multiplier를 동적으로 조정
    - 변동성 상승: multiplier 증가 (스탑 넓게)
    - 변동성 하락: multiplier 감소 (스탑 좁게)
    """
    
    def __init__(
        self,
        atr_calculator: ATRCalculator,
        base_multiplier: float = 2.0,
        min_multiplier: float = 1.5,
        max_multiplier: float = 3.0,
        volatility_lookback: int = 20,
        callback_on_trigger: Optional[Callable[[TrailingStopState], None]] = None,
    ):
        """
        Args:
            atr_calculator: ATR 계산기
            base_multiplier: 기본 배수
            min_multiplier: 최소 배수
            max_multiplier: 최대 배수
            volatility_lookback: 변동성 비교 기간
            callback_on_trigger: 트리거 콜백
        """
        super().__init__(atr_calculator, base_multiplier, callback_on_trigger)
        
        self.base_multiplier = base_multiplier
        self.min_multiplier = min_multiplier
        self.max_multiplier = max_multiplier
        self.volatility_lookback = volatility_lookback
        
        self.atr_history: deque = deque(maxlen=volatility_lookback)
    
    def update(
        self,
        current_price: Decimal,
        current_time: datetime,
        current_atr: Optional[Decimal] = None,
    ) -> TrailingStopState:
        """
        현재가 업데이트 및 적응형 스탑 조정
        """
        # ATR 히스토리 추가
        atr = current_atr if current_atr is not None else self.atr_calculator.get_current_atr()
        
        if atr is not None:
            self.atr_history.append(atr)
            
            # Multiplier 조정
            adjusted_multiplier = self._calculate_adaptive_multiplier(atr)
            
            if self.state:
                self.state.multiplier = adjusted_multiplier
        
        # 부모 클래스 업데이트
        return super().update(current_price, current_time, current_atr)
    
    def _calculate_adaptive_multiplier(self, current_atr: Decimal) -> float:
        """변동성 기반 multiplier 계산"""
        if len(self.atr_history) < 5:
            return self.base_multiplier
        
        # ATR의 평균 및 표준편차 (statistics.mean/stdev support Decimal in Python 3.13)
        avg_atr = statistics.mean(self.atr_history)
        stdev_atr = statistics.stdev(self.atr_history) if len(self.atr_history) > 1 else Decimal("0")
        
        if avg_atr == 0:
            return self.base_multiplier
        
        # 현재 ATR이 평균보다 얼마나 높은지
        volatility_ratio = float(current_atr / avg_atr)
        
        # Multiplier 조정
        if volatility_ratio > 1.2:
            # 변동성 높음 -> multiplier 증가
            adjusted = self.base_multiplier * 1.2
        elif volatility_ratio < 0.8:
            # 변동성 낮음 -> multiplier 감소
            adjusted = self.base_multiplier * 0.9
        else:
            adjusted = self.base_multiplier
        
        # 최소/최대 제한
        return max(self.min_multiplier, min(self.max_multiplier, adjusted))


def create_trailing_stop(
    atr_period: int = 14,
    multiplier: float = 2.0,
    adaptive: bool = False,
    callback_on_trigger: Optional[Callable[[TrailingStopState], None]] = None,
) -> ATRTrailingStop:
    """
    ATR 트레일링 스탑 팩토리 함수
    
    Args:
        atr_period: ATR 계산 기간
        multiplier: ATR 배수
        adaptive: 적응형 모드 활성화 여부
        callback_on_trigger: 트리거 콜백
        
    Returns:
        ATRTrailingStop 또는 AdaptiveATRTrailingStop 인스턴스
    """
    atr_calc = ATRCalculator(period=atr_period)
    
    if adaptive:
        return AdaptiveATRTrailingStop(
            atr_calculator=atr_calc,
            base_multiplier=multiplier,
            callback_on_trigger=callback_on_trigger,
        )
    else:
        return ATRTrailingStop(
            atr_calculator=atr_calc,
            multiplier=multiplier,
            callback_on_trigger=callback_on_trigger,
        )
