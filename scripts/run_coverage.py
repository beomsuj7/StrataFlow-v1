#!/usr/bin/env python3
"""
Unit Test Coverage Report Generator
====================================

Measures unit test coverage for core business logic:
- Trading strategies (tradingbot/app/strategies/)
- Calculators (backend/app/application/services/)
- Order validation
- Position management
- Risk management

Target: 80%+ coverage for critical business logic

Usage:
    python scripts/run_coverage.py
    python scripts/run_coverage.py --html
    python scripts/run_coverage.py --target 80
"""
import subprocess
import sys
from pathlib import Path
import argparse
import json


def run_coverage(html_report: bool = False, target_coverage: int = 80):
    """
    Run pytest with coverage measurement
    
    Args:
        html_report: Generate HTML coverage report
        target_coverage: Minimum required coverage percentage
    
    Returns:
        Exit code (0 = success, 1 = coverage below target)
    """
    project_root = Path(__file__).parent.parent
    
    print("=" * 70)
    print("📊 Unit Test Coverage Report")
    print("=" * 70)
    print(f"\nTarget Coverage: {target_coverage}%")
    print(f"Project Root: {project_root}")
    print()
    
    # Core business logic modules to measure
    coverage_modules = [
        "tradingbot/app/strategies",
        "backend/app/application/services/tax_and_fee_calculator.py",
        "backend/app/application/services/order_validator.py",
        "backend/app/application/services/position_manager.py",
        "backend/app/application/services/risk_manager.py",
        "shared/core",
    ]
    
    # Build coverage command
    coverage_args = []
    for module in coverage_modules:
        coverage_args.extend(["--cov=" + module])
    
    # Add coverage options
    coverage_args.extend([
        "--cov-report=term-missing",  # Show missing lines in terminal
        "--cov-report=json",           # Generate JSON for parsing
        f"--cov-fail-under={target_coverage}",  # Fail if below target
    ])
    
    if html_report:
        coverage_args.append("--cov-report=html")
        print("📈 HTML report will be generated at: htmlcov/index.html\n")
    
    # Run pytest with coverage
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        *coverage_args,
        "backend/tests/unit/",           # Backend unit tests
        "tradingbot/tests/unit/",        # Tradingbot unit tests
        "shared/tests/",                  # Shared library tests
        "-v",                             # Verbose output
        "--tb=short",                     # Short traceback
    ]
    
    print("Running command:")
    print(" ".join(cmd))
    print("\n" + "=" * 70)
    
    result = subprocess.run(cmd, cwd=project_root)
    
    # Parse coverage results
    coverage_json_path = project_root / "coverage.json"
    
    if coverage_json_path.exists():
        try:
            with open(coverage_json_path) as f:
                coverage_data = json.load(f)
            
            total_coverage = coverage_data.get("totals", {}).get("percent_covered", 0)
            
            print("\n" + "=" * 70)
            print("📊 Coverage Summary")
            print("=" * 70)
            
            # Print per-file coverage
            files = coverage_data.get("files", {})
            sorted_files = sorted(
                files.items(),
                key=lambda x: x[1]["summary"]["percent_covered"]
            )
            
            print("\nPer-File Coverage (sorted by coverage %):\n")
            print(f"{'File':<60} {'Coverage':>8}")
            print("-" * 70)
            
            for file_path, file_data in sorted_files:
                # Shorten path for readability
                short_path = file_path.replace(str(project_root) + "\\", "")
                coverage_pct = file_data["summary"]["percent_covered"]
                
                # Color code based on coverage
                if coverage_pct >= target_coverage:
                    marker = "[OK]"
                elif coverage_pct >= target_coverage * 0.8:
                    marker = "[WARN] "
                else:
                    marker = "[FAIL]"
                
                print(f"{marker} {short_path:<57} {coverage_pct:>6.1f}%")
            
            print("-" * 70)
            print(f"{'TOTAL COVERAGE':<60} {total_coverage:>6.1f}%")
            print("=" * 70)
            
            if total_coverage >= target_coverage:
                print(f"\n[OK] SUCCESS: Coverage {total_coverage:.1f}% meets target {target_coverage}%")
                return 0
            else:
                gap = target_coverage - total_coverage
                print(f"\n[FAIL] FAIL: Coverage {total_coverage:.1f}% below target {target_coverage}%")
                print(f"   Need {gap:.1f}% more coverage")
                return 1
                
        except Exception as e:
            print(f"\n[WARN]  Failed to parse coverage.json: {e}")
            return result.returncode
    
    return result.returncode


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Run unit tests with coverage measurement"
    )
    parser.add_argument(
        "--html",
        action="store_true",
        help="Generate HTML coverage report"
    )
    parser.add_argument(
        "--target",
        type=int,
        default=80,
        help="Target coverage percentage (default: 80)"
    )
    
    args = parser.parse_args()
    
    exit_code = run_coverage(
        html_report=args.html,
        target_coverage=args.target
    )
    
    if exit_code != 0:
        print("\n💡 Tips to improve coverage:")
        print("   1. Add unit tests for uncovered functions")
        print("   2. Test edge cases and error paths")
        print("   3. Mock external dependencies")
        print("   4. Focus on business logic (strategies, calculators)")
        print("\n📚 Run tests: pytest backend/tests/unit/ -v")
        print("📊 View coverage: open htmlcov/index.html")
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
