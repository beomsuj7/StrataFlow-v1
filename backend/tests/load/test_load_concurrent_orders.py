"""
Performance Test 1: Concurrent Order Placement

From Developing.md:
- Endpoint: /trading/orders
- Concurrent Users: 100
- Requests per User: 10
- Total Requests: 1,000
- Expected RPS: >100
- Expected Latency: p95 < 500ms
"""

import pytest
import httpx
import asyncio
import time
from datetime import datetime
from typing import List, Dict
import statistics


BASE_URL = "http://localhost:28001/api/v1"
TEST_SYMBOL = "005930"



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.performance
@pytest.mark.load_test
@pytest.mark.asyncio
async def test_concurrent_order_placement():
    """
    Load Test: 100 concurrent users placing 10 orders each (1,000 total)
    
    Metrics:
    - Requests per second (RPS)
    - Response time (p50, p95, p99)
    - Success rate
    - Error distribution
    """
    
    CONCURRENT_USERS = 100
    ORDERS_PER_USER = 10
    TOTAL_REQUESTS = CONCURRENT_USERS * ORDERS_PER_USER
    
    print(f"\n{'='*70}")
    print(f"🚀 LOAD TEST: Concurrent Order Placement")
    print(f"{'='*70}")
    print(f"Configuration:")
    print(f"  - Concurrent Users: {CONCURRENT_USERS}")
    print(f"  - Orders per User: {ORDERS_PER_USER}")
    print(f"  - Total Requests: {TOTAL_REQUESTS}")
    print(f"  - Target RPS: >100")
    print(f"  - Target p95 Latency: <500ms")
    print(f"{'='*70}\n")
    
    results: List[Dict] = []
    start_time = time.time()
    
    async def place_orders_for_user(user_id: int):
        """Simulate a single user placing multiple orders"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            for order_num in range(ORDERS_PER_USER):
                order_start = time.time()
                
                order_payload = {
                    "symbol": TEST_SYMBOL,
                    "side": "buy" if order_num % 2 == 0 else "sell",
                    "order_type": "limit",
                    "quantity": 1,
                    "price": 70000,
                    "account_number": f"test_account_{user_id}",
                    "idempotency_key": f"load_test_{user_id}_{order_num}_{int(time.time() * 1000)}"
                }
                
                try:
                    response = await client.post(
                        f"{BASE_URL}/trading/orders/validate",  # Use validation endpoint to avoid actual orders
                        json=order_payload
                    )
                    
                    order_end = time.time()
                    latency_ms = (order_end - order_start) * 1000
                    
                    results.append({
                        "user_id": user_id,
                        "order_num": order_num,
                        "status_code": response.status_code,
                        "latency_ms": latency_ms,
                        "success": response.status_code in [200, 201, 202],
                        "timestamp": order_end
                    })
                    
                except Exception as e:
                    order_end = time.time()
                    latency_ms = (order_end - order_start) * 1000
                    
                    results.append({
                        "user_id": user_id,
                        "order_num": order_num,
                        "status_code": 0,
                        "latency_ms": latency_ms,
                        "success": False,
                        "error": str(e),
                        "timestamp": order_end
                    })
    
    # Execute all users concurrently
    print(f"Starting load test at {datetime.now().strftime('%H:%M:%S')}...")
    
    tasks = [place_orders_for_user(user_id) for user_id in range(CONCURRENT_USERS)]
    await asyncio.gather(*tasks)
    
    end_time = time.time()
    total_duration = end_time - start_time
    
    # Calculate metrics
    successful_requests = sum(1 for r in results if r["success"])
    failed_requests = len(results) - successful_requests
    success_rate = (successful_requests / len(results)) * 100 if results else 0
    
    latencies = [r["latency_ms"] for r in results]
    latencies_sorted = sorted(latencies)
    
    p50_latency = latencies_sorted[int(len(latencies_sorted) * 0.50)]
    p95_latency = latencies_sorted[int(len(latencies_sorted) * 0.95)]
    p99_latency = latencies_sorted[int(len(latencies_sorted) * 0.99)]
    avg_latency = statistics.mean(latencies)
    min_latency = min(latencies)
    max_latency = max(latencies)
    
    rps = len(results) / total_duration
    
    # Print results
    print(f"\n{'='*70}")
    print(f"📊 LOAD TEST RESULTS")
    print(f"{'='*70}")
    print(f"\n⏱️  Performance Metrics:")
    print(f"  - Total Duration: {total_duration:.2f}s")
    print(f"  - Requests per Second: {rps:.2f} RPS")
    print(f"  - Total Requests: {len(results)}")
    print(f"  - Successful: {successful_requests} ({success_rate:.1f}%)")
    print(f"  - Failed: {failed_requests}")
    
    print(f"\n📈 Latency Distribution:")
    print(f"  - Min: {min_latency:.2f}ms")
    print(f"  - Average: {avg_latency:.2f}ms")
    print(f"  - Median (p50): {p50_latency:.2f}ms")
    print(f"  - p95: {p95_latency:.2f}ms")
    print(f"  - p99: {p99_latency:.2f}ms")
    print(f"  - Max: {max_latency:.2f}ms")
    
    # Error distribution
    error_codes = {}
    for result in results:
        code = result["status_code"]
        error_codes[code] = error_codes.get(code, 0) + 1
    
    print(f"\n📋 Response Code Distribution:")
    for code, count in sorted(error_codes.items()):
        print(f"  - {code}: {count} ({count/len(results)*100:.1f}%)")
    
    print(f"\n{'='*70}")
    
    # Assertions
    assert success_rate >= 95.0, f"Success rate too low: {success_rate:.1f}% (expected >=95%)"
    assert rps >= 100, f"RPS too low: {rps:.2f} (expected >=100)"
    assert p95_latency < 500, f"p95 latency too high: {p95_latency:.2f}ms (expected <500ms)"
    
    print(f"[OK] LOAD TEST PASSED")
    print(f"   - Success Rate: {success_rate:.1f}% [OK]")
    print(f"   - RPS: {rps:.2f} [OK]")
    print(f"   - p95 Latency: {p95_latency:.2f}ms [OK]")
    print(f"{'='*70}\n")


@pytest.mark.performance
@pytest.mark.load_test
@pytest.mark.asyncio
async def test_gradual_load_increase():
    """
    Test system behavior under gradually increasing load.
    
    Simulates realistic traffic patterns:
    - Start: 10 RPS
    - Ramp up: +10 RPS every 5 seconds
    - Peak: 100 RPS
    - Monitor degradation points
    """
    
    print(f"\n{'='*70}")
    print(f"📈 GRADUAL LOAD INCREASE TEST")
    print(f"{'='*70}\n")
    
    levels = [10, 20, 30, 50, 75, 100]
    duration_per_level = 5  # seconds
    
    results_by_level = {}
    
    for target_rps in levels:
        print(f"[Load Level] Target: {target_rps} RPS for {duration_per_level}s...")
        
        level_start = time.time()
        level_results = []
        
        async def send_request():
            async with httpx.AsyncClient(timeout=10.0) as client:
                req_start = time.time()
                try:
                    response = await client.get(f"{BASE_URL}/market/overview")
                    latency = (time.time() - req_start) * 1000
                    return {
                        "success": response.status_code == 200,
                        "latency_ms": latency,
                        "status_code": response.status_code
                    }
                except Exception as e:
                    return {
                        "success": False,
                        "latency_ms": (time.time() - req_start) * 1000,
                        "error": str(e)
                    }
        
        while time.time() - level_start < duration_per_level:
            batch_start = time.time()
            
            # Send batch of concurrent requests
            tasks = [send_request() for _ in range(target_rps // 10)]
            batch_results = await asyncio.gather(*tasks)
            level_results.extend(batch_results)
            
            # Wait to maintain target RPS
            elapsed = time.time() - batch_start
            sleep_time = max(0, 0.1 - elapsed)  # 10 batches per second
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
        
        # Calculate metrics for this level
        successful = sum(1 for r in level_results if r["success"])
        success_rate = (successful / len(level_results)) * 100 if level_results else 0
        latencies = [r["latency_ms"] for r in level_results]
        avg_latency = statistics.mean(latencies) if latencies else 0
        p95_latency = sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0
        
        results_by_level[target_rps] = {
            "success_rate": success_rate,
            "avg_latency": avg_latency,
            "p95_latency": p95_latency,
            "total_requests": len(level_results)
        }
        
        print(f"   Success: {success_rate:.1f}%, Latency: {avg_latency:.0f}ms (p95: {p95_latency:.0f}ms)")
    
    # Summary
    print(f"\n{'='*70}")
    print(f"📊 GRADUAL LOAD SUMMARY")
    print(f"{'='*70}")
    
    for rps, metrics in results_by_level.items():
        status = "[OK]" if metrics["success_rate"] >= 95 and metrics["p95_latency"] < 500 else "[WARN]"
        print(f"{status} {rps:3d} RPS: {metrics['success_rate']:5.1f}% success, "
              f"{metrics['avg_latency']:6.1f}ms avg, {metrics['p95_latency']:6.1f}ms p95")
    
    print(f"{'='*70}\n")
    
    # Check if system maintained performance
    final_level = results_by_level[100]
    assert final_level["success_rate"] >= 90, f"High load success rate too low: {final_level['success_rate']:.1f}%"
    print(f"[OK] System maintained {final_level['success_rate']:.1f}% success rate at 100 RPS")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
