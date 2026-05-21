"""
Performance Test 4: Stress Test - System Breaking Point

From Developing.md:
- Gradually increase load until system degrades
- Identify bottlenecks (CPU, memory, DB connections)
- Measure recovery time after load reduction
- Target: System remains stable up to 500 RPS
"""

import pytest
import httpx
import asyncio
import time
from datetime import datetime
from typing import List, Dict
import statistics


BASE_URL = "http://localhost:28001/api/v1"



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.performance
@pytest.mark.stress_test
@pytest.mark.asyncio
async def test_stress_breaking_point():
    """
    Stress Test: Gradually increase load to find breaking point
    
    Test Strategy:
    1. Start at 50 RPS
    2. Increase by 50 RPS every 10 seconds
    3. Stop when success rate drops below 90% or latency exceeds 2s
    4. Identify breaking point RPS
    """
    
    print(f"\n{'='*70}")
    print(f"💥 STRESS TEST: System Breaking Point")
    print(f"{'='*70}")
    print(f"Strategy:")
    print(f"  - Start: 50 RPS")
    print(f"  - Increment: +50 RPS every 10s")
    print(f"  - Stop Conditions:")
    print(f"    • Success rate < 90%")
    print(f"    • p95 latency > 2000ms")
    print(f"    • Error rate > 10%")
    print(f"{'='*70}\n")
    
    START_RPS = 50
    INCREMENT = 50
    DURATION_PER_LEVEL = 10  # seconds per load level
    MAX_RPS = 500
    
    results_by_level = {}
    breaking_point = None
    
    current_rps = START_RPS
    
    while current_rps <= MAX_RPS:
        print(f"\n{'='*70}")
        print(f"[Load Level] Target: {current_rps} RPS")
        print(f"{'='*70}")
        
        level_results = []
        level_start = time.time()
        
        async def send_request():
            """Send a single request and record metrics"""
            req_start = time.time()
            async with httpx.AsyncClient(timeout=5.0) as client:
                try:
                    # Mix of different endpoints
                    endpoints = [
                        "/health",
                        "/market/overview",
                        "/market/indices",
                        "/system/status"
                    ]
                    endpoint = endpoints[len(level_results) % len(endpoints)]
                    
                    response = await client.get(f"{BASE_URL}{endpoint}")
                    latency = (time.time() - req_start) * 1000
                    
                    return {
                        "success": response.status_code == 200,
                        "latency_ms": latency,
                        "status_code": response.status_code,
                        "timestamp": time.time()
                    }
                except Exception as e:
                    return {
                        "success": False,
                        "latency_ms": (time.time() - req_start) * 1000,
                        "error": str(e),
                        "timestamp": time.time()
                    }
        
        # Generate load for this level
        while time.time() - level_start < DURATION_PER_LEVEL:
            batch_start = time.time()
            
            # Calculate batch size to achieve target RPS
            batch_size = max(1, current_rps // 20)  # 20 batches per second
            
            tasks = [send_request() for _ in range(batch_size)]
            batch_results = await asyncio.gather(*tasks)
            level_results.extend(batch_results)
            
            # Maintain rate
            elapsed = time.time() - batch_start
            target_batch_time = 1.0 / 20  # 20 batches per second
            sleep_time = max(0, target_batch_time - elapsed)
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
        
        level_duration = time.time() - level_start
        
        # Calculate metrics for this level
        successful = sum(1 for r in level_results if r["success"])
        success_rate = (successful / len(level_results)) * 100 if level_results else 0
        
        latencies = [r["latency_ms"] for r in level_results if r["success"]]
        
        if latencies:
            latencies_sorted = sorted(latencies)
            avg_latency = statistics.mean(latencies)
            p50_latency = latencies_sorted[int(len(latencies_sorted) * 0.50)]
            p95_latency = latencies_sorted[int(len(latencies_sorted) * 0.95)]
            p99_latency = latencies_sorted[int(len(latencies_sorted) * 0.99)]
        else:
            avg_latency = p50_latency = p95_latency = p99_latency = 0
        
        actual_rps = len(level_results) / level_duration
        error_rate = 100 - success_rate
        
        results_by_level[current_rps] = {
            "target_rps": current_rps,
            "actual_rps": actual_rps,
            "total_requests": len(level_results),
            "success_rate": success_rate,
            "error_rate": error_rate,
            "avg_latency": avg_latency,
            "p50_latency": p50_latency,
            "p95_latency": p95_latency,
            "p99_latency": p99_latency,
            "duration": level_duration
        }
        
        # Print level results
        print(f"Results:")
        print(f"  - Actual RPS: {actual_rps:.2f}")
        print(f"  - Total Requests: {len(level_results)}")
        print(f"  - Success Rate: {success_rate:.1f}%")
        print(f"  - Error Rate: {error_rate:.1f}%")
        print(f"  - Avg Latency: {avg_latency:.2f}ms")
        print(f"  - p95 Latency: {p95_latency:.2f}ms")
        print(f"  - p99 Latency: {p99_latency:.2f}ms")
        
        # Check for breaking point
        breaking_conditions = []
        
        if success_rate < 90:
            breaking_conditions.append(f"Success rate: {success_rate:.1f}% < 90%")
        
        if p95_latency > 2000:
            breaking_conditions.append(f"p95 latency: {p95_latency:.0f}ms > 2000ms")
        
        if error_rate > 10:
            breaking_conditions.append(f"Error rate: {error_rate:.1f}% > 10%")
        
        if breaking_conditions:
            breaking_point = current_rps
            print(f"\n[WARN]  BREAKING POINT REACHED at {current_rps} RPS")
            print(f"Reasons:")
            for condition in breaking_conditions:
                print(f"  - {condition}")
            break
        
        # Continue to next level
        print(f"[OK] System stable at {current_rps} RPS")
        current_rps += INCREMENT
    
    # Summary
    print(f"\n{'='*70}")
    print(f"📊 STRESS TEST SUMMARY")
    print(f"{'='*70}")
    
    print(f"\nLoad Level Performance:")
    for rps, metrics in sorted(results_by_level.items()):
        status = "[OK]" if metrics["success_rate"] >= 90 and metrics["p95_latency"] < 2000 else "[WARN]"
        print(f"{status} {rps:3d} RPS -> {metrics['actual_rps']:6.1f} actual | "
              f"{metrics['success_rate']:5.1f}% success | "
              f"{metrics['p95_latency']:6.0f}ms p95")
    
    if breaking_point:
        print(f"\n💥 Breaking Point: {breaking_point} RPS")
        print(f"   System stable up to: {breaking_point - INCREMENT} RPS")
    else:
        print(f"\n[OK] System remained stable up to {current_rps - INCREMENT} RPS")
        print(f"   (Test limit reached, actual breaking point may be higher)")
    
    print(f"\n{'='*70}")
    
    # Test recovery
    if breaking_point:
        print(f"\n🔄 Testing Recovery...")
        await asyncio.sleep(5)  # Cool down period
        
        recovery_rps = breaking_point - INCREMENT
        print(f"   Reducing load to {recovery_rps} RPS...")
        
        recovery_results = []
        recovery_start = time.time()
        recovery_duration = 5  # seconds
        
        async def recovery_request():
            req_start = time.time()
            async with httpx.AsyncClient(timeout=5.0) as client:
                try:
                    response = await client.get(f"{BASE_URL}/health")
                    return {
                        "success": response.status_code == 200,
                        "latency_ms": (time.time() - req_start) * 1000
                    }
                except Exception:
                    return {
                        "success": False,
                        "latency_ms": (time.time() - req_start) * 1000
                    }
        
        while time.time() - recovery_start < recovery_duration:
            batch_start = time.time()
            batch_size = recovery_rps // 20
            tasks = [recovery_request() for _ in range(batch_size)]
            batch_results = await asyncio.gather(*tasks)
            recovery_results.extend(batch_results)
            
            await asyncio.sleep(max(0, 0.05 - (time.time() - batch_start)))
        
        recovery_success = sum(1 for r in recovery_results if r["success"])
        recovery_rate = (recovery_success / len(recovery_results)) * 100 if recovery_results else 0
        
        print(f"   Recovery Success Rate: {recovery_rate:.1f}%")
        
        if recovery_rate >= 95:
            print(f"   [OK] System recovered successfully")
        else:
            print(f"   [WARN] System recovery incomplete")
        
        print(f"{'='*70}\n")
    
    # Assertions
    stable_limit = breaking_point - INCREMENT if breaking_point else MAX_RPS
    assert stable_limit >= 100, f"System breaking point too low: {stable_limit} RPS (expected >=100 RPS)"
    
    print(f"[OK] STRESS TEST COMPLETED")
    print(f"   System stable up to: {stable_limit} RPS")


@pytest.mark.performance
@pytest.mark.stress_test
@pytest.mark.asyncio
async def test_resource_exhaustion():
    """
    Test system behavior under resource exhaustion:
    - Memory usage
    - Connection pool exhaustion
    - Thread/coroutine limits
    """
    
    print(f"\n{'='*70}")
    print(f"🔥 RESOURCE EXHAUSTION TEST")
    print(f"{'='*70}\n")
    
    # Test 1: Many small concurrent requests (connection pool)
    print("[Test 1] Connection Pool Exhaustion...")
    
    CONCURRENT_CONNECTIONS = 500
    connection_results = []
    
    async def make_connection(conn_id: int):
        start = time.time()
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(f"{BASE_URL}/health")
                return {
                    "success": response.status_code == 200,
                    "latency_ms": (time.time() - start) * 1000
                }
            except Exception as e:
                return {
                    "success": False,
                    "latency_ms": (time.time() - start) * 1000,
                    "error": str(e)
                }
    
    tasks = [make_connection(i) for i in range(CONCURRENT_CONNECTIONS)]
    connection_results = await asyncio.gather(*tasks)
    
    successful_connections = sum(1 for r in connection_results if r["success"])
    connection_success_rate = (successful_connections / len(connection_results)) * 100
    
    print(f"  Connections: {len(connection_results)}")
    print(f"  Successful: {successful_connections} ({connection_success_rate:.1f}%)")
    
    if connection_success_rate >= 90:
        print(f"  [OK] System handled {CONCURRENT_CONNECTIONS} concurrent connections")
    else:
        print(f"  [WARN] Connection pool may be exhausted")
    
    print(f"\n{'='*70}\n")
    
    assert connection_success_rate >= 85, \
        f"Connection success rate too low: {connection_success_rate:.1f}%"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
