"""
VWAP (Volume-Weighted Average Price) Strategy

거래량 가중 평균 가격 기준 전략 구현
- VWAP 계산: 누적(가격 × 거래량) / 누적 거래량
- 현재가와 VWAP 괴리율 기준 매매 신호 생성
- 시간대별 거래량 패턴 분석
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional, Tuple
from enum import Enum
from collections import deque
import statistics


class SignalType(Enum):
    """매매 신호 타입"""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class VWAPBar:
    """VWAP 계산을 위한 가격/거래량 바"""
    timestamp: datetime
    price: Decimal
    volume: int
    typical_price: Decimal = Decimal("0")  # (High + Low + Close) / 3
    
    def __post_init__(self):
        """전형 가격이 설정되지 않으면 현재가 사용"""
        if not isinstance(self.price, Decimal):
            self.price = Decimal(str(self.price))
        if not isinstance(self.typical_price, Decimal):
            self.typical_price = Decimal(str(self.typical_price))
        if self.typical_price == 0:
            self.typical_price = self.price


@dataclass
class VWAPCalculation:
    """VWAP 계산 결과"""
    vwap: Decimal
    cumulative_volume: int
    cumulative_pv: Decimal  # Price × Volume 누적
    num_bars: int
    start_time: datetime
    end_time: datetime
    
    def get_deviation(self, current_price: Decimal) -> float:
        """현재가와 VWAP 괴리율 계산 (%)"""
        if self.vwap == 0:
            return 0.0
        _price = current_price if isinstance(current_price, Decimal) else Decimal(str(current_price))
        return float((_price - self.vwap) / self.vwap * 100)


@dataclass
class VWAPSignal:
    """VWAP 기반 매매 신호"""
    signal_type: SignalType
    timestamp: datetime
    current_price: Decimal
    vwap: Decimal
    deviation_pct: float  # 괴리율 (%)
    confidence: float  # 신뢰도 (0~1)
    reason: str


class VWAPCalculator:
    """VWAP 계산기"""
    
    def __init__(
        self,
        session_start_time: Optional[datetime] = None,
        reset_daily: bool = True,
    ):
        """
        Args:
            session_start_time: 세션 시작 시간 (None이면 첫 바 시간 사용)
            reset_daily: 매일 0시에 VWAP 리셋 여부
        """
        self.session_start_time = session_start_time
        self.reset_daily = reset_daily
        
        self.bars: List[VWAPBar] = []
        self.cumulative_volume: int = 0
        self.cumulative_pv: Decimal = Decimal("0")  # Price × Volume
        
        self.current_date: Optional[datetime] = None
    
    def add_bar(self, bar: VWAPBar) -> VWAPCalculation:
        """
        새로운 바 추가 및 VWAP 계산
        
        Args:
            bar: 추가할 가격/거래량 바
            
        Returns:
            최신 VWAP 계산 결과
        """
        # 일일 리셋 확인
        if self.reset_daily and self.current_date:
            if bar.timestamp.date() != self.current_date.date():
                self.reset()
        
        if not self.current_date:
            self.current_date = bar.timestamp
        
        # 바 추가
        self.bars.append(bar)
        
        # 누적값 갱신
        pv = bar.typical_price * bar.volume
        self.cumulative_volume += bar.volume
        self.cumulative_pv += pv
        
        # VWAP 계산
        vwap = self.cumulative_pv / self.cumulative_volume if self.cumulative_volume > 0 else Decimal("0")
        
        return VWAPCalculation(
            vwap=vwap,
            cumulative_volume=self.cumulative_volume,
            cumulative_pv=self.cumulative_pv,
            num_bars=len(self.bars),
            start_time=self.bars[0].timestamp,
            end_time=self.bars[-1].timestamp,
        )
    
    def get_current_vwap(self) -> Optional[Decimal]:
        """현재 VWAP 값 조회"""
        if self.cumulative_volume == 0:
            return None
        return self.cumulative_pv / self.cumulative_volume
    
    def reset(self):
        """VWAP 계산 리셋"""
        self.bars.clear()
        self.cumulative_volume = 0
        self.cumulative_pv = Decimal("0")
        self.current_date = None


class VWAPStrategy:
    """
    VWAP 기반 매매 전략
    
    - 현재가 > VWAP + threshold: 매도 신호
    - 현재가 < VWAP - threshold: 매수 신호
    - 거래량 급증 시 신호 강화
    """
    
    def __init__(
        self,
        buy_threshold_pct: float = 2.0,   # VWAP 대비 -2% 이하에서 매수
        sell_threshold_pct: float = 2.0,  # VWAP 대비 +2% 이상에서 매도
        volume_surge_multiplier: float = 1.5,  # 평균 대비 1.5배 거래량을 급증으로 판단
        min_bars_for_signal: int = 10,  # 최소 바 개수 (신뢰도 확보)
        reset_daily: bool = True,
    ):
        """
        Args:
            buy_threshold_pct: 매수 신호 임계값 (%)
            sell_threshold_pct: 매도 신호 임계값 (%)
            volume_surge_multiplier: 거래량 급증 배수
            min_bars_for_signal: 신호 생성을 위한 최소 바 개수
            reset_daily: 매일 VWAP 리셋 여부
        """
        self.buy_threshold_pct = buy_threshold_pct
        self.sell_threshold_pct = sell_threshold_pct
        self.volume_surge_multiplier = volume_surge_multiplier
        self.min_bars_for_signal = min_bars_for_signal
        
        self.calculator = VWAPCalculator(reset_daily=reset_daily)
        self.recent_volumes: deque = deque(maxlen=20)  # 최근 20개 거래량
        
        # 통계
        self.total_signals: int = 0
        self.buy_signals: int = 0
        self.sell_signals: int = 0
        self.hold_signals: int = 0
    
    def add_bar(self, bar: VWAPBar) -> VWAPSignal:
        """
        새로운 바 추가 및 매매 신호 생성
        
        Args:
            bar: 가격/거래량 바
            
        Returns:
            매매 신호
        """
        # VWAP 계산
        calc = self.calculator.add_bar(bar)
        
        # 거래량 추적
        self.recent_volumes.append(bar.volume)
        
        # 신호 생성
        signal = self._generate_signal(bar, calc)
        
        # 통계 갱신
        self._update_statistics(signal)
        
        return signal
    
    def _generate_signal(self, bar: VWAPBar, calc: VWAPCalculation) -> VWAPSignal:
        """매매 신호 생성 로직"""
        current_price = bar.typical_price
        vwap = calc.vwap
        deviation_pct = calc.get_deviation(current_price)
        
        # 데이터 부족 시 HOLD
        if calc.num_bars < self.min_bars_for_signal:
            return VWAPSignal(
                signal_type=SignalType.HOLD,
                timestamp=bar.timestamp,
                current_price=current_price,
                vwap=vwap,
                deviation_pct=deviation_pct,
                confidence=0.0,
                reason="Insufficient data for reliable signal",
            )
        
        # 거래량 급증 여부 확인
        volume_surge = self._is_volume_surge(bar.volume)
        
        # 신호 판단
        signal_type = SignalType.HOLD
        reason = "Within VWAP threshold"
        confidence = 0.0
        
        if deviation_pct <= -self.buy_threshold_pct:
            # 매수 신호
            signal_type = SignalType.BUY
            confidence = min(1.0, abs(deviation_pct) / (self.buy_threshold_pct * 2))
            reason = f"Price {abs(deviation_pct):.2f}% below VWAP"
            
            if volume_surge:
                confidence = min(1.0, confidence * 1.3)
                reason += " with volume surge"
        
        elif deviation_pct >= self.sell_threshold_pct:
            # 매도 신호
            signal_type = SignalType.SELL
            confidence = min(1.0, deviation_pct / (self.sell_threshold_pct * 2))
            reason = f"Price {deviation_pct:.2f}% above VWAP"
            
            if volume_surge:
                confidence = min(1.0, confidence * 1.3)
                reason += " with volume surge"
        
        return VWAPSignal(
            signal_type=signal_type,
            timestamp=bar.timestamp,
            current_price=current_price,
            vwap=vwap,
            deviation_pct=deviation_pct,
            confidence=confidence,
            reason=reason,
        )
    
    def _is_volume_surge(self, current_volume: int) -> bool:
        """거래량 급증 여부 판단"""
        if len(self.recent_volumes) < 5:
            return False
        
        avg_volume = statistics.mean(self.recent_volumes)
        
        if avg_volume == 0:
            return False
        
        return current_volume >= avg_volume * self.volume_surge_multiplier
    
    def _update_statistics(self, signal: VWAPSignal):
        """통계 갱신"""
        self.total_signals += 1
        
        if signal.signal_type == SignalType.BUY:
            self.buy_signals += 1
        elif signal.signal_type == SignalType.SELL:
            self.sell_signals += 1
        else:
            self.hold_signals += 1
    
    def get_statistics(self) -> dict:
        """전략 통계 조회"""
        return {
            "total_signals": self.total_signals,
            "buy_signals": self.buy_signals,
            "sell_signals": self.sell_signals,
            "hold_signals": self.hold_signals,
            "buy_rate": self.buy_signals / self.total_signals if self.total_signals > 0 else 0.0,
            "sell_rate": self.sell_signals / self.total_signals if self.total_signals > 0 else 0.0,
        }
    
    def reset(self):
        """전략 리셋"""
        self.calculator.reset()
        self.recent_volumes.clear()
        self.total_signals = 0
        self.buy_signals = 0
        self.sell_signals = 0
        self.hold_signals = 0


class MultiTimeframeVWAP:
    """
    멀티 타임프레임 VWAP
    
    여러 시간대(1분, 5분, 15분 등)의 VWAP을 동시에 추적하여
    보다 정교한 매매 신호 생성
    """
    
    def __init__(
        self,
        timeframes: List[Tuple[str, int]],  # [("1m", 1), ("5m", 5), ("15m", 15)]
        reset_daily: bool = True,
    ):
        """
        Args:
            timeframes: 타임프레임 목록 [(이름, 분 단위 간격)]
            reset_daily: 매일 리셋 여부
        """
        self.timeframes = timeframes
        self.calculators: dict = {
            name: VWAPCalculator(reset_daily=reset_daily)
            for name, _ in timeframes
        }
        
        self.bar_buffers: dict = {
            name: []
            for name, _ in timeframes
        }
    
    def add_tick(
        self,
        timestamp: datetime,
        price: Decimal,
        volume: int,
    ) -> dict:
        """
        틱 데이터 추가 및 각 타임프레임별 VWAP 계산
        
        Args:
            timestamp: 틱 타임스탬프
            price: 가격
            volume: 거래량
            
        Returns:
            각 타임프레임별 VWAP 값 딕셔너리
        """
        results = {}
        
        for name, interval_minutes in self.timeframes:
            # 타임프레임에 맞는 바 생성
            bar = self._aggregate_to_bar(
                timestamp=timestamp,
                price=price,
                volume=volume,
                interval_minutes=interval_minutes,
                buffer=self.bar_buffers[name],
            )
            
            if bar:
                calc = self.calculators[name].add_bar(bar)
                results[name] = calc.vwap
            else:
                # 바가 완성되지 않았으면 현재 VWAP 유지
                current_vwap = self.calculators[name].get_current_vwap()
                results[name] = current_vwap if current_vwap is not None else Decimal("0")
        
        return results
    
    def _aggregate_to_bar(
        self,
        timestamp: datetime,
        price: Decimal,
        volume: int,
        interval_minutes: int,
        buffer: List,
    ) -> Optional[VWAPBar]:
        """틱을 타임프레임 바로 집계"""
        # 버퍼에 틱 추가
        buffer.append((timestamp, price, volume))
        
        # 첫 틱이면 아직 바 생성 불가
        if len(buffer) < 2:
            return None
        
        # 시간 간격 확인
        first_tick_time = buffer[0][0]
        time_diff = (timestamp - first_tick_time).total_seconds() / 60
        
        if time_diff >= interval_minutes:
            # 바 생성
            typical_price = statistics.mean([t[1] for t in buffer])
            total_volume = sum([t[2] for t in buffer])
            
            bar = VWAPBar(
                timestamp=timestamp,
                price=price,
                volume=total_volume,
                typical_price=typical_price,
            )
            
            # 버퍼 초기화
            buffer.clear()
            
            return bar
        
        return None
    
    def get_all_vwaps(self) -> dict:
        """모든 타임프레임의 현재 VWAP 조회"""
        return {
            name: calc.get_current_vwap()
            for name, calc in self.calculators.items()
        }
    
    def get_vwap_alignment(self) -> dict:
        """
        VWAP 정렬 상태 분석
        
        모든 타임프레임의 VWAP이 정렬되어 있는지 확인
        (상승 추세: 단기 > 중기 > 장기, 하락 추세: 단기 < 중기 < 장기)
        
        Returns:
            정렬 상태 및 추세 정보
        """
        vwaps = self.get_all_vwaps()
        
        # None 값 제외
        valid_vwaps = {k: v for k, v in vwaps.items() if v is not None}
        
        if len(valid_vwaps) < 2:
            return {
                "aligned": False,
                "trend": "unknown",
                "vwaps": vwaps,
            }
        
        # 값만 추출 (타임프레임 순서대로)
        values = list(valid_vwaps.values())
        
        # 상승 정렬 확인
        is_ascending = all(values[i] < values[i+1] for i in range(len(values)-1))
        
        # 하락 정렬 확인
        is_descending = all(values[i] > values[i+1] for i in range(len(values)-1))
        
        trend = "unknown"
        if is_ascending:
            trend = "bullish"  # 상승 추세
        elif is_descending:
            trend = "bearish"  # 하락 추세
        
        return {
            "aligned": is_ascending or is_descending,
            "trend": trend,
            "vwaps": vwaps,
        }


def create_vwap_strategy(
    buy_threshold: float = 2.0,
    sell_threshold: float = 2.0,
    reset_daily: bool = True,
) -> VWAPStrategy:
    """
    VWAP 전략 팩토리 함수
    
    Args:
        buy_threshold: 매수 임계값 (%)
        sell_threshold: 매도 임계값 (%)
        reset_daily: 매일 리셋 여부
        
    Returns:
        VWAPStrategy 인스턴스
    """
    return VWAPStrategy(
        buy_threshold_pct=buy_threshold,
        sell_threshold_pct=sell_threshold,
        reset_daily=reset_daily,
    )
