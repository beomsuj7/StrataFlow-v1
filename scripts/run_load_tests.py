#!/usr/bin/env python3
"""
Load Test Runner
================

Runs Locust load tests with predefined scenarios

Usage:
    python scripts/run_load_tests.py --scenario market_data
    python scripts/run_load_tests.py --scenario trading
    python scripts/run_load_tests.py --scenario full --users 1000
"""
import subprocess
import sys
from pathlib import Path
import argparse
import time


SCENARIOS = {
    "market_data": {
        "description": "High-frequency market data queries (1000 req/s target)",
        "locustfile": "infra/locust/locustfile.py",
        "users": 1000,
        "spawn_rate": 100,
        "run_time": "5m",
        "host": "http://localhost:8000"
    },
    "trading": {
        "description": "Trading API under load (order submission)",
        "locustfile": "infra/locust/locustfile.py",
        "users": 100,
        "spawn_rate": 10,
        "run_time": "3m",
        "host": "http://localhost:8000"
    },
    "websocket": {
        "description": "WebSocket connection stability (100+ concurrent)",
        "locustfile": "infra/locust/websocket_load.py",
        "users": 100,
        "spawn_rate": 10,
        "run_time": "5m",
        "host": "http://localhost:8000"
    },
    "full": {
        "description": "Full system load test (all endpoints)",
        "locustfile": "infra/locust/locustfile.py",
        "users": 1000,
        "spawn_rate": 50,
        "run_time": "10m",
        "host": "http://localhost:8000"
    }
}


def run_load_test(scenario: str, users: int = None, headless: bool = True):
    """
    Run Locust load test with scenario
    
    Args:
        scenario: Test scenario name
        users: Override user count
        headless: Run without web UI
    """
    project_root = Path(__file__).parent.parent
    
    if scenario not in SCENARIOS:
        print(f"[FAIL] Unknown scenario: {scenario}")
        print(f"Available scenarios: {', '.join(SCENARIOS.keys())}")
        return 1
    
    config = SCENARIOS[scenario]
    
    print("=" * 70)
    print(f"🔥 Starting Load Test: {scenario}")
    print("=" * 70)
    print(f"Description: {config['description']}")
    print(f"Users: {users or config['users']}")
    print(f"Spawn rate: {config['spawn_rate']} users/s")
    print(f"Duration: {config['run_time']}")
    print(f"Target: {config['host']}")
    print("=" * 70)
    
    # Build command
    cmd = [
        sys.executable,
        "-m",
        "locust",
        "-f", config['locustfile'],
        "--host", config['host'],
        "--users", str(users or config['users']),
        "--spawn-rate", str(config['spawn_rate']),
        "--run-time", config['run_time'],
    ]
    
    if headless:
        cmd.append("--headless")
        print("\nRunning in headless mode (no web UI)")
    else:
        print("\n🌐 Web UI will be available at: http://localhost:8089")
    
    print(f"\nCommand: {' '.join(cmd)}")
    print("=" * 70)
    
    # Check if backend is running
    import requests
    try:
        response = requests.get(f"{config['host']}/health", timeout=5)
        print(f"[OK] Backend is running (status: {response.status_code})")
    except requests.exceptions.RequestException:
        print(f"[WARN]  Warning: Could not reach {config['host']}/health")
        print("   Make sure the backend service is running!")
        
        response = input("\nContinue anyway? (y/N): ")
        if response.lower() != 'y':
            print("[FAIL] Cancelled")
            return 1
    
    print("\n" + "=" * 70)
    print("Starting load test...")
    print("=" * 70 + "\n")
    
    # Run load test
    result = subprocess.run(cmd, cwd=project_root)
    
    return result.returncode


def list_scenarios():
    """List available load test scenarios"""
    print("=" * 70)
    print("📋 Available Load Test Scenarios")
    print("=" * 70)
    
    for name, config in SCENARIOS.items():
        print(f"\n{name}:")
        print(f"  Description: {config['description']}")
        print(f"  Users: {config['users']}")
        print(f"  Duration: {config['run_time']}")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Run Locust load tests"
    )
    parser.add_argument(
        "--scenario",
        choices=list(SCENARIOS.keys()),
        default="market_data",
        help="Load test scenario to run"
    )
    parser.add_argument(
        "--users",
        type=int,
        help="Override number of users"
    )
    parser.add_argument(
        "--web-ui",
        action="store_true",
        help="Run with web UI (default: headless)"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List available scenarios"
    )
    
    args = parser.parse_args()
    
    if args.list:
        list_scenarios()
        return 0
    
    exit_code = run_load_test(
        scenario=args.scenario,
        users=args.users,
        headless=not args.web_ui
    )
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
