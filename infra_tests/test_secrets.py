#!/usr/bin/env python3
"""
Test Secrets & Environment Configuration
==========================================

Validates secret/env management implementation.

Single Source of Truth: root .env / .env.example
- Production: .env 파일 사용
- Development: .env 없으면 .env.example 자동 fallback

Docker Secrets는 사용하지 않습니다.

Test Scenarios:
1. .env.example has all required keys
2. Settings loads from .env / .env.example
3. Pydantic BaseSettings env_file 설정 확인
4. docker-compose.yml references .env
5. .gitignore excludes .env
"""
import os
import sys
from pathlib import Path
import pytest

# Add project root to path
project_root = Path(__file__).parent.parent

from shared.core.config import settings, Settings


class TestSecretLoading:
    """Test suite for environment/secret configuration"""

    def test_env_example_has_all_required_keys(self):
        """Test: .env.example contains all required configuration keys"""
        print("\n[Test 1/8] .env.example Required Keys")
        print("=" * 60)

        env_example = project_root / ".env.example"
        assert env_example.exists(), ".env.example not found at project root"

        content = env_example.read_text(encoding="utf-8")

        required_keys = [
            "KIS_APP_KEY",
            "KIS_APP_SECRET",
            "KIS_ACCOUNT_NO",
            "DB_PASSWORD",
            "REDIS_PASSWORD",
            "JWT_SECRET_KEY",
            "INTERNAL_SERVICE_TOKEN",
            "OPENAI_API_KEY",
            "CLAUDE_API_KEY",
        ]

        for key in required_keys:
            assert key in content, f"Required key '{key}' not in .env.example"
            print(f"  [OK] {key}")

        print("[OK] PASS")

    def test_settings_env_file_config(self):
        """Test: Settings.model_config.env_file includes .env.example fallback"""
        print("\n[Test 2/8] Settings env_file Configuration")
        print("=" * 60)

        env_file = Settings.model_config.get("env_file")
        # Should be a list [".env", ".env.example"] for fallback
        assert env_file is not None, "env_file not configured"

        if isinstance(env_file, (list, tuple)):
            assert ".env" in env_file, ".env not in env_file list"
            assert ".env.example" in env_file, ".env.example not in env_file list"
            print(f"  [OK] env_file = {env_file}")
            print("  [OK] Production: .env -> Development fallback: .env.example")
        else:
            # Single file is also valid
            print(f"  [OK] env_file = {env_file}")

        print("[OK] PASS")

    def test_settings_loads_from_env(self):
        """Test: Settings class loads from environment variables / .env"""
        print("\n[Test 3/8] Settings Loads from .env / Environment")
        print("=" * 60)

        test_settings = Settings()

        assert len(test_settings.kis_app_key) > 0, "KIS App Key not loaded"
        assert len(test_settings.database_password) > 0, "Database Password not loaded"
        assert len(test_settings.jwt_secret_key) > 0, "JWT Secret Key not loaded"

        print(f"  [OK] KIS App Key: {test_settings.kis_app_key[:10]}...")
        print(f"  [OK] Database Password: {test_settings.database_password[:5]}***")
        print(f"  [OK] JWT Secret Key: {test_settings.jwt_secret_key[:10]}...")

        print("[OK] PASS")

    def test_required_vs_optional_secrets(self):
        """Test: Required secrets have values, optional can be empty"""
        print("\n[Test 4/8] Required vs Optional Secrets")
        print("=" * 60)

        required_fields = [
            "kis_app_key",
            "kis_app_secret",
            "kis_account_no",
            "database_password",
            "jwt_secret_key",
            "internal_service_token",
        ]

        print("  [OK] Required secrets have values:")
        for field in required_fields:
            value = getattr(settings, field)
            assert value is not None and len(value) > 0, \
                f"Required field {field} is empty"
            print(f"    {field}: {value[:5]}***")

        print("[OK] PASS")

    def test_docker_compose_uses_env(self):
        """Test: docker-compose.yml uses .env for configuration"""
        print("\n[Test 5/8] Docker Compose Uses .env")
        print("=" * 60)

        docker_compose_path = project_root / "docker-compose.yml"
        assert docker_compose_path.exists(), "docker-compose.yml not found"

        content = docker_compose_path.read_text(encoding="utf-8")

        assert "env_file" in content or "${" in content, \
            "docker-compose.yml should reference .env variables"
        print("  [OK] docker-compose.yml references .env variables")

        # Docker Secrets should NOT be used
        assert "docker secret" not in content.lower() or "사용하지 않습니다" in content, \
            "docker-compose.yml should not use Docker Secrets"
        print("  [OK] No Docker Secrets usage")

        # infra/secrets should NOT be referenced
        assert "infra/secrets" not in content, \
            "docker-compose.yml should not reference infra/secrets (deleted)"
        print("  [OK] No infra/secrets references")

        print("[OK] PASS")

    def test_gitignore_excludes_env(self):
        """Test: .gitignore excludes .env and secret files"""
        print("\n[Test 6/8] .gitignore Excludes Sensitive Files")
        print("=" * 60)

        gitignore_path = project_root / ".gitignore"
        assert gitignore_path.exists(), ".gitignore not found"

        content = gitignore_path.read_text(encoding="utf-8")

        assert ".env" in content, ".env not excluded in .gitignore"
        print("  [OK] .env excluded from git")

        print("[OK] PASS")

    def test_env_example_has_placeholders(self):
        """Test: .env.example has placeholder values, not real secrets"""
        print("\n[Test 7/8] .env.example Placeholder Values")
        print("=" * 60)

        env_example = project_root / ".env.example"
        assert env_example.exists(), ".env.example not found"

        content = env_example.read_text(encoding="utf-8")

        placeholders = ["your_", "YOUR_", "changeme", "CHANGEME", "your-"]
        has_placeholders = any(p in content for p in placeholders)
        assert has_placeholders, ".env.example should have placeholder values"
        print("  [OK] .env.example has placeholder values (not real secrets)")

        print("[OK] PASS")

    def test_no_docker_secrets_in_config(self):
        """Test: Config code does not use Docker Secrets or /run/secrets/"""
        print("\n[Test 8/8] No Docker Secrets in Config")
        print("=" * 60)

        config_init = project_root / "shared" / "core" / "config" / "__init__.py"
        assert config_init.exists(), "config/__init__.py not found"

        content = config_init.read_text(encoding="utf-8")

        # load_secrets_from_files validator should NOT exist
        assert "load_secrets_from_files" not in content, \
            "load_secrets_from_files model_validator should be removed"
        print("  [OK] No load_secrets_from_files validator")

        # /run/secrets/ should NOT be referenced in __init__.py
        assert "/run/secrets" not in content, \
            "Config __init__.py should not reference /run/secrets/"
        print("  [OK] No /run/secrets/ reference in config")

        # env_file should include .env.example
        assert ".env.example" in content, \
            "Config should include .env.example in env_file"
        print("  [OK] .env.example included as fallback")

        print("[OK] PASS")


