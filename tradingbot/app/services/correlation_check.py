"""
Correlation Check

포트폴리오 내 종목 간 상관계수를 계산하고, 높은 상관관계가 있는 종목에 대한 추가 진입을 차단하는 로직을 제공합니다.

상관계수(Correlation Coefficient):
- 두 종목의 가격 움직임이 얼마나 유사한지 측정
- 범위: -1 (완전 역상관) ~ +1 (완전 정상관)
- 0: 상관관계 없음

높은 상관관계 문제:
- 상관계수 0.8 이상: 사실상 같은 종목에 중복 투자
- 분산 투자 효과 감소
- 동시 하락 리스크 증가

적용 전략:
- 상관계수 0.8 이상이면 추가 진입 차단
- 포트폴리오 분산도 모니터링
- 섹터/산업군 다각화 권장
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from collections import deque
from shared.core.logger import get_logger

logger = get_logger(__name__)


@dataclass
class PriceData:
    """가격 데이터"""
    symbol: str
    timestamp: datetime
    price: float


@dataclass
class CorrelationResult:
    """상관계수 결과"""
    symbol1: str
    symbol2: str
    correlation: float
    sample_size: int
    is_high_correlation: bool
    threshold: float


@dataclass
class CorrelationConfig:
    """상관계수 설정"""
    correlation_threshold: float = 0.8  # 높은 상관관계 임계값
    min_data_points: int = 30  # 최소 데이터 포인트
    lookback_window: int = 100  # 계산 윈도우 크기


class PriceHistory:
    """가격 히스토리 관리"""
    
    def __init__(self, max_length: int = 100):
        """
        Args:
            max_length: 최대 히스토리 길이
        """
        self.max_length = max_length
        self.history: Dict[str, deque] = {}
    
    def add_price(self, symbol: str, price: float, timestamp: datetime):
        """가격 추가"""
        if symbol not in self.history:
            self.history[symbol] = deque(maxlen=self.max_length)
        
        self.history[symbol].append({
            "price": price,
            "timestamp": timestamp,
        })
    
    def get_prices(self, symbol: str) -> List[float]:
        """가격 리스트 조회"""
        if symbol not in self.history:
            return []
        
        return [entry["price"] for entry in self.history[symbol]]
    
    def get_price_count(self, symbol: str) -> int:
        """가격 데이터 개수"""
        return len(self.history.get(symbol, []))
    
    def has_sufficient_data(self, symbol: str, min_count: int) -> bool:
        """충분한 데이터 보유 여부"""
        return self.get_price_count(symbol) >= min_count


class CorrelationCalculator:
    """상관계수 계산기"""
    
    def calculate_correlation(
        self,
        prices1: List[float],
        prices2: List[float],
    ) -> float:
        """
        피어슨 상관계수 계산
        
        Args:
            prices1: 종목1 가격 리스트
            prices2: 종목2 가격 리스트
        
        Returns:
            상관계수 (-1 ~ 1)
        """
        if len(prices1) != len(prices2) or len(prices1) == 0:
            return 0.0
        
        n = len(prices1)
        
        # 평균
        mean1 = sum(prices1) / n
        mean2 = sum(prices2) / n
        
        # 편차
        dev1 = [p - mean1 for p in prices1]
        dev2 = [p - mean2 for p in prices2]
        
        # 공분산
        covariance = sum(d1 * d2 for d1, d2 in zip(dev1, dev2)) / n
        
        # 표준편차
        std1 = (sum(d ** 2 for d in dev1) / n) ** 0.5
        std2 = (sum(d ** 2 for d in dev2) / n) ** 0.5
        
        # 상관계수
        if std1 == 0 or std2 == 0:
            return 0.0
        
        correlation = covariance / (std1 * std2)
        
        # -1 ~ 1 범위로 제한
        return max(-1.0, min(1.0, correlation))
    
    def calculate_returns_correlation(
        self,
        prices1: List[float],
        prices2: List[float],
    ) -> float:
        """
        수익률 기반 상관계수 계산 (더 정확)
        
        Args:
            prices1: 종목1 가격 리스트
            prices2: 종목2 가격 리스트
        
        Returns:
            상관계수 (-1 ~ 1)
        """
        if len(prices1) < 2 or len(prices2) < 2:
            return 0.0
        
        # 수익률 계산 -- 동일 인덱스만 사용 (temporal alignment 유지)
        min_len = min(len(prices1), len(prices2))
        returns1: List[float] = []
        returns2: List[float] = []
        for i in range(1, min_len):
            if prices1[i-1] == 0 or prices2[i-1] == 0:
                continue  # 어느 쪽이든 0이면 양쪽 모두 skip
            returns1.append((prices1[i] - prices1[i-1]) / prices1[i-1])
            returns2.append((prices2[i] - prices2[i-1]) / prices2[i-1])
        
        return self.calculate_correlation(returns1, returns2)


class CorrelationChecker:
    """상관관계 체커"""
    
    def __init__(
        self,
        config: Optional[CorrelationConfig] = None,
        price_history: Optional[PriceHistory] = None,
    ):
        """
        Args:
            config: 상관계수 설정
            price_history: 가격 히스토리
        """
        self.config = config or CorrelationConfig()
        self.price_history = price_history or PriceHistory(
            max_length=self.config.lookback_window
        )
        self.calculator = CorrelationCalculator()
        
        self.correlation_cache: Dict[Tuple[str, str], CorrelationResult] = {}
        self.blocked_pairs: List[Tuple[str, str]] = []
    
    def add_price_data(self, symbol: str, price: float, timestamp: datetime):
        """가격 데이터 추가"""
        self.price_history.add_price(symbol, price, timestamp)
        
        # 캐시 무효화 (새 데이터 추가 시)
        self._invalidate_cache_for_symbol(symbol)
    
    def _invalidate_cache_for_symbol(self, symbol: str):
        """특정 종목 관련 캐시 무효화"""
        keys_to_remove = [
            key for key in self.correlation_cache.keys()
            if symbol in key
        ]
        
        for key in keys_to_remove:
            del self.correlation_cache[key]
    
    def calculate_correlation(
        self,
        symbol1: str,
        symbol2: str,
        use_returns: bool = True,
    ) -> Optional[CorrelationResult]:
        """
        두 종목 간 상관계수 계산
        
        Args:
            symbol1: 종목1
            symbol2: 종목2
            use_returns: 수익률 기반 계산 여부
        
        Returns:
            상관계수 결과 (데이터 부족 시 None)
        """
        # 캐시 확인
        cache_key = tuple(sorted([symbol1, symbol2]))
        if cache_key in self.correlation_cache:
            return self.correlation_cache[cache_key]
        
        # 데이터 체크
        if not self.price_history.has_sufficient_data(symbol1, self.config.min_data_points):
            logger.warning(f"Insufficient data for {symbol1}")
            return None
        
        if not self.price_history.has_sufficient_data(symbol2, self.config.min_data_points):
            logger.warning(f"Insufficient data for {symbol2}")
            return None
        
        # 가격 데이터 조회
        prices1 = self.price_history.get_prices(symbol1)
        prices2 = self.price_history.get_prices(symbol2)
        
        # 길이 맞추기 (짧은 쪽 기준)
        min_length = min(len(prices1), len(prices2))
        prices1 = prices1[-min_length:]
        prices2 = prices2[-min_length:]
        
        # 상관계수 계산
        if use_returns:
            correlation = self.calculator.calculate_returns_correlation(prices1, prices2)
        else:
            correlation = self.calculator.calculate_correlation(prices1, prices2)
        
        # 결과 생성
        result = CorrelationResult(
            symbol1=symbol1,
            symbol2=symbol2,
            correlation=correlation,
            sample_size=min_length,
            is_high_correlation=abs(correlation) >= self.config.correlation_threshold,
            threshold=self.config.correlation_threshold,
        )
        
        # 캐시 저장
        self.correlation_cache[cache_key] = result
        
        return result
    
    def can_add_position(
        self,
        new_symbol: str,
        existing_symbols: List[str],
    ) -> Tuple[bool, Optional[str]]:
        """
        새 종목 추가 가능 여부
        
        Args:
            new_symbol: 추가하려는 종목
            existing_symbols: 기존 보유 종목 리스트
        
        Returns:
            (가능 여부, 차단 이유)
        """
        for existing_symbol in existing_symbols:
            if existing_symbol == new_symbol:
                continue
            
            result = self.calculate_correlation(new_symbol, existing_symbol)
            
            if result is None:
                # 데이터 부족 시 허용
                continue
            
            if result.is_high_correlation:
                reason = (
                    f"High correlation with {existing_symbol}: "
                    f"{result.correlation:.3f} >= {self.config.correlation_threshold}"
                )
                
                logger.warning(f"Position blocked: {reason}")
                
                # 차단 기록
                pair = tuple(sorted([new_symbol, existing_symbol]))
                if pair not in self.blocked_pairs:
                    self.blocked_pairs.append(pair)
                
                return False, reason
        
        return True, None
    
    def get_portfolio_correlation_matrix(
        self,
        symbols: List[str],
    ) -> Dict[Tuple[str, str], float]:
        """
        포트폴리오 상관계수 매트릭스
        
        Args:
            symbols: 종목 리스트
        
        Returns:
            {(symbol1, symbol2): correlation}
        """
        matrix = {}
        
        for i, symbol1 in enumerate(symbols):
            for symbol2 in symbols[i+1:]:
                result = self.calculate_correlation(symbol1, symbol2)
                
                if result:
                    matrix[(symbol1, symbol2)] = result.correlation
        
        return matrix
    
    def get_diversification_score(
        self,
        symbols: List[str],
    ) -> float:
        """
        포트폴리오 분산도 점수 (0~100)
        
        낮은 상관계수 = 높은 분산도 = 높은 점수
        
        Args:
            symbols: 종목 리스트
        
        Returns:
            분산도 점수 (0~100)
        """
        if len(symbols) < 2:
            return 100.0
        
        matrix = self.get_portfolio_correlation_matrix(symbols)
        
        if not matrix:
            return 100.0
        
        # 평균 상관계수
        avg_correlation = sum(matrix.values()) / len(matrix)
        
        # 분산도 점수: 낮은 상관계수일수록 높은 점수
        # 상관계수 0 -> 100점, 상관계수 1 -> 0점
        score = (1 - avg_correlation) * 100
        
        return max(0.0, min(100.0, score))
    
    def get_statistics(self) -> Dict[str, any]:
        """통계 정보"""
        return {
            "total_symbols": len(self.price_history.history),
            "cached_correlations": len(self.correlation_cache),
            "blocked_pairs": len(self.blocked_pairs),
        }


def create_correlation_checker(
    correlation_threshold: float = 0.8,
    min_data_points: int = 30,
    lookback_window: int = 100,
) -> CorrelationChecker:
    """
    상관관계 체커 생성 (팩토리 함수)
    
    Args:
        correlation_threshold: 높은 상관관계 임계값
        min_data_points: 최소 데이터 포인트
        lookback_window: 계산 윈도우 크기
    
    Returns:
        CorrelationChecker
    """
    config = CorrelationConfig(
        correlation_threshold=correlation_threshold,
        min_data_points=min_data_points,
        lookback_window=lookback_window,
    )
    
    price_history = PriceHistory(max_length=lookback_window)
    
    return CorrelationChecker(
        config=config,
        price_history=price_history,
    )
