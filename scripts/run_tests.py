#!/usr/bin/env python3
"""
KIS Trading Platform -- 통합 테스트 러너
=========================================

Python + Frontend 모든 테스트를 하나의 진입점으로 실행합니다.

Usage:
    python scripts/run_tests.py                    # Python 로컬 전체
    python scripts/run_tests.py --all              # Python + Frontend 전체
    python scripts/run_tests.py --infra            # Docker 인프라 포함
    python scripts/run_tests.py -c unit            # 카테고리별
    python scripts/run_tests.py -c frontend-e2e    # Frontend Playwright
    python scripts/run_tests.py -s backend         # 서비스별
    python scripts/run_tests.py --list             # 카테고리 목록
"""
import argparse
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


PROJECT_ROOT = Path(__file__).parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"


# ============================================================================
# 카테고리 정의
# ============================================================================

@dataclass
class TestCategory:
    """테스트 카테고리."""

    name: str
    description: str
    needs_infra: bool = False
    # Python 카테고리
    pytest_path: Optional[str] = None
    # Frontend 카테고리
    frontend_cmd: Optional[list[str]] = None


CATEGORIES: list[TestCategory] = [
    # -- Python: Backend --
    TestCategory("unit", "Backend 유닛 (2,398)", pytest_path="backend/tests/unit/"),
    TestCategory("api", "Backend API 라우터 (239)", pytest_path="backend/tests/api/"),
    TestCategory("integration", "Backend 통합 (122)", pytest_path="backend/tests/integration/"),
    TestCategory("e2e", "Backend E2E (65)", pytest_path="backend/tests/e2e/"),
    TestCategory("security", "보안 (22)", pytest_path="backend/tests/security/"),
    TestCategory("property", "Property 기반 (32)", pytest_path="backend/tests/property/"),
    TestCategory("snapshot", "API 스냅샷 (17)", pytest_path="backend/tests/snapshot/"),
    TestCategory("load", "부하/스트레스 (10)", needs_infra=True, pytest_path="backend/tests/load/"),
    TestCategory("structure", "구조 검증 (9)", pytest_path="backend/tests/structure/"),
    # -- Python: 서비스별 --
    TestCategory("crawler", "Crawler (420)", pytest_path="crawler/tests/"),
    TestCategory("shared", "Shared 라이브러리 (629)", pytest_path="shared/tests/"),
    TestCategory("tradingbot", "TradingBot (643)", pytest_path="tradingbot/tests/"),
    TestCategory("infra", "인프라 (Docker 환경)", needs_infra=True, pytest_path="infra_tests/"),
    # -- Frontend --
    TestCategory(
        "frontend-e2e",
        "Frontend Playwright E2E (27 spec)",
        needs_infra=True,
        frontend_cmd=["npx", "playwright", "test"],
    ),
]

# 서비스 그룹
SERVICE_GROUPS: dict[str, list[str]] = {
    "backend": ["unit", "api", "integration", "e2e", "security", "property", "snapshot", "structure"],
    "crawler": ["crawler"],
    "shared": ["shared"],
    "tradingbot": ["tradingbot"],
    "python": [c.name for c in CATEGORIES if c.pytest_path],
    "frontend": ["frontend-e2e"],
    "all": [c.name for c in CATEGORIES],
}


# ============================================================================
# 실행
# ============================================================================

@dataclass
class RunResult:
    """실행 결과."""

    category: str
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    duration: float = 0.0
    returncode: int = 0
    is_frontend: bool = False


def _parse_pytest_summary(output: str) -> tuple[int, int, int]:
    """pytest 출력에서 passed/failed/skipped 추출."""
    passed = failed = skipped = 0
    m = re.search(r"(\d+) passed", output)
    if m:
        passed = int(m.group(1))
    m = re.search(r"(\d+) failed", output)
    if m:
        failed = int(m.group(1))
    m = re.search(r"(\d+) skipped", output)
    if m:
        skipped = int(m.group(1))
    return passed, failed, skipped


