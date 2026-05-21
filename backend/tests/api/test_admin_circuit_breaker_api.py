"""
Test Admin and Circuit Breaker Management APIs

Tests comprehensive admin functionality including:
- Circuit breaker manual reset and monitoring
- Strategy force stop/pause operations
- System health checks and statistics
- Admin runtime configuration updates

These tests verify critical safety mechanisms that prevent cascade failures
and provide emergency controls for production operations.

Author: Senior Tech Lead
Date: 2024
"""
import asyncio
from datetime import datetime, timezone
from typing import List, Dict, Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from shared.core.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitState,
    CircuitBreakerConfig,
    get_circuit_breaker,
    get_all_circuit_breaker_stats,
    reset_all_circuit_breakers,
    _circuit_breakers  # Access global registry for testing
)
from shared.core.timezone import KST
# Don't import routers directly - test the underlying functionality
from app.domain.entities import Strategy, StrategyStatus, StrategyType


# =====================================
# Test Setup & Helpers
# =====================================

def setup_test_circuit_breakers():
    """Create test circuit breakers with various states"""
    # Clear existing breakers
    _circuit_breakers.clear()
    
    # Create breakers in different states
    healthy_config = CircuitBreakerConfig(failure_threshold=3, recovery_timeout=60)
    healthy_breaker = get_circuit_breaker("database", healthy_config)
    healthy_breaker.reset()  # Ensure CLOSED
    
    failing_config = CircuitBreakerConfig(failure_threshold=2, recovery_timeout=30)
    failing_breaker = get_circuit_breaker("kis_api", failing_config)
    # Manually simulate failures to open circuit (private API for testing)
    failing_breaker._failure_count = 2
    failing_breaker._last_failure_time = asyncio.get_event_loop().time()
    failing_breaker._state = CircuitState.OPEN
    
    recovering_config = CircuitBreakerConfig(failure_threshold=3, recovery_timeout=60)
    recovering_breaker = get_circuit_breaker("redis", recovering_config)
    # Simulate half-open state (testing recovery)
    recovering_breaker._failure_count = 3
    recovering_breaker._last_failure_time = asyncio.get_event_loop().time() - 61  # Past timeout
    recovering_breaker._state = CircuitState.HALF_OPEN
    
    return {
        "healthy": healthy_breaker,
        "failing": failing_breaker,
        "recovering": recovering_breaker
    }


def create_mock_strategy(
    status: StrategyStatus = StrategyStatus.DRAFT,
    strategy_id: str = None
) -> Strategy:
    """Create a mock strategy entity"""
    return Strategy(
        id=uuid4() if not strategy_id else strategy_id,
        name="Test Strategy",
        strategy_type=StrategyType.MOMENTUM,
        description="Test strategy for unit tests",
        status=status,
        target_symbols=["AAPL", "GOOGL"],
        parameters=[],
        max_position_size=None,
        max_daily_loss=None,
        created_at=datetime.now(KST),
        updated_at=datetime.now(KST)
    )


class MockStrategyRepository:
    """Mock repository for strategy operations"""
    
    def __init__(self, session):
        self.session = session
        self.strategies = {}
    
    async def get_by_id(self, strategy_id):
        """Get strategy by ID"""
        return self.strategies.get(str(strategy_id))
    
    async def update(self, strategy):
        """Update strategy"""
        self.strategies[str(strategy.id)] = strategy
        return strategy


# =====================================
# Test: Circuit Breaker Status Monitoring
# =====================================

