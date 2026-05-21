"""
Gap Correction Logic

장 시작 시 발생하는 가격 갭(Gap)을 인식하고, 지표 계산을 보정하는 로직을 제공합니다.

갭(Gap)이란:
- 전일 종가(Previous Close)와 당일 시가(Open) 사이의 가격 차이
- Gap Up: 시가 > 전일 종가 (긍정적 뉴스, 호재)
- Gap Down: 시가 < 전일 종가 (부정적 뉴스, 악재)

갭 보정 필요성:
- 이동평균(MA), RSI, ATR 등의 기술적 지표는 연속적인 가격 흐름을 가정
- 갭이 발생하면 지표가 왜곡될 수 있음
- 갭 크기와 방향을 고려하여 지표 계산을 조정해야 함
"""

from dataclasses import dataclass
from datetime import datetime, time
from typing import Optional, List, Dict, Any
from enum import Enum
from shared.core.logger import get_logger

logger = get_logger(__name__)


class GapType(Enum):
    """갭 유형"""
    NO_GAP = "no_gap"  # 갭 없음
    GAP_UP = "gap_up"  # 상향 갭
    GAP_DOWN = "gap_down"  # 하향 갭


@dataclass
class GapInfo:
    """갭 정보"""
    symbol: str
    timestamp: datetime
    previous_close: float
    open_price: float
    gap_amount: float  # 절대값
    gap_percentage: float  # 퍼센트
    gap_type: GapType


@dataclass
class CorrectedIndicator:
    """보정된 지표"""
    indicator_name: str
    original_value: float
    corrected_value: float
    correction_applied: bool
    correction_method: str


class GapDetector:
    """갭 감지기"""
    
    def __init__(
        self,
        gap_threshold_percentage: float = 0.5,  # 갭 인식 임계값 (0.5%)
    ):
        """
        Args:
            gap_threshold_percentage: 갭으로 인식할 최소 퍼센트 변화
        """
        self.gap_threshold_percentage = gap_threshold_percentage
        self.detected_gaps: Dict[str, List[GapInfo]] = {}
    
    def detect_gap(
        self,
        symbol: str,
        previous_close: float,
        open_price: float,
        timestamp: datetime,
    ) -> Optional[GapInfo]:
        """
        갭 감지
        
        Args:
            symbol: 종목 코드
            previous_close: 전일 종가
            open_price: 당일 시가
            timestamp: 시간
        
        Returns:
            GapInfo if gap detected, else None
        """
        gap_amount = open_price - previous_close
        
        # Guard: previous_close == 0 -> no meaningful gap
        if previous_close == 0:
            return GapInfo(
                symbol=symbol,
                timestamp=timestamp,
                previous_close=previous_close,
                open_price=open_price,
                gap_amount=abs(gap_amount),
                gap_percentage=0.0,
                gap_type=GapType.NO_GAP,
            )
        
        gap_percentage = (gap_amount / previous_close) * 100
        
        # 갭 유형 결정
        if abs(gap_percentage) < self.gap_threshold_percentage:
            gap_type = GapType.NO_GAP
        elif gap_amount > 0:
            gap_type = GapType.GAP_UP
        else:
            gap_type = GapType.GAP_DOWN
        
        # 갭 정보 생성
        gap_info = GapInfo(
            symbol=symbol,
            timestamp=timestamp,
            previous_close=previous_close,
            open_price=open_price,
            gap_amount=abs(gap_amount),
            gap_percentage=abs(gap_percentage),
            gap_type=gap_type,
        )
        
        # 갭이 있는 경우에만 저장
        if gap_type != GapType.NO_GAP:
            if symbol not in self.detected_gaps:
                self.detected_gaps[symbol] = []
            
            self.detected_gaps[symbol].append(gap_info)
            
            logger.info(
                f"Gap detected for {symbol}: {gap_type.value} "
                f"({gap_percentage:.2f}%) at {timestamp}"
            )
        
        return gap_info
    
    def get_recent_gap(self, symbol: str) -> Optional[GapInfo]:
        """최근 갭 정보 조회"""
        if symbol in self.detected_gaps and self.detected_gaps[symbol]:
            return self.detected_gaps[symbol][-1]
        
        return None


