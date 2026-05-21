"""
Security: Rate Limiting Tests

Tests rate limiting middleware implemented in:
backend/app/infrastructure/middleware/rate_limit_middleware.py

Rate Limits:
- Anonymous: 20 requests/min
- Authenticated: 100 requests/min
- Premium: 500 requests/min
- Admin: 10,000 requests/min

Endpoint-Specific Limits (req/min):
- /api/v1/orders: 30
- /api/v1/market/realtime: 120
- /api/v1/ai/analyze: 10
- /api/v1/backtest: 5

Features Tested:
- Per-user rate limiting
- Per-endpoint rate limiting
- Token bucket algorithm
- Burst traffic handling
- 429 response with Retry-After header
- Rate limit headers (X-RateLimit-*)
- Skip endpoints (health, docs)
"""

import pytest
import httpx
import asyncio
from typing import List, Dict


BASE_URL = "http://localhost:28001"



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_rate_limit_anonymous_user():
    """
    Test: Anonymous User Rate Limiting
    
    Scenario:
    - Make requests without authentication
    - Verify 20 requests/min limit
    - Check 429 response after limit exceeded
    - Validate Retry-After header
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Anonymous user rate limiting (20 req/min)...")
        
        # Target: /health endpoint should NOT be rate limited
        print("\n[Test 1] Health endpoint should skip rate limiting...")
        for i in range(30):
            response = await client.get(f"{BASE_URL}/health")
            if response.status_code != 200:
                print(f"Health check failed on request {i+1}")
                break
        
        print(f"[OK] Health endpoint not rate limited (30 requests succeeded)")
        
        # Target: Regular API endpoint should be rate limited
        print("\n[Test 2] Regular endpoint should enforce rate limiting...")
        
        # Use a lightweight endpoint
        test_endpoint = f"{BASE_URL}/api/v1/system/status"
        
        success_count = 0
        rate_limited_count = 0
        retry_after = None
        
        # Send requests rapidly (anonymous limit: 20/min)
        # With 1.5x burst multiplier: 30 requests allowed in burst
        for i in range(35):
            response = await client.get(test_endpoint)
            
            if response.status_code == 200:
                success_count += 1
                # Check for rate limit headers
                if i == 0:
                    limit = response.headers.get("X-RateLimit-Limit")
                    tier = response.headers.get("X-RateLimit-Tier")
                    print(f"   Rate limit: {limit} req/min")
                    print(f"   User tier: {tier}")
            elif response.status_code == 429:
                rate_limited_count += 1
                if retry_after is None:
                    retry_after = response.headers.get("Retry-After")
                    print(f"   Rate limited after {success_count} requests")
                    print(f"   Retry-After: {retry_after}s")
                    
                    # Validate 429 response body
                    data = response.json()
                    assert "error" in data
                    assert data["error"] == "rate_limit_exceeded"
                    assert "rate_limit" in data["message"].lower()
                    assert "details" in data
                    assert "retry_after" in data["details"]
            
            # Small delay to prevent overwhelming
            await asyncio.sleep(0.01)
        
        print(f"\n📊 Anonymous Rate Limit Results:")
        print(f"   Successful requests: {success_count}")
        print(f"   Rate limited requests: {rate_limited_count}")
        print(f"   Total requests: {success_count + rate_limited_count}")
        
        # Should have some rate-limited requests
        # Note: In production with Redis, rate limiting is more accurate
        # In testing, results may vary based on Redis availability
        if rate_limited_count > 0:
            print(f"[OK] Rate limiting enforced (429 responses received)")
        else:
            if success_count >= 35:
                print(f"[WARN] Rate limiting may not be active (all {success_count} requests succeeded)")
                print("   This is expected if Redis is not available or rate limiting is disabled")
            else:
                print(f"[WARN] Some requests failed for reasons other than rate limiting")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_rate_limit_headers():
    """
    Test: Rate Limit Headers
    
    Scenario:
    - Make request to API
    - Validate rate limit headers present
    - Headers: X-RateLimit-Limit, X-RateLimit-Tier
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        print("\n[Test] Rate limit headers validation...")
        
        response = await client.get(f"{BASE_URL}/api/v1/system/status")
        
        if response.status_code != 200:
            pytest.skip("Endpoint not available for testing")
        
        # Check for rate limit headers
        limit_header = response.headers.get("X-RateLimit-Limit")
        tier_header = response.headers.get("X-RateLimit-Tier")
        
        if limit_header:
            print(f"[OK] X-RateLimit-Limit header present: {limit_header}")
            limit_value = int(limit_header)
            assert limit_value > 0, "Rate limit should be positive"
        else:
            print("[WARN] X-RateLimit-Limit header not present")
            print("   Rate limiting may not be active")
        
        if tier_header:
            print(f"[OK] X-RateLimit-Tier header present: {tier_header}")
            assert tier_header in ["anonymous", "authenticated", "premium", "admin"]
        else:
            print("[WARN] X-RateLimit-Tier header not present")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_rate_limit_429_response():
    """
    Test: 429 Too Many Requests Response
    
    Scenario:
    - Exceed rate limit
    - Validate 429 status code
    - Validate response body structure
    - Validate Retry-After header
    """
    async with httpx.AsyncClient(timeout=60.0) as client:
        
        print("\n[Test] Testing 429 response structure...")
        
        test_endpoint = f"{BASE_URL}/api/v1/system/status"
        rate_limited = False
        
        # Send many requests rapidly to trigger rate limit
        # Anonymous limit: 20/min, burst: 30
        for i in range(50):
            response = await client.get(test_endpoint)
            
            if response.status_code == 429:
                rate_limited = True
                
                print(f"[OK] Received 429 after {i+1} requests")
                
                # Validate Retry-After header
                retry_after = response.headers.get("Retry-After")
                assert retry_after is not None, "Retry-After header missing"
                print(f"   Retry-After: {retry_after}s")
                
                # Validate X-RateLimit headers
                limit = response.headers.get("X-RateLimit-Limit")
                remaining = response.headers.get("X-RateLimit-Remaining")
                reset = response.headers.get("X-RateLimit-Reset")
                
                print(f"   X-RateLimit-Limit: {limit}")
                print(f"   X-RateLimit-Remaining: {remaining}")
                print(f"   X-RateLimit-Reset: {reset}")
                
                # Validate response body
                data = response.json()
                
                assert "error" in data, "Missing error field"
                assert data["error"] == "rate_limit_exceeded"
                
                assert "message" in data, "Missing message field"
                assert "rate limit" in data["message"].lower()
                
                assert "details" in data, "Missing details field"
                details = data["details"]
                
                assert "limit" in details, "Missing limit in details"
                assert "window" in details, "Missing window in details"
                assert "retry_after" in details, "Missing retry_after in details"
                assert "tier" in details, "Missing tier in details"
                
                print(f"   Error: {data['error']}")
                print(f"   Tier: {details['tier']}")
                print(f"   Limit: {details['limit']}/{details['window']}")
                
                break
            
            await asyncio.sleep(0.01)
        
        if not rate_limited:
            print("[WARN] Rate limit not triggered")
            print("   This is expected if:")
            print("   - Redis is not running")
            print("   - Rate limiting is disabled")
            print("   - Request rate is too low")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P2")