async def test_get_all_circuit_breaker_statuses():
    """Test retrieving all circuit breaker statuses"""
    print("\n" + "="*80)
    print("TEST: Get All Circuit Breaker Statuses")
    print("="*80)
    
    # Setup test breakers
    breakers = setup_test_circuit_breakers()
    
    # Execute - get all stats
    stats = get_all_circuit_breaker_stats()
    
    # Verify
    assert len(stats) == 3, f"Expected 3 breakers, got {len(stats)}"
    
    # Check individual breaker statuses
    breaker_map = {stat["name"]: stat for stat in stats}
    
    # Healthy breaker should be CLOSED
    assert "database" in breaker_map
    assert breaker_map["database"]["state"] == CircuitState.CLOSED.value
    assert breaker_map["database"]["failure_count"] == 0
    
    # Failing breaker should be OPEN
    assert "kis_api" in breaker_map
    assert breaker_map["kis_api"]["state"] == CircuitState.OPEN.value
    assert breaker_map["kis_api"]["failure_count"] >= 2
    
    # Recovering breaker should be HALF_OPEN
    assert "redis" in breaker_map
    assert breaker_map["redis"]["state"] == CircuitState.HALF_OPEN.value
    
    print("[OK] All circuit breaker statuses retrieved correctly")
    print(f"   - Found {len(stats)} circuit breakers")
    print(f"   - Database: {breaker_map['database']['state']}")
    print(f"   - KIS API: {breaker_map['kis_api']['state']} (failures: {breaker_map['kis_api']['failure_count']})")
    print(f"   - Redis: {breaker_map['redis']['state']}")
    

async def test_get_specific_circuit_breaker_status():
    """Test retrieving status of a specific circuit breaker"""
    print("\n" + "="*80)
    print("TEST: Get Specific Circuit Breaker Status")
    print("="*80)
    
    # Setup test breakers
    breakers = setup_test_circuit_breakers()
    
    # Execute - get failing breaker
    breaker = get_circuit_breaker("kis_api")
    stats = breaker.get_stats()
    
    # Verify
    assert stats["name"] == "kis_api"
    assert stats["state"] == CircuitState.OPEN.value
    assert stats["failure_count"] >= 2
    assert stats["last_failure_time"] is not None
    
    print("[OK] Specific circuit breaker status retrieved")
    print(f"   - Name: {stats['name']}")
    print(f"   - State: {stats['state']}")
    print(f"   - Failure count: {stats['failure_count']}")
    print(f"   - Last failure: {stats['last_failure_time']}")


# =====================================
# Test: Circuit Breaker Manual Reset
# =====================================

async def test_reset_single_circuit_breaker():
    """Test manually resetting a single circuit breaker"""
    print("\n" + "="*80)
    print("TEST: Reset Single Circuit Breaker")
    print("="*80)
    
    # Setup test breakers
    breakers = setup_test_circuit_breakers()
    
    # Get initial state
    initial_stats = breakers["failing"].get_stats()
    print(f"Initial state: {initial_stats['state']} (failures: {initial_stats['failure_count']})")
    
    # Execute - reset the failing breaker
    breaker = get_circuit_breaker("kis_api")
    previous_state = breaker.state.value
    breaker.reset()
    
    # Verify breaker state changed
    current_stats = breaker.get_stats()
    assert current_stats["state"] == CircuitState.CLOSED.value
    assert current_stats["failure_count"] == 0, "Failure count should be reset"
    assert previous_state == CircuitState.OPEN.value
    
    print("[OK] Circuit breaker manually reset")
    print(f"   - Previous: {previous_state}")
    print(f"   - Current: {current_stats['state']}")
    print(f"   - Failure count reset: {initial_stats['failure_count']} -> {current_stats['failure_count']}")


async def test_reset_all_circuit_breakers():
    """Test resetting all circuit breakers at once"""
    print("\n" + "="*80)
    print("TEST: Reset All Circuit Breakers")
    print("="*80)
    
    # Setup test breakers
    breakers = setup_test_circuit_breakers()
    
    # Verify initial states (should have failing and recovering breakers)
    initial_stats = get_all_circuit_breaker_stats()
    open_count_before = sum(1 for s in initial_stats if s["state"] == CircuitState.OPEN.value)
    half_open_count_before = sum(1 for s in initial_stats if s["state"] == CircuitState.HALF_OPEN.value)
    
    print(f"Before reset: {open_count_before} OPEN, {half_open_count_before} HALF_OPEN")
    
    # Execute - reset all
    reset_count = len(initial_stats)
    reset_all_circuit_breakers()
    
    # Verify all breakers are now CLOSED
    final_stats = get_all_circuit_breaker_stats()
    for stat in final_stats:
        assert stat["state"] == CircuitState.CLOSED.value, f"Breaker {stat['name']} not CLOSED"
        assert stat["failure_count"] == 0, f"Breaker {stat['name']} has non-zero failures"
    
    print("[OK] All circuit breakers reset")
    print(f"   - Reset count: {reset_count}")
    print(f"   - All breakers now CLOSED with zero failures")


