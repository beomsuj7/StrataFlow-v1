"""
Pyramiding Logic Tests

불타기(Pyramiding) 로직 검증 테스트 스위트
"""

import pytest
from decimal import Decimal
from datetime import datetime
from tradingbot.app.services.pyramiding import (
    PositionSide,
    PyramidEntry,
    Position,
    PyramidingConfig,
    PyramidingManager,
    FixedSizePyramidingManager,
    create_pyramiding_manager,
)


# ============================================
# Test Suite: Position
# ============================================

class TestPosition:
    """Position 테스트"""
    
    def test_unrealized_pnl_long(self):
        """롱 포지션 미실현 손익"""
        position = Position(
            symbol="AAPL",
            side=PositionSide.LONG,
            total_quantity=10,
            average_price=100.0,
            current_price=105.0,
        )
        
        assert position.unrealized_pnl == 50.0  # (105 - 100) * 10
        assert position.unrealized_pnl_percentage == 5.0
    
    def test_unrealized_pnl_short(self):
        """숏 포지션 미실현 손익"""
        position = Position(
            symbol="AAPL",
            side=PositionSide.SHORT,
            total_quantity=10,
            average_price=100.0,
            current_price=95.0,
        )
        
        assert position.unrealized_pnl == 50.0  # (100 - 95) * 10
        assert position.unrealized_pnl_percentage == 5.0
    
    def test_unrealized_pnl_loss(self):
        """손실 상태"""
        position = Position(
            symbol="AAPL",
            side=PositionSide.LONG,
            total_quantity=10,
            average_price=100.0,
            current_price=95.0,
        )
        
        assert position.unrealized_pnl == -50.0
        assert position.unrealized_pnl_percentage == -5.0


# ============================================
# Test Suite: PyramidingManager - Initial Position
# ============================================

class TestInitialPosition:
    """초기 포지션 테스트"""
    
    def test_add_initial_position(self):
        """초기 포지션 추가"""
        manager = PyramidingManager()
        
        position = manager.add_initial_position(
            symbol="AAPL",
            side=PositionSide.LONG,
            price=100.0,
            quantity=10,
        )
        
        assert position.symbol == "AAPL"
        assert position.total_quantity == 10
        assert position.average_price == 100.0
        assert len(position.entries) == 1
    
    def test_initial_entry_details(self):
        """초기 진입 상세 정보"""
        manager = PyramidingManager()
        
        position = manager.add_initial_position(
            symbol="AAPL",
            side=PositionSide.LONG,
            price=100.0,
            quantity=10,
        )
        
        entry = position.entries[0]
        
        assert entry.entry_number == 1
        assert entry.price == 100.0
        assert entry.quantity == 10


# ============================================
# Test Suite: PyramidingManager - Pyramid Entry
# ============================================

class TestPyramidEntry:
    """불타기 추가 진입 테스트"""
    
    def test_can_add_position_with_profit(self):
        """수익 발생 시 추가 진입 가능"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=2.0,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 3% 수익 발생
        can_add = manager.can_add_position("AAPL", current_price=103.0)
        
        assert can_add
    
    def test_cannot_add_position_with_loss(self):
        """손실 시 추가 진입 불가"""
        manager = PyramidingManager()
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 손실
        can_add = manager.can_add_position("AAPL", current_price=98.0)
        
        assert not can_add
    
    def test_cannot_add_position_insufficient_profit(self):
        """수익 부족 시 추가 진입 불가"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=5.0,  # 5% 이상 필요
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 2% 수익 (부족)
        can_add = manager.can_add_position("AAPL", current_price=102.0)
        
        assert not can_add
    
    def test_max_entries_limit(self):
        """최대 진입 횟수 제한"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                max_entries=3,
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 2번째 진입
        manager.add_pyramid_position("AAPL", current_price=102.0)
        
        # 3번째 진입
        manager.add_pyramid_position("AAPL", current_price=105.0)
        
        # 4번째 진입 시도 (불가)
        can_add = manager.can_add_position("AAPL", current_price=108.0)
        
        assert not can_add
    
    def test_add_pyramid_position(self):
        """불타기 추가 진입"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=2.0,
                size_reduction_factor=0.75,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 3% 수익 후 추가 진입
        entry = manager.add_pyramid_position("AAPL", current_price=103.0)
        
        assert entry is not None
        assert entry.entry_number == 2
        assert entry.quantity == 10 * 0.75  # 7.5
    
    def test_average_price_update(self):
        """평균 진입가 업데이트"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.add_pyramid_position("AAPL", current_price=110.0)
        
        position = manager.get_position("AAPL")
        
        # 평균 진입가: (100*10 + 110*7.5) / (10 + 7.5) = 104.29
        assert abs(position.average_price - Decimal("104.29")) < Decimal("0.01")
        assert position.total_quantity == 17.5
    
    def test_multiple_pyramid_entries(self):
        """여러 번 불타기"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                max_entries=3,
                min_profit_percentage=1.0,
                size_reduction_factor=0.75,
                price_gap_percentage=0.5,
            )
        )
        
        # 초기 진입
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 2번째 진입
        manager.add_pyramid_position("AAPL", current_price=103.0)
        
        # 3번째 진입
        manager.add_pyramid_position("AAPL", current_price=107.0)
        
        position = manager.get_position("AAPL")
        
        assert len(position.entries) == 3
        assert position.entries[0].quantity == 10.0
        assert position.entries[1].quantity == 7.5  # 10 * 0.75
        assert abs(position.entries[2].quantity - 5.625) < 0.01  # 10 * 0.75^2


