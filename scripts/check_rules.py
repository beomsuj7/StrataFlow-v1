"""
check_rules.py — 로컬 개발자용 원클릭 전체 규칙 검증 스크립트.

DevelopingRule.md의 모든 자동화 가능한 규칙을 한 번에 검증한다.
커밋 전 반드시 실행 권장.

Usage:
    python scripts/check_rules.py              # 전체 검사
    python scripts/check_rules.py --quick      # 빠른 검사 (lint + architecture만)
    python scripts/check_rules.py --fix        # 자동 수정 가능한 항목 수정
    python scripts/check_rules.py --frontend   # 프론트엔드 포함
"""

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_APP = PROJECT_ROOT / "backend" / "app"
CRAWLER_APP = PROJECT_ROOT / "crawler" / "app"
TRADINGBOT_APP = PROJECT_ROOT / "tradingbot" / "app"
SHARED_DIR = PROJECT_ROOT / "shared"
FRONTEND_DIR = PROJECT_ROOT / "frontend"

MAX_FILE_LINES = 600
MAX_TEST_FILE_LINES = 500

SKIP_PATTERNS = {"__pycache__", ".venv", "venv", "node_modules", ".git", "migrations"}

# ============================================================================
# Colors
# ============================================================================

class Color:
    """ANSI color codes."""
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    RESET = "\033[0m"


def _safe_print(msg: str) -> None:
    """Print with fallback for encoding issues."""
    try:
        print(msg)
    except UnicodeEncodeError:
        print(msg.encode("ascii", errors="replace").decode("ascii"))


def ok(msg: str) -> None:
    _safe_print(f"  {Color.GREEN}[OK]{Color.RESET} {msg}")


def fail(msg: str) -> None:
    _safe_print(f"  {Color.RED}[FAIL]{Color.RESET} {msg}")


def warn(msg: str) -> None:
    _safe_print(f"  {Color.YELLOW}[WARN]{Color.RESET} {msg}")


def header(msg: str) -> None:
    _safe_print(f"\n{Color.BOLD}{Color.BLUE}>> {msg}{Color.RESET}")


# ============================================================================
# File Iterators
# ============================================================================

def iter_python_files(*dirs: Path) -> list[Path]:
    """Iterate all .py files in given directories."""
    files = []
    for d in dirs:
        if not d.exists():
            continue
        for py_file in d.rglob("*.py"):
            if any(part in SKIP_PATTERNS for part in py_file.parts):
                continue
            files.append(py_file)
    return files


def iter_production_files() -> list[Path]:
    """All production (non-test) Python files."""
    return [
        f for f in iter_python_files(BACKEND_APP, CRAWLER_APP, TRADINGBOT_APP, SHARED_DIR)
        if "/tests/" not in f.as_posix() and "\\tests\\" not in str(f)
    ]


def iter_test_files() -> list[Path]:
    """All test Python files."""
    test_dirs = [
        PROJECT_ROOT / "backend" / "tests",
        PROJECT_ROOT / "crawler" / "tests",
        PROJECT_ROOT / "tradingbot" / "tests",
        PROJECT_ROOT / "shared" / "tests",
    ]
    return iter_python_files(*test_dirs)


def rel(path: Path) -> str:
    """Relative path from project root."""
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


# ============================================================================
# Rule Checks
# ============================================================================

def check_ap01_sys_path() -> list[str]:
    """AP-01: sys.path.insert() / sys.path.append() 금지."""
    pattern = re.compile(r"sys\.path\.(insert|append)\s*\(")
    violations = []
    for f in iter_production_files():
        source = f.read_text(encoding="utf-8", errors="ignore")
        for line_num, line in enumerate(source.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            if pattern.search(line):
                violations.append(f"{rel(f)}:{line_num}")
    return violations


def check_ap02_global() -> list[str]:
    """AP-02: global 키워드 금지."""
    violations = []
    for f in iter_production_files():
        try:
            source = f.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(f))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Global):
                violations.append(f"{rel(f)}:{node.lineno} → global {', '.join(node.names)}")
    return violations


