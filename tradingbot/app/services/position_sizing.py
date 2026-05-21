"""
Position Sizing (Kelly Criterion)

켈리 공식을 적용한 최적 베팅 비율 계산 모듈을 제공합니다.

켈리 공식(Kelly Criterion):
- 장기적으로 자본을 극대화하는 최적 베팅 비율 계산
- f* = (bp - q) / b
  - f*: 최적 베팅 비율
  - b: 승률 대비 수익률 (odds)
  - p: 승률 (win rate)
  - q: 패율 (1 - p)

실전 적용:
1. Full Kelly: 공격적, 변동성 큼
2. Half Kelly: 보수적, 안정성 높음 (권장)
3. Quarter Kelly: 매우 보수적

주의사항:
- 켈리 공식은 승률과 손익비가 정확해야 함
- 과거 데이터 기반 추정치는 오차 가능성
- 실전에서는 Fractional Kelly (0.25 ~ 0.5) 사용 권장
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional, List, Dict, Any
from enum import Enum
from shared.core.logger import get_logger

logger = get_logger(__name__)


class KellyMode(Enum):
    """켈리 비율 모드"""
    FULL = "full"  # 100% Kelly
    HALF = "half"  # 50% Kelly (권장)
    QUARTER = "quarter"  # 25% Kelly (보수적)
    CUSTOM = "custom"  # 사용자 정의


@dataclass
class TradingStatistics:
    """거래 통계"""
    total_trades: int
    winning_trades: int
    losing_trades: int
    total_profit: Decimal
    total_loss: Decimal
    
    @property
    def win_rate(self) -> float:
        """승률 (%)"""
        if self.total_trades == 0:
            return 0.0
        return (self.winning_trades / self.total_trades) * 100
    
    @property
    def average_win(self) -> Decimal:
        """평균 수익"""
        if self.winning_trades == 0:
            return Decimal("0")
        return self.total_profit / self.winning_trades
    
    @property
    def average_loss(self) -> Decimal:
        """평균 손실 (양수)"""
        if self.losing_trades == 0:
            return Decimal("0")
        return abs(self.total_loss / self.losing_trades)
    
    @property
    def profit_factor(self) -> float:
        """수익 팩터 (총 수익 / 총 손실)"""
        if self.total_loss == 0:
            return float('inf') if self.total_profit > 0 else 0.0
        return float(self.total_profit / abs(self.total_loss))
    
    @property
    def risk_reward_ratio(self) -> float:
        """손익비 (평균 수익 / 평균 손실)"""
        if self.average_loss == 0:
            return float('inf') if self.average_win > 0 else 0.0
        return float(self.average_win / self.average_loss)


@dataclass
class KellyConfig:
    """켈리 공식 설정"""
    mode: KellyMode = KellyMode.HALF
    custom_fraction: float = 0.5  # CUSTOM 모드 시 사용
    min_position_size: float = 0.01  # 최소 포지션 크기 (1%)
    max_position_size: float = 0.25  # 최대 포지션 크기 (25%)
    min_trades_required: int = 30  # 최소 거래 횟수


@dataclass
class PositionSizeResult:
    """포지션 크기 결과"""
    kelly_fraction: float  # 켈리 비율
    recommended_size: float  # 권장 포지션 크기 (%)
    actual_size: float  # 실제 적용 크기 (제한 후)
    capital_to_risk: Decimal  # 투입할 자본 (USD)
    win_rate: float  # 승률 (%)
    risk_reward_ratio: float  # 손익비
    confidence_level: str  # 신뢰도 ("high", "medium", "low")


class KellyCriterionCalculator:
    """켈리 공식 계산기"""
    
    def __init__(self, config: Optional[KellyConfig] = None):
        """
        Args:
            config: 켈리 공식 설정
        """
        self.config = config or KellyConfig()
        self.trade_history: List[Dict[str, Any]] = []
        self._max_trade_history = 5000
    
    def calculate_kelly_fraction(
        self,
        win_rate: float,
        risk_reward_ratio: float,
    ) -> float:
        """
        켈리 비율 계산
        
        Kelly Formula: f* = (bp - q) / b
        - b: risk_reward_ratio (손익비)
        - p: win_rate (승률, 0~1)
        - q: 1 - p (패율)
        
        Args:
            win_rate: 승률 (0~100)
            risk_reward_ratio: 손익비 (평균 수익 / 평균 손실)
        
        Returns:
            켈리 비율 (0~1)
        """
        if win_rate <= 0 or risk_reward_ratio <= 0:
            return 0.0
        
        p = win_rate / 100  # 승률 (0~1)
        q = 1 - p  # 패율
        b = risk_reward_ratio  # 손익비
        
        # Kelly Formula: f* = (bp - q) / b
        # When b -> inf (all winners): limit = p
        if b == float('inf'):
            kelly_fraction = p
        else:
            kelly_fraction = (b * p - q) / b
        
        # 음수면 0 반환 (베팅 불리)
        if kelly_fraction < 0:
            logger.warning(
                f"Negative Kelly fraction: {kelly_fraction:.4f} "
                f"(win_rate={win_rate:.2f}%, RR={risk_reward_ratio:.2f})"
            )
            return 0.0
        
        return kelly_fraction
    
    def calculate_position_size(
        self,
        statistics: TradingStatistics,
        account_balance: Decimal,
    ) -> PositionSizeResult:
        """
        포지션 크기 계산
        
        Args:
            statistics: 거래 통계
            account_balance: 계좌 잔고
        
        Returns:
            포지션 크기 결과
        """
        # 충분한 거래 데이터 체크
        if statistics.total_trades < self.config.min_trades_required:
            logger.warning(
                f"Insufficient trade data: {statistics.total_trades} < "
                f"{self.config.min_trades_required}. Using minimum position size."
            )
            
            _balance = account_balance if isinstance(account_balance, Decimal) else Decimal(str(account_balance))
            
            return PositionSizeResult(
                kelly_fraction=0.0,
                recommended_size=self.config.min_position_size,
                actual_size=self.config.min_position_size,
                capital_to_risk=_balance * Decimal(str(self.config.min_position_size)),
                win_rate=statistics.win_rate,
                risk_reward_ratio=statistics.risk_reward_ratio,
                confidence_level="low",
            )
        
        # 켈리 비율 계산
        kelly_fraction = self.calculate_kelly_fraction(
            win_rate=statistics.win_rate,
            risk_reward_ratio=statistics.risk_reward_ratio,
        )
        
        # 모드에 따른 조정
        if self.config.mode == KellyMode.FULL:
            adjusted_kelly = kelly_fraction
        elif self.config.mode == KellyMode.HALF:
            adjusted_kelly = kelly_fraction * 0.5
        elif self.config.mode == KellyMode.QUARTER:
            adjusted_kelly = kelly_fraction * 0.25
        else:  # CUSTOM
            adjusted_kelly = kelly_fraction * self.config.custom_fraction
        
        # 최소/최대 제한 적용
        actual_size = max(
            self.config.min_position_size,
            min(adjusted_kelly, self.config.max_position_size)
        )
        
        # 신뢰도 평가
        confidence_level = self._assess_confidence(statistics)
        
        # 자본 계산
        _balance = account_balance if isinstance(account_balance, Decimal) else Decimal(str(account_balance))
        capital_to_risk = _balance * Decimal(str(actual_size))
        
        return PositionSizeResult(
            kelly_fraction=kelly_fraction,
            recommended_size=adjusted_kelly,
            actual_size=actual_size,
            capital_to_risk=capital_to_risk,
            win_rate=statistics.win_rate,
            risk_reward_ratio=statistics.risk_reward_ratio,
            confidence_level=confidence_level,
        )
    
    def _assess_confidence(self, statistics: TradingStatistics) -> str:
        """
        신뢰도 평가
        
        Args:
            statistics: 거래 통계
        
        Returns:
            "high", "medium", "low"
        """
        # 거래 횟수 기반
        if statistics.total_trades < 30:
            return "low"
        elif statistics.total_trades < 100:
            confidence_score = 1
        else:
            confidence_score = 2
        
        # 승률 기반
        if statistics.win_rate >= 55:
            confidence_score += 1
        
        # 손익비 기반
        if statistics.risk_reward_ratio >= 2.0:
            confidence_score += 1
        
        # 최종 평가
        if confidence_score >= 4:
            return "high"
        elif confidence_score >= 2:
            return "medium"
        else:
            return "low"
    
    def record_trade(
        self,
        profit: Decimal,
        trade_data: Optional[Dict[str, Any]] = None,
    ):
        """
        거래 기록 저장
        
        Args:
            profit: 손익 (양수=수익, 음수=손실)
            trade_data: 거래 추가 데이터
        """
        record = {
            "profit": profit if isinstance(profit, Decimal) else Decimal(str(profit)),
            "is_win": profit > 0,
        }
        
        if trade_data:
            record.update(trade_data)
        
        self.trade_history.append(record)
        if len(self.trade_history) > self._max_trade_history:
            self.trade_history = self.trade_history[-self._max_trade_history:]
    
    def get_statistics(self) -> TradingStatistics:
        """거래 통계 조회"""
        if not self.trade_history:
            return TradingStatistics(
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                total_profit=Decimal("0"),
                total_loss=Decimal("0"),
            )
        
        winning_trades = [t for t in self.trade_history if t["is_win"]]
        losing_trades = [t for t in self.trade_history if not t["is_win"]]
        
        total_profit = sum((t["profit"] for t in winning_trades), Decimal("0"))
        total_loss = sum((t["profit"] for t in losing_trades), Decimal("0"))
        
        return TradingStatistics(
            total_trades=len(self.trade_history),
            winning_trades=len(winning_trades),
            losing_trades=len(losing_trades),
            total_profit=total_profit,
            total_loss=total_loss,
        )


class DynamicKellyCalculator(KellyCriterionCalculator):
    """동적 켈리 계산기 (최근 거래에 더 높은 가중치)"""
    
    def __init__(
        self,
        config: Optional[KellyConfig] = None,
        recent_trade_window: int = 50,
    ):
        """
        Args:
            config: 켈리 공식 설정
            recent_trade_window: 최근 거래 윈도우 크기
        """
        super().__init__(config)
        self.recent_trade_window = recent_trade_window
    
    def get_statistics(self) -> TradingStatistics:
        """거래 통계 조회 (최근 거래 중심)"""
        if not self.trade_history:
            return TradingStatistics(
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                total_profit=Decimal("0"),
                total_loss=Decimal("0"),
            )
        
        # 최근 N개 거래만 사용
        recent_trades = self.trade_history[-self.recent_trade_window:]
        
        winning_trades = [t for t in recent_trades if t["is_win"]]
        losing_trades = [t for t in recent_trades if not t["is_win"]]
        
        total_profit = sum((t["profit"] for t in winning_trades), Decimal("0"))
        total_loss = sum((t["profit"] for t in losing_trades), Decimal("0"))
        
        return TradingStatistics(
            total_trades=len(recent_trades),
            winning_trades=len(winning_trades),
            losing_trades=len(losing_trades),
            total_profit=total_profit,
            total_loss=total_loss,
        )


def create_kelly_calculator(
    mode: KellyMode = KellyMode.HALF,
    min_position_size: float = 0.01,
    max_position_size: float = 0.25,
    dynamic: bool = False,
) -> KellyCriterionCalculator:
    """
    켈리 계산기 생성 (팩토리 함수)
    
    Args:
        mode: 켈리 모드
        min_position_size: 최소 포지션 크기
        max_position_size: 최대 포지션 크기
        dynamic: 동적 계산기 사용 여부
    
    Returns:
        KellyCriterionCalculator 또는 DynamicKellyCalculator
    """
    config = KellyConfig(
        mode=mode,
        min_position_size=min_position_size,
        max_position_size=max_position_size,
    )
    
    if dynamic:
        return DynamicKellyCalculator(config=config)
    else:
        return KellyCriterionCalculator(config=config)
