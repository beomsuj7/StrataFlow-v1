"""
Multi-Symbol Monitoring Tests

멀티 심볼 모니터링 기능 검증 테스트 스위트
"""

import pytest
import asyncio
from datetime import datetime, timedelta
from tradingbot.app.services.multi_symbol_monitor import (
    SymbolStatus,
    SymbolData,
    SymbolMonitorState,
    MonitoringStatistics,
    SymbolMonitor,
    MultiSymbolMonitor,
    SymbolGroupMonitor,
    create_multi_symbol_monitor,
)


# ============================================
# Mock Functions
# ============================================

async def mock_data_fetcher(symbol: str) -> dict:
    """모의 데이터 가져오기"""
    await asyncio.sleep(0.01)  # 네트워크 지연 시뮬레이션
    return {
        "price": 100.0 + hash(symbol) % 100,
        "volume": 1000,
        "metadata": {"symbol": symbol},
    }


def mock_data_handler(data: SymbolData):
    """모의 데이터 처리"""
    pass


def mock_error_handler(symbol: str, error: Exception):
    """모의 에러 처리"""
    pass


async def failing_data_fetcher(symbol: str) -> dict:
    """실패하는 데이터 가져오기"""
    raise Exception(f"Failed to fetch data for {symbol}")


# ============================================
# Test Suite: SymbolData
# ============================================

class TestSymbolData:
    """SymbolData 테스트"""
    
    def test_symbol_data_creation(self):
        """SymbolData 생성"""
        data = SymbolData(
            symbol="AAPL",
            timestamp=datetime.now(),
            price=150.0,
            volume=1000,
            metadata={"exchange": "NASDAQ"},
        )
        
        assert data.symbol == "AAPL"
        assert data.price == 150.0
        assert data.volume == 1000
        assert data.metadata["exchange"] == "NASDAQ"


# ============================================
# Test Suite: SymbolMonitor
# ============================================

@pytest.mark.asyncio
class TestSymbolMonitor:
    """SymbolMonitor 테스트"""
    
    async def test_monitor_start_stop(self):
        """모니터 시작/중지"""
        monitor = SymbolMonitor(
            symbol="AAPL",
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            update_interval=0.1,
        )
        
        assert monitor.state.status == SymbolStatus.IDLE
        
        await monitor.start()
        
        assert monitor.state.status == SymbolStatus.RUNNING
        
        # 잠시 실행
        await asyncio.sleep(0.5)
        
        # 업데이트 확인
        assert monitor.state.update_count > 0
        assert monitor.state.last_update_time is not None
        
        await monitor.stop()
        
        assert monitor.state.status == SymbolStatus.STOPPED
    
    async def test_monitor_pause_resume(self):
        """모니터 일시정지/재개"""
        monitor = SymbolMonitor(
            symbol="AAPL",
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            update_interval=0.1,
        )
        
        await monitor.start()
        
        # 일시정지
        monitor.pause()
        assert monitor.state.status == SymbolStatus.PAUSED
        
        update_count_paused = monitor.state.update_count
        
        # 일시정지 중에는 업데이트 안 됨
        await asyncio.sleep(0.3)
        assert monitor.state.update_count == update_count_paused
        
        # 재개
        monitor.resume()
        assert monitor.state.status == SymbolStatus.RUNNING
        
        await asyncio.sleep(0.3)
        
        # 재개 후 업데이트
        assert monitor.state.update_count > update_count_paused
        
        await monitor.stop()
    
    async def test_monitor_error_handling(self):
        """모니터 에러 처리"""
        error_log = []
        
        def error_handler(symbol: str, error: Exception):
            error_log.append((symbol, str(error)))
        
        monitor = SymbolMonitor(
            symbol="FAIL",
            data_fetcher=failing_data_fetcher,
            data_handler=mock_data_handler,
            error_handler=error_handler,
            update_interval=0.1,
            max_retries=2,
        )
        
        await monitor.start()
        
        # 에러가 발생하고 재시도 후 ERROR 상태로 전환 (exponential backoff 고려: 0.1 + 2 + 4 = 6.1초)
        await asyncio.sleep(7.0)
        
        assert monitor.state.status == SymbolStatus.ERROR
        assert monitor.state.error_count > 0
        assert len(error_log) > 0
        
        await monitor.stop()


# ============================================
# Test Suite: MultiSymbolMonitor
# ============================================