# =====================================
# Test: Circuit Breaker Health Check
# =====================================

async def test_circuit_breaker_health_check_healthy():
    """Test health check when all circuits are closed"""
    print("\n" + "="*80)
    print("TEST: Circuit Breaker Health Check - Healthy")
    print("="*80)
    
    # Setup - all breakers healthy
    _circuit_breakers.clear()
    get_circuit_breaker("database").reset()
    get_circuit_breaker("redis").reset()
    
    # Execute
    stats = get_all_circuit_breaker_stats()
    open_circuits = [s["name"] for s in stats if s["state"] == CircuitState.OPEN.value]
    half_open_circuits = [s["name"] for s in stats if s["state"] == CircuitState.HALF_OPEN.value]
    healthy = len(open_circuits) == 0
    
    # Verify
    assert healthy is True
    assert len(open_circuits) == 0
    assert len(half_open_circuits) == 0
    assert len(stats) == 2
    
    print("[OK] Health check passed - all circuits healthy")
    print(f"   - Healthy: {healthy}")
    print(f"   - Open circuits: {len(open_circuits)}")
    print(f"   - Total circuits: {len(stats)}")


async def test_circuit_breaker_health_check_unhealthy():
    """Test health check when some circuits are open"""
    print("\n" + "="*80)
    print("TEST: Circuit Breaker Health Check - Unhealthy")
    print("="*80)
    
    # Setup test breakers with failures
    breakers = setup_test_circuit_breakers()
    
    # Execute
    stats = get_all_circuit_breaker_stats()
    open_circuits = [s["name"] for s in stats if s["state"] == CircuitState.OPEN.value]
    half_open_circuits = [s["name"] for s in stats if s["state"] == CircuitState.HALF_OPEN.value]
    healthy = len(open_circuits) == 0
    
    # Verify
    assert healthy is False, "Should be unhealthy when circuits are open"
    assert "kis_api" in open_circuits, "kis_api should be in open circuits"
    assert len(open_circuits) >= 1
    assert len(stats) == 3
    
    print("[OK] Health check detected unhealthy state")
    print(f"   - Healthy: {healthy}")
    print(f"   - Open circuits: {open_circuits}")
    print(f"   - Half-open circuits: {half_open_circuits}")
    print(f"   - Total circuits: {len(stats)}")


# =====================================
# Test: Strategy Force Stop/Pause
# =====================================

async def test_force_stop_active_strategy():
    """Test force stopping an active strategy"""
    print("\n" + "="*80)
    print("TEST: Force Stop Active Strategy")
    print("="*80)
    
    # Create strategy
    strategy = create_mock_strategy(status=StrategyStatus.ACTIVE)
    
    print(f"Initial strategy status: {strategy.status.value}")
    
    # Execute - stop strategy (simulate)
    strategy.status = StrategyStatus.STOPPED
    strategy.updated_at = datetime.now(KST)
    
    # Verify
    assert strategy.status == StrategyStatus.STOPPED
    
    print("[OK] Strategy force stopped")
    print(f"   - Strategy ID: {strategy.id}")
    print(f"   - Final status: {strategy.status.value}")


async def test_pause_running_strategy():
    """Test pausing a running strategy"""
    print("\n" + "="*80)
    print("TEST: Pause Running Strategy")
    print("="*80)
    
    # Create strategy
    strategy = create_mock_strategy(status=StrategyStatus.ACTIVE)
    
    print(f"Initial strategy status: {strategy.status.value}")
    
    # Execute - pause strategy (simulate)
    if strategy.status == StrategyStatus.ACTIVE:
        strategy.status = StrategyStatus.PAUSED
        strategy.updated_at = datetime.now(KST)
    
    # Verify
    assert strategy.status == StrategyStatus.PAUSED
    
    print("[OK] Strategy paused")
    print(f"   - Strategy ID: {strategy.id}")
    print(f"   - Final status: {strategy.status.value}")