class MovingAverageCorrector:
    """이동평균 보정기"""
    
    def correct_ma(
        self,
        ma_value: float,
        gap_info: GapInfo,
        correction_factor: float = 0.5,
    ) -> CorrectedIndicator:
        """
        이동평균 보정
        
        전략:
        - Gap Up: MA를 상향 조정 (가격 상승 반영)
        - Gap Down: MA를 하향 조정 (가격 하락 반영)
        - correction_factor로 보정 강도 조절 (0.0 ~ 1.0)
        
        Args:
            ma_value: 원본 이동평균 값
            gap_info: 갭 정보
            correction_factor: 보정 강도 (0.0 = 보정 없음, 1.0 = 갭 전체 반영)
        
        Returns:
            보정된 지표 정보
        """
        if gap_info.gap_type == GapType.NO_GAP:
            return CorrectedIndicator(
                indicator_name="MA",
                original_value=ma_value,
                corrected_value=ma_value,
                correction_applied=False,
                correction_method="no_correction",
            )
        
        # 갭 방향에 따른 보정
        gap_adjustment = gap_info.gap_amount * correction_factor
        
        if gap_info.gap_type == GapType.GAP_UP:
            corrected_value = ma_value + gap_adjustment
        else:  # GAP_DOWN
            corrected_value = ma_value - gap_adjustment
        
        return CorrectedIndicator(
            indicator_name="MA",
            original_value=ma_value,
            corrected_value=corrected_value,
            correction_applied=True,
            correction_method=f"gap_adjustment_{gap_info.gap_type.value}",
        )


class RSICorrector:
    """RSI 보정기"""
    
    def correct_rsi(
        self,
        rsi_value: float,
        gap_info: GapInfo,
        sensitivity: float = 0.3,
    ) -> CorrectedIndicator:
        """
        RSI 보정
        
        전략:
        - Gap Up: RSI를 상향 조정 (과매수 쪽으로 이동)
        - Gap Down: RSI를 하향 조정 (과매도 쪽으로 이동)
        - RSI는 0~100 범위 유지
        
        Args:
            rsi_value: 원본 RSI 값
            gap_info: 갭 정보
            sensitivity: 민감도 (0.0 ~ 1.0)
        
        Returns:
            보정된 지표 정보
        """
        if gap_info.gap_type == GapType.NO_GAP:
            return CorrectedIndicator(
                indicator_name="RSI",
                original_value=rsi_value,
                corrected_value=rsi_value,
                correction_applied=False,
                correction_method="no_correction",
            )
        
        # 갭 크기를 RSI 변화로 변환
        # 갭 1% = RSI 변화 약 3 포인트 (경험적 값)
        rsi_adjustment = gap_info.gap_percentage * 3.0 * sensitivity
        
        if gap_info.gap_type == GapType.GAP_UP:
            corrected_value = min(100.0, rsi_value + rsi_adjustment)
        else:  # GAP_DOWN
            corrected_value = max(0.0, rsi_value - rsi_adjustment)
        
        return CorrectedIndicator(
            indicator_name="RSI",
            original_value=rsi_value,
            corrected_value=corrected_value,
            correction_applied=True,
            correction_method=f"gap_adjustment_{gap_info.gap_type.value}",
        )


class ATRCorrector:
    """ATR (Average True Range) 보정기"""
    
    def correct_atr(
        self,
        atr_value: float,
        gap_info: GapInfo,
        gap_weight: float = 0.5,
    ) -> CorrectedIndicator:
        """
        ATR 보정
        
        전략:
        - 갭은 변동성을 증가시키므로 ATR을 상향 조정
        - 갭 크기를 ATR 계산에 반영
        
        Args:
            atr_value: 원본 ATR 값
            gap_info: 갭 정보
            gap_weight: 갭의 가중치 (0.0 ~ 1.0)
        
        Returns:
            보정된 지표 정보
        """
        if gap_info.gap_type == GapType.NO_GAP:
            return CorrectedIndicator(
                indicator_name="ATR",
                original_value=atr_value,
                corrected_value=atr_value,
                correction_applied=False,
                correction_method="no_correction",
            )
        
        # 갭을 True Range에 추가 반영
        gap_contribution = gap_info.gap_amount * gap_weight
        corrected_value = atr_value + gap_contribution
        
        return CorrectedIndicator(
            indicator_name="ATR",
            original_value=atr_value,
            corrected_value=corrected_value,
            correction_applied=True,
            correction_method="gap_volatility_adjustment",
        )


