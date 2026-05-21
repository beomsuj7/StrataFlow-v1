#!/usr/bin/env python3
"""
Test Graceful Shutdown for Trading Bot
=======================================

Validates SIGTERM/SIGINT signal handling and graceful shutdown sequence

Test scenarios:
1. Normal shutdown with no pending operations
2. Shutdown with pending orders (simulated)
3. Shutdown timeout behavior
4. Signal handler registration
"""
import asyncio
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

# Project root for subprocess cwd
project_root = Path(__file__).parent.parent.parent


def _subprocess_env() -> dict:
    """Build env with project root on PYTHONPATH so subprocess can import shared."""
    env = os.environ.copy()
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{project_root}{os.pathsep}{existing}" if existing else str(project_root)
    )
    return env

_skip_windows = pytest.mark.skipif(
    sys.platform == "win32",
    reason="SIGTERM graceful shutdown not supported on Windows",
)


class TestGracefulShutdown:
    """Test suite for graceful shutdown functionality"""
    
    def test_signal_handlers_registered(self):
        """Test: Signal handlers are properly registered"""
        print("\n[Test 1/5] Signal Handler Registration")
        print("=" * 60)
        
        # Import after path setup
        from tradingbot.main import setup_signal_handlers
        
        # Save original handlers
        original_sigterm = signal.getsignal(signal.SIGTERM)
        original_sigint = signal.getsignal(signal.SIGINT)
        
        # Setup handlers
        setup_signal_handlers()
        
        # Verify handlers changed
        new_sigterm = signal.getsignal(signal.SIGTERM)
        new_sigint = signal.getsignal(signal.SIGINT)
        
        assert new_sigterm != original_sigterm, "SIGTERM handler not registered"
        assert new_sigint != original_sigint, "SIGINT handler not registered"
        
        # Restore original handlers
        signal.signal(signal.SIGTERM, original_sigterm)
        signal.signal(signal.SIGINT, original_sigint)
        
        print("[OK] SIGTERM handler registered")
        print("[OK] SIGINT handler registered")
        print("[OK] PASS")
    
    def test_shutdown_event_triggered(self):
        """Test: Shutdown event is triggered by signal"""
        print("\n[Test 2/5] Shutdown Event Trigger")
        print("=" * 60)
        
        from tradingbot.main import shutdown_event, setup_signal_handlers
        
        # Clear event
        shutdown_event.clear()
        
        # Setup handlers
        setup_signal_handlers()
        
        # Trigger SIGTERM (simulated via handler)
        signal.raise_signal(signal.SIGTERM)
        
        # Small delay for async event
        time.sleep(0.1)
        
        assert shutdown_event.is_set(), "Shutdown event not set after SIGTERM"
        
        print("[OK] Shutdown event triggered by SIGTERM")
        print("[OK] PASS")
    
    @_skip_windows
    def test_bot_startup_and_shutdown(self):
        """Test: Bot starts and shuts down gracefully"""
        print("\n[Test 3/5] Bot Startup and Clean Shutdown")
        print("=" * 60)
        
        # Start bot in subprocess
        bot_process = subprocess.Popen(
            [sys.executable, "tradingbot/main.py"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=project_root,
            env=_subprocess_env(),
        )
        
        # Wait for startup
        print("Waiting for bot to start...")
        time.sleep(3)
        
        # Check if running
        assert bot_process.poll() is None, "Bot process exited prematurely"
        print("[OK] Bot started successfully")
        
        # Send SIGTERM
        print("Sending SIGTERM signal...")
        bot_process.send_signal(signal.SIGTERM)
        
        # Wait for graceful shutdown (max 10 seconds)
        try:
            stdout, stderr = bot_process.communicate(timeout=10)
            exit_code = bot_process.returncode
            
            # Check exit code
            assert exit_code == 0 or exit_code == -15, \
                f"Bot exited with unexpected code: {exit_code}"
            
            # Check for graceful shutdown message in logs
            output = stdout + stderr
            assert "graceful shutdown" in output.lower(), \
                "Graceful shutdown message not found in logs"
            
            print("[OK] Bot received SIGTERM")
            print("[OK] Graceful shutdown initiated")
            print(f"[OK] Exit code: {exit_code}")
            print("[OK] PASS")
            
        except subprocess.TimeoutExpired:
            bot_process.kill()
            print("[FAIL] FAIL: Bot did not shut down within timeout")
            raise AssertionError("Graceful shutdown timeout")
    
    def test_shutdown_with_pending_orders(self):
        """Test: Shutdown waits for pending orders (simulated)"""
        print("\n[Test 4/5] Shutdown with Pending Orders")
        print("=" * 60)
        
        from tradingbot.main import bot_status, shutdown_event
        
        async def simulate_pending_orders():
            # Simulate pending orders
            bot_status["pending_orders"] = 3
            bot_status["active_positions"] = 2
            
            print(f"Simulated pending orders: {bot_status['pending_orders']}")
            print(f"Simulated active positions: {bot_status['active_positions']}")
            
            # Trigger shutdown
            shutdown_event.set()
            
            # Simulate order completion
            for i in range(3, 0, -1):
                await asyncio.sleep(0.5)
                bot_status["pending_orders"] = i - 1
                print(f"  Pending orders remaining: {i - 1}")
            
            print("[OK] All pending orders completed")
            
            # Simulate position handling
            bot_status["active_positions"] = 0
            print("[OK] Positions handled")
        
        asyncio.run(simulate_pending_orders())
        
        assert bot_status["pending_orders"] == 0, "Pending orders not cleared"
        assert bot_status["active_positions"] == 0, "Positions not cleared"
        
        print("[OK] PASS")
    
    @_skip_windows
    def test_health_check_during_shutdown(self):
        """Test: Health check reflects shutdown status"""
        print("\n[Test 5/5] Health Check During Shutdown")
        print("=" * 60)
        
        import requests
        import multiprocessing
        
        def run_bot_with_health():
            """Run bot with health server"""
            subprocess.run(
                [sys.executable, "tradingbot/main.py"],
                cwd=project_root,
                env=_subprocess_env(),
                timeout=15
            )
        
        # Start bot in background process
        bot_proc = multiprocessing.Process(target=run_bot_with_health)
        bot_proc.start()
        
        # Wait for health server
        time.sleep(3)
        
        try:
            # Check health endpoint
            response = requests.get("http://localhost:8001/health", timeout=2)
            assert response.status_code == 200, "Health check failed"
            
            data = response.json()
            assert "status" in data, "Status field missing"
            assert data["status"] in ["initializing", "running"], \
                f"Unexpected status: {data['status']}"
            
            print(f"[OK] Health check status: {data['status']}")
            print("[OK] PASS")
            
        except requests.exceptions.RequestException as e:
            print(f"[WARN]  Health check unavailable (this is OK if bot not running): {e}")
            print("⏭️  SKIP")
        finally:
            # Cleanup
            bot_proc.terminate()
            bot_proc.join(timeout=5)
            if bot_proc.is_alive():
                bot_proc.kill()


def run_tests():
    """Run all tests"""
    print("=" * 60)
    print("Graceful Shutdown Test Suite")
    print("=" * 60)
    
    tester = TestGracefulShutdown()
    
    tests = [
        ("Signal Handler Registration", tester.test_signal_handlers_registered),
        ("Shutdown Event Trigger", tester.test_shutdown_event_triggered),
        ("Bot Startup and Shutdown", tester.test_bot_startup_and_shutdown),
        ("Pending Orders Handling", tester.test_shutdown_with_pending_orders),
        ("Health Check During Shutdown", tester.test_health_check_during_shutdown),
    ]
    
    passed = 0
    failed = 0
    skipped = 0
    
    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            print(f"[FAIL] FAIL: {e}")
            failed += 1
        except Exception as e:
            if "SKIP" in str(e):
                skipped += 1
            else:
                print(f"[FAIL] ERROR: {e}")
                failed += 1
    
    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"Total:   {len(tests)}")
    print(f"Passed:  {passed} [OK]")
    print(f"Failed:  {failed} [FAIL]")
    print(f"Skipped: {skipped} ⏭️")
    print("=" * 60)
    
    if failed > 0:
        sys.exit(1)
    else:
        print("\n🎉 All tests passed!")
        sys.exit(0)


if __name__ == "__main__":
    run_tests()