def run_tests():
    """Run all secret tests"""
    print("=" * 60)
    print("Secrets & Environment Configuration Test Suite")
    print("=" * 60)
    print("\nSingle Source of Truth: root .env / .env.example")
    print("Production -> .env, Development -> .env.example fallback")
    print("Docker Secrets: 사용하지 않음")
    print("=" * 60)

    tester = TestSecretLoading()

    tests = [
        (".env.example Required Keys", tester.test_env_example_has_all_required_keys),
        ("Settings env_file Config", tester.test_settings_env_file_config),
        ("Settings from .env", tester.test_settings_loads_from_env),
        ("Required vs Optional", tester.test_required_vs_optional_secrets),
        ("Docker Compose .env", tester.test_docker_compose_uses_env),
        (".gitignore", tester.test_gitignore_excludes_env),
        ("Placeholder Values", tester.test_env_example_has_placeholders),
        ("No Docker Secrets in Config", tester.test_no_docker_secrets_in_config),
    ]

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            print(f"[FAIL] FAIL: {e}")
            failed += 1
        except Exception as e:
            print(f"[FAIL] ERROR: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print("\n" + "=" * 60)
    print("Test Summary")
    print("=" * 60)
    print(f"Total:  {len(tests)}")
    print(f"Passed: {passed} [OK]")
    print(f"Failed: {failed} [FAIL]")
    print("=" * 60)

    if failed > 0:
        print("\n[WARN]  Some tests failed. Check logs above.")
        sys.exit(1)
    else:
        print("\n🎉 All secret management tests passed!")
        print("\nConfiguration: All secrets managed via root .env file")
        sys.exit(0)


if __name__ == "__main__":
    run_tests()
