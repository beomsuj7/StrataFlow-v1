#!/usr/bin/env python3
"""
Property-based Test Runner
===========================

Runs Hypothesis property-based tests with statistics

Usage:
    python scripts/run_property_tests.py                   # Run all property tests
    python scripts/run_property_tests.py --verbose         # Detailed output
    python scripts/run_property_tests.py --examples 500    # More test cases
"""
import subprocess
import sys
from pathlib import Path
import argparse


def run_property_tests(verbose: bool = False, max_examples: int = 200):
    """
    Run property-based tests with Hypothesis
    
    Args:
        verbose: Show detailed test output
        max_examples: Number of random test cases per property
    """
    project_root = Path(__file__).parent.parent
    
    print("=" * 70)
    print("🔬 Property-based Test Runner (Hypothesis)")
    print("=" * 70)
    print(f"\nMax examples per test: {max_examples}")
    print("Hypothesis will generate random test data to find edge cases")
    
    # Build command
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "backend/tests/property/",
        "-m", "property",
        "--hypothesis-show-statistics",
        "--tb=short",
    ]
    
    if verbose:
        cmd.append("-v")
    else:
        cmd.append("-q")
    
    # Set max examples via environment variable
    import os
    os.environ['HYPOTHESIS_MAX_EXAMPLES'] = str(max_examples)
    
    print(f"\nRunning: {' '.join(cmd)}")
    print("=" * 70)
    
    # Run tests
    result = subprocess.run(cmd, cwd=project_root)
    
    print("\n" + "=" * 70)
    
    if result.returncode == 0:
        print("[OK] All property tests passed!")
        print("\n💡 Hypothesis successfully validated invariants across random inputs")
        print("   No edge cases or counterexamples found")
    else:
        print("[FAIL] Property test failures detected")
        print("\n💡 Hypothesis found a counterexample that violates an invariant!")
        print("   Check the output above for:")
        print("   1. The failing property test")
        print("   2. The specific input values that caused failure")
        print("   3. Hypothesis will try to shrink the failing case to minimal example")
    
    return result.returncode


def show_property_stats():
    """Show statistics from previous property test run"""
    project_root = Path(__file__).parent.parent
    hypothesis_dir = project_root / ".hypothesis"
    
    if not hypothesis_dir.exists():
        print("No Hypothesis statistics found")
        print("Run property tests first to generate statistics")
        return
    
    print("=" * 70)
    print("📊 Hypothesis Statistics")
    print("=" * 70)
    
    examples_db = hypothesis_dir / "examples"
    if examples_db.exists():
        print(f"\nExamples database: {examples_db}")
        print(f"Size: {examples_db.stat().st_size} bytes")
    
    print("\nHypothesis saves examples that:")
    print("  • Previously failed (to prevent regressions)")
    print("  • Are interesting edge cases")
    print("  • Cover boundary conditions")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Run property-based tests with Hypothesis"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show detailed test output"
    )
    parser.add_argument(
        "--examples",
        type=int,
        default=200,
        help="Number of random examples per test (default: 200)"
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Show Hypothesis statistics from previous runs"
    )
    
    args = parser.parse_args()
    
    if args.stats:
        show_property_stats()
        return 0
    
    exit_code = run_property_tests(
        verbose=args.verbose,
        max_examples=args.examples
    )
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
