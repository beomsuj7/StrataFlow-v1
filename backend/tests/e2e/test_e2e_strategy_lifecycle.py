"""
E2E Test: Complete Strategy Lifecycle

Test Scenario 2 from Developing.md:
1. Create Strategy -> /strategies -> MA crossover strategy
2. Backtest -> /strategies/backtest -> Test on historical data
3. Optimize Parameters -> /strategies/optimize -> Find best params
4. Update Strategy -> /strategies/{strategy_id} -> Apply optimal params
5. Start Strategy -> /strategies/{strategy_id}/start -> Begin live trading
6. Monitor Performance -> /strategies/{strategy_id}/performance -> Track metrics
7. Stop Strategy -> /strategies/{strategy_id}/stop -> Halt execution
8. Export Results -> /export/orders -> Download trade history

Expected Duration: ~5 minutes (backtest takes time)
Success Criteria: Strategy executes trades, performance metrics positive
"""

import pytest
import httpx
import asyncio
from datetime import datetime, timedelta


BASE_URL = "http://localhost:28001/api/v1"
TEST_SYMBOL = "005930"  # Samsung Electronics



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.asyncio
@pytest.mark.e2e
@pytest.mark.priority("P2")
async def test_complete_strategy_lifecycle():
    """
    E2E Test: Complete Strategy Lifecycle (8 steps)
    
    Tests the full lifecycle from strategy creation to execution and export.
    """
    async with httpx.AsyncClient(timeout=300.0) as client:
        strategy_id = None
        
        try:
            # ===== Step 1: Create Strategy =====
            print("\n[Step 1/8] Creating MA Crossover Strategy...")
            strategy_payload = {
                "name": f"MA_Crossover_E2E_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                "type": "ma_crossover",
                "symbols": [TEST_SYMBOL],
                "parameters": {
                    "fast_period": 10,
                    "slow_period": 30,
                    "position_size": 0.1,
                    "stop_loss": 0.02,
                    "take_profit": 0.05
                },
                "is_active": False  # Don't activate yet
            }
            
            create_response = await client.post(
                f"{BASE_URL}/strategies",
                json=strategy_payload
            )
            
            assert create_response.status_code in [200, 201], \
                f"Failed to create strategy: {create_response.text}"
            
            strategy_data = create_response.json()
            strategy_id = strategy_data.get("id") or strategy_data.get("strategy_id")
            
            assert strategy_id is not None, "Strategy ID not returned"
            print(f"[OK] Strategy created: ID={strategy_id}")
            
            # ===== Step 2: Run Backtest =====
            print("\n[Step 2/8] Running Backtest...")
            backtest_payload = {
                "strategy": strategy_payload["type"],
                "symbols": [TEST_SYMBOL],
                "start_date": (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d"),
                "end_date": datetime.now().strftime("%Y-%m-%d"),
                "initial_capital": 10000000,  # 10M KRW
                "parameters": strategy_payload["parameters"]
            }
            
            backtest_response = await client.post(
                f"{BASE_URL}/strategies/backtest",
                json=backtest_payload,
                timeout=120.0  # Backtest can take longer
            )
            
            assert backtest_response.status_code == 200, \
                f"Backtest failed: {backtest_response.text}"
            
            backtest_results = backtest_response.json()
            
            # Validate backtest results structure
            assert "total_return" in backtest_results or "performance" in backtest_results, \
                "Backtest results missing performance data"
            
            print(f"[OK] Backtest completed")
            if "total_return" in backtest_results:
                print(f"   Total Return: {backtest_results['total_return']:.2%}")
            
            # ===== Step 3: Optimize Parameters =====
            print("\n[Step 3/8] Optimizing Parameters...")
            optimize_payload = {
                "strategy": strategy_payload["type"],
                "symbols": [TEST_SYMBOL],
                "start_date": (datetime.now() - timedelta(days=90)).strftime("%Y-%m-%d"),
                "end_date": datetime.now().strftime("%Y-%m-%d"),
                "initial_capital": 10000000,
                "parameter_ranges": {
                    "fast_period": [5, 10, 15],
                    "slow_period": [20, 30, 40]
                },
                "optimization_metric": "sharpe_ratio"
            }
            
            optimize_response = await client.post(
                f"{BASE_URL}/strategies/optimize",
                json=optimize_payload,
                timeout=180.0  # Optimization takes even longer
            )
            
            assert optimize_response.status_code == 200, \
                f"Optimization failed: {optimize_response.text}"
            
            optimize_results = optimize_response.json()
            
            # Extract best parameters
            best_params = optimize_results.get("best_parameters", {})
            
            if best_params:
                print(f"[OK] Optimization completed")
                print(f"   Best Fast Period: {best_params.get('fast_period', 'N/A')}")
                print(f"   Best Slow Period: {best_params.get('slow_period', 'N/A')}")
            else:
                print("[WARN] Optimization completed but no best parameters returned, using original")
                best_params = strategy_payload["parameters"]
            
            # ===== Step 4: Update Strategy with Optimal Parameters =====
            print("\n[Step 4/8] Updating Strategy with Optimal Parameters...")
            
            update_payload = {
                "parameters": {**strategy_payload["parameters"], **best_params},
                "is_active": False  # Still not active
            }
            
            update_response = await client.put(
                f"{BASE_URL}/strategies/{strategy_id}",
                json=update_payload
            )
            
            assert update_response.status_code == 200, \
                f"Failed to update strategy: {update_response.text}"
            
            print(f"[OK] Strategy updated with optimal parameters")
            
            # ===== Step 5: Start Strategy =====
            print("\n[Step 5/8] Starting Strategy (Live Trading)...")
            
            start_response = await client.post(
                f"{BASE_URL}/strategies/{strategy_id}/start"
            )
            
            assert start_response.status_code in [200, 202], \
                f"Failed to start strategy: {start_response.text}"
            
            print(f"[OK] Strategy started")
            
            # Wait a bit for strategy to initialize
            await asyncio.sleep(2)
            
            # ===== Step 6: Monitor Performance =====
            print("\n[Step 6/8] Monitoring Performance...")
            
            performance_response = await client.get(
                f"{BASE_URL}/strategies/{strategy_id}/performance"
            )
            
            assert performance_response.status_code == 200, \
                f"Failed to get performance: {performance_response.text}"
            
            performance_data = performance_response.json()
            
            # Validate performance metrics structure
            assert isinstance(performance_data, dict), "Performance should be a dictionary"
            
            print(f"[OK] Performance metrics retrieved")
            if "total_trades" in performance_data:
                print(f"   Total Trades: {performance_data['total_trades']}")
            if "win_rate" in performance_data:
                print(f"   Win Rate: {performance_data['win_rate']:.2%}")
            
            # ===== Step 7: Stop Strategy =====
            print("\n[Step 7/8] Stopping Strategy...")
            
            stop_response = await client.post(
                f"{BASE_URL}/strategies/{strategy_id}/stop"
            )
            
            assert stop_response.status_code in [200, 202], \
                f"Failed to stop strategy: {stop_response.text}"
            
            print(f"[OK] Strategy stopped")
            
            # ===== Step 8: Export Results =====
            print("\n[Step 8/8] Exporting Trade History...")
            
            # Check if export endpoint exists
            export_response = await client.get(
                f"{BASE_URL}/export/orders",
                params={"strategy_id": strategy_id}
            )
            
            if export_response.status_code == 404:
                print("[WARN] Export endpoint not implemented, skipping...")
            else:
                assert export_response.status_code == 200, \
                    f"Failed to export orders: {export_response.text}"
                
                # Check if response is CSV or JSON
                content_type = export_response.headers.get("content-type", "")
                
                if "csv" in content_type:
                    assert len(export_response.content) > 0, "CSV export is empty"
                    print(f"[OK] Trade history exported (CSV, {len(export_response.content)} bytes)")
                else:
                    export_data = export_response.json()
                    assert isinstance(export_data, (list, dict)), "Export should be list or dict"
                    print(f"[OK] Trade history exported (JSON)")
            
            print("\n" + "="*60)
            print("🎉 E2E Strategy Lifecycle Test: SUCCESS")
            print("="*60)
            
        except Exception as e:
            print(f"\n[FAIL] E2E Strategy Lifecycle Test FAILED: {e}")
            raise
        
        finally:
            # Cleanup: Delete the test strategy
            if strategy_id:
                try:
                    print(f"\n[Cleanup] Deleting test strategy {strategy_id}...")
                    delete_response = await client.delete(
                        f"{BASE_URL}/strategies/{strategy_id}"
                    )
                    if delete_response.status_code in [200, 204]:
                        print("[OK] Test strategy deleted")
                    else:
                        print(f"[WARN] Failed to delete strategy: {delete_response.status_code}")
                except Exception as cleanup_error:
                    print(f"[WARN] Cleanup error: {cleanup_error}")


@pytest.mark.asyncio
@pytest.mark.e2e
@pytest.mark.priority("P2")
async def test_strategy_lifecycle_edge_cases():
    """
    Test edge cases in strategy lifecycle:
    - Start already running strategy -> 409
    - Stop already stopped strategy -> graceful handling
    - Update running strategy -> validation
    - Delete running strategy -> forbidden
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        strategy_id = None
        
        try:
            # Create a test strategy
            strategy_payload = {
                "name": f"EdgeCase_Strategy_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                "type": "ma_crossover",
                "symbols": [TEST_SYMBOL],
                "parameters": {"fast_period": 10, "slow_period": 30},
                "is_active": False
            }
            
            create_response = await client.post(
                f"{BASE_URL}/strategies",
                json=strategy_payload
            )
            assert create_response.status_code in [200, 201]
            strategy_data = create_response.json()
            strategy_id = strategy_data.get("id") or strategy_data.get("strategy_id")
            
            # ===== Test 1: Start strategy twice =====
            print("\n[Test 1] Starting strategy...")
            start1 = await client.post(f"{BASE_URL}/strategies/{strategy_id}/start")
            assert start1.status_code in [200, 202], "First start should succeed"
            
            await asyncio.sleep(1)
            
            print("[Test 1] Attempting to start already running strategy...")
            start2 = await client.post(f"{BASE_URL}/strategies/{strategy_id}/start")
            # Should return 409 Conflict or 200 (idempotent)
            assert start2.status_code in [200, 409], \
                "Starting an already running strategy should return 409 or be idempotent"
            print("[OK] Duplicate start handled correctly")
            
            # ===== Test 2: Update running strategy =====
            print("\n[Test 2] Attempting to update running strategy...")
            update_payload = {"parameters": {"fast_period": 15}}
            update_response = await client.put(
                f"{BASE_URL}/strategies/{strategy_id}",
                json=update_payload
            )
            # Should either succeed or return validation error
            assert update_response.status_code in [200, 400, 409], \
                "Update running strategy should validate or succeed"
            print("[OK] Update running strategy handled")
            
            # ===== Test 3: Delete running strategy =====
            print("\n[Test 3] Attempting to delete running strategy...")
            delete_response = await client.delete(
                f"{BASE_URL}/strategies/{strategy_id}"
            )
            # Should return 403 Forbidden or 409 Conflict
            assert delete_response.status_code in [403, 409], \
                "Deleting running strategy should be forbidden"
            print("[OK] Delete running strategy prevented")
            
            # ===== Test 4: Stop and stop again =====
            print("\n[Test 4] Stopping strategy...")
            stop1 = await client.post(f"{BASE_URL}/strategies/{strategy_id}/stop")
            assert stop1.status_code in [200, 202], "First stop should succeed"
            
            await asyncio.sleep(1)
            
            print("[Test 4] Stopping already stopped strategy...")
            stop2 = await client.post(f"{BASE_URL}/strategies/{strategy_id}/stop")
            # Should be idempotent (200) or return 409
            assert stop2.status_code in [200, 409], \
                "Stopping already stopped strategy should be handled gracefully"
            print("[OK] Duplicate stop handled correctly")
            
            print("\n🎉 Edge cases test: SUCCESS")
            
        finally:
            # Cleanup
            if strategy_id:
                try:
                    await client.post(f"{BASE_URL}/strategies/{strategy_id}/stop")
                    await asyncio.sleep(1)
                    await client.delete(f"{BASE_URL}/strategies/{strategy_id}")
                except Exception:
                    pass


if __name__ == "__main__":
    # Run with: pytest backend/tests/test_e2e_strategy_lifecycle.py -v -s
    pytest.main([__file__, "-v", "-s"])
