#!/usr/bin/env python3
"""
Snapshot Test Runner
====================

Runs snapshot tests and manages snapshot updates

Usage:
    python scripts/run_snapshot_tests.py                # Run tests
    python scripts/run_snapshot_tests.py --update       # Update snapshots
    python scripts/run_snapshot_tests.py --review       # Review changes
"""
import subprocess
import sys
from pathlib import Path
import argparse


def run_snapshot_tests(update: bool = False, review: bool = False):
    """
    Run snapshot tests with optional update/review
    
    Args:
        update: Update snapshots to match current output
        review: Show snapshot diff before updating
    """
    project_root = Path(__file__).parent.parent
    
    print("=" * 70)
    print("📸 Snapshot Test Runner")
    print("=" * 70)
    
    # Build command
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "backend/tests/snapshot/",
        "-v",
        "-m", "snapshot",
        "--tb=short",
    ]
    
    if update:
        cmd.append("--snapshot-update")
        print("\n[WARN]  UPDATE MODE: Snapshots will be updated to match current output")
        print("   Make sure this is intentional!")
        
        # Confirm update
        response = input("\nContinue with snapshot update? (y/N): ")
        if response.lower() != 'y':
            print("[FAIL] Cancelled")
            return 1
    
    if review:
        cmd.append("--snapshot-details")
        print("\n🔍 REVIEW MODE: Showing detailed snapshot differences")
    
    print(f"\nRunning: {' '.join(cmd)}")
    print("=" * 70)
    
    # Run tests
    result = subprocess.run(cmd, cwd=project_root)
    
    print("\n" + "=" * 70)
    
    if result.returncode == 0:
        print("[OK] All snapshot tests passed!")
        
        if not update:
            print("\n💡 API response formats are stable")
    else:
        print("[FAIL] Snapshot test failures detected")
        
        if not update:
            print("\n💡 API response format has changed!")
            print("   Options:")
            print("   1. Fix the code to match expected format")
            print("   2. Update snapshots (if change is intentional):")
            print("      python scripts/run_snapshot_tests.py --update")
    
    return result.returncode


def show_snapshot_diff():
    """Show diff of snapshot changes"""
    project_root = Path(__file__).parent.parent
    snapshot_dir = project_root / "backend" / "tests" / "snapshot" / "__snapshots__"
    
    if not snapshot_dir.exists():
        print("No snapshots found")
        return
    
    print("=" * 70)
    print("📸 Snapshot Files")
    print("=" * 70)
    
    for snapshot_file in snapshot_dir.glob("*.ambr"):
        print(f"\n{snapshot_file.name}:")
        print(f"  Size: {snapshot_file.stat().st_size} bytes")
        print(f"  Modified: {snapshot_file.stat().st_mtime}")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Run snapshot tests for API response validation"
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Update snapshots to match current output"
    )
    parser.add_argument(
        "--review",
        action="store_true",
        help="Show detailed snapshot differences"
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List existing snapshot files"
    )
    
    args = parser.parse_args()
    
    if args.list:
        show_snapshot_diff()
        return 0
    
    exit_code = run_snapshot_tests(
        update=args.update,
        review=args.review
    )
    
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
