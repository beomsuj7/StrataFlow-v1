"""
Gap Correction Tests

갭 보정 로직 검증 테스트 스위트
"""

import pytest
from datetime import datetime
from tradingbot.app.services.gap_correction import (
    GapType,
    GapInfo,
    CorrectedIndicator,
    GapDetector,
    MovingAverageCorrector,
    RSICorrector,
    ATRCorrector,
    GapCorrectionManager,
    create_gap_correction_manager,
)


# ============================================
# Test Suite: GapDetector
# ============================================

class TestGapDetector:
    """GapDetector 테스트"""
    
    def test_no_gap(self):
        """갭 없음"""
        detector = GapDetector(gap_threshold_percentage=0.5)
        
        gap_info = detector.detect_gap(
            symbol="AAPL",
            previous_close=100.0,
            open_price=100.2,  # 0.2% 변화 (임계값 미만)
            timestamp=datetime.now(),
        )
        
        assert gap_info.gap_type == GapType.NO_GAP
        assert gap_info.gap_percentage < 0.5
    
    def test_gap_up(self):
        """상향 갭"""
        detector = GapDetector(gap_threshold_percentage=0.5)
        
        gap_info = detector.detect_gap(
            symbol="AAPL",
            previous_close=100.0,
            open_price=102.0,  # 2.0% 상승
            timestamp=datetime.now(),
        )
        
        assert gap_info.gap_type == GapType.GAP_UP
        assert gap_info.gap_amount == 2.0
        assert gap_info.gap_percentage == 2.0
    
    def test_gap_down(self):
        """하향 갭"""
        detector = GapDetector(gap_threshold_percentage=0.5)
        
        gap_info = detector.detect_gap(
            symbol="AAPL",
            previous_close=100.0,
            open_price=97.0,  # 3.0% 하락
            timestamp=datetime.now(),
        )
        
        assert gap_info.gap_type == GapType.GAP_DOWN
        assert gap_info.gap_amount == 3.0
        assert gap_info.gap_percentage == 3.0
    
    def test_gap_storage(self):
        """갭 저장"""
        detector = GapDetector()
        
        # 첫 번째 갭
        detector.detect_gap("AAPL", 100.0, 103.0, datetime.now())
        
        # 두 번째 갭
        detector.detect_gap("AAPL", 103.0, 100.0, datetime.now())
        
        assert len(detector.detected_gaps["AAPL"]) == 2
    
    def test_get_recent_gap(self):
        """최근 갭 조회"""
        detector = GapDetector()
        
        gap1 = detector.detect_gap("AAPL", 100.0, 103.0, datetime.now())
        gap2 = detector.detect_gap("AAPL", 103.0, 106.0, datetime.now())
        
        recent = detector.get_recent_gap("AAPL")
        
        assert recent == gap2


# ============================================
# Test Suite: MovingAverageCorrector
# ============================================

class TestMovingAverageCorrector:
    """MovingAverageCorrector 테스트"""
    
    def test_no_gap_no_correction(self):
        """갭 없으면 보정 없음"""
        corrector = MovingAverageCorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=100.2,
            gap_amount=0.2,
            gap_percentage=0.2,
            gap_type=GapType.NO_GAP,
        )
        
        result = corrector.correct_ma(ma_value=99.5, gap_info=gap_info)
        
        assert not result.correction_applied
        assert result.corrected_value == 99.5
    
    def test_gap_up_correction(self):
        """상향 갭 보정"""
        corrector = MovingAverageCorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=104.0,
            gap_amount=4.0,
            gap_percentage=4.0,
            gap_type=GapType.GAP_UP,
        )
        
        result = corrector.correct_ma(
            ma_value=99.0,
            gap_info=gap_info,
            correction_factor=0.5,  # 갭의 50%만 반영
        )
        
        assert result.correction_applied
        assert result.corrected_value == 99.0 + (4.0 * 0.5)  # 101.0
    
    def test_gap_down_correction(self):
        """하향 갭 보정"""
        corrector = MovingAverageCorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=96.0,
            gap_amount=4.0,
            gap_percentage=4.0,
            gap_type=GapType.GAP_DOWN,
        )
        
        result = corrector.correct_ma(
            ma_value=101.0,
            gap_info=gap_info,
            correction_factor=0.5,
        )
        
        assert result.correction_applied
        assert result.corrected_value == 101.0 - (4.0 * 0.5)  # 99.0
    
    def test_full_correction_factor(self):
        """전체 갭 반영"""
        corrector = MovingAverageCorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=105.0,
            gap_amount=5.0,
            gap_percentage=5.0,
            gap_type=GapType.GAP_UP,
        )
        
        result = corrector.correct_ma(
            ma_value=100.0,
            gap_info=gap_info,
            correction_factor=1.0,  # 100% 반영
        )
        
        assert result.corrected_value == 105.0


