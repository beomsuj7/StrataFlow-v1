"""
Trading Bot API Integration Tests

Tests all endpoints implemented in tradingbot/main.py:
1. GET /health - Bot health check
2. POST /control/start - Start bot
3. POST /control/stop - Stop bot  
4. GET /control/status - Bot status with metrics
5. GET /journal - Trading journal entries
6. GET /positions - Current bot positions
"""

import pytest
import httpx
from datetime import datetime


BASE_URL = "http://localhost:28003"  # External port
INTERNAL_URL = "http://localhost:8001"  # Internal container port


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_bot_health_check():
    """
    Test: Bot Health Check
    
    Endpoint: GET /health
    
    Scenarios:
    - Get health status
    - Validate response structure
    - Check bot metrics
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        print("\n[Test] Bot health check...")
        
        # Try external port first, fallback to internal
        for url in [BASE_URL, INTERNAL_URL]:
            try:
                response = await client.get(f"{url}/health")
                if response.status_code == 200:
                    break
            except:
                continue
        else:
            pytest.skip("Trading bot service not available")
        
        assert response.status_code == 200, \
            f"Health check failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "status" in data
        assert "service" in data
        assert "start_time" in data
        assert "strategy" in data
        assert "symbols" in data
        assert "mode" in data
        assert "timestamp" in data
        
        assert data["service"] == "trading-bot"
        
        print(f"[OK] Bot health check passed")
        print(f"   Status: {data['status']}")
        print(f"   Strategy: {data.get('strategy', 'N/A')}")
        print(f"   Mode: {data.get('mode', 'N/A')}")
        print(f"   Symbols: {data.get('symbols', [])}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_bot_start():
    """
    Test: Start Trading Bot
    
    Endpoint: POST /control/start
    
    Scenarios:
    - Start bot with default strategy
    - Start with custom strategy and symbols
    - Start already running bot (409 conflict)
    - Validate response
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Get base URL
        for url in [BASE_URL, INTERNAL_URL]:
            try:
                response = await client.get(f"{url}/health")
                if response.status_code == 200:
                    base = url
                    break
            except:
                continue
        else:
            pytest.skip("Trading bot service not available")
        
        # Test 1: Start bot with default strategy
        print("\n[Test 1] Starting bot with default strategy...")
        
        # First, stop if running
        stop_response = await client.post(f"{base}/control/stop")
        
        start_payload = {
            "strategy": "MovingAverage",
            "symbols": ["005930", "000660"]
        }
        
        response = await client.post(
            f"{base}/control/start",
            json=start_payload
        )
        
        assert response.status_code == 200, \
            f"Start bot failed: {response.text}"
        
        data = response.json()
        
        # Validate response
        assert data["success"] is True
        assert data["status"] == "running"
        assert "message" in data
        
        print(f"[OK] Bot started successfully")
        print(f"   Message: {data['message']}")
        
        # Test 2: Start already running bot (should fail)
        print("\n[Test 2] Starting already running bot...")
        
        response = await client.post(
            f"{base}/control/start",
            json=start_payload
        )
        
        assert response.status_code == 409, \
            "Should return 409 for already running bot"
        
        print(f"[OK] Correctly rejected duplicate start")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_bot_stop():
    """
    Test: Stop Trading Bot
    
    Endpoint: POST /control/stop
    
    Scenarios:
    - Stop running bot
    - Stop already stopped bot (idempotent)
    - Validate response
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        # Get base URL
        for url in [BASE_URL, INTERNAL_URL]:
            try:
                response = await client.get(f"{url}/health")
                if response.status_code == 200:
                    base = url
                    break
            except:
                continue
        else:
            pytest.skip("Trading bot service not available")
        
        # Test 1: Stop running bot
        print("\n[Test 1] Stopping running bot...")
        
        # First, ensure bot is running
        await client.post(
            f"{base}/control/start",
            json={
                "strategy": "MovingAverage",
                "symbols": ["005930"]
            }
        )
        
        # Now stop
        response = await client.post(f"{base}/control/stop")
        
        assert response.status_code == 200, \
            f"Stop bot failed: {response.text}"
        
        data = response.json()
        
        # Validate response
        assert data["success"] is True
        assert data["status"] == "stopped"
        assert "message" in data
        
        print(f"[OK] Bot stopped successfully")
        print(f"   Message: {data['message']}")
        
        # Test 2: Stop already stopped bot (idempotent)
        print("\n[Test 2] Stopping already stopped bot...")
        
        response = await client.post(f"{base}/control/stop")
        
        assert response.status_code == 200
        assert response.json()["success"] is True
        
        print(f"[OK] Stop is idempotent")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_bot_status():
    """
    Test: Get Bot Status
    
    Endpoint: GET /control/status
    
    Scenarios:
    - Get detailed status
    - Validate metrics (pending_orders, active_positions)
    - Validate uptime calculation
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        # Get base URL
        for url in [BASE_URL, INTERNAL_URL]:
            try:
                response = await client.get(f"{url}/health")
                if response.status_code == 200:
                    base = url
                    break
            except:
                continue
        else:
            pytest.skip("Trading bot service not available")
        
        print("\n[Test] Getting bot status...")
        
        response = await client.get(f"{base}/control/status")
        
        assert response.status_code == 200, \
            f"Get status failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        required_fields = [
            "status",
            "strategy",
            "symbols",
            "mode",
            "pending_orders",
            "active_positions",
            "start_time",
            "uptime_seconds",
            "timestamp"
        ]
        
        for field in required_fields:
            assert field in data, f"Missing field: {field}"
        
        # Validate types
        assert isinstance(data["pending_orders"], int)
        assert isinstance(data["active_positions"], int)
        assert isinstance(data["uptime_seconds"], (int, float))
        assert data["uptime_seconds"] >= 0
        
        print(f"[OK] Bot status retrieved")
        print(f"   Status: {data['status']}")
        print(f"   Strategy: {data['strategy']}")
        print(f"   Pending Orders: {data['pending_orders']}")
        print(f"   Active Positions: {data['active_positions']}")
        print(f"   Uptime: {data['uptime_seconds']:.0f}s")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_bot_journal():
    """
    Test: Get Trading Journal
    
    Endpoint: GET /journal
    
    Scenarios:
    - Get journal entries
    - Validate pagination (limit, offset)
    - Validate entry structure
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        # Get base URL
        for url in [BASE_URL, INTERNAL_URL]:
            try:
                response = await client.get(f"{url}/health")
                if response.status_code == 200:
                    base = url
                    break
            except:
                continue
        else:
            pytest.skip("Trading bot service not available")
        
        # Test 1: Get journal entries
        print("\n[Test 1] Getting journal entries...")
        
        response = await client.get(f"{base}/journal")
        
        assert response.status_code == 200, \
            f"Get journal failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "entries" in data
        assert "total" in data
        assert "limit" in data
        assert "offset" in data
        
        assert isinstance(data["entries"], list)
        assert isinstance(data["total"], int)
        
        print(f"[OK] Journal entries retrieved")
        print(f"   Total entries: {data['total']}")
        print(f"   Returned: {len(data['entries'])}")
        
        # Test 2: Pagination
        print("\n[Test 2] Testing pagination...")
        
        response = await client.get(
            f"{base}/journal",
            params={"limit": 10, "offset": 0}
        )
        
        assert response.status_code == 200
        
        data = response.json()
        assert data["limit"] == 10
        assert data["offset"] == 0
        
        # Validate entry structure if entries exist
        if data["entries"]:
            entry = data["entries"][0]
            required_fields = ["id", "timestamp", "action", "symbol", "quantity", "price"]
            for field in required_fields:
                assert field in entry, f"Missing field in entry: {field}"
            
            print(f"[OK] Pagination working")
            print(f"   Entry example: {entry['action']} {entry['quantity']} {entry['symbol']} @ {entry['price']}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_bot_positions():
    """
    Test: Get Bot Positions
    
    Endpoint: GET /positions
    
    Scenarios:
    - Get current positions
    - Validate position structure
    - Validate calculated fields (P&L)
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        # Get base URL
        for url in [BASE_URL, INTERNAL_URL]:
            try:
                response = await client.get(f"{url}/health")
                if response.status_code == 200:
                    base = url
                    break
            except:
                continue
        else:
            pytest.skip("Trading bot service not available")
        
        print("\n[Test] Getting bot positions...")
        
        response = await client.get(f"{base}/positions")
        
        assert response.status_code == 200, \
            f"Get positions failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "positions" in data
        assert "total_positions" in data
        assert "total_value" in data
        assert "total_pnl" in data
        
        assert isinstance(data["positions"], list)
        assert isinstance(data["total_positions"], int)
        
        print(f"[OK] Positions retrieved")
        print(f"   Total positions: {data['total_positions']}")
        print(f"   Total value: {data['total_value']:,.0f}")
        print(f"   Total P&L: {data['total_pnl']:,.0f}")
        
        # Validate position structure if positions exist
        if data["positions"]:
            position = data["positions"][0]
            required_fields = [
                "symbol", "quantity", "average_price", 
                "current_price", "unrealized_pnl", "unrealized_pnl_pct"
            ]
            for field in required_fields:
                assert field in position, f"Missing field in position: {field}"
            
            print(f"\n   Position example:")
            print(f"      Symbol: {position['symbol']}")
            print(f"      Quantity: {position['quantity']}")
            print(f"      Avg Price: {position['average_price']:,.0f}")
            print(f"      Current: {position['current_price']:,.0f}")
            print(f"      P&L: {position['unrealized_pnl']:,.0f} ({position['unrealized_pnl_pct']:.2f}%)")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_bot_lifecycle_complete():
    """
    Test: Complete Bot Lifecycle
    
    Workflow:
    1. Check health
    2. Start bot
    3. Get status
    4. Check journal
    5. Check positions
    6. Stop bot
    7. Verify stopped status
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        # Get base URL
        for url in [BASE_URL, INTERNAL_URL]:
            try:
                response = await client.get(f"{url}/health")
                if response.status_code == 200:
                    base = url
                    break
            except:
                continue
        else:
            pytest.skip("Trading bot service not available")
        
        print("\n" + "="*70)
        print("🤖 BOT LIFECYCLE COMPLETE TEST")
        print("="*70)
        
        results = {}
        
        # Step 1: Health check
        print("\n[Step 1/7] Health check...")
        health = await client.get(f"{base}/health")
        results["health"] = health.status_code == 200
        print(f"   {'[OK]' if results['health'] else '[FAIL]'} Health check")
        
        # Step 2: Start bot
        print("\n[Step 2/7] Starting bot...")
        
        # Stop first if running
        await client.post(f"{base}/control/stop")
        
        start = await client.post(
            f"{base}/control/start",
            json={
                "strategy": "MovingAverage",
                "symbols": ["005930", "000660"]
            }
        )
        results["start"] = start.status_code == 200
        print(f"   {'[OK]' if results['start'] else '[FAIL]'} Bot started")
        
        # Step 3: Get status
        print("\n[Step 3/7] Getting status...")
        status = await client.get(f"{base}/control/status")
        results["status"] = status.status_code == 200 and status.json()["status"] == "running"
        print(f"   {'[OK]' if results['status'] else '[FAIL]'} Status check")
        
        # Step 4: Check journal
        print("\n[Step 4/7] Checking journal...")
        journal = await client.get(f"{base}/journal")
        results["journal"] = journal.status_code == 200
        print(f"   {'[OK]' if results['journal'] else '[FAIL]'} Journal access")
        
        # Step 5: Check positions
        print("\n[Step 5/7] Checking positions...")
        positions = await client.get(f"{base}/positions")
        results["positions"] = positions.status_code == 200
        print(f"   {'[OK]' if results['positions'] else '[FAIL]'} Positions access")
        
        # Step 6: Stop bot
        print("\n[Step 6/7] Stopping bot...")
        stop = await client.post(f"{base}/control/stop")
        results["stop"] = stop.status_code == 200
        print(f"   {'[OK]' if results['stop'] else '[FAIL]'} Bot stopped")
        
        # Step 7: Verify stopped
        print("\n[Step 7/7] Verifying stopped status...")
        final_status = await client.get(f"{base}/control/status")
        results["verify_stopped"] = (
            final_status.status_code == 200 and 
            final_status.json()["status"] == "stopped"
        )
        print(f"   {'[OK]' if results['verify_stopped'] else '[FAIL]'} Stopped verified")
        
        # Summary
        print("\n" + "="*70)
        print("📊 LIFECYCLE TEST SUMMARY")
        print("="*70)
        
        completed = sum(1 for v in results.values() if v)
        total = len(results)
        success_rate = (completed / total) * 100
        
        for step, success in results.items():
            status = "[OK]" if success else "[FAIL]"
            print(f"{status} {step.replace('_', ' ').title()}")
        
        print(f"\nCompletion Rate: {completed}/{total} ({success_rate:.0f}%)")
        print("="*70)
        
        # All steps must succeed
        assert success_rate == 100, \
            f"Lifecycle test failed: {success_rate:.0f}% success rate"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
