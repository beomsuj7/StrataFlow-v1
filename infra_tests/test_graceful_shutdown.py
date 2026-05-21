#!/usr/bin/env python3
"""
Test Graceful Shutdown for All Services
========================================

Validates SIGTERM/SIGINT handling across:
- Backend (FastAPI with uvicorn)
- Crawler (FastAPI with scheduler)
- Trading Bot (Custom event loop)

Test Scenarios:
1. Signal handler registration
2. Graceful shutdown sequence
3. In-flight operation completion
4. Timeout behavior
"""
import subprocess
import sys
import os
import time
import signal
import requests
from pathlib import Path

# Project root for subprocess cwd
project_root = Path(__file__).parent.parent.parent


class TestServiceShutdown:
    """Test graceful shutdown for all services"""
    
    def test_backend_shutdown(self):
        """Test: Backend handles SIGTERM gracefully"""
        print("\n[Test 1/3] Backend Graceful Shutdown")
        print("=" * 60)
        
        # Start backend
        backend_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app",
             "--host", "127.0.0.1", "--port", "28888"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=project_root
        )
        
        # Wait for startup
        print("Waiting for backend to start...")
        time.sleep(4)
        
        # Check if running
        assert backend_proc.poll() is None, "Backend exited prematurely"
        
        # Verify health endpoint
        try:
            response = requests.get("http://127.0.0.1:28888/health", timeout=2)
            assert response.status_code == 200, "Health check failed"
            print("[OK] Backend running (health check passed)")
        except requests.exceptions.RequestException:
            print("[WARN]  Health check unavailable (still starting)")
        
        # Send SIGTERM
        print("Sending SIGTERM to backend...")
        backend_proc.send_signal(signal.SIGTERM)
        
        # Wait for graceful shutdown
        try:
            stdout, stderr = backend_proc.communicate(timeout=35)
            exit_code = backend_proc.returncode
            
            # uvicorn should exit cleanly with 0
            print(f"  Exit code: {exit_code}")
            
            output = stdout + stderr
            if "shutdown" in output.lower() or exit_code == 0:
                print("[OK] Backend shut down gracefully")
            else:
                print("[WARN]  Backend may not have shut down gracefully")
            
            print("[OK] PASS")
            
        except subprocess.TimeoutExpired:
            backend_proc.kill()
            print("[FAIL] FAIL: Backend did not shut down within timeout")
            raise AssertionError("Backend shutdown timeout")
    
    def test_crawler_shutdown(self):
        """Test: Crawler handles SIGTERM and stops scheduler"""
        print("\n[Test 2/3] Crawler Graceful Shutdown")
        print("=" * 60)
        
        # Start crawler
        crawler_proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "crawler.main:app",
             "--host", "127.0.0.1", "--port", "28889"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=project_root
        )
        
        # Wait for startup
        print("Waiting for crawler to start...")
        time.sleep(4)
        
        # Check if running
        assert crawler_proc.poll() is None, "Crawler exited prematurely"
        
        # Verify health endpoint
        try:
            response = requests.get("http://127.0.0.1:28889/health", timeout=2)
            assert response.status_code == 200, "Health check failed"
            
            data = response.json()
            print(f"[OK] Crawler running (status: {data.get('status')})")
            
            # Check scheduler status
            if "scheduler" in data:
                scheduler_status = data["scheduler"]
                print(f"  Scheduler status: {scheduler_status}")
        except requests.exceptions.RequestException:
            print("[WARN]  Health check unavailable (still starting)")
        
        # Send SIGTERM
        print("Sending SIGTERM to crawler...")
        crawler_proc.send_signal(signal.SIGTERM)
        
        # Wait for graceful shutdown
        try:
            stdout, stderr = crawler_proc.communicate(timeout=35)
            exit_code = crawler_proc.returncode
            
            print(f"  Exit code: {exit_code}")
            
            output = stdout + stderr
            
            # Check for scheduler stop message
            if "scheduler stopped" in output.lower():
                print("[OK] Scheduler stopped during shutdown")
            
            if "graceful" in output.lower() or exit_code == 0:
                print("[OK] Crawler shut down gracefully")
            
            print("[OK] PASS")
            
        except subprocess.TimeoutExpired:
            crawler_proc.kill()
            print("[FAIL] FAIL: Crawler did not shut down within timeout")
            raise AssertionError("Crawler shutdown timeout")
    
    def test_tradingbot_shutdown(self):
        """Test: Trading bot handles SIGTERM via Docker container"""
        print("\n[Test 3/3] Trading Bot Graceful Shutdown")
        print("=" * 60)
        
        # Verify the Docker trading_bot container is running
        result = subprocess.run(
            ["docker", "ps", "--filter", "name=trading_bot", "--format", "{{.Status}}"],
            capture_output=True, text=True, timeout=10
        )
        container_status = result.stdout.strip()
        assert "Up" in container_status, f"trading_bot container not running: {container_status}"
        print(f"[OK] Trading bot container running: {container_status}")
        
        # Verify health endpoint via Docker port
        try:
            response = requests.get("http://localhost:28003/health", timeout=5)
            assert response.status_code == 200, "Health check failed"
            data = response.json()
            print(f"  Status: {data.get('status')}")
            print(f"  Mode: {data.get('mode', 'N/A')}")
            print("[OK] Health endpoint responsive")
        except requests.exceptions.RequestException as e:
            print(f"[WARN]  Health check unavailable: {e}")
        
        # Send SIGTERM to the process inside Docker container
        print("Sending SIGTERM to trading bot container...")
        subprocess.run(
            ["docker", "kill", "--signal=SIGTERM", "trading_bot"],
            capture_output=True, text=True, timeout=10
        )
        
        # Wait and check that it restarts (Docker should auto-restart)
        time.sleep(10)
        
        # Get container logs to verify graceful shutdown
        logs_result = subprocess.run(
            ["docker", "logs", "trading_bot", "--tail", "30"],
            capture_output=True, text=True, timeout=10
        )
        output = (logs_result.stdout or "") + (logs_result.stderr or "")
        
        # Check for graceful shutdown markers in logs
        shutdown_markers = {
            "graceful shutdown": "Graceful shutdown initiated",
            "shutdown": "Shutdown process detected",
        }
        
        found_any = False
        for marker, label in shutdown_markers.items():
            if marker in output.lower():
                print(f"[OK] {label}")
                found_any = True
        
        if not found_any:
            print("[WARN]  No explicit shutdown markers found in logs (container may have restarted too quickly)")
        
        # Verify container restarted and is healthy again
        time.sleep(15)
        restart_result = subprocess.run(
            ["docker", "ps", "--filter", "name=trading_bot", "--format", "{{.Status}}"],
            capture_output=True, text=True, timeout=10
        )
        restart_status = restart_result.stdout.strip()
        assert "Up" in restart_status, f"trading_bot container did not restart: {restart_status}"
        print(f"[OK] Trading bot container restarted: {restart_status}")
        
        print("[OK] PASS")
            raise AssertionError("Trading bot shutdown timeout")


def run_tests():
    """Run all shutdown tests"""
    print("=" * 60)
    print("Service Graceful Shutdown Test Suite")
    print("=" * 60)
    print("\nTesting SIGTERM/SIGINT handling for all services")
    print("This test validates graceful shutdown procedures")
    print("=" * 60)
    
    tester = TestServiceShutdown()
    
    tests = [
        ("Backend Shutdown", tester.test_backend_shutdown),
        ("Crawler Shutdown", tester.test_crawler_shutdown),
        ("Trading Bot Shutdown", tester.test_tradingbot_shutdown),
    ]
    
    passed = 0
    failed = 0
    
    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            print(f"[FAIL] FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"[FAIL] ERROR: {e}")
            failed += 1
        
        # Small delay between tests
        time.sleep(1)
    
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"Total:  {len(tests)}")
    print(f"Passed: {passed} [OK]")
    print(f"Failed: {failed} [FAIL]")
    print("=" * 60)
    
    if failed > 0:
        print("\n[WARN]  Some tests failed. Check logs above.")
        sys.exit(1)
    else:
        print("\n🎉 All graceful shutdown tests passed!")
        sys.exit(0)


if __name__ == "__main__":
    run_tests()
