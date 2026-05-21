"""
Test Idempotency Key Handling

Tests validate:
1. Duplicate request detection (same key)
2. Cached response return
3. Processing state handling
4. TTL expiration
5. Different keys allow separate requests
"""
import pytest
import asyncio
from uuid import uuid4
from datetime import datetime, timedelta

from app.infrastructure.cache.idempotency import IdempotencyManager, IdempotencyKeyError

# Use mock Redis for testing
class MockRedis:
    """Mock Redis for testing without actual Redis instance"""
    
    def __init__(self):
        self.data = {}
        self.expiry = {}
    
    async def get(self, key: str):
        """Get value from mock storage"""
        # Check expiry
        if key in self.expiry:
            if datetime.now() > self.expiry[key]:
                del self.data[key]
                del self.expiry[key]
                return None
        return self.data.get(key)
    
    async def set(self, key: str, value: str, ex: int = None):
        """Set value in mock storage"""
        self.data[key] = value
        if ex:
            self.expiry[key] = datetime.now() + timedelta(seconds=ex)
    
    async def delete(self, key: str):
        """Delete value from mock storage"""
        if key in self.data:
            del self.data[key]
        if key in self.expiry:
            del self.expiry[key]
    
    async def exists(self, key: str) -> bool:
        """Check if key exists"""
        return key in self.data


class MockRedisCache:
    """Mock RedisCache that uses MockRedis"""
    
    def __init__(self):
        self.redis = MockRedis()
    
    async def get(self, key: str):
        return await self.redis.get(key)
    
    async def set(self, key: str, value: str, ttl: int = None):
        await self.redis.set(key, value, ex=ttl)
    
    async def delete(self, key: str):
        await self.redis.delete(key)


@pytest.fixture
def idempotency_manager():
    """Create idempotency manager with mock Redis"""
    cache = MockRedisCache()
    return IdempotencyManager(cache)


# ==================== TEST CASES ====================

@pytest.mark.asyncio
async def test_idempotency_new_request(idempotency_manager):
    """
    Test new request (key doesn't exist)
    
    Expected: Returns None (proceed with request)
    """
    key = f"test-order-{uuid4()}"
    
    result = await idempotency_manager.check_key(key, namespace="order")
    
    assert result is None, "New key should return None"
    print("[PASS] New request handled correctly")


@pytest.mark.asyncio
async def test_idempotency_processing_duplicate(idempotency_manager):
    """
    Test duplicate request while processing
    
    Expected: Raises IdempotencyKeyError (409 Conflict)
    """
    key = f"test-order-{uuid4()}"
    
    # Mark as processing
    await idempotency_manager.mark_processing(key, namespace="order")
    
    # Try to process again (should raise)
    with pytest.raises(IdempotencyKeyError) as exc_info:
        await idempotency_manager.check_key(key, namespace="order")
    
    assert "already being processed" in str(exc_info.value)
    print("[PASS] Processing duplicate detected")


@pytest.mark.asyncio
async def test_idempotency_completed_cached(idempotency_manager):
    """
    Test duplicate request after completion
    
    Expected: Returns cached response
    """
    key = f"test-order-{uuid4()}"
    
    # Simulate completed order
    response_data = {
        "order_id": "ORD-12345",
        "symbol": "005930",
        "quantity": 10,
        "status": "FILLED"
    }
    
    await idempotency_manager.store_response(
        idempotency_key=key,
        response=response_data,
        namespace="order"
    )
    
    # Check key again (should return cached response)
    cached = await idempotency_manager.check_key(key, namespace="order")
    
    assert cached is not None, "Should return cached response"
    assert cached["order_id"] == "ORD-12345"
    assert cached["symbol"] == "005930"
    print("[PASS] Cached response returned correctly")


@pytest.mark.asyncio
async def test_idempotency_different_keys(idempotency_manager):
    """
    Test that different keys are independent
    
    Expected: Each key is processed separately
    """
    key1 = f"test-order-{uuid4()}"
    key2 = f"test-order-{uuid4()}"
    
    # Mark key1 as processing
    await idempotency_manager.mark_processing(key1, namespace="order")
    
    # key2 should be new (not blocked by key1)
    result = await idempotency_manager.check_key(key2, namespace="order")
    assert result is None, "Different keys should be independent"
    
    # key1 should still be processing
    with pytest.raises(IdempotencyKeyError):
        await idempotency_manager.check_key(key1, namespace="order")
    
    print("[PASS] Different keys handled independently")