class GapCorrectionManager:
    """갭 보정 관리자"""
    
    def __init__(
        self,
        gap_detector: Optional[GapDetector] = None,
        ma_corrector: Optional[MovingAverageCorrector] = None,
        rsi_corrector: Optional[RSICorrector] = None,
        atr_corrector: Optional[ATRCorrector] = None,
    ):
        """
        Args:
            gap_detector: 갭 감지기
            ma_corrector: 이동평균 보정기
            rsi_corrector: RSI 보정기
            atr_corrector: ATR 보정기
        """
        self.gap_detector = gap_detector or GapDetector()
        self.ma_corrector = ma_corrector or MovingAverageCorrector()
        self.rsi_corrector = rsi_corrector or RSICorrector()
        self.atr_corrector = atr_corrector or ATRCorrector()
        
        self.corrections_applied: Dict[str, List[CorrectedIndicator]] = {}
    
    def process_market_open(
        self,
        symbol: str,
        previous_close: float,
        open_price: float,
        timestamp: datetime,
        indicators: Dict[str, float],
    ) -> Dict[str, CorrectedIndicator]:
        """
        장 시작 시 갭 감지 및 지표 보정
        
        Args:
            symbol: 종목 코드
            previous_close: 전일 종가
            open_price: 당일 시가
            timestamp: 시간
            indicators: 보정할 지표들 {"MA": 100.0, "RSI": 50.0, "ATR": 2.5}
        
        Returns:
            보정된 지표들
        """
        # 갭 감지
        gap_info = self.gap_detector.detect_gap(
            symbol=symbol,
            previous_close=previous_close,
            open_price=open_price,
            timestamp=timestamp,
        )
        
        corrected_indicators = {}
        
        # MA 보정
        if "MA" in indicators:
            corrected_ma = self.ma_corrector.correct_ma(
                ma_value=indicators["MA"],
                gap_info=gap_info,
            )
            corrected_indicators["MA"] = corrected_ma
        
        # RSI 보정
        if "RSI" in indicators:
            corrected_rsi = self.rsi_corrector.correct_rsi(
                rsi_value=indicators["RSI"],
                gap_info=gap_info,
            )
            corrected_indicators["RSI"] = corrected_rsi
        
        # ATR 보정
        if "ATR" in indicators:
            corrected_atr = self.atr_corrector.correct_atr(
                atr_value=indicators["ATR"],
                gap_info=gap_info,
            )
            corrected_indicators["ATR"] = corrected_atr
        
        # 보정 기록
        if symbol not in self.corrections_applied:
            self.corrections_applied[symbol] = []
        
        self.corrections_applied[symbol].extend(corrected_indicators.values())
        
        return corrected_indicators
    
    def get_correction_summary(self, symbol: str) -> Dict[str, Any]:
        """보정 요약 정보"""
        corrections = self.corrections_applied.get(symbol, [])
        
        total_corrections = len(corrections)
        applied_corrections = sum(1 for c in corrections if c.correction_applied)
        
        return {
            "symbol": symbol,
            "total_corrections": total_corrections,
            "applied_corrections": applied_corrections,
            "recent_gaps": len(self.gap_detector.detected_gaps.get(symbol, [])),
        }


def create_gap_correction_manager(
    gap_threshold_percentage: float = 0.5,
) -> GapCorrectionManager:
    """갭 보정 관리자 생성 (팩토리 함수)"""
    gap_detector = GapDetector(gap_threshold_percentage=gap_threshold_percentage)
    ma_corrector = MovingAverageCorrector()
    rsi_corrector = RSICorrector()
    atr_corrector = ATRCorrector()
    
    return GapCorrectionManager(
        gap_detector=gap_detector,
        ma_corrector=ma_corrector,
        rsi_corrector=rsi_corrector,
        atr_corrector=atr_corrector,
    )