@pytest.mark.asyncio
class TestMultiSymbolMonitor:
    """MultiSymbolMonitor 테스트"""
    
    async def test_add_symbol(self):
        """심볼 추가"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        monitor = await multi_monitor.add_symbol("AAPL", auto_start=False)
        
        assert "AAPL" in multi_monitor.monitors
        assert monitor.symbol == "AAPL"
    
    async def test_add_multiple_symbols(self):
        """여러 심볼 추가"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        symbols = ["AAPL", "GOOGL", "MSFT", "TSLA"]
        
        await multi_monitor.add_symbols(symbols)
        
        assert len(multi_monitor.monitors) == len(symbols)
        
        # 모두 실행 중
        active = multi_monitor.get_active_symbols()
        assert len(active) == len(symbols)
        
        await multi_monitor.stop_all()
    
    async def test_remove_symbol(self):
        """심볼 제거"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        await multi_monitor.add_symbol("AAPL")
        
        assert "AAPL" in multi_monitor.monitors
        
        await multi_monitor.remove_symbol("AAPL")
        
        assert "AAPL" not in multi_monitor.monitors
    
    async def test_start_stop_all(self):
        """전체 시작/중지"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        symbols = ["AAPL", "GOOGL", "MSFT"]
        
        # 자동 시작 없이 추가
        for symbol in symbols:
            await multi_monitor.add_symbol(symbol, auto_start=False)
        
        # 모두 시작
        await multi_monitor.start_all()
        
        await asyncio.sleep(0.5)
        
        # 모든 심볼이 업데이트됨
        for symbol in symbols:
            state = multi_monitor.monitors[symbol].get_state()
            assert state.update_count > 0
        
        # 모두 중지
        await multi_monitor.stop_all()
        
        for symbol in symbols:
            state = multi_monitor.monitors[symbol].get_state()
            assert state.status == SymbolStatus.STOPPED
    
    async def test_pause_resume_symbol(self):
        """특정 심볼 일시정지/재개"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        await multi_monitor.add_symbol("AAPL")
        
        await asyncio.sleep(0.3)
        
        # 일시정지
        multi_monitor.pause_symbol("AAPL")
        
        state = multi_monitor.monitors["AAPL"].get_state()
        assert state.status == SymbolStatus.PAUSED
        
        update_count_paused = state.update_count
        
        await asyncio.sleep(0.3)
        
        # 업데이트 안 됨
        state = multi_monitor.monitors["AAPL"].get_state()
        assert state.update_count == update_count_paused
        
        # 재개
        multi_monitor.resume_symbol("AAPL")
        
        await asyncio.sleep(0.3)
        
        # 업데이트 재개
        state = multi_monitor.monitors["AAPL"].get_state()
        assert state.update_count > update_count_paused
        
        await multi_monitor.stop_all()
    
    async def test_get_statistics(self):
        """통계 조회"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        symbols = ["AAPL", "GOOGL", "MSFT"]
        
        await multi_monitor.add_symbols(symbols)
        
        await asyncio.sleep(0.5)
        
        stats = multi_monitor.get_statistics()
        
        assert stats.total_symbols == len(symbols)
        assert stats.active_symbols == len(symbols)
        assert stats.total_updates > 0
        
        await multi_monitor.stop_all()
    
    async def test_health_check(self):
        """헬스 체크"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        symbols = ["AAPL", "GOOGL"]
        
        await multi_monitor.add_symbols(symbols)
        
        await asyncio.sleep(0.5)
        
        health = await multi_monitor.health_check()
        
        assert len(health) == len(symbols)
        assert all(health.values())  # 모두 건강함
        
        await multi_monitor.stop_all()
    
    async def test_max_concurrent_symbols(self):
        """최대 동시 심볼 수 제한"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
            max_concurrent_symbols=5,
        )
        
        # 5개는 성공
        for i in range(5):
            await multi_monitor.add_symbol(f"SYM{i}", auto_start=False)
        
        # 6번째는 실패
        with pytest.raises(ValueError):
            await multi_monitor.add_symbol("SYM6", auto_start=False)


# ============================================
# Test Suite: SymbolGroupMonitor
# ============================================