@pytest.mark.asyncio
async def test_idempotency_namespace_isolation(idempotency_manager):
    """
    Test that different namespaces are isolated
    
    Expected: Same key in different namespaces are independent
    """
    key = f"test-{uuid4()}"
    
    # Mark as processing in 'order' namespace
    await idempotency_manager.mark_processing(key, namespace="order")
    
    # Same key in 'payment' namespace should be new
    result = await idempotency_manager.check_key(key, namespace="payment")
    assert result is None, "Same key in different namespace should be independent"
    
    # Original namespace should still be processing
    with pytest.raises(IdempotencyKeyError):
        await idempotency_manager.check_key(key, namespace="order")
    
    print("[PASS] Namespace isolation works")


@pytest.mark.asyncio
async def test_idempotency_ttl_expiration(idempotency_manager):
    """
    Test TTL expiration of idempotency keys
    
    Expected: Expired keys are treated as new requests
    """
    key = f"test-order-{uuid4()}"
    
    # Store with very short TTL (1 second)
    await idempotency_manager.store_response(
        idempotency_key=key,
        response={"order_id": "EXP-001"},
        namespace="order",
        ttl=timedelta(seconds=1)
    )
    
    # Immediately check (should exist)
    cached = await idempotency_manager.check_key(key, namespace="order")
    assert cached is not None, "Should exist before expiration"
    
    # Wait for expiration
    await asyncio.sleep(2)
    
    # Check again (should be expired)
    result = await idempotency_manager.check_key(key, namespace="order")
    assert result is None, "Should be None after expiration"
    
    print("[PASS] TTL expiration works")


@pytest.mark.asyncio
async def test_idempotency_workflow_complete(idempotency_manager):
    """
    Test complete workflow: mark processing -> store response -> retrieve cached
    
    Simulates real order placement flow
    """
    key = f"test-order-{uuid4()}"
    
    # Step 1: Check key (new request)
    result = await idempotency_manager.check_key(key, namespace="order")
    assert result is None, "Should be new request"
    
    # Step 2: Mark as processing
    await idempotency_manager.mark_processing(key, namespace="order")
    
    # Step 3: Try duplicate (should fail)
    with pytest.raises(IdempotencyKeyError):
        await idempotency_manager.check_key(key, namespace="order")
    
    # Step 4: Complete processing and store response
    response_data = {
        "order_id": "ORD-COMPLETE-123",
        "status": "FILLED",
        "executed_at": "2024-01-01T10:00:00Z"
    }
    
    await idempotency_manager.store_response(
        idempotency_key=key,
        response=response_data,
        namespace="order"
    )
    
    # Step 5: Subsequent requests return cached response
    cached = await idempotency_manager.check_key(key, namespace="order")
    assert cached is not None, "Should return cached response"
    assert cached["order_id"] == "ORD-COMPLETE-123"
    assert cached["status"] == "FILLED"
    
    print("[PASS] Complete workflow verified")


# ==================== MAIN ====================

if __name__ == "__main__":
    """
    Run tests manually
    
    Usage:
        python backend/tests/test_idempotency.py
    """
    import sys

    async def run_all_tests():
        """Run all tests sequentially"""
        print("\n" + "="*60)
        print("IDEMPOTENCY KEY HANDLING TEST SUITE")
        print("="*60 + "\n")
        
        manager = IdempotencyManager(MockRedisCache())
        
        failed = 0
        passed = 0
        
        tests = [
            ("New Request", test_idempotency_new_request),
            ("Processing Duplicate", test_idempotency_processing_duplicate),
            ("Completed Cached", test_idempotency_completed_cached),
            ("Different Keys", test_idempotency_different_keys),
            ("Namespace Isolation", test_idempotency_namespace_isolation),
            ("TTL Expiration", test_idempotency_ttl_expiration),
            ("Complete Workflow", test_idempotency_workflow_complete)
        ]
        
        for test_name, test_func in tests:
            print(f"\n> Running: {test_name}")
            try:
                await test_func(manager)
                passed += 1
            except Exception as e:
                failed += 1
                print(f"[FAILED] {test_name}")
                print(f"   Error: {e}")
                import traceback
                traceback.print_exc()
        
        # Summary
        print("\n" + "="*60)
        print(f"TEST RESULTS: {passed} passed, {failed} failed")
        print("="*60 + "\n")
        
        return failed == 0
    
    success = asyncio.run(run_all_tests())
    sys.exit(0 if success else 1)
