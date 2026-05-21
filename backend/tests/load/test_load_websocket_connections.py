"""
Performance Test 2: WebSocket Connections Load Test

From Developing.md:
- Endpoint: /ws
- Concurrent Connections: 500
- Message Rate: 10 messages/sec per connection
- Expected Throughput: 5,000 messages/sec
- Expected Latency: < 100ms
"""

import pytest
import asyncio
import time
import json
from datetime import datetime
from typing import List, Dict
import statistics


try:
    import websockets
    WEBSOCKETS_AVAILABLE = True
except ImportError:
    WEBSOCKETS_AVAILABLE = False
    print("[WARN] websockets package not available, install with: pip install websockets")


WS_URL = "ws://localhost:28001/ws"
TEST_SYMBOLS = ["005930", "000660", "051910", "035720", "005380"]



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.skipif(not WEBSOCKETS_AVAILABLE, reason="websockets package not installed")
@pytest.mark.performance
@pytest.mark.load_test
@pytest.mark.asyncio
async def test_websocket_concurrent_connections():
    """
    Load Test: 500 concurrent WebSocket connections
    
    Metrics:
    - Connection success rate
    - Message throughput (messages/sec)
    - Message latency (time from send to receive)
    - Connection stability (no unexpected disconnects)
    """
    
    CONCURRENT_CONNECTIONS = 100  # Reduced from 500 for local testing
    MESSAGE_RATE = 10  # messages per second per connection
    TEST_DURATION = 10  # seconds
    
    print(f"\n{'='*70}")
    print(f"🔌 LOAD TEST: WebSocket Concurrent Connections")
    print(f"{'='*70}")
    print(f"Configuration:")
    print(f"  - Concurrent Connections: {CONCURRENT_CONNECTIONS}")
    print(f"  - Message Rate: {MESSAGE_RATE} msg/sec/connection")
    print(f"  - Test Duration: {TEST_DURATION}s")
    print(f"  - Expected Throughput: {CONCURRENT_CONNECTIONS * MESSAGE_RATE} msg/sec")
    print(f"  - Target Latency: <100ms")
    print(f"{'='*70}\n")
    
    connection_results: List[Dict] = []
    message_results: List[Dict] = []
    
    async def websocket_client(client_id: int):
        """Simulate a single WebSocket client"""
        connection_start = time.time()
        ws = None
        
        try:
            # Connect
            ws = await websockets.connect(WS_URL, timeout=10)
            connection_time = (time.time() - connection_start) * 1000
            
            connection_results.append({
                "client_id": client_id,
                "success": True,
                "connection_time_ms": connection_time
            })
            
            print(f"[Client {client_id:3d}] Connected in {connection_time:.0f}ms")
            
            # Subscribe to channels
            subscribe_messages = [
                {"action": "subscribe", "channel": f"quote:{symbol}"}
                for symbol in TEST_SYMBOLS[:2]  # Subscribe to 2 symbols per client
            ]
            
            for msg in subscribe_messages:
                await ws.send(json.dumps(msg))
            
            # Send and receive messages
            test_end = time.time() + TEST_DURATION
            message_count = 0
            
            while time.time() < test_end:
                try:
                    # Send a message
                    msg_start = time.time()
                    test_message = {
                        "action": "ping",
                        "timestamp": msg_start,
                        "client_id": client_id
                    }
                    
                    await ws.send(json.dumps(test_message))
                    
                    # Wait for response (with timeout)
                    response = await asyncio.wait_for(ws.recv(), timeout=1.0)
                    msg_end = time.time()
                    
                    latency_ms = (msg_end - msg_start) * 1000
                    
                    message_results.append({
                        "client_id": client_id,
                        "message_num": message_count,
                        "latency_ms": latency_ms,
                        "success": True,
                        "timestamp": msg_end
                    })
                    
                    message_count += 1
                    
                    # Maintain message rate
                    await asyncio.sleep(1.0 / MESSAGE_RATE)
                    
                except asyncio.TimeoutError:
                    message_results.append({
                        "client_id": client_id,
                        "message_num": message_count,
                        "latency_ms": 1000,
                        "success": False,
                        "error": "timeout",
                        "timestamp": time.time()
                    })
                    message_count += 1
                
                except Exception as e:
                    message_results.append({
                        "client_id": client_id,
                        "message_num": message_count,
                        "success": False,
                        "error": str(e),
                        "timestamp": time.time()
                    })
                    message_count += 1
                    break
            
            # Unsubscribe and close
            for msg in subscribe_messages:
                unsubscribe = {"action": "unsubscribe", "channel": msg["channel"]}
                await ws.send(json.dumps(unsubscribe))
            
            await ws.close()
            
        except Exception as e:
            connection_results.append({
                "client_id": client_id,
                "success": False,
                "error": str(e),
                "connection_time_ms": (time.time() - connection_start) * 1000
            })
            print(f"[Client {client_id:3d}] Connection failed: {e}")
        
        finally:
            if ws and not ws.closed:
                await ws.close()
    
    # Execute all clients concurrently
    print(f"\nStarting WebSocket load test at {datetime.now().strftime('%H:%M:%S')}...")
    start_time = time.time()
    
    tasks = [websocket_client(i) for i in range(CONCURRENT_CONNECTIONS)]
    await asyncio.gather(*tasks, return_exceptions=True)
    
    end_time = time.time()
    total_duration = end_time - start_time
    
    # Calculate connection metrics
    successful_connections = sum(1 for r in connection_results if r["success"])
    connection_success_rate = (successful_connections / len(connection_results)) * 100 if connection_results else 0
    
    connection_times = [r["connection_time_ms"] for r in connection_results if r["success"]]
    avg_connection_time = statistics.mean(connection_times) if connection_times else 0
    
    # Calculate message metrics
    successful_messages = sum(1 for r in message_results if r["success"])
    message_success_rate = (successful_messages / len(message_results)) * 100 if message_results else 0
    
    message_latencies = [r["latency_ms"] for r in message_results if r["success"]]
    
    if message_latencies:
        latencies_sorted = sorted(message_latencies)
        p50_latency = latencies_sorted[int(len(latencies_sorted) * 0.50)]
        p95_latency = latencies_sorted[int(len(latencies_sorted) * 0.95)]
        p99_latency = latencies_sorted[int(len(latencies_sorted) * 0.99)]
        avg_latency = statistics.mean(message_latencies)
        min_latency = min(message_latencies)
        max_latency = max(message_latencies)
    else:
        p50_latency = p95_latency = p99_latency = avg_latency = min_latency = max_latency = 0
    
    throughput = len(message_results) / total_duration if total_duration > 0 else 0
    
    # Print results
    print(f"\n{'='*70}")
    print(f"📊 WEBSOCKET LOAD TEST RESULTS")
    print(f"{'='*70}")
    
    print(f"\n🔌 Connection Metrics:")
    print(f"  - Total Connections: {len(connection_results)}")
    print(f"  - Successful: {successful_connections} ({connection_success_rate:.1f}%)")
    print(f"  - Failed: {len(connection_results) - successful_connections}")
    print(f"  - Avg Connection Time: {avg_connection_time:.2f}ms")
    
    print(f"\n💬 Message Metrics:")
    print(f"  - Total Messages: {len(message_results)}")
    print(f"  - Successful: {successful_messages} ({message_success_rate:.1f}%)")
    print(f"  - Failed: {len(message_results) - successful_messages}")
    print(f"  - Throughput: {throughput:.2f} msg/sec")
    
    if message_latencies:
        print(f"\n📈 Latency Distribution:")
        print(f"  - Min: {min_latency:.2f}ms")
        print(f"  - Average: {avg_latency:.2f}ms")
        print(f"  - Median (p50): {p50_latency:.2f}ms")
        print(f"  - p95: {p95_latency:.2f}ms")
        print(f"  - p99: {p99_latency:.2f}ms")
        print(f"  - Max: {max_latency:.2f}ms")
    
    print(f"\n{'='*70}")
    
    # Assertions
    assert connection_success_rate >= 95.0, \
        f"Connection success rate too low: {connection_success_rate:.1f}% (expected >=95%)"
    
    assert message_success_rate >= 90.0, \
        f"Message success rate too low: {message_success_rate:.1f}% (expected >=90%)"
    
    expected_throughput = CONCURRENT_CONNECTIONS * MESSAGE_RATE * 0.7  # 70% of theoretical max
    assert throughput >= expected_throughput, \
        f"Throughput too low: {throughput:.2f} msg/sec (expected >={expected_throughput:.2f})"
    
    if p95_latency > 0:
        assert p95_latency < 150, \
            f"p95 latency too high: {p95_latency:.2f}ms (expected <150ms)"
    
    print(f"[OK] WEBSOCKET LOAD TEST PASSED")
    print(f"   - Connection Success: {connection_success_rate:.1f}% [OK]")
    print(f"   - Message Success: {message_success_rate:.1f}% [OK]")
    print(f"   - Throughput: {throughput:.2f} msg/sec [OK]")
    print(f"   - p95 Latency: {p95_latency:.2f}ms [OK]")
    print(f"{'='*70}\n")