def check_ap05_cross_service() -> list[str]:
    """AP-05: 타 서비스 import 금지."""
    rules = {
        "backend": ["crawler.app", "tradingbot.app"],
        "crawler": ["backend.app", "tradingbot.app"],
        "tradingbot": ["backend.app", "crawler.app"],
        "shared": ["backend.app", "crawler.app", "tradingbot.app"],
    }
    violations = []
    for service, forbidden in rules.items():
        service_dir = PROJECT_ROOT / service
        if not service_dir.exists():
            continue
        for f in iter_python_files(service_dir):
            if "/tests/" in f.as_posix() or "\\tests\\" in str(f):
                continue
            try:
                source = f.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source, filename=str(f))
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                module_name = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        module_name = alias.name
                elif isinstance(node, ast.ImportFrom) and node.module:
                    module_name = node.module
                if module_name:
                    for prefix in forbidden:
                        if module_name.startswith(prefix):
                            violations.append(f"{rel(f)}:{node.lineno} → {module_name}")
    return violations


def check_ap06_print() -> list[str]:
    """AP-06: print() 디버깅 금지."""
    allowed_files = {"__main__.py", "cli.py"}
    violations = []
    for f in iter_production_files():
        if f.name in allowed_files:
            continue
        try:
            source = f.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(f))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "print"
            ):
                violations.append(f"{rel(f)}:{node.lineno}")
    return violations


def check_ap12_file_lines() -> list[str]:
    """AP-12: 파일 줄 수 제한."""
    violations = []
    for f in iter_production_files():
        try:
            lines = len(f.read_text(encoding="utf-8", errors="ignore").splitlines())
        except Exception:
            continue
        if lines > MAX_FILE_LINES:
            violations.append(f"{rel(f)}: {lines}줄 (최대 {MAX_FILE_LINES})")

    for f in iter_test_files():
        try:
            lines = len(f.read_text(encoding="utf-8", errors="ignore").splitlines())
        except Exception:
            continue
        if lines > MAX_TEST_FILE_LINES:
            violations.append(f"{rel(f)}: {lines}줄 (최대 {MAX_TEST_FILE_LINES})")
    return violations


def check_ap15_utcnow() -> list[str]:
    """AP-15: datetime.utcnow() 금지."""
    pattern = re.compile(r"\.utcnow\s*\(")
    violations = []
    for f in iter_production_files():
        source = f.read_text(encoding="utf-8", errors="ignore")
        for line_num, line in enumerate(source.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            if pattern.search(line):
                violations.append(f"{rel(f)}:{line_num}")
    return violations


def check_domain_boundary() -> list[str]:
    """domain/ 에서 인프라 import 금지."""
    forbidden = ["sqlalchemy", "redis", "httpx", "aiohttp", "requests", "fastapi", "elasticsearch"]
    domain_dir = BACKEND_APP / "domain"
    if not domain_dir.exists():
        return []
    violations = []
    for f in iter_python_files(domain_dir):
        try:
            source = f.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(f))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            mod = None
            if isinstance(node, ast.Import):
                for alias in node.names:
                    mod = alias.name
            elif isinstance(node, ast.ImportFrom) and node.module:
                mod = node.module
            if mod:
                for fb in forbidden:
                    if mod == fb or mod.startswith(f"{fb}."):
                        violations.append(f"{rel(f)}:{node.lineno} → {mod}")
    return violations


def check_ap09_bare_except() -> list[str]:
    """AP-09: except Exception: pass 금지."""
    violations = []
    for f in iter_production_files():
        try:
            source = f.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(f))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                if (
                    len(node.body) == 1
                    and isinstance(node.body[0], ast.Pass)
                    and node.type is not None
                    and isinstance(node.type, ast.Name)
                    and node.type.id == "Exception"
                ):
                    violations.append(f"{rel(f)}:{node.lineno}")
    return violations


# ============================================================================
# External Tool Runners
# ============================================================================

def run_ruff(fix: bool = False) -> bool:
    """Run ruff linter."""
    cmd = [sys.executable, "-m", "ruff", "check", "."]
    if fix:
        cmd.append("--fix")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        _safe_print(result.stdout[:2000] if result.stdout else "")
        return False
    return True


def run_ruff_format(fix: bool = False) -> bool:
    """Run ruff formatter check."""
    cmd = [sys.executable, "-m", "ruff", "format"]
    if not fix:
        cmd.append("--check")
    cmd.append(".")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        _safe_print(result.stdout[:2000] if result.stdout else "")
        return False
    return True


def run_mypy() -> bool:
    """Run mypy on backend."""
    cmd = [sys.executable, "-m", "mypy", "backend/app", "--ignore-missing-imports", "--no-error-summary"]
    result = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        lines = (result.stdout or "").strip().splitlines()
        for line in lines[:15]:
            _safe_print(f"    {line}")
        if len(lines) > 15:
            _safe_print(f"    ... and {len(lines) - 15} more")
        return False
    return True