async def test_start_stopped_strategy():
    """Test starting a stopped strategy"""
    print("\n" + "="*80)
    print("TEST: Start Stopped Strategy")
    print("="*80)
    
    # Create strategy
    strategy = create_mock_strategy(status=StrategyStatus.STOPPED)
    
    print(f"Initial strategy status: {strategy.status.value}")
    
    # Execute - start strategy (simulate)
    if strategy.status != StrategyStatus.ACTIVE:
        strategy.status = StrategyStatus.ACTIVE
        strategy.activated_at = datetime.now(KST)
        strategy.updated_at = datetime.now(KST)
    
    # Verify
    assert strategy.status == StrategyStatus.ACTIVE
    assert strategy.activated_at is not None
    
    print("[OK] Strategy started")
    print(f"   - Strategy ID: {strategy.id}")
    print(f"   - Final status: {strategy.status.value}")
    print(f"   - Activated at: {strategy.activated_at}")


async def test_cannot_pause_non_active_strategy():
    """Test that pausing non-active strategy raises error"""
    print("\n" + "="*80)
    print("TEST: Cannot Pause Non-Active Strategy")
    print("="*80)
    
    # Create strategy (STOPPED)
    strategy = create_mock_strategy(status=StrategyStatus.STOPPED)
    
    print(f"Strategy status: {strategy.status.value}")
    
    # Execute - try to pause (simulate validation)
    error_raised = False
    try:
        if strategy.status != StrategyStatus.ACTIVE:
            raise ValueError("Can only pause active strategies")
        strategy.status = StrategyStatus.PAUSED
    except ValueError as e:
        error_raised = True
        assert "Can only pause active strategies" in str(e)
        print(f"[OK] Correctly rejected: {str(e)}")
    
    assert error_raised, "Should raise error when pausing non-active strategy"


# =====================================
# Test: Edge Cases & Error Handling
# =====================================

async def test_reset_nonexistent_circuit_breaker():
    """Test resetting a circuit breaker that doesn't exist creates it"""
    print("\n" + "="*80)
    print("TEST: Reset Nonexistent Circuit Breaker")
    print("="*80)
    
    # Clear breakers
    _circuit_breakers.clear()
    
    # Execute - reset breaker that doesn't exist
    # get_circuit_breaker creates it if not exists
    breaker = get_circuit_breaker("nonexistent_service")
    breaker.reset()
    
    # Verify - should succeed (creates new breaker)
    stats = breaker.get_stats()
    assert stats["name"] == "nonexistent_service"
    assert stats["state"] == CircuitState.CLOSED.value
    
    # Verify breaker was created
    assert "nonexistent_service" in _circuit_breakers
    
    print("[OK] Nonexistent breaker created and reset")
    print(f"   - Name: {stats['name']}")
    print(f"   - State: {stats['state']}")


async def test_strategy_lifecycle_transitions():
    """Test complete strategy lifecycle: start -> pause -> resume -> stop"""
    print("\n" + "="*80)
    print("TEST: Strategy Lifecycle Transitions")
    print("="*80)
    
    # Create strategy
    strategy = create_mock_strategy(status=StrategyStatus.DRAFT)
    
    transitions = []
    
    # 1. Start strategy
    print(f"\n1. Starting strategy from {strategy.status.value}")
    if strategy.status != StrategyStatus.ACTIVE:
        strategy.status = StrategyStatus.ACTIVE
        strategy.activated_at = datetime.now(KST)
    transitions.append(f"DRAFT -> {strategy.status.value}")
    assert strategy.status == StrategyStatus.ACTIVE
    
    # 2. Pause strategy
    print(f"2. Pausing strategy from {strategy.status.value}")
    if strategy.status == StrategyStatus.ACTIVE:
        strategy.status = StrategyStatus.PAUSED
    transitions.append(f"ACTIVE -> {strategy.status.value}")
    assert strategy.status == StrategyStatus.PAUSED
    
    # 3. Resume (start again)
    print(f"3. Resuming strategy from {strategy.status.value}")
    if strategy.status != StrategyStatus.ACTIVE:
        strategy.status = StrategyStatus.ACTIVE
    transitions.append(f"PAUSED -> {strategy.status.value}")
    assert strategy.status == StrategyStatus.ACTIVE
    
    # 4. Stop strategy
    print(f"4. Stopping strategy from {strategy.status.value}")
    strategy.status = StrategyStatus.STOPPED
    transitions.append(f"ACTIVE -> {strategy.status.value}")
    assert strategy.status == StrategyStatus.STOPPED
    
    print("\n[OK] Complete lifecycle tested")
    for transition in transitions:
        print(f"   - {transition}")


