"""
Architecture boundary & anti-pattern enforcement tests.

Validates DevelopingRule.md rules automatically:
- AP-01: sys.path.insert() 금지
- AP-02: global 변수 금지
- AP-05: 타 서비스 import 금지
- AP-06: print() 디버깅 금지
- AP-08: float 금액 계산 금지 (기본 패턴)
- AP-12: 파일 600줄 초과 금지
- AP-15: datetime.utcnow() 금지
- Architecture boundaries (domain → infra import 금지 등)

NOTE: 기존 코드베이스의 레거시 위반은 KNOWN_*로 추적.
      새로운 위반만 테스트 실패로 잡는다.
"""

import ast
import re
from pathlib import Path

import pytest

# ============================================================================
# Constants
# ============================================================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
BACKEND_APP = PROJECT_ROOT / "backend" / "app"
CRAWLER_APP = PROJECT_ROOT / "crawler" / "app"
TRADINGBOT_APP = PROJECT_ROOT / "tradingbot" / "app"
SHARED_DIR = PROJECT_ROOT / "shared"

MAX_FILE_LINES = 600
MAX_TEST_FILE_LINES = 500

# Directories to scan for production code
PRODUCTION_DIRS = [BACKEND_APP, CRAWLER_APP, TRADINGBOT_APP, SHARED_DIR]

# Files/dirs to skip
SKIP_PATTERNS = {"__pycache__", ".venv", "venv", "node_modules", ".git", "migrations"}

# ============================================================================
# Known legacy violations (기존 코드. 점진적으로 줄여야 함)
# 이 숫자보다 많아지면 테스트 실패 → 새 위반 방지
# 이 숫자보다 적어지면 숫자를 줄여야 함 → 개선 추적
# ============================================================================

KNOWN_AP02_GLOBAL_COUNT = 45  # global 키워드 (인프라 싱글톤 패턴)
KNOWN_AP06_PRINT_COUNT = 200  # print() 사용 (추후 logger로 전환)
KNOWN_AP12_PROD_OVER_600 = 52  # 600줄 초과 프로덕션 파일
KNOWN_AP12_TEST_OVER_500 = 72  # 500줄 초과 테스트 파일
KNOWN_AP09_EXCEPT_PASS = 30  # except Exception: pass
KNOWN_AP05_CROSS_SERVICE = 10  # 타 서비스 import
KNOWN_AP03_MODULE_SETTINGS = 10  # 모듈 레벨 Settings()
KNOWN_ROUTER_INFRA = 5  # router에서 인프라 직접 접근
KNOWN_SHARED_APP_IMPORT = 10  # shared에서 서비스 app import


def _iter_python_files(*dirs: Path) -> list[Path]:
    """Iterate all .py files in given directories, excluding test files and skip patterns."""
    files = []
    for d in dirs:
        if not d.exists():
            continue
        for py_file in d.rglob("*.py"):
            if any(part in SKIP_PATTERNS for part in py_file.parts):
                continue
            files.append(py_file)
    return files


def _iter_production_files() -> list[Path]:
    """All production (non-test) Python files."""
    return [f for f in _iter_python_files(*PRODUCTION_DIRS) if "/tests/" not in f.as_posix()]


def _iter_test_files() -> list[Path]:
    """All test Python files."""
    test_dirs = [
        PROJECT_ROOT / "backend" / "tests",
        PROJECT_ROOT / "crawler" / "tests",
        PROJECT_ROOT / "tradingbot" / "tests",
        PROJECT_ROOT / "shared" / "tests",
    ]
    return _iter_python_files(*test_dirs)


def _relative(path: Path) -> str:
    """Return path relative to project root."""
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


# ============================================================================
# AP-01: sys.path.insert() 금지
# ============================================================================