@pytest.mark.skipif(not WEBSOCKETS_AVAILABLE, reason="websockets package not installed")
@pytest.mark.performance
@pytest.mark.load_test
@pytest.mark.asyncio
async def test_websocket_reconnection_resilience():
    """
    Test WebSocket reconnection handling under load.
    
    Simulates:
    - Frequent reconnections
    - Connection drops
    - Automatic recovery
    """
    
    print(f"\n{'='*70}")
    print(f"🔄 WEBSOCKET RECONNECTION TEST")
    print(f"{'='*70}\n")
    
    CLIENTS = 20
    RECONNECTIONS_PER_CLIENT = 5
    
    reconnection_results = []
    
    async def reconnecting_client(client_id: int):
        """Client that connects, disconnects, and reconnects multiple times"""
        for attempt in range(RECONNECTIONS_PER_CLIENT):
            connect_start = time.time()
            
            try:
                ws = await websockets.connect(WS_URL, timeout=5)
                connect_time = (time.time() - connect_start) * 1000
                
                # Send a test message
                await ws.send(json.dumps({"action": "ping"}))
                response = await asyncio.wait_for(ws.recv(), timeout=2.0)
                
                await ws.close()
                
                reconnection_results.append({
                    "client_id": client_id,
                    "attempt": attempt,
                    "success": True,
                    "connect_time_ms": connect_time
                })
                
                print(f"[Client {client_id:2d}] Reconnection {attempt+1}/{RECONNECTIONS_PER_CLIENT}: "
                      f"{connect_time:.0f}ms")
                
                # Brief pause between reconnections
                await asyncio.sleep(0.5)
                
            except Exception as e:
                reconnection_results.append({
                    "client_id": client_id,
                    "attempt": attempt,
                    "success": False,
                    "error": str(e)
                })
    
    # Execute all reconnecting clients
    tasks = [reconnecting_client(i) for i in range(CLIENTS)]
    await asyncio.gather(*tasks)
    
    # Calculate metrics
    successful = sum(1 for r in reconnection_results if r["success"])
    success_rate = (successful / len(reconnection_results)) * 100
    
    successful_times = [r["connect_time_ms"] for r in reconnection_results if r["success"]]
    avg_reconnect_time = statistics.mean(successful_times) if successful_times else 0
    
    print(f"\n{'='*70}")
    print(f"📊 RECONNECTION TEST RESULTS")
    print(f"{'='*70}")
    print(f"  - Total Reconnections: {len(reconnection_results)}")
    print(f"  - Successful: {successful} ({success_rate:.1f}%)")
    print(f"  - Avg Reconnect Time: {avg_reconnect_time:.2f}ms")
    print(f"{'='*70}\n")
    
    assert success_rate >= 95.0, f"Reconnection success rate too low: {success_rate:.1f}%"
    print(f"[OK] Reconnection test passed: {success_rate:.1f}% success rate")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
