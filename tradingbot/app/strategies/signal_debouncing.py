"""
Signal Debouncing Module

순간적인 틱 튀김(Outlier)으로 인한 잘못된 매매 신호를 필터링하는 로직.
통계적 이상치 감지 및 시간 기반 신호 검증을 통해 노이즈를 제거합니다.
"""

from typing import List, Optional, Dict, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
import statistics
from collections import deque


class SignalType(Enum):
    """매매 신호 타입"""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


@dataclass
class PricePoint:
    """가격 데이터 포인트"""
    timestamp: datetime
    price: Decimal
    volume: int = 0


@dataclass
class Signal:
    """매매 신호"""
    timestamp: datetime
    signal_type: SignalType
    price: Decimal
    confidence: float = 1.0
    metadata: Dict = field(default_factory=dict)


class OutlierDetector:
    """
    통계적 이상치 감지기
    
    Z-Score 및 IQR(Interquartile Range) 방법을 사용하여
    가격 데이터의 이상치를 감지합니다.
    """
    
    def __init__(self, z_threshold: float = 3.0, iqr_multiplier: float = 1.5):
        """
        Args:
            z_threshold: Z-Score 임계값 (기본 3.0 표준편차)
            iqr_multiplier: IQR 곱수 (기본 1.5)
        """
        self.z_threshold = z_threshold
        self.iqr_multiplier = iqr_multiplier
    
    def is_outlier_zscore(self, prices: List[float], test_value: float) -> bool:
        """
        Z-Score 방법으로 이상치 감지
        
        Args:
            prices: 가격 히스토리
            test_value: 검사할 값
            
        Returns:
            이상치 여부
        """
        if len(prices) < 3:
            return False
        
        try:
            mean = statistics.mean(prices)
            stdev = statistics.stdev(prices)
            
            if stdev == 0:
                return False
            
            z_score = abs((test_value - mean) / stdev)
            return z_score > self.z_threshold
        except statistics.StatisticsError:
            return False
    
    def is_outlier_iqr(self, prices: List[float], test_value: float) -> bool:
        """
        IQR(Interquartile Range) 방법으로 이상치 감지
        
        Args:
            prices: 가격 히스토리
            test_value: 검사할 값
            
        Returns:
            이상치 여부
        """
        if len(prices) < 4:
            return False
        
        sorted_prices = sorted(prices)
        q1_idx = len(sorted_prices) // 4
        q3_idx = 3 * len(sorted_prices) // 4
        
        q1 = sorted_prices[q1_idx]
        q3 = sorted_prices[q3_idx]
        iqr = q3 - q1
        
        if iqr == 0:
            return False
        
        lower_bound = q1 - (self.iqr_multiplier * iqr)
        upper_bound = q3 + (self.iqr_multiplier * iqr)
        
        return test_value < lower_bound or test_value > upper_bound
    
    def is_outlier(self, prices: List[float], test_value: float, method: str = "both") -> bool:
        """
        이상치 여부 판단
        
        Args:
            prices: 가격 히스토리
            test_value: 검사할 값
            method: 감지 방법 ("zscore", "iqr", "both")
            
        Returns:
            이상치 여부
        """
        if method == "zscore":
            return self.is_outlier_zscore(prices, test_value)
        elif method == "iqr":
            return self.is_outlier_iqr(prices, test_value)
        else:  # both
            return self.is_outlier_zscore(prices, test_value) or self.is_outlier_iqr(prices, test_value)