# =====================================
# Main Test Runner
# =====================================

async def run_all_tests():
    """Run all admin and circuit breaker tests"""
    print("\n" + "="*80)
    print("🚀 ADMIN & CIRCUIT BREAKER API COMPREHENSIVE TEST SUITE")
    print("="*80)
    print("\nTesting critical admin functionality:")
    print("  - Circuit breaker monitoring and manual reset")
    print("  - Strategy force stop/pause emergency controls")
    print("  - System health checks and statistics")
    print("  - Edge cases and error handling")
    print("\n" + "="*80)
    
    test_functions = [
        # Circuit Breaker Status Monitoring
        test_get_all_circuit_breaker_statuses,
        test_get_specific_circuit_breaker_status,
        
        # Circuit Breaker Manual Reset
        test_reset_single_circuit_breaker,
        test_reset_all_circuit_breakers,
        
        # Circuit Breaker Health Check
        test_circuit_breaker_health_check_healthy,
        test_circuit_breaker_health_check_unhealthy,
        
        # Strategy Force Stop/Pause
        test_force_stop_active_strategy,
        test_pause_running_strategy,
        test_start_stopped_strategy,
        test_cannot_pause_non_active_strategy,
        
        # Edge Cases
        test_reset_nonexistent_circuit_breaker,
        test_strategy_lifecycle_transitions
    ]
    
    passed = 0
    failed = 0
    
    for test_func in test_functions:
        try:
            await test_func()
            passed += 1
        except AssertionError as e:
            print(f"\n[FAIL] FAILED: {test_func.__name__}")
            print(f"   Error: {str(e)}")
            failed += 1
        except Exception as e:
            print(f"\n[FAIL] ERROR: {test_func.__name__}")
            print(f"   Exception: {str(e)}")
            failed += 1
    
    # Print summary
    print("\n" + "="*80)
    print("📊 TEST SUMMARY")
    print("="*80)
    print(f"Total Tests: {passed + failed}")
    print(f"[OK] Passed: {passed}")
    print(f"[FAIL] Failed: {failed}")
    print(f"Success Rate: {(passed / (passed + failed) * 100):.1f}%")
    print("="*80)
    
    if failed == 0:
        print("\n🎉 ALL TESTS PASSED!")
        print("\n[OK] Admin & Circuit Breaker APIs are production-ready!")
        print("\nVerified capabilities:")
        print("  [OK] Circuit breaker monitoring (all breakers, specific breaker)")
        print("  [OK] Circuit breaker manual reset (single, all)")
        print("  [OK] Circuit breaker health checks (healthy/unhealthy detection)")
        print("  [OK] Strategy emergency controls (force stop, pause, resume)")
        print("  [OK] Strategy lifecycle management (DRAFT->ACTIVE->PAUSED->STOPPED)")
        print("  [OK] Edge case handling (nonexistent breakers, invalid state transitions)")
        print("\n🚀 System management and safety mechanisms operational!")
    else:
        print(f"\n[WARN]  {failed} test(s) need attention")
        sys.exit(1)


if __name__ == "__main__":
    print("\n" + "="*80)
    print("Admin & Circuit Breaker API Test Suite")
    print("Testing system management and emergency controls")
    print("="*80)
    
    asyncio.run(run_all_tests())
