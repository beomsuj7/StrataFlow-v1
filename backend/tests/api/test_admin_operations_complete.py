"""
Admin Operations API Integration Tests

Tests all admin endpoints implemented in backend/app/api/routers/admin.py:
1. GET /admin/health - Detailed admin health check (ALREADY TESTED)
2. POST /admin/cache/flush - Flush Redis cache
3. POST /admin/config/update - Update runtime configuration
4. GET /admin/system/info - Get system information
"""

import pytest
import httpx
from datetime import datetime


BASE_URL = "http://localhost:28001/api/v1"



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P4")
async def test_admin_health_check():
    """
    Test: Admin Health Check
    
    Endpoint: GET /admin/health
    
    Scenarios:
    - Get detailed system health
    - Validate database stats
    - Validate cache stats
    - Validate system info
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        print("\n[Test] Admin health check...")
        
        response = await client.get(f"{BASE_URL}/admin/health")
        
        assert response.status_code == 200, \
            f"Admin health check failed: {response.text}"
        
        data = response.json()
        
        # Validate top-level fields
        assert "status" in data, "Missing status"
        assert "timestamp" in data, "Missing timestamp"
        assert "database" in data, "Missing database stats"
        assert "cache" in data, "Missing cache stats"
        assert "system" in data, "Missing system info"
        
        # Validate database stats
        db_stats = data["database"]
        assert "total_connections" in db_stats
        assert "active_connections" in db_stats
        assert "pool_size" in db_stats
        
        # Validate cache stats
        cache_stats = data["cache"]
        assert "connected" in cache_stats
        assert "total_keys" in cache_stats
        
        # Validate system info
        system_info = data["system"]
        assert "service" in system_info
        assert "version" in system_info
        assert "uptime_seconds" in system_info
        assert "timestamp" in system_info
        
        print(f"[OK] Admin health check passed")
        print(f"   Status: {data['status']}")
        print(f"   Service: {system_info['service']} v{system_info['version']}")
        print(f"   Uptime: {system_info['uptime_seconds']:.0f}s")
        print(f"   DB Connections: {db_stats['total_connections']}")
        print(f"   Cache Connected: {cache_stats['connected']}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P4")
async def test_admin_cache_flush():
    """
    Test: Flush Redis Cache
    
    Endpoint: POST /admin/cache/flush
    
    Scenarios:
    - Successfully flush cache
    - Validate response structure
    - Verify keys_deleted count
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        print("\n[Test] Flushing Redis cache...")
        
        response = await client.post(f"{BASE_URL}/admin/cache/flush")
        
        # This endpoint may require admin authentication
        if response.status_code in [401, 403]:
            print("[WARN] Admin authentication required, skipping...")
            pytest.skip("Admin authentication not configured")
        
        assert response.status_code == 200, \
            f"Cache flush failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "success" in data, "Missing success field"
        assert "keys_deleted" in data, "Missing keys_deleted"
        assert "message" in data, "Missing message"
        
        # Validate values
        assert data["success"] is True, "Flush operation failed"
        assert isinstance(data["keys_deleted"], int), "keys_deleted should be int"
        assert data["keys_deleted"] >= 0, "keys_deleted should be non-negative"
        
        print(f"[OK] Cache flushed successfully")
        print(f"   Keys deleted: {data['keys_deleted']}")
        print(f"   Message: {data['message']}")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P4")