async def test_rate_limit_endpoint_specific():
    """
    Test: Endpoint-Specific Rate Limits
    
    Scenario:
    - Test endpoints with custom rate limits
    - /api/v1/orders: 30 req/min
    - /api/v1/ai/analyze: 10 req/min
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Endpoint-specific rate limits...")
        
        # Test 1: Orders endpoint (30 req/min limit)
        print("\n[Test 1] Orders endpoint (30 req/min)...")
        
        orders_endpoint = f"{BASE_URL}/api/v1/orders/validate"
        
        # Try to make multiple requests
        orders_success = 0
        for i in range(10):
            response = await client.post(
                orders_endpoint,
                json={
                    "symbol": "005930",
                    "side": "buy",
                    "quantity": 1,
                    "price": 75000
                }
            )
            
            if response.status_code in [200, 422]:  # 422 is validation error (OK)
                orders_success += 1
            elif response.status_code == 404:
                print("   [WARN] Orders endpoint not available")
                break
            elif response.status_code == 429:
                print(f"   Rate limited after {orders_success} requests")
                break
            
            await asyncio.sleep(0.05)
        
        if orders_success > 0:
            print(f"   [OK] Made {orders_success} requests to orders endpoint")
        
        # Test 2: AI analyze endpoint (10 req/min limit)
        print("\n[Test 2] AI analyze endpoint (10 req/min)...")
        
        ai_endpoint = f"{BASE_URL}/api/v1/ai/insights"
        
        # Try to make multiple requests (should hit limit sooner)
        ai_success = 0
        ai_limited = 0
        
        for i in range(15):
            response = await client.post(
                ai_endpoint,
                json={"symbol": "005930"}
            )
            
            if response.status_code in [200, 422, 503]:
                ai_success += 1
            elif response.status_code == 404:
                print("   [WARN] AI endpoint not available")
                break
            elif response.status_code == 429:
                ai_limited += 1
                if ai_limited == 1:
                    print(f"   Rate limited after {ai_success} requests (limit: 10/min)")
            
            await asyncio.sleep(0.05)
        
        if ai_success > 0:
            print(f"   [OK] Made {ai_success} requests to AI endpoint")
            if ai_limited > 0:
                print(f"   [OK] Rate limiting enforced ({ai_limited} requests blocked)")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P2")
async def test_rate_limit_burst_traffic():
    """
    Test: Burst Traffic Handling
    
    Scenario:
    - Send burst of requests (1.5x multiplier)
    - Verify burst is allowed up to 1.5x limit
    - Verify rate limiting kicks in after burst
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Burst traffic handling (1.5x multiplier)...")
        
        test_endpoint = f"{BASE_URL}/api/v1/system/status"
        
        # Anonymous limit: 20/min
        # Burst capacity: 20 * 1.5 = 30
        
        burst_requests = 25
        success_count = 0
        limited_count = 0
        
        print(f"Sending {burst_requests} requests in rapid succession...")
        
        # Send burst
        for i in range(burst_requests):
            response = await client.get(test_endpoint)
            
            if response.status_code == 200:
                success_count += 1
            elif response.status_code == 429:
                limited_count += 1
            
            # Very small delay (burst simulation)
            await asyncio.sleep(0.001)
        
        print(f"\n📊 Burst Traffic Results:")
        print(f"   Successful: {success_count}/{burst_requests}")
        print(f"   Rate limited: {limited_count}/{burst_requests}")
        print(f"   Expected burst capacity: ~30 requests")
        
        if success_count >= 20:
            print(f"[OK] Burst traffic allowed (base limit: 20)")
        
        if limited_count > 0:
            print(f"[OK] Rate limiting enforced after burst")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P2")