class SignalDebouncer:
    """
    신호 디바운싱 클래스
    
    연속된 신호가 일정 기간 동안 유지되어야만 유효한 신호로 인정합니다.
    또한 가격 이상치를 감지하여 허위 신호를 필터링합니다.
    """
    
    def __init__(
        self,
        debounce_duration: timedelta = timedelta(seconds=5),
        min_confirmations: int = 3,
        price_history_size: int = 100,
        outlier_detection_enabled: bool = True,
        z_threshold: float = 3.0,
        iqr_multiplier: float = 1.5,
    ):
        """
        Args:
            debounce_duration: 신호 유지 기간
            min_confirmations: 최소 확인 횟수
            price_history_size: 가격 히스토리 크기
            outlier_detection_enabled: 이상치 감지 활성화
            z_threshold: Z-Score 임계값
            iqr_multiplier: IQR 곱수
        """
        self.debounce_duration = debounce_duration
        self.min_confirmations = min_confirmations
        self.price_history_size = price_history_size
        self.outlier_detection_enabled = outlier_detection_enabled
        
        # 가격 히스토리
        self.price_history: deque = deque(maxlen=price_history_size)
        
        # 신호 히스토리
        self.signal_history: List[Signal] = []
        
        # 마지막 확정 신호
        self.last_confirmed_signal: Optional[Signal] = None
        
        # 이상치 감지기
        self.outlier_detector = OutlierDetector(z_threshold, iqr_multiplier)
        
        # 통계
        self.stats = {
            "total_signals": 0,
            "confirmed_signals": 0,
            "rejected_signals": 0,
            "outliers_detected": 0,
        }
    
    def add_price_point(self, price_point: PricePoint) -> None:
        """
        가격 데이터 포인트 추가
        
        Args:
            price_point: 가격 데이터
        """
        self.price_history.append(price_point)
    
    def is_price_outlier(self, price: float) -> bool:
        """
        가격이 이상치인지 확인
        
        Args:
            price: 검사할 가격
            
        Returns:
            이상치 여부
        """
        if not self.outlier_detection_enabled:
            return False
        
        if len(self.price_history) < 10:
            return False
        
        prices = [float(p.price) for p in self.price_history]
        return self.outlier_detector.is_outlier(prices, float(price))
    
    def add_signal(self, signal: Signal) -> Optional[Signal]:
        """
        신호 추가 및 디바운싱
        
        Args:
            signal: 입력 신호
            
        Returns:
            확정된 신호 (없으면 None)
        """
        self.stats["total_signals"] += 1
        
        # 이상치 가격 체크
        if self.is_price_outlier(signal.price):
            self.stats["outliers_detected"] += 1
            self.stats["rejected_signals"] += 1
            return None
        
        # 신호 히스토리에 추가
        self.signal_history.append(signal)
        
        # 오래된 신호 제거 (debounce_duration 이전)
        cutoff_time = signal.timestamp - self.debounce_duration
        self.signal_history = [
            s for s in self.signal_history
            if s.timestamp > cutoff_time
        ]
        
        # 같은 타입 신호 개수 확인
        same_type_signals = [
            s for s in self.signal_history
            if s.signal_type == signal.signal_type
        ]
        
        # 최소 확인 횟수 미달
        if len(same_type_signals) < self.min_confirmations:
            return None
        
        # 이미 같은 타입 신호가 확정됨
        if (self.last_confirmed_signal and 
            self.last_confirmed_signal.signal_type == signal.signal_type):
            return None
        
        # 신호 확정
        confirmed_signal = Signal(
            timestamp=signal.timestamp,
            signal_type=signal.signal_type,
            price=signal.price,
            confidence=len(same_type_signals) / len(self.signal_history),
            metadata={
                "confirmations": len(same_type_signals),
                "duration": (signal.timestamp - same_type_signals[0].timestamp).total_seconds(),
            }
        )
        
        self.last_confirmed_signal = confirmed_signal
        self.stats["confirmed_signals"] += 1
        
        return confirmed_signal
    
    def reset(self) -> None:
        """디바운서 초기화"""
        self.signal_history.clear()
        self.last_confirmed_signal = None
    
    def get_statistics(self) -> Dict:
        """
        통계 정보 반환
        
        Returns:
            통계 딕셔너리
        """
        total = self.stats["total_signals"]
        return {
            **self.stats,
            "confirmation_rate": self.stats["confirmed_signals"] / total if total > 0 else 0,
            "rejection_rate": self.stats["rejected_signals"] / total if total > 0 else 0,
            "outlier_rate": self.stats["outliers_detected"] / total if total > 0 else 0,
        }


