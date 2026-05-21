#!/usr/bin/env python3
"""
Chaos Engineering Runner
=========================

Runs chaos experiments to test system resilience

Usage:
    python scripts/run_chaos_tests.py                    # Run all chaos tests
    python scripts/run_chaos_tests.py --scenario db      # Database failure only
    python scripts/run_chaos_tests.py --dry-run          # Show what would run
"""
import subprocess
import sys
from pathlib import Path
import argparse
import time


SCENARIOS = {
    "db": {
        "description": "PostgreSQL failure and recovery",
        "test": "infra_tests/chaos/test_chaos_engineering.py::TestDatabaseFailure",
        "duration": "~2 minutes",
        "impact": "Database queries fail, health check degraded"
    },
    "redis": {
        "description": "Redis failure and graceful degradation",
        "test": "infra_tests/chaos/test_chaos_engineering.py::TestRedisFailure",
        "duration": "~1 minute",
        "impact": "Cache unavailable, requests slower"
    },
    "service": {
        "description": "Service crash and restart",
        "test": "infra_tests/chaos/test_chaos_engineering.py::TestServiceCrash",
        "duration": "~30 seconds",
        "impact": "Service unavailable until restart"
    },
    "circuit": {
        "description": "Circuit breaker activation",
        "test": "infra_tests/chaos/test_chaos_engineering.py::TestCircuitBreaker",
        "duration": "~30 seconds",
        "impact": "Fast-fail after threshold failures"
    }
}


def run_chaos_test(scenario: str = None, dry_run: bool = False):
    """
    Run chaos engineering tests
    
    Args:
        scenario: Specific scenario to run (default: all)
        dry_run: Show what would run without executing
    """
    project_root = Path(__file__).parent.parent
    
    print("=" * 70)
    print("🔥 Chaos Engineering Test Runner")
    print("=" * 70)
    
    if dry_run:
        print("\n[WARN]  DRY RUN MODE - No tests will be executed\n")
    
    # Determine which scenarios to run
    if scenario:
        if scenario not in SCENARIOS:
            print(f"[FAIL] Unknown scenario: {scenario}")
            print(f"Available: {', '.join(SCENARIOS.keys())}")
            return 1
        
        scenarios_to_run = {scenario: SCENARIOS[scenario]}
    else:
        scenarios_to_run = SCENARIOS
    
    # Display scenarios
    print("\n📋 Chaos Scenarios:")
    for name, config in scenarios_to_run.items():
        print(f"\n{name}:")
        print(f"  Description: {config['description']}")
        print(f"  Duration: {config['duration']}")
        print(f"  Impact: {config['impact']}")
    
    if dry_run:
        print("\n[OK] Dry run complete")
        return 0
    
    # Warning
    print("\n" + "=" * 70)
    print("[WARN]  WARNING: Chaos tests will disrupt services!")
    print("=" * 70)
    print("These tests will:")
    print("  • Stop database/Redis containers")
    print("  • Kill running services")
    print("  • Inject network delays")
    print("\nOnly run in development/test environment!")
    print("=" * 70)
    
    response = input("\nContinue with chaos tests? (y/N): ")
    if response.lower() != 'y':
        print("[FAIL] Cancelled")
        return 1
    
    # Run tests
    print("\n" + "=" * 70)
    print("Starting chaos experiments...")
    print("=" * 70 + "\n")
    
    failures = []
    
    for name, config in scenarios_to_run.items():
        print(f"\n{'=' * 70}")
        print(f"🔥 Running: {name}")
        print(f"{'=' * 70}")
        
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            config['test'],
            "-v",
            "-s",  # Show stdout (important for chaos logging)
            "-m", "chaos",
            "--tb=short",
        ]
        
        result = subprocess.run(cmd, cwd=project_root)
        
        if result.returncode != 0:
            failures.append(name)
            print(f"\n[FAIL] {name} test failed")
        else:
            print(f"\n[OK] {name} test passed")
    
    # Summary
    print("\n" + "=" * 70)
    print("📊 Chaos Test Summary")
    print("=" * 70)
    
    print(f"\nTotal scenarios: {len(scenarios_to_run)}")
    print(f"Passed: {len(scenarios_to_run) - len(failures)}")
    print(f"Failed: {len(failures)}")
    
    if failures:
        print(f"\n[FAIL] Failed scenarios: {', '.join(failures)}")
        return 1
    else:
        print("\n[OK] All chaos scenarios passed!")
        print("\n💡 System demonstrated resilience to:")
        for name, config in scenarios_to_run.items():
            print(f"  • {config['description']}")
        return 0


def list_scenarios():
    """List available chaos scenarios"""
    print("=" * 70)
    print("📋 Available Chaos Scenarios")
    print("=" * 70)
    
    for name, config in SCENARIOS.items():
        print(f"\n{name}:")
        print(f"  Description: {config['description']}")
        print(f"  Duration: {config['duration']}")
        print(f"  Impact: {config['impact']}")
        print(f"  Test: {config['test']}")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Run chaos engineering tests"
    )
    parser.add_argument(
        "--scenario",
        choices=list(SCENARIOS.keys()),
        help="Run specific scenario only"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would run without executing"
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
    
    exit_code = run_chaos_test(
        scenario=args.scenario,
        dry_run=args.dry_run
    )
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