def _parse_playwright_summary(output: str) -> tuple[int, int, int]:
    """Playwright 출력에서 passed/failed/skipped 추출."""
    passed = failed = skipped = 0
    m = re.search(r"(\d+) passed", output)
    if m:
        passed = int(m.group(1))
    m = re.search(r"(\d+) failed", output)
    if m:
        failed = int(m.group(1))
    m = re.search(r"(\d+) skipped", output)
    if m:
        skipped = int(m.group(1))
    return passed, failed, skipped


def run_pytest(cat: TestCategory, infra: bool, extra_args: list[str]) -> RunResult:
    """pytest 카테고리 실행."""
    cmd = [sys.executable, "-m", "pytest", cat.pytest_path, "--tb=short", "-q"]
    if infra:
        cmd.append("--run-infra")
    cmd.extend(extra_args)

    start = time.time()
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(PROJECT_ROOT))
    duration = time.time() - start

    output = result.stdout + result.stderr
    passed, failed, skipped = _parse_pytest_summary(output)

    return RunResult(
        category=cat.name,
        passed=passed,
        failed=failed,
        skipped=skipped,
        duration=duration,
        returncode=result.returncode,
    )


def run_frontend(cat: TestCategory) -> RunResult:
    """Frontend 테스트 실행."""
    if not FRONTEND_DIR.exists():
        return RunResult(category=cat.name, returncode=1, is_frontend=True)

    # node_modules 확인
    if not (FRONTEND_DIR / "node_modules").exists():
        print("    [WARN] node_modules 없음. 'cd frontend && npm install' 실행 필요")
        return RunResult(category=cat.name, returncode=1, is_frontend=True)

    start = time.time()
    env = os.environ.copy()

    result = subprocess.run(
        cat.frontend_cmd,
        capture_output=True,
        text=True,
        cwd=str(FRONTEND_DIR),
        env=env,
        shell=(os.name == "nt"),  # Windows에서 npm/npx 실행용
    )
    duration = time.time() - start

    output = result.stdout + result.stderr
    passed, failed, skipped = _parse_playwright_summary(output)

    return RunResult(
        category=cat.name,
        passed=passed,
        failed=failed,
        skipped=skipped,
        duration=duration,
        returncode=result.returncode,
        is_frontend=True,
    )


def run_category(cat: TestCategory, infra: bool, extra_args: list[str]) -> RunResult:
    """카테고리별 실행 분기."""
    if cat.frontend_cmd:
        return run_frontend(cat)
    return run_pytest(cat, infra, extra_args)


# ============================================================================
# 출력
# ============================================================================

def print_header(title: str) -> None:
    """섹션 헤더."""
    print(f"\n{'=' * 70}")
    print(f"  {title}")
    print(f"{'=' * 70}")


def print_results(results: list[RunResult]) -> None:
    """결과 요약 테이블."""
    print_header("테스트 결과 요약")

    total_p = total_f = total_s = 0
    total_dur = 0.0

    print(f"{'카테고리':<16} {'결과':^6} {'Passed':>7} {'Failed':>7} {'Skip':>6} {'시간':>7}")
    print("-" * 56)

    for r in results:
        icon = "[OK]" if r.returncode == 0 else "[!!]"
        status = "PASS" if r.returncode == 0 else "FAIL"
        print(
            f"{icon} {r.category:<13} {status:^6} {r.passed:>7} {r.failed:>7} "
            f"{r.skipped:>6} {r.duration:>6.1f}s"
        )
        total_p += r.passed
        total_f += r.failed
        total_s += r.skipped
        total_dur += r.duration

    print("-" * 56)
    overall = "PASS" if total_f == 0 else "FAIL"
    print(
        f"    {'TOTAL':<13} {overall:^6} {total_p:>7} {total_f:>7} "
        f"{total_s:>6} {total_dur:>6.1f}s"
    )
    print()

    if total_f > 0:
        failed_cats = [r.category for r in results if r.failed > 0 or (r.returncode != 0 and r.passed == 0)]
        print(f"[FAIL] 실패 카테고리: {', '.join(failed_cats)}")
        print(f"       상세: python scripts/run_tests.py -c <카테고리> -- -v --tb=long")
    else:
        print(f"[OK] 전체 {total_p}개 PASSED ({total_s}개 skipped)")


