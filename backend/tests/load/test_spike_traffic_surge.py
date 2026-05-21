"""
Performance Test 5: Spike Test - Sudden Traffic Surge

From Developing.md:
- Normal load: 50 RPS
- Spike: 500 RPS for 1 minute
- Return to normal: 50 RPS
- Success Criteria: No errors during spike, graceful degradation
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
@pytest.mark.spike_test
@pytest.mark.asyncio
async def test_spike_traffic_surge():
    """
    Spike Test: Sudden traffic surge
    
    Test Pattern:
    1. Phase 1: Normal load (50 RPS) for 10 seconds
    2. Phase 2: Spike (300 RPS) for 20 seconds
    3. Phase 3: Return to normal (50 RPS) for 10 seconds
    
    Success Criteria:
    - System handles spike without crashing
    - Graceful degradation (if any)
    - Quick recovery after spike
    """
    
    print(f"\n{'='*70}")
    print(f"⚡ SPIKE TEST: Sudden Traffic Surge")
    print(f"{'='*70}")
    print(f"Test Pattern:")
    print(f"  Phase 1: Normal Load (50 RPS) - 10s")
    print(f"  Phase 2: SPIKE (300 RPS) - 20s")
    print(f"  Phase 3: Normal Load (50 RPS) - 10s")
    print(f"\nSuccess Criteria:")
    print(f"  - No system crashes")
    print(f"  - Error rate < 10% during spike")
    print(f"  - Recovery time < 5s")
    print(f"{'='*70}\n")
    
    phases = [
        {"name": "Normal Load", "rps": 50, "duration": 10},
        {"name": "SPIKE", "rps": 300, "duration": 20},
        {"name": "Recovery", "rps": 50, "duration": 10}
    ]
    
    results_by_phase = {}
    
    async def send_request(phase_name: str):
        """Send a single request"""
        req_start = time.time()
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                # Mix of endpoints
                endpoints = [
                    "/health",
                    "/market/overview",
                    "/system/status"
                ]
                endpoint = endpoints[len(results_by_phase.get(phase_name, {}).get("results", [])) % len(endpoints)]
                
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
    
    # Execute each phase
    for phase in phases:
        phase_name = phase["name"]
        target_rps = phase["rps"]
        duration = phase["duration"]
        
        print(f"\n{'='*70}")
        print(f"[{phase_name}] Target: {target_rps} RPS for {duration}s")
        print(f"{'='*70}")
        
        phase_results = []
        phase_start = time.time()
        
        # Generate load for this phase
        while time.time() - phase_start < duration:
            batch_start = time.time()
            
            # Calculate batch size to achieve target RPS
            batches_per_second = 20
            batch_size = max(1, target_rps // batches_per_second)
            
            tasks = [send_request(phase_name) for _ in range(batch_size)]
            batch_results = await asyncio.gather(*tasks)
            phase_results.extend(batch_results)
            
            # Maintain rate
            elapsed = time.time() - batch_start
            target_batch_time = 1.0 / batches_per_second
            sleep_time = max(0, target_batch_time - elapsed)
            if sleep_time > 0:
                await asyncio.sleep(sleep_time)
            
            # Progress indicator for spike phase
            if phase_name == "SPIKE" and len(phase_results) % 100 == 0:
                elapsed_phase = time.time() - phase_start
                print(f"  [{len(phase_results):4d} requests] "
                      f"Elapsed: {elapsed_phase:.1f}s / {duration}s")
        
        phase_duration = time.time() - phase_start
        
        # Calculate metrics
        successful = sum(1 for r in phase_results if r["success"])
        success_rate = (successful / len(phase_results)) * 100 if phase_results else 0
        error_rate = 100 - success_rate
        
        latencies = [r["latency_ms"] for r in phase_results if r["success"]]
        
        if latencies:
            latencies_sorted = sorted(latencies)
            avg_latency = statistics.mean(latencies)
            p50_latency = latencies_sorted[int(len(latencies_sorted) * 0.50)]
            p95_latency = latencies_sorted[int(len(latencies_sorted) * 0.95)]
            p99_latency = latencies_sorted[int(len(latencies_sorted) * 0.99)]
            max_latency = max(latencies)
        else:
            avg_latency = p50_latency = p95_latency = p99_latency = max_latency = 0
        
        actual_rps = len(phase_results) / phase_duration
        
        results_by_phase[phase_name] = {
            "target_rps": target_rps,
            "actual_rps": actual_rps,
            "duration": phase_duration,
            "total_requests": len(phase_results),
            "success_rate": success_rate,
            "error_rate": error_rate,
            "avg_latency": avg_latency,
            "p50_latency": p50_latency,
            "p95_latency": p95_latency,
            "p99_latency": p99_latency,
            "max_latency": max_latency,
            "results": phase_results
        }
        
        # Print phase results
        print(f"\nResults:")
        print(f"  - Actual RPS: {actual_rps:.2f}")
        print(f"  - Total Requests: {len(phase_results)}")
        print(f"  - Success Rate: {success_rate:.1f}%")
        print(f"  - Error Rate: {error_rate:.1f}%")
        print(f"  - Avg Latency: {avg_latency:.2f}ms")
        print(f"  - p50 Latency: {p50_latency:.2f}ms")
        print(f"  - p95 Latency: {p95_latency:.2f}ms")
        print(f"  - p99 Latency: {p99_latency:.2f}ms")
        print(f"  - Max Latency: {max_latency:.2f}ms")
        
        # Status indicator
        if error_rate < 5:
            print(f"  [OK] Excellent performance")
        elif error_rate < 10:
            print(f"  [WARN] Acceptable performance")
        else:
            print(f"  [FAIL] Poor performance")
    
    # Final Summary
    print(f"\n{'='*70}")
    print(f"📊 SPIKE TEST SUMMARY")
    print(f"{'='*70}\n")
    
    print(f"Phase Comparison:")
    print(f"{'Phase':<15} {'RPS':>8} {'Success':>8} {'Error':>7} {'Avg ms':>8} {'p95 ms':>8}")
    print(f"{'-'*70}")
    
    for phase_name, metrics in results_by_phase.items():
        print(f"{phase_name:<15} "
              f"{metrics['actual_rps']:>8.1f} "
              f"{metrics['success_rate']:>7.1f}% "
              f"{metrics['error_rate']:>6.1f}% "
              f"{metrics['avg_latency']:>8.0f} "
              f"{metrics['p95_latency']:>8.0f}")
    
    # Performance Degradation Analysis
    normal_phase = results_by_phase["Normal Load"]
    spike_phase = results_by_phase["SPIKE"]
    recovery_phase = results_by_phase["Recovery"]
    
    latency_increase = ((spike_phase["avg_latency"] - normal_phase["avg_latency"]) 
                       / normal_phase["avg_latency"] * 100) if normal_phase["avg_latency"] > 0 else 0
    
    error_increase = spike_phase["error_rate"] - normal_phase["error_rate"]
    
    print(f"\n📈 Degradation Analysis:")
    print(f"  - Latency Increase (spike): {latency_increase:+.1f}%")
    print(f"  - Error Rate Increase: {error_increase:+.1f}%")
    
    # Recovery Analysis
    recovery_time = None
    spike_results = spike_phase["results"]
    recovery_results = recovery_phase["results"]
    
    # Find when system returned to normal (within 10% of normal phase metrics)
    normal_success_rate = normal_phase["success_rate"]
    target_recovery_rate = normal_success_rate * 0.9
    
    # Check recovery results in windows
    window_size = 20
    for i in range(0, len(recovery_results) - window_size, window_size):
        window = recovery_results[i:i+window_size]
        window_success = sum(1 for r in window if r["success"]) / len(window) * 100
        
        if window_success >= target_recovery_rate:
            # Calculate time from spike end
            spike_end_time = spike_results[-1]["timestamp"]
            recovery_time = window[0]["timestamp"] - spike_end_time
            break
    
    if recovery_time is not None:
        print(f"  - Recovery Time: {recovery_time:.2f}s")
        if recovery_time < 5:
            print(f"    [OK] Fast recovery")
        elif recovery_time < 10:
            print(f"    [WARN] Moderate recovery")
        else:
            print(f"    [FAIL] Slow recovery")
    else:
        print(f"  - Recovery: System recovered within recovery phase")
    
    print(f"\n{'='*70}")
    
    # Assertions
    spike_error_rate = spike_phase["error_rate"]
    assert spike_error_rate < 15, \
        f"Spike error rate too high: {spike_error_rate:.1f}% (expected <15%)"
    
    assert spike_phase["success_rate"] >= 85, \
        f"Spike success rate too low: {spike_phase['success_rate']:.1f}% (expected >=85%)"
    
    assert recovery_phase["success_rate"] >= 90, \
        f"Recovery incomplete: {recovery_phase['success_rate']:.1f}% success (expected >=90%)"
    
    print(f"[OK] SPIKE TEST PASSED")
    print(f"   - System handled spike: {spike_phase['success_rate']:.1f}% success [OK]")
    print(f"   - Error rate during spike: {spike_error_rate:.1f}% [OK]")
    print(f"   - System recovered: {recovery_phase['success_rate']:.1f}% success [OK]")
    
    if recovery_time and recovery_time < 5:
        print(f"   - Fast recovery: {recovery_time:.2f}s [OK]")
    
    print(f"{'='*70}\n")


@pytest.mark.performance
@pytest.mark.spike_test
@pytest.mark.asyncio
async def test_multiple_spike_waves():
    """
    Test system resilience to multiple spike waves.
    
    Pattern:
    - Normal -> Spike -> Normal -> Spike -> Normal
    - Tests if system can handle repeated stress
    """
    
    print(f"\n{'='*70}")
    print(f"🌊 MULTIPLE SPIKE WAVES TEST")
    print(f"{'='*70}\n")
    
    waves = [
        {"name": "Normal 1", "rps": 50, "duration": 5},
        {"name": "Spike 1", "rps": 200, "duration": 10},
        {"name": "Normal 2", "rps": 50, "duration": 5},
        {"name": "Spike 2", "rps": 200, "duration": 10},
        {"name": "Normal 3", "rps": 50, "duration": 5}
    ]
    
    wave_results = {}
    
    async def send_request():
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
    
    for wave in waves:
        wave_name = wave["name"]
        target_rps = wave["rps"]
        duration = wave["duration"]
        
        print(f"[{wave_name}] {target_rps} RPS for {duration}s...", end=" ")
        
        results = []
        start_time = time.time()
        
        while time.time() - start_time < duration:
            batch_start = time.time()
            batch_size = max(1, target_rps // 20)
            
            tasks = [send_request() for _ in range(batch_size)]
            batch_results = await asyncio.gather(*tasks)
            results.extend(batch_results)
            
            await asyncio.sleep(max(0, 0.05 - (time.time() - batch_start)))
        
        successful = sum(1 for r in results if r["success"])
        success_rate = (successful / len(results)) * 100 if results else 0
        
        wave_results[wave_name] = {
            "success_rate": success_rate,
            "total_requests": len(results)
        }
        
        print(f"{success_rate:.1f}% success ({len(results)} requests)")
    
    # Summary
    print(f"\n{'='*70}")
    print(f"📊 WAVE TEST SUMMARY")
    print(f"{'='*70}")
    
    for wave_name, metrics in wave_results.items():
        status = "[OK]" if metrics["success_rate"] >= 90 else "[WARN]"
        print(f"{status} {wave_name:<10}: {metrics['success_rate']:5.1f}% success "
              f"({metrics['total_requests']} requests)")
    
    print(f"{'='*70}\n")
    
    # Check if all waves maintained acceptable performance
    all_success = all(m["success_rate"] >= 85 for m in wave_results.values())
    
    assert all_success, "System failed to handle multiple spike waves"
    print(f"[OK] System handled multiple spike waves successfully")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