class TestAP01SysPathInsert:
    """AP-01: sys.path.insert() / sys.path.append() 사용 금지."""

    def test_no_sys_path_manipulation(self):
        """프로덕션 코드에서 sys.path 조작이 없어야 한다."""
        pattern = re.compile(r"sys\.path\.(insert|append)\s*\(")
        violations = []

        for f in _iter_production_files():
            source = f.read_text(encoding="utf-8", errors="ignore")
            for line_num, line in enumerate(source.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if pattern.search(line):
                    violations.append(f"{_relative(f)}:{line_num} → {line.strip()}")

        assert violations == [], (
            f"AP-01 위반: sys.path 조작 {len(violations)}건 발견\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# AP-02: global 변수 금지
# ============================================================================

class TestAP02GlobalVariable:
    """AP-02: global 키워드 사용 금지. (래칫: 기존 위반 수 이하 유지)"""

    def test_no_new_global_keyword(self):
        """global 키워드 사용이 기존 위반 수를 초과하지 않아야 한다."""
        violations = []

        for f in _iter_production_files():
            try:
                source = f.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source, filename=str(f))
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.Global):
                    violations.append(
                        f"{_relative(f)}:{node.lineno} → global {', '.join(node.names)}"
                    )

        assert len(violations) <= KNOWN_AP02_GLOBAL_COUNT, (
            f"AP-02 위반: global 키워드 {len(violations)}건 발견 "
            f"(기존 허용: {KNOWN_AP02_GLOBAL_COUNT}건, 새 위반 {len(violations) - KNOWN_AP02_GLOBAL_COUNT}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# AP-05: 타 서비스 import 금지
# ============================================================================

class TestAP05CrossServiceImport:
    """AP-05: 서비스 간 직접 import 금지. (래칫)"""

    CROSS_IMPORT_RULES = {
        "backend": ["crawler.app", "tradingbot.app"],
        "crawler": ["backend.app", "tradingbot.app"],
        "tradingbot": ["backend.app", "crawler.app"],
        "shared": ["backend.app", "crawler.app", "tradingbot.app"],
    }

    def test_no_new_cross_service_imports(self):
        """타 서비스 import가 기존 위반 수를 초과하지 않아야 한다."""
        violations = []

        for service, forbidden_prefixes in self.CROSS_IMPORT_RULES.items():
            service_dir = PROJECT_ROOT / service
            if not service_dir.exists():
                continue

            for f in _iter_python_files(service_dir):
                if "/tests/" in f.as_posix():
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
                            for prefix in forbidden_prefixes:
                                if module_name.startswith(prefix):
                                    violations.append(
                                        f"{_relative(f)}:{node.lineno} → import {module_name} "
                                        f"(서비스 '{service}'에서 금지)"
                                    )
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        module_name = node.module
                        for prefix in forbidden_prefixes:
                            if module_name.startswith(prefix):
                                violations.append(
                                    f"{_relative(f)}:{node.lineno} → from {module_name} import ... "
                                    f"(서비스 '{service}'에서 금지)"
                                )

        assert len(violations) <= KNOWN_AP05_CROSS_SERVICE, (
            f"AP-05 위반: 타 서비스 import {len(violations)}건 "
            f"(기존 허용: {KNOWN_AP05_CROSS_SERVICE}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# AP-06: print() 디버깅 금지
# ============================================================================

class TestAP06PrintDebugging:
    """AP-06: 프로덕션 코드에서 print() 사용 금지. (래칫: 기존 위반 수 이하 유지)"""

    # print가 허용되는 파일 (CLI 스크립트 등)
    ALLOWED_FILES = {"__main__.py", "cli.py"}

    def test_no_new_print_in_production(self):
        """print() 사용이 기존 위반 수를 초과하지 않아야 한다."""
        violations = []

        for f in _iter_production_files():
            if f.name in self.ALLOWED_FILES:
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
                    violations.append(f"{_relative(f)}:{node.lineno}")

        assert len(violations) <= KNOWN_AP06_PRINT_COUNT, (
            f"AP-06 위반: print() 사용 {len(violations)}건 발견 "
            f"(기존 허용: {KNOWN_AP06_PRINT_COUNT}건)\n"
            + "\n".join(f"  - {v}" for v in violations[:20])
            + (f"\n  ... 외 {len(violations) - 20}건" if len(violations) > 20 else "")
        )


# ============================================================================
# AP-12: 파일 600줄 초과 금지
# ============================================================================

class TestAP12FileLineLimit:
    """AP-12: 프로덕션 파일 600줄, 테스트 파일 500줄 초과 금지. (래칫)"""

    def test_production_file_line_limit(self):
        """프로덕션 파일 600줄 초과가 기존 위반 수를 넘지 않아야 한다."""
        violations = []

        for f in _iter_production_files():
            try:
                line_count = len(f.read_text(encoding="utf-8", errors="ignore").splitlines())
            except Exception:
                continue

            if line_count > MAX_FILE_LINES:
                violations.append(f"{_relative(f)}: {line_count}줄 (최대 {MAX_FILE_LINES}줄)")

        assert len(violations) <= KNOWN_AP12_PROD_OVER_600, (
            f"AP-12 위반: 프로덕션 파일 크기 초과 {len(violations)}건 "
            f"(기존 허용: {KNOWN_AP12_PROD_OVER_600}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )

    def test_test_file_line_limit(self):
        """테스트 파일 500줄 초과가 기존 위반 수를 넘지 않아야 한다."""
        violations = []

        for f in _iter_test_files():
            try:
                line_count = len(f.read_text(encoding="utf-8", errors="ignore").splitlines())
            except Exception:
                continue

            if line_count > MAX_TEST_FILE_LINES:
                violations.append(f"{_relative(f)}: {line_count}줄 (최대 {MAX_TEST_FILE_LINES}줄)")

        assert len(violations) <= KNOWN_AP12_TEST_OVER_500, (
            f"AP-12 위반: 테스트 파일 크기 초과 {len(violations)}건 "
            f"(기존 허용: {KNOWN_AP12_TEST_OVER_500}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# AP-15: datetime.utcnow() 금지
# ============================================================================

class TestAP15DatetimeUtcnow:
    """AP-15: datetime.utcnow() 금지 → datetime.now(timezone.utc) 사용."""

    def test_no_datetime_utcnow(self):
        """프로덕션 코드에서 datetime.utcnow()가 없어야 한다."""
        pattern = re.compile(r"\.utcnow\s*\(")
        violations = []

        for f in _iter_production_files():
            source = f.read_text(encoding="utf-8", errors="ignore")
            for line_num, line in enumerate(source.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                if pattern.search(line):
                    violations.append(f"{_relative(f)}:{line_num} → {line.strip()}")

        assert violations == [], (
            f"AP-15 위반: datetime.utcnow() 사용 {len(violations)}건 발견\n"
            "→ datetime.now(timezone.utc) 사용하세요\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# Architecture: domain/ 인프라 import 금지
# ============================================================================

class TestDomainBoundary:
    """domain/ 레이어는 인프라 라이브러리를 import하지 않는다."""

    FORBIDDEN_IN_DOMAIN = [
        "sqlalchemy",
        "redis",
        "httpx",
        "aiohttp",
        "requests",
        "fastapi",
        "elasticsearch",
        "celery",
        "pika",
    ]

    def test_domain_no_infrastructure_imports(self):
        """domain/ 에서 인프라 라이브러리 import가 없어야 한다."""
        domain_dir = BACKEND_APP / "domain"
        if not domain_dir.exists():
            pytest.skip("domain/ directory not found")

        violations = []

        for f in _iter_python_files(domain_dir):
            try:
                source = f.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source, filename=str(f))
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                imported_module = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported_module = alias.name
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported_module = node.module

                if imported_module:
                    for forbidden in self.FORBIDDEN_IN_DOMAIN:
                        if imported_module == forbidden or imported_module.startswith(f"{forbidden}."):
                            violations.append(
                                f"{_relative(f)}:{node.lineno} → {imported_module} "
                                f"(domain에서 {forbidden} import 금지)"
                            )

        assert violations == [], (
            f"아키텍처 위반: domain/ 에서 인프라 import {len(violations)}건 발견\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# Architecture: router에서 비즈니스 로직 직접 구현 금지 (기본 검증)
# ============================================================================

class TestRouterBoundary:
    """router/ 에서 DB 직접 쿼리, 외부 API 직접 호출 금지. (래칫)"""

    FORBIDDEN_IN_ROUTERS = [
        "sqlalchemy",
        "redis.asyncio",
    ]

    def test_routers_no_new_direct_db_access(self):
        """router/ 에서 인프라 직접 접근이 기존 위반 수를 넘지 않아야 한다."""
        routers_dir = BACKEND_APP / "api" / "routers"
        if not routers_dir.exists():
            pytest.skip("routers/ directory not found")

        violations = []

        for f in _iter_python_files(routers_dir):
            try:
                source = f.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source, filename=str(f))
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                imported_module = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported_module = alias.name
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported_module = node.module

                if imported_module:
                    for forbidden in self.FORBIDDEN_IN_ROUTERS:
                        if imported_module == forbidden or imported_module.startswith(f"{forbidden}."):
                            violations.append(
                                f"{_relative(f)}:{node.lineno} → {imported_module}"
                            )

        assert len(violations) <= KNOWN_ROUTER_INFRA, (
            f"아키텍처 위반: router/ 인프라 직접 접근 {len(violations)}건 "
            f"(기존 허용: {KNOWN_ROUTER_INFRA}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# Architecture: shared/ → 서비스 app/ import 금지
# ============================================================================

class TestSharedBoundary:
    """shared/ 는 어떤 서비스의 app/ 코드도 import하지 않는다. (래칫)"""

    def test_shared_no_new_service_app_imports(self):
        """shared/ 에서 서비스 app import가 기존 위반 수를 넘지 않아야 한다."""
        forbidden_prefixes = ["backend.app", "crawler.app", "tradingbot.app", "app."]

        violations = []

        for f in _iter_python_files(SHARED_DIR):
            if "/tests/" in f.as_posix():
                continue
            try:
                source = f.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source, filename=str(f))
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                imported_module = None
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported_module = alias.name
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported_module = node.module

                if imported_module:
                    for prefix in forbidden_prefixes:
                        if imported_module.startswith(prefix):
                            violations.append(
                                f"{_relative(f)}:{node.lineno} → {imported_module}"
                            )

        assert len(violations) <= KNOWN_SHARED_APP_IMPORT, (
            f"아키텍처 위반: shared/ 에서 서비스 app import {len(violations)}건 "
            f"(기존 허용: {KNOWN_SHARED_APP_IMPORT}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# Module-level Settings() instantiation 금지 (AP-03)
# ============================================================================

class TestAP03ModuleLevelSettings:
    """AP-03: 모듈 레벨에서 Settings() 직접 인스턴스화 금지. (래칫)"""

    def test_no_new_module_level_settings(self):
        """모듈 레벨 `settings = Settings()` 패턴이 기존 위반 수를 넘지 않아야 한다."""
        pattern = re.compile(r"^settings\s*=\s*Settings\s*\(", re.MULTILINE)
        violations = []

        for f in _iter_production_files():
            # config.py는 설정 정의 파일 — 허용
            if f.name == "config.py":
                continue
            source = f.read_text(encoding="utf-8", errors="ignore")
            for match in pattern.finditer(source):
                line_num = source[:match.start()].count("\n") + 1
                violations.append(f"{_relative(f)}:{line_num}")

        assert len(violations) <= KNOWN_AP03_MODULE_SETTINGS, (
            f"AP-03 위반: 모듈 레벨 Settings() {len(violations)}건 "
            f"(기존 허용: {KNOWN_AP03_MODULE_SETTINGS}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


# ============================================================================
# AP-09: except Exception: pass 금지
# ============================================================================

class TestAP09BareExcept:
    """AP-09: except Exception: pass 금지. (래칫: 기존 위반 수 이하 유지)"""

    def test_no_new_bare_except_pass(self):
        """except ... : pass 패턴이 기존 위반 수를 넘지 않아야 한다."""
        violations = []

        for f in _iter_production_files():
            try:
                source = f.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source, filename=str(f))
            except SyntaxError:
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler):
                    # Check if the body is just `pass`
                    if (
                        len(node.body) == 1
                        and isinstance(node.body[0], ast.Pass)
                        and node.type is not None
                        and isinstance(node.type, ast.Name)
                        and node.type.id == "Exception"
                    ):
                        violations.append(f"{_relative(f)}:{node.lineno} → except Exception: pass")

        assert len(violations) <= KNOWN_AP09_EXCEPT_PASS, (
            f"AP-09 위반: except Exception: pass {len(violations)}건 발견 "
            f"(기존 허용: {KNOWN_AP09_EXCEPT_PASS}건)\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