# ============================================
# Test Suite: PyramidingManager - Position Management
# ============================================

class TestPositionManagement:
    """포지션 관리 테스트"""
    
    def test_update_position_price(self):
        """포지션 가격 업데이트"""
        manager = PyramidingManager()
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.update_position_price("AAPL", current_price=105.0)
        
        position = manager.get_position("AAPL")
        
        assert position.current_price == 105.0
        assert position.unrealized_pnl == 50.0
    
    def test_close_position(self):
        """포지션 청산"""
        manager = PyramidingManager()
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        closed_position = manager.close_position("AAPL", exit_price=110.0)
        
        assert closed_position is not None
        assert closed_position.unrealized_pnl == 100.0
        assert manager.get_position("AAPL") is None
    
    def test_get_all_positions(self):
        """모든 포지션 조회"""
        manager = PyramidingManager()
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.add_initial_position("GOOGL", PositionSide.SHORT, 2800.0, 5)
        
        positions = manager.get_all_positions()
        
        assert len(positions) == 2


# ============================================
# Test Suite: PyramidingManager - Statistics
# ============================================

class TestStatistics:
    """통계 테스트"""
    
    def test_pyramid_entry_count(self):
        """불타기 진입 횟수"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.add_pyramid_position("AAPL", current_price=103.0)
        manager.add_pyramid_position("AAPL", current_price=106.0)
        
        stats = manager.get_statistics()
        
        assert stats["total_pyramid_entries"] == 2
    
    def test_successful_pyramid(self):
        """성공한 불타기"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.add_pyramid_position("AAPL", current_price=103.0)
        
        # 수익으로 청산
        manager.close_position("AAPL", exit_price=110.0)
        
        stats = manager.get_statistics()
        
        assert stats["successful_pyramids"] == 1
        assert stats["failed_pyramids"] == 0
    
    def test_failed_pyramid(self):
        """실패한 불타기"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.add_pyramid_position("AAPL", current_price=103.0)
        
        # 손실로 청산
        manager.close_position("AAPL", exit_price=95.0)
        
        stats = manager.get_statistics()
        
        assert stats["successful_pyramids"] == 0
        assert stats["failed_pyramids"] == 1
    
    def test_success_rate(self):
        """성공률"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        # 첫 번째: 성공
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.add_pyramid_position("AAPL", current_price=103.0)
        manager.close_position("AAPL", exit_price=110.0)
        
        # 두 번째: 실패
        manager.add_initial_position("GOOGL", PositionSide.LONG, 2800.0, 5)
        manager.add_pyramid_position("GOOGL", current_price=2850.0)
        manager.close_position("GOOGL", exit_price=2750.0)
        
        stats = manager.get_statistics()
        
        assert stats["success_rate"] == 50.0


# ============================================
# Test Suite: FixedSizePyramidingManager
# ============================================