# ============================================
# Test Suite: RSICorrector
# ============================================

class TestRSICorrector:
    """RSICorrector 테스트"""
    
    def test_no_gap_no_correction(self):
        """갭 없으면 보정 없음"""
        corrector = RSICorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=100.1,
            gap_amount=0.1,
            gap_percentage=0.1,
            gap_type=GapType.NO_GAP,
        )
        
        result = corrector.correct_rsi(rsi_value=50.0, gap_info=gap_info)
        
        assert not result.correction_applied
        assert result.corrected_value == 50.0
    
    def test_gap_up_rsi_increase(self):
        """상향 갭 시 RSI 증가"""
        corrector = RSICorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=103.0,
            gap_amount=3.0,
            gap_percentage=3.0,
            gap_type=GapType.GAP_UP,
        )
        
        result = corrector.correct_rsi(
            rsi_value=50.0,
            gap_info=gap_info,
            sensitivity=0.3,
        )
        
        assert result.correction_applied
        assert result.corrected_value > 50.0
        # 갭 3% * 3.0 * 0.3 = 2.7 포인트 증가
        assert abs(result.corrected_value - 52.7) < 0.1
    
    def test_gap_down_rsi_decrease(self):
        """하향 갭 시 RSI 감소"""
        corrector = RSICorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=97.0,
            gap_amount=3.0,
            gap_percentage=3.0,
            gap_type=GapType.GAP_DOWN,
        )
        
        result = corrector.correct_rsi(
            rsi_value=50.0,
            gap_info=gap_info,
            sensitivity=0.3,
        )
        
        assert result.correction_applied
        assert result.corrected_value < 50.0
    
    def test_rsi_upper_bound(self):
        """RSI 상한 (100) 제한"""
        corrector = RSICorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=110.0,
            gap_amount=10.0,
            gap_percentage=10.0,
            gap_type=GapType.GAP_UP,
        )
        
        result = corrector.correct_rsi(
            rsi_value=95.0,
            gap_info=gap_info,
            sensitivity=1.0,
        )
        
        assert result.corrected_value <= 100.0
    
    def test_rsi_lower_bound(self):
        """RSI 하한 (0) 제한"""
        corrector = RSICorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=90.0,
            gap_amount=10.0,
            gap_percentage=10.0,
            gap_type=GapType.GAP_DOWN,
        )
        
        result = corrector.correct_rsi(
            rsi_value=5.0,
            gap_info=gap_info,
            sensitivity=1.0,
        )
        
        assert result.corrected_value >= 0.0


# ============================================
# Test Suite: ATRCorrector
# ============================================

class TestATRCorrector:
    """ATRCorrector 테스트"""
    
    def test_no_gap_no_correction(self):
        """갭 없으면 보정 없음"""
        corrector = ATRCorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=100.1,
            gap_amount=0.1,
            gap_percentage=0.1,
            gap_type=GapType.NO_GAP,
        )
        
        result = corrector.correct_atr(atr_value=2.0, gap_info=gap_info)
        
        assert not result.correction_applied
        assert result.corrected_value == 2.0
    
    def test_gap_increases_atr(self):
        """갭 발생 시 ATR 증가"""
        corrector = ATRCorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=105.0,
            gap_amount=5.0,
            gap_percentage=5.0,
            gap_type=GapType.GAP_UP,
        )
        
        result = corrector.correct_atr(
            atr_value=2.0,
            gap_info=gap_info,
            gap_weight=0.5,
        )
        
        assert result.correction_applied
        assert result.corrected_value == 2.0 + (5.0 * 0.5)  # 4.5
    
    def test_gap_down_also_increases_atr(self):
        """하향 갭도 변동성 증가로 ATR 상승"""
        corrector = ATRCorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=95.0,
            gap_amount=5.0,  # 절대값
            gap_percentage=5.0,
            gap_type=GapType.GAP_DOWN,
        )
        
        result = corrector.correct_atr(
            atr_value=2.0,
            gap_info=gap_info,
            gap_weight=0.5,
        )
        
        assert result.correction_applied
        assert result.corrected_value == 4.5  # 상승과 동일