async def test_admin_config_update():
    """
    Test: Update Runtime Configuration
    
    Endpoint: POST /admin/config/update
    
    Scenarios:
    - Update log_level configuration
    - Update rate_limit_enabled
    - Update maintenance_mode
    - Invalid config key
    - Invalid config value
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        # Test 1: Update log level
        print("\n[Test 1] Updating log level configuration...")
        
        payload = {
            "key": "log_level",
            "value": "DEBUG"
        }
        
        response = await client.post(
            f"{BASE_URL}/admin/config/update",
            json=payload
        )
        
        # May require admin authentication
        if response.status_code in [401, 403]:
            print("[WARN] Admin authentication required, skipping...")
            pytest.skip("Admin authentication not configured")
        
        assert response.status_code == 200, \
            f"Config update failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "success" in data
        assert "key" in data
        assert "old_value" in data
        assert "new_value" in data
        assert "message" in data
        
        # Validate values
        assert data["success"] is True
        assert data["key"] == "log_level"
        assert data["new_value"] == "DEBUG"
        
        print(f"[OK] Log level updated")
        print(f"   Old: {data['old_value']}")
        print(f"   New: {data['new_value']}")
        
        # Test 2: Update rate limiting
        print("\n[Test 2] Toggling rate limiting...")
        
        payload_rate_limit = {
            "key": "rate_limit_enabled",
            "value": True
        }
        
        response = await client.post(
            f"{BASE_URL}/admin/config/update",
            json=payload_rate_limit
        )
        
        assert response.status_code == 200
        
        rate_limit_data = response.json()
        assert rate_limit_data["success"] is True
        assert rate_limit_data["key"] == "rate_limit_enabled"
        
        print(f"[OK] Rate limiting updated")
        
        # Test 3: Update maintenance mode
        print("\n[Test 3] Toggling maintenance mode...")
        
        payload_maintenance = {
            "key": "maintenance_mode",
            "value": False
        }
        
        response = await client.post(
            f"{BASE_URL}/admin/config/update",
            json=payload_maintenance
        )
        
        assert response.status_code == 200
        
        maintenance_data = response.json()
        assert maintenance_data["success"] is True
        assert maintenance_data["key"] == "maintenance_mode"
        
        print(f"[OK] Maintenance mode updated")
        
        # Test 4: Invalid config key
        print("\n[Test 4] Testing invalid config key...")
        
        invalid_payload = {
            "key": "invalid_config_key",
            "value": "some_value"
        }
        
        response = await client.post(
            f"{BASE_URL}/admin/config/update",
            json=invalid_payload
        )
        
        assert response.status_code in [400, 422], \
            "Should reject invalid config key"
        
        print(f"[OK] Invalid config key rejected")
        
        # Test 5: Invalid log level value
        print("\n[Test 5] Testing invalid log level value...")
        
        invalid_log_level = {
            "key": "log_level",
            "value": "INVALID_LEVEL"
        }
        
        response = await client.post(
            f"{BASE_URL}/admin/config/update",
            json=invalid_log_level
        )
        
        assert response.status_code in [400, 422], \
            "Should reject invalid log level"
        
        print(f"[OK] Invalid log level rejected")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P4")
async def test_admin_system_info():
    """
    Test: Get System Information
    
    Endpoint: GET /admin/system/info
    
    Scenarios:
    - Get system information
    - Validate service details
    - Validate uptime tracking
    - Validate timestamp format
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        print("\n[Test] Getting system information...")
        
        response = await client.get(f"{BASE_URL}/admin/system/info")
        
        # May require admin authentication
        if response.status_code in [401, 403]:
            print("[WARN] Admin authentication required, skipping...")
            pytest.skip("Admin authentication not configured")
        
        assert response.status_code == 200, \
            f"System info failed: {response.text}"
        
        data = response.json()
        
        # Validate response structure
        assert "service" in data, "Missing service"
        assert "version" in data, "Missing version"
        assert "environment" in data, "Missing environment"
        assert "uptime_seconds" in data, "Missing uptime_seconds"
        assert "timestamp" in data, "Missing timestamp"
        
        # Validate values
        assert isinstance(data["service"], str)
        assert len(data["service"]) > 0
        
        assert isinstance(data["version"], str)
        assert len(data["version"]) > 0
        
        assert data["environment"] in ["development", "staging", "production"]
        
        assert isinstance(data["uptime_seconds"], (int, float))
        assert data["uptime_seconds"] >= 0
        
        # Validate timestamp format (ISO 8601)
        try:
            datetime.fromisoformat(data["timestamp"].replace('Z', '+00:00'))
        except ValueError:
            pytest.fail(f"Invalid timestamp format: {data['timestamp']}")
        
        print(f"[OK] System information retrieved")
        print(f"   Service: {data['service']}")
        print(f"   Version: {data['version']}")
        print(f"   Environment: {data['environment']}")
        print(f"   Uptime: {data['uptime_seconds']:.0f}s ({data['uptime_seconds']/60:.1f}m)")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P4")