class TestFixedSizePyramiding:
    """고정 크기 불타기 테스트"""
    
    def test_fixed_size_pyramid(self):
        """고정 크기 불타기"""
        manager = FixedSizePyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        entry = manager.add_pyramid_position("AAPL", current_price=103.0)
        
        # 포지션 크기 동일
        assert entry.quantity == 10.0
    
    def test_multiple_fixed_size_entries(self):
        """여러 번 고정 크기 불타기"""
        manager = FixedSizePyramidingManager(
            config=PyramidingConfig(
                max_entries=3,
                min_profit_percentage=1.0,
                price_gap_percentage=0.5,
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        manager.add_pyramid_position("AAPL", current_price=103.0)
        manager.add_pyramid_position("AAPL", current_price=107.0)
        
        position = manager.get_position("AAPL")
        
        # 모든 진입 크기 동일
        assert position.entries[0].quantity == 10.0
        assert position.entries[1].quantity == 10.0
        assert position.entries[2].quantity == 10.0
        assert position.total_quantity == 30.0


# ============================================
# Test Suite: Integration
# ============================================

class TestIntegration:
    """통합 테스트"""
    
    def test_realistic_long_pyramid_scenario(self):
        """실제 롱 불타기 시나리오"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                max_entries=3,
                min_profit_percentage=3.0,
                size_reduction_factor=0.75,
                price_gap_percentage=2.0,
            )
        )
        
        # 초기 진입: $100에 10주 매수
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 가격 상승: $105 (5% 수익)
        manager.update_position_price("AAPL", 105.0)
        
        # 2번째 진입: $105에 7.5주 추가 매수
        entry2 = manager.add_pyramid_position("AAPL", current_price=105.0)
        assert entry2 is not None
        
        # 가격 추가 상승: $112 (약 7.5% 수익)
        manager.update_position_price("AAPL", 112.0)
        
        # 3번째 진입: $112에 5.625주 추가 매수
        entry3 = manager.add_pyramid_position("AAPL", current_price=112.0)
        assert entry3 is not None
        
        position = manager.get_position("AAPL")
        
        # 총 수량: 10 + 7.5 + 5.625 = 23.125
        assert abs(position.total_quantity - 23.125) < 0.01
        
        # 평균 진입가: (100*10 + 105*7.5 + 112*5.625) / 23.125 = 104.54
        assert abs(position.average_price - Decimal("104.54")) < Decimal("0.1")
        
        # 가격 $120으로 청산
        closed = manager.close_position("AAPL", exit_price=120.0)
        
        # 최종 수익: (120 - 104.87) * 23.125 = 349.89
        assert closed.unrealized_pnl > 300
    
    def test_realistic_short_pyramid_scenario(self):
        """실제 숏 불타기 시나리오"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                max_entries=2,
                min_profit_percentage=2.0,
                size_reduction_factor=0.8,
                price_gap_percentage=1.0,
            )
        )
        
        # 초기 진입: $100에 10주 공매도
        manager.add_initial_position("AAPL", PositionSide.SHORT, 100.0, 10)
        
        # 가격 하락: $97 (3% 수익)
        manager.update_position_price("AAPL", 97.0)
        
        # 2번째 진입: $97에 8주 추가 공매도
        entry2 = manager.add_pyramid_position("AAPL", current_price=97.0)
        assert entry2 is not None
        assert entry2.quantity == 8.0
        
        position = manager.get_position("AAPL")
        
        # 총 수량: 10 + 8 = 18
        assert position.total_quantity == 18
        
        # 평균 진입가: (100*10 + 97*8) / 18 = 98.67
        assert abs(position.average_price - Decimal("98.67")) < Decimal("0.1")
        
        # 가격 $90으로 청산 (환매수)
        closed = manager.close_position("AAPL", exit_price=90.0)
        
        # 최종 수익: (98.78 - 90) * 18 = 158.04
        assert closed.unrealized_pnl > 150


# ============================================
# Test Suite: Edge Cases
# ============================================

class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    def test_price_gap_check(self):
        """가격 갭 체크"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=1.0,
                price_gap_percentage=2.0,  # 2% 이상 가격 변화 필요
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 3% 수익이지만 가격 갭 부족
        can_add = manager.can_add_position("AAPL", current_price=103.0)
        
        # 3% 변화이므로 가능
        assert can_add
        
        # 추가 진입
        manager.add_pyramid_position("AAPL", current_price=103.0)
        
        # 이제 103에서 1% 더 오른 104 (가격 갭 1% = 부족)
        can_add_2 = manager.can_add_position("AAPL", current_price=104.0)
        
        assert not can_add_2
    
    def test_no_position_for_symbol(self):
        """존재하지 않는 종목"""
        manager = PyramidingManager()
        
        can_add = manager.can_add_position("NONEXISTENT", current_price=100.0)
        
        assert not can_add
    
    def test_zero_profit(self):
        """수익 0"""
        manager = PyramidingManager(
            config=PyramidingConfig(
                min_profit_percentage=0.0,  # 수익 0% 이상 필요
            )
        )
        
        manager.add_initial_position("AAPL", PositionSide.LONG, 100.0, 10)
        
        # 가격 변화 없음
        can_add = manager.can_add_position("AAPL", current_price=100.0)
        
        # 가격 갭이 충분하지 않아서 불가
        assert not can_add


# ============================================
# Test Suite: Factory Function
# ============================================

class TestFactoryFunction:
    """팩토리 함수 테스트"""
    
    def test_create_standard_manager(self):
        """표준 관리자 생성"""
        manager = create_pyramiding_manager(
            max_entries=5,
            min_profit_percentage=3.0,
        )
        
        assert isinstance(manager, PyramidingManager)
        assert not isinstance(manager, FixedSizePyramidingManager)
        assert manager.config.max_entries == 5
    
    def test_create_fixed_size_manager(self):
        """고정 크기 관리자 생성"""
        manager = create_pyramiding_manager(
            max_entries=3,
            fixed_size=True,
        )
        
        assert isinstance(manager, FixedSizePyramidingManager)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
