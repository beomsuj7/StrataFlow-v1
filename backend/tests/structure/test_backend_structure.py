"""
Backend structure and import validation tests
"""
from pathlib import Path

import pytest


class TestBackendStructure:
    """Test backend module structure and imports"""

    def test_backend_directory_exists(self):
        """Test that backend directory exists"""
        backend_dir = Path(__file__).parent.parent.parent
        assert backend_dir.exists()
        assert (backend_dir / "app").exists()

    def test_app_modules_exist(self):
        """Test that all app modules exist"""
        backend_dir = Path(__file__).parent.parent.parent
        app_dir = backend_dir / "app"
        
        required_modules = [
            "api",
            "application",
            "core",
            "domain",
            "infrastructure"
        ]
        
        for module in required_modules:
            module_path = app_dir / module
            assert module_path.exists(), f"Module {module} does not exist"
            assert (module_path / "__init__.py").exists(), f"Module {module} missing __init__.py"

    def test_api_routers_exist(self):
        """Test that API routers exist"""
        backend_dir = Path(__file__).parent.parent.parent
        routers_dir = backend_dir / "app" / "api" / "routers"
        
        if routers_dir.exists():
            assert (routers_dir / "__init__.py").exists()
            print(f"[OK] API routers directory exists")
        else:
            pytest.skip("Routers directory not yet created")

    def test_domain_entities_exist(self):
        """Test that domain entities exist"""
        backend_dir = Path(__file__).parent.parent.parent
        entities_dir = backend_dir / "app" / "domain" / "entities"
        
        if entities_dir.exists():
            assert (entities_dir / "__init__.py").exists()
            print(f"[OK] Domain entities directory exists")
        else:
            pytest.skip("Entities directory not yet created")

    def test_infrastructure_modules_exist(self):
        """Test that infrastructure modules exist"""
        backend_dir = Path(__file__).parent.parent.parent
        infra_dir = backend_dir / "app" / "infrastructure"
        
        expected_modules = [
            "database",
            "cache",
            "external"
        ]
        
        for module in expected_modules:
            module_path = infra_dir / module
            if module_path.exists():
                assert (module_path / "__init__.py").exists()
                print(f"[OK] Infrastructure module {module} exists")


class TestRouterAuthorizationBindings:
    """모든 라우터의 RequireRead/RequireTrade/RequireAdmin 바인딩이

    팩토리 함수 호출 결과(RequireScope 인스턴스)로 되어 있는지 검증한다.
    `Depends(RequireRead)` (괄호 누락) -> 스코프 검증 바이패스 방지.
    """

    def test_no_bare_require_scope_factory_in_depends(self):
        """모든 라우터 소스에서 Depends(RequireRead) 패턴(괄호 누락)이 없어야 한다.

        AST 기반 정적 분석으로 순환 import 없이 검증한다.
        올바른 패턴: Depends(RequireRead())  -- 팩토리 호출 결과 전달
        잘못된 패턴: Depends(RequireRead)    -- 팩토리 함수 자체 전달 -> 스코프 검증 미실행
        """
        import ast
        import re

        routers_dir = (
            Path(__file__).parent.parent.parent / "app" / "api" / "routers"
        )
        assert routers_dir.exists(), "Routers directory missing"

        # Depends(RequireXxx) 괄호 없는 패턴 (RequireXxx 뒤에 ( ) 가 없는 경우)
        bare_pattern = re.compile(
            r"Depends\(\s*(RequireRead|RequireTrade|RequireAdmin)\s*\)"
        )
        # Depends(RequireXxx()) 올바른 패턴
        correct_pattern = re.compile(
            r"Depends\(\s*(RequireRead|RequireTrade|RequireAdmin)\s*\(\s*\)\s*\)"
        )

        violations: list[str] = []
        checked_files = 0

        for py_file in routers_dir.rglob("*.py"):
            if py_file.name == "__init__.py":
                continue

            source = py_file.read_text(encoding="utf-8")

            # RequireRead/RequireTrade/RequireAdmin을 사용하지 않는 파일은 스킵
            if not re.search(r"Require(Read|Trade|Admin)", source):
                continue

            checked_files += 1

            for line_num, line in enumerate(source.splitlines(), start=1):
                if bare_pattern.search(line) and not correct_pattern.search(line):
                    violations.append(
                        f"{py_file.name}:{line_num} -> {line.strip()}"
                    )

        assert checked_files > 0, (
            "RequireRead/Trade/Admin을 사용하는 라우터 파일이 0개 -- 탐색 경로 확인 필요"
        )
        assert violations == [], (
            f"Authorization bypass 위험: {len(violations)}건의 괄호 누락 발견\n"
            + "\n".join(f"  - {v}" for v in violations)
        )


class TestSharedModule:
    """Test shared module structure"""

    def test_shared_directory_exists(self):
        """Test that shared directory exists"""
        project_root = Path(__file__).parent.parent.parent.parent
        shared_dir = project_root / "shared"
        assert shared_dir.exists(), "Shared directory does not exist"
        assert (shared_dir / "__init__.py").exists()

    def test_shared_core_exists(self):
        """Test that shared/core exists"""
        project_root = Path(__file__).parent.parent.parent.parent
        core_dir = project_root / "shared" / "core"
        assert core_dir.exists()
        assert (core_dir / "__init__.py").exists()
        
        # Check for key modules
        key_files = ["config.py", "logger.py", "exceptions.py"]
        for file_name in key_files:
            file_path = core_dir / file_name
            if file_path.exists():
                print(f"[OK] Found {file_name}")

    def test_shared_database_exists(self):
        """Test that shared/database exists"""
        project_root = Path(__file__).parent.parent.parent.parent
        db_dir = project_root / "shared" / "database"
        assert db_dir.exists()
        assert (db_dir / "__init__.py").exists()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