@pytest.mark.asyncio
class TestSymbolGroupMonitor:
    """SymbolGroupMonitor 테스트"""
    
    async def test_create_group(self):
        """그룹 생성"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        group_monitor = SymbolGroupMonitor(multi_monitor)
        
        tech_stocks = ["AAPL", "GOOGL", "MSFT"]
        group_monitor.create_group("tech", tech_stocks)
        
        assert "tech" in group_monitor.groups
        assert len(group_monitor.groups["tech"]) == len(tech_stocks)
    
    async def test_start_stop_group(self):
        """그룹 시작/중지"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        group_monitor = SymbolGroupMonitor(multi_monitor)
        
        tech_stocks = ["AAPL", "GOOGL"]
        group_monitor.create_group("tech", tech_stocks)
        
        # 그룹 시작
        await group_monitor.start_group("tech")
        
        await asyncio.sleep(0.5)
        
        # 모든 심볼이 활성화됨
        active = multi_monitor.get_active_symbols()
        assert len(active) == len(tech_stocks)
        
        # 그룹 중지
        await group_monitor.stop_group("tech")
        
        assert len(multi_monitor.monitors) == 0
    
    async def test_get_group_symbols(self):
        """그룹 심볼 조회"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        group_monitor = SymbolGroupMonitor(multi_monitor)
        
        tech_stocks = ["AAPL", "GOOGL", "MSFT"]
        group_monitor.create_group("tech", tech_stocks)
        
        symbols = group_monitor.get_group_symbols("tech")
        
        assert len(symbols) == len(tech_stocks)
        assert set(symbols) == set(tech_stocks)


# ============================================
# Test Suite: Integration
# ============================================

@pytest.mark.asyncio
class TestIntegration:
    """통합 테스트"""
    
    async def test_realistic_monitoring_scenario(self):
        """실제 모니터링 시나리오"""
        processed_data = []
        
        def data_handler(data: SymbolData):
            processed_data.append(data)
        
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=data_handler,
            default_update_interval=0.1,
        )
        
        # 초기 심볼 추가
        initial_symbols = ["AAPL", "GOOGL", "MSFT"]
        await multi_monitor.add_symbols(initial_symbols)
        
        await asyncio.sleep(0.5)
        
        # 데이터 처리 확인
        assert len(processed_data) > 0
        
        # 동적 심볼 추가
        await multi_monitor.add_symbol("TSLA")
        
        await asyncio.sleep(0.3)
        
        # TSLA 데이터도 처리됨
        tsla_data = [d for d in processed_data if d.symbol == "TSLA"]
        assert len(tsla_data) > 0
        
        # 심볼 제거
        await multi_monitor.remove_symbol("GOOGL")
        
        await asyncio.sleep(0.3)
        
        # GOOGL은 더 이상 활성화 안 됨
        active = multi_monitor.get_active_symbols()
        assert "GOOGL" not in active
        
        # 통계 확인
        stats = multi_monitor.get_statistics()
        assert stats.total_symbols == 3  # AAPL, MSFT, TSLA
        assert stats.total_updates > 0
        
        await multi_monitor.stop_all()
    
    async def test_concurrent_monitoring_performance(self):
        """병렬 모니터링 성능 테스트"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        # 50개 심볼 동시 모니터링
        symbols = [f"SYM{i:03d}" for i in range(50)]
        
        start_time = datetime.now()
        
        await multi_monitor.add_symbols(symbols)
        
        await asyncio.sleep(1.0)
        
        stats = multi_monitor.get_statistics()
        
        # 모든 심볼이 활성화됨
        assert stats.active_symbols == len(symbols)
        
        # 모든 심볼이 최소 1번 이상 업데이트됨
        states = multi_monitor.get_all_states()
        assert all(s.update_count > 0 for s in states.values())
        
        await multi_monitor.stop_all()
        
        elapsed = (datetime.now() - start_time).total_seconds()
        
        # 50개 심볼이 1초 이내에 모두 시작되고 업데이트됨
        assert elapsed < 3.0


# ============================================
# Test Suite: Factory Function
# ============================================

@pytest.mark.asyncio
class TestCreateMultiSymbolMonitor:
    """팩토리 함수 테스트"""
    
    async def test_factory_without_symbols(self):
        """심볼 없이 생성"""
        monitor = await create_multi_symbol_monitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            update_interval=0.1,
        )
        
        assert isinstance(monitor, MultiSymbolMonitor)
        assert len(monitor.monitors) == 0
    
    async def test_factory_with_symbols(self):
        """초기 심볼과 함께 생성"""
        symbols = ["AAPL", "GOOGL"]
        
        monitor = await create_multi_symbol_monitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            symbols=symbols,
            update_interval=0.1,
        )
        
        assert len(monitor.monitors) == len(symbols)
        
        # 자동 시작됨
        active = monitor.get_active_symbols()
        assert len(active) == len(symbols)
        
        await monitor.stop_all()


# ============================================
# Test Suite: Edge Cases
# ============================================

@pytest.mark.asyncio
class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    async def test_duplicate_symbol_addition(self):
        """중복 심볼 추가"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        await multi_monitor.add_symbol("AAPL", auto_start=False)
        
        # 중복 추가 (경고만 발생, 에러 아님)
        monitor = await multi_monitor.add_symbol("AAPL", auto_start=False)
        
        assert len(multi_monitor.monitors) == 1
    
    async def test_remove_nonexistent_symbol(self):
        """존재하지 않는 심볼 제거"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        # 에러 발생하지 않음
        await multi_monitor.remove_symbol("NONEXISTENT")
    
    async def test_empty_symbols_list(self):
        """빈 심볼 목록"""
        multi_monitor = MultiSymbolMonitor(
            data_fetcher=mock_data_fetcher,
            data_handler=mock_data_handler,
            default_update_interval=0.1,
        )
        
        await multi_monitor.add_symbols([])
        
        assert len(multi_monitor.monitors) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