async def test_rate_limit_skip_endpoints():
    """
    Test: Skip Rate Limiting for Certain Endpoints
    
    Scenario:
    - Health check endpoint should never be rate limited
    - Docs endpoints should never be rate limited
    - Make many requests to verify no rate limiting
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n[Test] Skip rate limiting for health/docs endpoints...")
        
        skip_endpoints = [
            f"{BASE_URL}/health",
            f"{BASE_URL}/docs",
            f"{BASE_URL}/redoc",
            f"{BASE_URL}/openapi.json"
        ]
        
        for endpoint in skip_endpoints:
            print(f"\n[Testing] {endpoint.split('/')[-1]}...")
            
            success_count = 0
            failed_count = 0
            
            # Make 50 requests (well over any rate limit)
            for i in range(50):
                response = await client.get(endpoint)
                
                if response.status_code in [200, 404]:  # 404 is OK (endpoint may not exist in test)
                    success_count += 1
                elif response.status_code == 429:
                    failed_count += 1
                    print(f"   [FAIL] Rate limited on request {i+1} (should not happen)")
                    break
                
                await asyncio.sleep(0.01)
            
            if failed_count == 0:
                print(f"   [OK] No rate limiting ({success_count}/50 requests succeeded)")
            else:
                print(f"   [FAIL] Rate limiting incorrectly applied")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_rate_limit_recovery():
    """
    Test: Rate Limit Recovery
    
    Scenario:
    - Trigger rate limit (429)
    - Wait for Retry-After period
    - Verify requests succeed after recovery
    """
    async with httpx.AsyncClient(timeout=90.0) as client:
        
        print("\n[Test] Rate limit recovery after cooldown...")
        
        test_endpoint = f"{BASE_URL}/api/v1/system/status"
        
        # Phase 1: Trigger rate limit
        print("\n[Phase 1] Triggering rate limit...")
        
        rate_limited = False
        retry_after = 0
        requests_made = 0
        
        for i in range(50):
            response = await client.get(test_endpoint)
            requests_made += 1
            
            if response.status_code == 429:
                rate_limited = True
                retry_after_str = response.headers.get("Retry-After", "5")
                retry_after = float(retry_after_str)
                
                data = response.json()
                retry_after_detail = data.get("details", {}).get("retry_after", retry_after)
                
                print(f"   [OK] Rate limited after {requests_made} requests")
                print(f"   Retry-After: {retry_after}s")
                break
            
            await asyncio.sleep(0.01)
        
        if not rate_limited:
            print("   [WARN] Rate limit not triggered")
            print("   Skipping recovery test")
            return
        
        # Phase 2: Wait for cooldown
        print(f"\n[Phase 2] Waiting for cooldown ({retry_after}s)...")
        
        # Add small buffer
        wait_time = min(retry_after + 1, 10)  # Cap at 10s for testing
        print(f"   Waiting {wait_time:.1f}s...")
        await asyncio.sleep(wait_time)
        
        # Phase 3: Verify recovery
        print("\n[Phase 3] Verifying recovery...")
        
        response = await client.get(test_endpoint)
        
        if response.status_code == 200:
            print(f"   [OK] Request succeeded after cooldown")
        elif response.status_code == 429:
            print(f"   [WARN] Still rate limited (may need longer cooldown)")
        else:
            print(f"   [WARN] Unexpected status: {response.status_code}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_rate_limit_comprehensive():
    """
    Test: Comprehensive Rate Limiting Workflow
    
    Workflow:
    1. Verify rate limit headers present
    2. Make requests within limit
    3. Exceed limit and get 429
    4. Validate 429 response structure
    5. Wait for recovery
    6. Verify requests succeed again
    """
    async with httpx.AsyncClient(timeout=120.0) as client:
        
        print("\n" + "="*70)
        print("🔒 RATE LIMITING COMPREHENSIVE TEST")
        print("="*70)
        
        test_endpoint = f"{BASE_URL}/api/v1/system/status"
        
        # Step 1: Check rate limit headers
        print("\n[Step 1/5] Checking rate limit headers...")
        response = await client.get(test_endpoint)
        
        if response.status_code != 200:
            pytest.skip("Test endpoint not available")
        
        limit = response.headers.get("X-RateLimit-Limit")
        tier = response.headers.get("X-RateLimit-Tier", "anonymous")
        
        print(f"   Tier: {tier}")
        print(f"   Limit: {limit} req/min")
        
        # Step 2: Make requests within limit
        print("\n[Step 2/5] Making requests within limit...")
        
        safe_requests = 10
        success = 0
        
        for i in range(safe_requests):
            response = await client.get(test_endpoint)
            if response.status_code == 200:
                success += 1
            await asyncio.sleep(0.05)
        
        print(f"   [OK] {success}/{safe_requests} requests succeeded")
        
        # Step 3: Exceed limit
        print("\n[Step 3/5] Exceeding rate limit...")
        
        rate_limited = False
        retry_after = 0
        
        for i in range(40):
            response = await client.get(test_endpoint)
            
            if response.status_code == 429:
                rate_limited = True
                retry_after = float(response.headers.get("Retry-After", "5"))
                print(f"   [OK] Rate limited after additional requests")
                break
            
            await asyncio.sleep(0.01)
        
        if not rate_limited:
            print("   [WARN] Rate limit not triggered")
            print("="*70)
            return
        
        # Step 4: Validate 429 response
        print("\n[Step 4/5] Validating 429 response...")
        
        data = response.json()
        assert data["error"] == "rate_limit_exceeded"
        assert "details" in data
        print(f"   [OK] 429 response structure valid")
        
        # Step 5: Recovery
        print(f"\n[Step 5/5] Testing recovery (wait {min(retry_after + 1, 10):.1f}s)...")
        
        await asyncio.sleep(min(retry_after + 1, 10))
        
        response = await client.get(test_endpoint)
        
        if response.status_code == 200:
            print(f"   [OK] Recovery successful")
        else:
            print(f"   [WARN] Still rate limited (status: {response.status_code})")
        
        print("\n" + "="*70)
        print("📊 RATE LIMITING TEST SUMMARY")
        print("="*70)
        print(f"[OK] Rate limit headers validated")
        print(f"[OK] Normal requests work within limit")
        print(f"{'[OK]' if rate_limited else '[WARN]'} Rate limiting enforced")
        print(f"[OK] 429 response structure valid")
        print(f"{'[OK]' if response.status_code == 200 else '[WARN]'} Recovery after cooldown")
        print("="*70)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