# ============================================
# Test Suite: GapCorrectionManager
# ============================================

class TestGapCorrectionManager:
    """GapCorrectionManager 테스트"""
    
    def test_process_market_open_with_gap(self):
        """장 시작 갭 처리"""
        manager = GapCorrectionManager()
        
        indicators = {
            "MA": 100.0,
            "RSI": 50.0,
            "ATR": 2.0,
        }
        
        corrected = manager.process_market_open(
            symbol="AAPL",
            previous_close=100.0,
            open_price=103.0,  # 3% 갭 업
            timestamp=datetime.now(),
            indicators=indicators,
        )
        
        # 모든 지표가 보정되어야 함
        assert "MA" in corrected
        assert "RSI" in corrected
        assert "ATR" in corrected
        
        # MA는 상승 보정
        assert corrected["MA"].corrected_value > indicators["MA"]
        
        # RSI는 상승 보정
        assert corrected["RSI"].corrected_value > indicators["RSI"]
        
        # ATR은 증가
        assert corrected["ATR"].corrected_value > indicators["ATR"]
    
    def test_process_market_open_no_gap(self):
        """장 시작 갭 없음"""
        manager = GapCorrectionManager()
        
        indicators = {
            "MA": 100.0,
            "RSI": 50.0,
            "ATR": 2.0,
        }
        
        corrected = manager.process_market_open(
            symbol="AAPL",
            previous_close=100.0,
            open_price=100.1,  # 갭 없음
            timestamp=datetime.now(),
            indicators=indicators,
        )
        
        # 보정이 적용되지 않아야 함
        assert corrected["MA"].corrected_value == indicators["MA"]
        assert corrected["RSI"].corrected_value == indicators["RSI"]
        assert corrected["ATR"].corrected_value == indicators["ATR"]
    
    def test_partial_indicators(self):
        """일부 지표만 제공"""
        manager = GapCorrectionManager()
        
        indicators = {
            "MA": 100.0,
            # RSI, ATR 없음
        }
        
        corrected = manager.process_market_open(
            symbol="AAPL",
            previous_close=100.0,
            open_price=103.0,
            timestamp=datetime.now(),
            indicators=indicators,
        )
        
        # MA만 보정됨
        assert "MA" in corrected
        assert "RSI" not in corrected
        assert "ATR" not in corrected
    
    def test_correction_summary(self):
        """보정 요약"""
        manager = GapCorrectionManager()
        
        # 첫 번째 보정
        manager.process_market_open(
            symbol="AAPL",
            previous_close=100.0,
            open_price=103.0,
            timestamp=datetime.now(),
            indicators={"MA": 100.0, "RSI": 50.0},
        )
        
        # 두 번째 보정
        manager.process_market_open(
            symbol="AAPL",
            previous_close=103.0,
            open_price=106.0,
            timestamp=datetime.now(),
            indicators={"MA": 102.0},
        )
        
        summary = manager.get_correction_summary("AAPL")
        
        assert summary["total_corrections"] == 3  # MA, RSI, MA
        assert summary["recent_gaps"] == 2


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_gap_up_scenario(self):
        """실제 갭 업 시나리오"""
        manager = create_gap_correction_manager(gap_threshold_percentage=0.5)
        
        # 전일: AAPL 종가 $150.00
        # 당일: 긍정적 실적 발표로 시가 $155.00 (3.33% 갭 업)
        
        indicators = {
            "MA": 148.0,  # 이동평균 $148
            "RSI": 55.0,  # RSI 55 (중립)
            "ATR": 2.5,  # ATR $2.5
        }
        
        corrected = manager.process_market_open(
            symbol="AAPL",
            previous_close=150.0,
            open_price=155.0,
            timestamp=datetime.now(),
            indicators=indicators,
        )
        
        # 갭 업으로 인한 보정 확인
        ma_result = corrected["MA"]
        rsi_result = corrected["RSI"]
        atr_result = corrected["ATR"]
        
        # MA: 상승 조정 (기본 correction_factor=0.5)
        # 갭 $5 * 0.5 = $2.5 상승
        assert ma_result.corrected_value > 148.0
        assert abs(ma_result.corrected_value - 150.5) < 0.1
        
        # RSI: 과매수 방향 이동
        assert rsi_result.corrected_value > 55.0
        
        # ATR: 변동성 증가
        assert atr_result.corrected_value > 2.5
    
    def test_realistic_gap_down_scenario(self):
        """실제 갭 다운 시나리오"""
        manager = create_gap_correction_manager()
        
        # 전일: AAPL 종가 $150.00
        # 당일: 부정적 뉴스로 시가 $145.00 (3.33% 갭 다운)
        
        indicators = {
            "MA": 152.0,
            "RSI": 45.0,
            "ATR": 2.5,
        }
        
        corrected = manager.process_market_open(
            symbol="AAPL",
            previous_close=150.0,
            open_price=145.0,
            timestamp=datetime.now(),
            indicators=indicators,
        )
        
        # 갭 다운 보정 확인
        ma_result = corrected["MA"]
        rsi_result = corrected["RSI"]
        atr_result = corrected["ATR"]
        
        # MA: 하락 조정
        assert ma_result.corrected_value < 152.0
        
        # RSI: 과매도 방향 이동
        assert rsi_result.corrected_value < 45.0
        
        # ATR: 변동성 증가
        assert atr_result.corrected_value > 2.5
    
    def test_multiple_symbols(self):
        """여러 종목 동시 처리"""
        manager = create_gap_correction_manager()
        
        # AAPL 갭 업
        corrected_aapl = manager.process_market_open(
            symbol="AAPL",
            previous_close=150.0,
            open_price=155.0,
            timestamp=datetime.now(),
            indicators={"MA": 148.0},
        )
        
        # GOOGL 갭 다운
        corrected_googl = manager.process_market_open(
            symbol="GOOGL",
            previous_close=2800.0,
            open_price=2750.0,
            timestamp=datetime.now(),
            indicators={"MA": 2820.0},
        )
        
        # 각각 독립적으로 보정됨
        assert corrected_aapl["MA"].corrected_value > 148.0
        assert corrected_googl["MA"].corrected_value < 2820.0


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_zero_gap(self):
        """갭 0 (시가 = 전일 종가)"""
        detector = GapDetector()
        
        gap_info = detector.detect_gap(
            symbol="AAPL",
            previous_close=100.0,
            open_price=100.0,
            timestamp=datetime.now(),
        )
        
        assert gap_info.gap_type == GapType.NO_GAP
        assert gap_info.gap_amount == 0.0
    
    def test_extreme_gap(self):
        """극단적 갭 (10% 이상)"""
        detector = GapDetector()
        
        gap_info = detector.detect_gap(
            symbol="AAPL",
            previous_close=100.0,
            open_price=115.0,  # 15% 갭
            timestamp=datetime.now(),
        )
        
        assert gap_info.gap_type == GapType.GAP_UP
        assert gap_info.gap_percentage == 15.0
    
    def test_rsi_extreme_values(self):
        """RSI 극단값 (0, 100 근처)"""
        corrector = RSICorrector()
        
        gap_info = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=110.0,
            gap_amount=10.0,
            gap_percentage=10.0,
            gap_type=GapType.GAP_UP,
        )
        
        # RSI 95에서 갭 업
        result_high = corrector.correct_rsi(rsi_value=95.0, gap_info=gap_info)
        assert result_high.corrected_value <= 100.0
        
        # RSI 5에서 갭 다운
        gap_info_down = GapInfo(
            symbol="AAPL",
            timestamp=datetime.now(),
            previous_close=100.0,
            open_price=90.0,
            gap_amount=10.0,
            gap_percentage=10.0,
            gap_type=GapType.GAP_DOWN,
        )
        
        result_low = corrector.correct_rsi(rsi_value=5.0, gap_info=gap_info_down)
        assert result_low.corrected_value >= 0.0


# ============================================
# Test Suite: Factory Function
# ============================================

class TestFactoryFunction:
    """팩토리 함수 테스트"""
    
    def test_create_gap_correction_manager(self):
        """팩토리 함수로 생성"""
        manager = create_gap_correction_manager(gap_threshold_percentage=1.0)
        
        assert isinstance(manager, GapCorrectionManager)
        assert manager.gap_detector.gap_threshold_percentage == 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