def list_categories() -> None:
    """카테고리 목록 출력."""
    print_header("테스트 카테고리")

    print(f"\n  {'이름':<16} {'인프라':^5} {'유형':^8} {'설명'}")
    print("  " + "-" * 60)
    for cat in CATEGORIES:
        infra = "필요" if cat.needs_infra else "-"
        kind = "Frontend" if cat.frontend_cmd else "Python"
        print(f"  {cat.name:<16} {infra:^5} {kind:^8} {cat.description}")

    print(f"\n  서비스 그룹:")
    for name, cats in SERVICE_GROUPS.items():
        print(f"    {name}: {', '.join(cats)}")
    print()


# ============================================================================
# Main
# ============================================================================

def main() -> int:
    """진입점."""
    parser = argparse.ArgumentParser(
        description="KIS Trading Platform 통합 테스트 러너",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
예시:
  python scripts/run_tests.py                       # Python 로컬 전체
  python scripts/run_tests.py --all                 # Python + Frontend 전체
  python scripts/run_tests.py --infra               # 인프라 포함
  python scripts/run_tests.py -c unit               # 유닛
  python scripts/run_tests.py -c frontend-e2e       # Frontend Playwright
  python scripts/run_tests.py -s backend            # Backend 서비스
  python scripts/run_tests.py --list                # 카테고리 보기
        """,
    )
    parser.add_argument("-c", "--category", help="카테고리 (--list로 확인)")
    parser.add_argument("-s", "--service", choices=SERVICE_GROUPS.keys(), help="서비스 그룹")
    parser.add_argument("--infra", action="store_true", help="인프라 필요 테스트 포함")
    parser.add_argument("--all", action="store_true", help="Python + Frontend 전체")
    parser.add_argument("--list", action="store_true", help="카테고리 목록")
    parser.add_argument("pytest_args", nargs="*", help="추가 pytest 인자 (-- 뒤에)")

    args = parser.parse_args()

    if args.list:
        list_categories()
        return 0

    # 실행 카테고리 결정
    cat_map = {c.name: c for c in CATEGORIES}

    if args.category:
        if args.category not in cat_map:
            print(f"[ERROR] 알 수 없는 카테고리: {args.category}")
            print(f"        --list로 카테고리 확인")
            return 1
        cat_names = [args.category]
    elif args.service:
        cat_names = SERVICE_GROUPS[args.service]
    elif args.all:
        cat_names = [c.name for c in CATEGORIES]
    else:
        # 기본: 인프라 불필요 Python만
        cat_names = [c.name for c in CATEGORIES if not c.needs_infra and c.pytest_path]
        if args.infra:
            cat_names = [c.name for c in CATEGORIES if c.pytest_path]

    # 인프라 없이 인프라 필요 카테고리 필터링
    targets: list[TestCategory] = []
    for name in cat_names:
        cat = cat_map[name]
        if cat.needs_infra and not args.infra:
            # frontend-e2e는 --all 시에도 --infra 없으면 스킵
            if name not in ("e2e",):  # e2e는 부분 실행 가능
                print(f"[SKIP] {name}: --infra 필요")
                continue
        targets.append(cat)

    if not targets:
        print("[ERROR] 실행할 테스트 없음. --list로 카테고리 확인.")
        return 1

    # 실행
    label = ""
    if args.infra:
        label = " (인프라 포함)"
    if any(t.frontend_cmd for t in targets):
        label += " +Frontend"
    print_header(f"KIS Trading Platform 테스트{label}")
    print(f"카테고리: {', '.join(t.name for t in targets)}")

    results: list[RunResult] = []
    for cat in targets:
        kind = "Frontend" if cat.frontend_cmd else "Python"
        print(f"\n--- [{cat.name}] {cat.description} ({kind}) ---")
        result = run_category(cat, args.infra, args.pytest_args or [])
        results.append(result)

        icon = "[OK]" if result.returncode == 0 else "[!!]"
        print(
            f"  {icon} {result.passed} passed, {result.failed} failed, "
            f"{result.skipped} skipped ({result.duration:.1f}s)"
        )

    print_results(results)
    return 1 if any(r.returncode != 0 and r.category != "e2e" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