def run_eslint() -> bool:
    """Run ESLint on frontend."""
    if not (FRONTEND_DIR / "node_modules").exists():
        warn("frontend/node_modules not found -- run npm install first")
        return True  # Skip, don't fail
    cmd = ["npx", "next", "lint"]
    result = subprocess.run(cmd, cwd=FRONTEND_DIR, capture_output=True, text=True, shell=True)
    if result.returncode != 0:
        _safe_print(result.stdout[:2000] if result.stdout else "")
        return False
    return True


def run_structure_tests() -> bool:
    """Run architecture structure tests."""
    cmd = [
        sys.executable, "-m", "pytest",
        "backend/tests/structure/",
        "-v", "--tb=short", "-q",
    ]
    result = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        _safe_print(result.stdout[:3000] if result.stdout else "")
        return False
    return True


# ============================================================================
# Main
# ============================================================================

def main() -> int:
    parser = argparse.ArgumentParser(description="DevelopingRule.md 전체 규칙 검증")
    parser.add_argument("--quick", action="store_true", help="빠른 검사 (lint + architecture만)")
    parser.add_argument("--fix", action="store_true", help="자동 수정 가능한 항목 수정")
    parser.add_argument("--frontend", action="store_true", help="프론트엔드 ESLint 포함")
    args = parser.parse_args()

    total_violations = 0
    total_checks = 0
    passed = 0

    _safe_print(f"{Color.BOLD}{'=' * 60}")
    _safe_print("  DevelopingRule.md Rules Checker")
    _safe_print(f"{'=' * 60}{Color.RESET}")

    # ---- Anti-Pattern Checks ----
    checks = [
        ("AP-01: sys.path 조작 금지", check_ap01_sys_path),
        ("AP-02: global 변수 금지", check_ap02_global),
        ("AP-05: 타 서비스 import 금지", check_ap05_cross_service),
        ("AP-06: print() 디버깅 금지", check_ap06_print),
        ("AP-09: except Exception: pass 금지", check_ap09_bare_except),
        ("AP-12: 파일 줄 수 초과 금지", check_ap12_file_lines),
        ("AP-15: datetime.utcnow() 금지", check_ap15_utcnow),
        ("아키텍처: domain/ 인프라 import 금지", check_domain_boundary),
    ]

    header("Anti-Pattern & Architecture 검사")
    for name, check_fn in checks:
        total_checks += 1
        violations = check_fn()
        if violations:
            fail(f"{name} — {len(violations)}건 위반")
            for v in violations[:5]:
                print(f"      {v}")
            if len(violations) > 5:
                print(f"      ... 외 {len(violations) - 5}건")
            total_violations += len(violations)
        else:
            ok(name)
            passed += 1

    # ---- Ruff Lint ----
    header("Ruff Lint 검사")
    total_checks += 1
    if run_ruff(fix=args.fix):
        ok("ruff check 통과")
        passed += 1
    else:
        fail("ruff check 실패")
        total_violations += 1

    # ---- Ruff Format ----
    header("Ruff Format 검사")
    total_checks += 1
    if run_ruff_format(fix=args.fix):
        ok("ruff format 통과")
        passed += 1
    else:
        fail("ruff format 불일치 (--fix로 자동 수정 가능)")
        total_violations += 1

    if not args.quick:
        # ---- Mypy ----
        header("Mypy 타입 검사")
        total_checks += 1
        if run_mypy():
            ok("mypy 통과")
            passed += 1
        else:
            fail("mypy 타입 에러 발견")
            total_violations += 1

        # ---- Structure Tests ----
        header("Structure 테스트")
        total_checks += 1
        if run_structure_tests():
            ok("structure 테스트 통과")
            passed += 1
        else:
            fail("structure 테스트 실패")
            total_violations += 1

    if args.frontend:
        header("Frontend ESLint 검사")
        total_checks += 1
        if run_eslint():
            ok("ESLint 통과")
            passed += 1
        else:
            fail("ESLint 에러 발견")
            total_violations += 1

    # ---- Summary ----
    _safe_print(f"\n{Color.BOLD}{'=' * 60}")
    _safe_print(f"  Result: {passed}/{total_checks} passed")
    if total_violations > 0:
        _safe_print(f"  {Color.RED}Violations: {total_violations}{Color.RESET}")
    else:
        _safe_print(f"  {Color.GREEN}All rules passed!{Color.RESET}")
    _safe_print(f"{'=' * 60}{Color.RESET}")

    return 1 if total_violations > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