class AdaptiveDebouncer(SignalDebouncer):
    """
    적응형 디바운서
    
    시장 변동성에 따라 디바운스 파라미터를 동적으로 조정합니다.
    변동성이 높을 때는 더 엄격한 필터링을 적용합니다.
    """
    
    def __init__(
        self,
        base_debounce_duration: timedelta = timedelta(seconds=5),
        base_min_confirmations: int = 3,
        volatility_window: int = 20,
        **kwargs
    ):
        """
        Args:
            base_debounce_duration: 기본 디바운스 기간
            base_min_confirmations: 기본 최소 확인 횟수
            volatility_window: 변동성 계산 윈도우 크기
        """
        super().__init__(
            debounce_duration=base_debounce_duration,
            min_confirmations=base_min_confirmations,
            **kwargs
        )
        self.base_debounce_duration = base_debounce_duration
        self.base_min_confirmations = base_min_confirmations
        self.volatility_window = volatility_window
    
    def calculate_volatility(self) -> float:
        """
        최근 가격 변동성 계산
        
        Returns:
            변동성 (표준편차)
        """
        if len(self.price_history) < 2:
            return 0.0
        
        recent_prices = list(self.price_history)[-self.volatility_window:]
        
        if len(recent_prices) < 2:
            return 0.0
        
        try:
            prices = [float(p.price) for p in recent_prices]
            return statistics.stdev(prices)
        except statistics.StatisticsError:
            return 0.0
    
    def adjust_parameters(self) -> None:
        """변동성에 따라 파라미터 조정"""
        if len(self.price_history) < self.volatility_window:
            return
        
        volatility = self.calculate_volatility()
        
        # 평균 가격 대비 변동성 비율
        avg_price = statistics.mean([float(p.price) for p in self.price_history])
        volatility_ratio = volatility / avg_price if avg_price > 0 else 0
        
        # 변동성이 높을수록 더 긴 디바운스 기간과 더 많은 확인 필요
        if volatility_ratio > 0.05:  # 5% 이상 변동
            self.debounce_duration = self.base_debounce_duration * 2
            self.min_confirmations = self.base_min_confirmations + 2
        elif volatility_ratio > 0.02:  # 2~5% 변동
            self.debounce_duration = self.base_debounce_duration * 1.5
            self.min_confirmations = self.base_min_confirmations + 1
        else:  # 2% 미만 변동
            self.debounce_duration = self.base_debounce_duration
            self.min_confirmations = self.base_min_confirmations
    
    def add_price_point(self, price_point: PricePoint) -> None:
        """
        가격 포인트 추가 및 파라미터 조정
        
        Args:
            price_point: 가격 데이터
        """
        super().add_price_point(price_point)
        self.adjust_parameters()


def create_debouncer(
    adaptive: bool = True,
    debounce_seconds: float = 5.0,
    min_confirmations: int = 3,
    **kwargs
) -> SignalDebouncer:
    """
    디바운서 팩토리 함수
    
    Args:
        adaptive: 적응형 디바운서 사용 여부
        debounce_seconds: 디바운스 기간 (초)
        min_confirmations: 최소 확인 횟수
        **kwargs: 추가 파라미터
        
    Returns:
        디바운서 인스턴스
    """
    duration = timedelta(seconds=debounce_seconds)
    
    if adaptive:
        return AdaptiveDebouncer(
            base_debounce_duration=duration,
            base_min_confirmations=min_confirmations,
            **kwargs
        )
    else:
        return SignalDebouncer(
            debounce_duration=duration,
            min_confirmations=min_confirmations,
            **kwargs
        )