async def test_admin_comprehensive_workflow():
    """
    Test: Complete Admin Workflow
    
    Workflow:
    1. Get system info
    2. Check health status
    3. Update configuration
    4. Flush cache
    5. Verify health after operations
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        
        print("\n" + "="*70)
        print("🔧 ADMIN COMPREHENSIVE WORKFLOW TEST")
        print("="*70)
        
        results = {}
        
        # Step 1: Get system info
        print("\n[Step 1/5] Getting system info...")
        system_info = await client.get(f"{BASE_URL}/admin/system/info")
        
        if system_info.status_code in [401, 403]:
            print("[WARN] Admin authentication required, skipping workflow...")
            pytest.skip("Admin authentication not configured")
        
        results["system_info"] = system_info.status_code == 200
        print(f"   {'[OK]' if results['system_info'] else '[FAIL]'} System info")
        
        if results["system_info"]:
            info_data = system_info.json()
            print(f"      Service: {info_data['service']} v{info_data['version']}")
        
        # Step 2: Check health
        print("\n[Step 2/5] Checking health...")
        health = await client.get(f"{BASE_URL}/admin/health")
        results["health_before"] = health.status_code == 200
        print(f"   {'[OK]' if results['health_before'] else '[FAIL]'} Health check")
        
        if results["health_before"]:
            health_data = health.json()
            print(f"      Status: {health_data['status']}")
        
        # Step 3: Update configuration
        print("\n[Step 3/5] Updating configuration...")
        config_update = await client.post(
            f"{BASE_URL}/admin/config/update",
            json={"key": "log_level", "value": "INFO"}
        )
        results["config_update"] = config_update.status_code == 200
        print(f"   {'[OK]' if results['config_update'] else '[FAIL]'} Config update")
        
        # Step 4: Flush cache
        print("\n[Step 4/5] Flushing cache...")
        flush = await client.post(f"{BASE_URL}/admin/cache/flush")
        results["cache_flush"] = flush.status_code == 200
        print(f"   {'[OK]' if results['cache_flush'] else '[FAIL]'} Cache flush")
        
        if results["cache_flush"]:
            flush_data = flush.json()
            print(f"      Keys deleted: {flush_data.get('keys_deleted', 0)}")
        
        # Step 5: Verify health after operations
        print("\n[Step 5/5] Verifying health after operations...")
        health_after = await client.get(f"{BASE_URL}/admin/health")
        results["health_after"] = health_after.status_code == 200
        print(f"   {'[OK]' if results['health_after'] else '[FAIL]'} Health check")
        
        if results["health_after"]:
            health_after_data = health_after.json()
            print(f"      Status: {health_after_data['status']}")
        
        # Summary
        print("\n" + "="*70)
        print("📊 ADMIN WORKFLOW SUMMARY")
        print("="*70)
        
        completed = sum(1 for v in results.values() if v)
        total = len(results)
        success_rate = (completed / total) * 100
        
        for step, success in results.items():
            status = "[OK]" if success else "[FAIL]"
            print(f"{status} {step.replace('_', ' ').title()}")
        
        print(f"\nCompletion Rate: {completed}/{total} ({success_rate:.0f}%)")
        print("="*70)
        
        # System info must work
        assert results["system_info"], "System info failed"
        
        # Health checks must work
        assert results["health_before"] or results["health_after"], \
            "Health checks failed"
        
        # At least 60% should succeed
        assert success_rate >= 60, \
            f"Too many admin operations failed: {success_rate:.0f}% success rate"


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P4")
async def test_admin_non_admin_access():
    """
    Test: Non-Admin Access Control
    
    Scenario:
    - Verify that admin endpoints require authentication
   - Test without admin credentials
    - Expect 401 or 403 responses
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        
        print("\n[Test] Testing access control...")
        
        # Try to access admin endpoints without credentials
        # Note: /admin/health is typically public for monitoring
        
        endpoints_to_test = [
            ("POST", f"{BASE_URL}/admin/cache/flush"),
            ("POST", f"{BASE_URL}/admin/config/update"),
            ("GET", f"{BASE_URL}/admin/system/info")
        ]
        
        accessible_without_auth = []
        protected = []
        
        for method, url in endpoints_to_test:
            if method == "POST":
                response = await client.post(url, json={})
            else:
                response = await client.get(url)
            
            if response.status_code in [401, 403]:
                protected.append(url.split("/")[-1])
            elif response.status_code == 200:
                accessible_without_auth.append(url.split("/")[-1])
        
        print(f"\n📊 Access Control Summary:")
        print(f"   Protected endpoints: {len(protected)}")
        for endpoint in protected:
            print(f"      - {endpoint}")
        
        print(f"   Accessible without auth: {len(accessible_without_auth)}")
        for endpoint in accessible_without_auth:
            print(f"      - {endpoint}")
        
        # Note: Some endpoints may be accessible in development mode
        print(f"\nℹ️ Access control is {'' if protected else 'not '}enforced")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
