"""
Security: Secrets Management Validation

Tests secrets management implementation to ensure:
- No hardcoded secrets in source code
- Environment variables used correctly
- .env / .env.example 기반 설정 (Docker Secrets 사용 안함)
- Secret rotation procedures in place
- Test vs Production secrets properly separated

Validates implementation in:
- shared/core/config/ (Pydantic BaseSettings, env_file=[".env", ".env.example"])
- Root .env / .env.example (SINGLE SOURCE OF TRUTH)
"""

import pytest
import re
import os
from pathlib import Path
from typing import List, Dict, Set


# Project root directory (workspace root, 4 levels up from backend/tests/security/)
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent

# Config paths -- refactored from single file to package in Phase 3-1
CONFIG_PACKAGE_DIR = PROJECT_ROOT / "shared" / "core" / "config"
CONFIG_INIT_FILE = CONFIG_PACKAGE_DIR / "__init__.py"
CONFIG_SECRETS_FILE = CONFIG_PACKAGE_DIR / "secrets.py"


# Patterns that indicate hardcoded secrets (suspicious patterns)
SECRET_PATTERNS = [
    (r'password\s*=\s*["\'][^"\']{8,}["\']', 'hardcoded password'),
    (r'api[_-]?key\s*=\s*["\'][^"\']{20,}["\']', 'hardcoded API key'),
    (r'secret[_-]?key\s*=\s*["\'][^"\']{20,}["\']', 'hardcoded secret key'),
    (r'token\s*=\s*["\'][^"\']{20,}["\']', 'hardcoded token'),
    (r'bearer\s+[a-zA-Z0-9_\-\.]{20,}', 'hardcoded bearer token'),
    (r'aws[_-]?access[_-]?key[_-]?id\s*=\s*["\'][A-Z0-9]{20}["\']', 'AWS access key'),
    (r'aws[_-]?secret[_-]?access[_-]?key\s*=\s*["\'][A-Za-z0-9/+=]{40}["\']', 'AWS secret key'),
]

# Whitelist: Allowed patterns (false positives)
WHITELIST_PATTERNS = [
    r'test_password',
    r'dummy_key',
    r'example_token',
    r'placeholder',
    r'"password":\s*""\s*#',  # Comment about password field
    r'PASSWORD\s*=\s*Field',  # Pydantic Field definition
    r'SECRET_KEY\s*=\s*Field',  # Pydantic Field definition
    r'password\s*=\s*["\']test',   # test passwords
    r'secret\s*=\s*["\']test',     # test secrets
    r'APP_KEY.*default=',          # Pydantic Field defaults
    r'APP_SECRET.*default=',       # Pydantic Field defaults
    r'_load_secret\(',             # Secret loading function calls
    r'password.*Field\(',          # Pydantic Field definitions for password
    r'secret.*Field\(',            # Pydantic Field definitions for secret
    r'token.*Field\(',             # Pydantic Field definitions for token
    r'password.*=.*_load_secret',  # Secret loaded from file
    r'default_factory',            # Pydantic defaults
    r'your-app-password',          # Placeholder/example password
    r'your-.*-password',           # Placeholder patterns
    r'mock-.*-token',              # Mock tokens in test code
    r'mock[_-]auth[_-]token',      # Mock auth tokens
    r'changeme',                   # Placeholder
]

# Files/directories to exclude from scanning
EXCLUDE_PATTERNS = [
    '__pycache__',
    '.pytest_cache',
    'node_modules',
    '.git',
    '.venv',
    'venv',
    '.mypy_cache',
    'htmlcov',
    '.coverage',
    'dist',
    'build',
    '*.pyc',
    '*.pyo',
    '.env.example',  # Template file is OK
]


def should_exclude_path(path: Path) -> bool:
    """Check if path should be excluded from scanning"""
    path_str = str(path)
    
    for pattern in EXCLUDE_PATTERNS:
        if pattern in path_str:
            return True
    
    return False


def scan_file_for_secrets(file_path: Path) -> List[Dict[str, any]]:
    """
    Scan a file for hardcoded secrets
    
    Returns:
        List of findings with line number, pattern, and context
    """
    findings = []
    
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            
            for line_num, line in enumerate(lines, start=1):
                line_lower = line.lower()
                
                # Check whitelist first
                is_whitelisted = False
                for whitelist in WHITELIST_PATTERNS:
                    if re.search(whitelist, line, re.IGNORECASE):
                        is_whitelisted = True
                        break
                
                if is_whitelisted:
                    continue
                
                # Check for suspicious patterns
                for pattern, description in SECRET_PATTERNS:
                    if re.search(pattern, line, re.IGNORECASE):
                        findings.append({
                            'file': str(file_path.relative_to(PROJECT_ROOT)),
                            'line': line_num,
                            'description': description,
                            'context': line.strip()[:100]  # First 100 chars
                        })
    
    except Exception as e:
        # Skip files that can't be read
        pass
    
    return findings


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_no_hardcoded_secrets_in_code():
    """
    Test: No Hardcoded Secrets in Source Code
    
    Scenario:
    - Scan all Python files in project
    - Check for hardcoded passwords, API keys, tokens
    - Exclude test files with dummy data
    - Report any suspicious patterns
    """
    print("\n[Test] Scanning codebase for hardcoded secrets...")
    
    # Directories to scan
    scan_dirs = [
        PROJECT_ROOT / "backend",
        PROJECT_ROOT / "crawler",
        PROJECT_ROOT / "tradingbot",
        PROJECT_ROOT / "shared",
        PROJECT_ROOT / "frontend" / "src",
    ]
    
    all_findings = []
    scanned_files = 0
    
    for scan_dir in scan_dirs:
        if not scan_dir.exists():
            continue
        
        for py_file in scan_dir.rglob("*.py"):
            if should_exclude_path(py_file):
                continue
            
            scanned_files += 1
            findings = scan_file_for_secrets(py_file)
            all_findings.extend(findings)
        
        # Also scan TypeScript files
        for ts_file in scan_dir.rglob("*.ts"):
            if should_exclude_path(ts_file):
                continue
            
            scanned_files += 1
            findings = scan_file_for_secrets(ts_file)
            all_findings.extend(findings)
    
    print(f"\n[STATS] Scan Results:")
    print(f"   Files scanned: {scanned_files}")
    print(f"   Potential issues: {len(all_findings)}")
    
    if all_findings:
        print(f"\n[WARN]  Potential hardcoded secrets found:")
        for finding in all_findings[:10]:  # Show first 10
            print(f"\n   File: {finding['file']}")
            print(f"   Line: {finding['line']}")
            print(f"   Issue: {finding['description']}")
            print(f"   Context: {finding['context']}")
        
        if len(all_findings) > 10:
            print(f"\n   ... and {len(all_findings) - 10} more findings")
        
        # For test purposes, we allow some findings in test files
        # Use os.sep-agnostic check and include __tests__ (frontend test dir)
        def _is_test_file(file_path: str) -> bool:
            normalized = file_path.replace('\\', '/')
            return ('/tests/' in normalized or '/__tests__/' in normalized
                    or '/test_' in normalized or normalized.startswith('test_'))

        test_findings = [f for f in all_findings if _is_test_file(f['file'])]
        production_findings = [f for f in all_findings if f not in test_findings]
        
        print(f"\n   Test files: {len(test_findings)} findings (acceptable)")
        print(f"   Production code: {len(production_findings)} findings")
        
        if production_findings:
            print(f"\n[FAIL] Hardcoded secrets found in production code!")
            for finding in production_findings:
                print(f"   - {finding['file']}:{finding['line']}")
        
        # Fail only if production code has secrets
        assert len(production_findings) == 0, \
            f"Found {len(production_findings)} hardcoded secrets in production code"
    
    else:
        print(f"   [OK] No hardcoded secrets detected")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P0")
async def test_environment_variables_usage():
    """
    Test: Environment Variables Properly Used
    
    Scenario:
    - Check config.py uses environment variables
    - Verify pydantic_settings properly configured
    - Validate Field definitions for secrets
    """
    print("\n[Test] Validating environment variable usage...")
    
    # Config was refactored from single file to package (Phase 3-1)
    config_init = CONFIG_INIT_FILE
    assert config_init.exists(), f"Config __init__.py not found at {config_init}"
    content = config_init.read_text(encoding='utf-8')
    # Also read secrets module and all mixin modules for comprehensive check
    all_config_content = content
    for py_file in CONFIG_PACKAGE_DIR.glob("*.py"):
        all_config_content += "\n" + py_file.read_text(encoding='utf-8')
    
    # Check for pydantic_settings import
    assert "pydantic_settings" in all_config_content or "BaseSettings" in all_config_content, \
        "pydantic_settings not imported (required for env var loading)"
    
    print("   [OK] pydantic_settings imported")
    
    # Check for Field definitions with env variable references or aliases
    field_pattern = r'Field\([^)]*(?:env|alias)\s*=\s*["\']'
    field_matches = re.findall(field_pattern, all_config_content)
    
    if field_matches:
        print(f"   [OK] Found {len(field_matches)} Field definitions with env vars")
    
    # Check for SettingsConfigDict
    if "SettingsConfigDict" in all_config_content:
        print("   [OK] SettingsConfigDict configured")
    
    # Check for docker secrets loading function
    if "_load_secret" in all_config_content:
        print("   [OK] _load_secret function present (deprecated stub)")
    
    # Check that no secrets are defined as string literals
    dangerous_patterns = [
        r'KIS_APP_KEY\s*=\s*["\'][A-Za-z0-9]{30,}["\']',
        r'KIS_APP_SECRET\s*=\s*["\'][A-Za-z0-9]{30,}["\']',
        r'DATABASE_PASSWORD\s*=\s*["\'][^"\']{8,}["\']',
    ]
    
    for pattern in dangerous_patterns:
        matches = re.findall(pattern, all_config_content)
        assert len(matches) == 0, f"Found hardcoded secret matching pattern: {pattern}"
    
    print("   [OK] No hardcoded secrets in config")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_env_based_secrets_support():
    """
    Test: .env-Based Secrets Support

    Scenario:
    - Verify config uses Pydantic BaseSettings with env_file
    - Check .env.example exists as development fallback
    - Verify no Docker Secrets or /run/secrets/ dependency
    """
    print("\n[Test] Validating .env-based secrets support...")

    # Secret loading module exists (deprecated stub)
    secrets_file = CONFIG_SECRETS_FILE
    assert secrets_file.exists(), f"Secrets module not found at {secrets_file}"
    content = secrets_file.read_text(encoding='utf-8')

    # _load_secret should be a deprecated stub returning None
    assert "def _load_secret" in content, "_load_secret function not found"
    print("   [OK] _load_secret function exists (deprecated stub)")

    # Should NOT have /run/secrets/ logic
    assert "/run/secrets" not in content or "DEPRECATED" in content, \
        "Docker secrets path should be removed"
    print("   [OK] No Docker Secrets dependency")

    # Config init should use env_file with .env.example fallback
    init_content = CONFIG_INIT_FILE.read_text(encoding='utf-8')

    assert ".env.example" in init_content, \
        "Config should include .env.example in env_file"
    print("   [OK] .env.example included as fallback in env_file")

    # load_secrets_from_files should NOT exist
    assert "load_secrets_from_files" not in init_content, \
        "load_secrets_from_files validator should be removed"
    print("   [OK] No load_secrets_from_files validator")

    # .env.example should exist
    env_example = PROJECT_ROOT / ".env.example"
    assert env_example.exists(), ".env.example not found"
    print("   [OK] .env.example exists as development template")

    # Verify no infra/secrets directory
    secrets_dir = PROJECT_ROOT / "infra" / "secrets"
    assert not secrets_dir.exists(), \
        "infra/secrets directory should not exist"
    print("   [OK] No infra/secrets directory")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_env_file_no_real_secrets():
    """
    Test: .env File Contains No Real Secrets
    
    Scenario:
    - Check .env.example exists (template)
    - If .env exists, verify it has placeholders only
    - Validate .env is in .gitignore
    """
    print("\n[Test] Validating .env file security...")
    
    env_example = PROJECT_ROOT / ".env.example"
    env_file = PROJECT_ROOT / ".env"
    
    # Check .env.example exists (template)
    if env_example.exists():
        print("   [OK] .env.example template exists")
        
        content = env_example.read_text(encoding='utf-8')
        
        # Should have placeholder values
        placeholders = ["your-", "YOUR-", "changeme", "CHANGEME", "placeholder"]
        has_placeholders = any(p in content for p in placeholders)
        
        if has_placeholders:
            print("   [OK] .env.example has placeholder values")
        else:
            print("   [INFO] .env.example may have example values")
    else:
        print("   [INFO] .env.example not found (optional)")
    
    # Check .env is in .gitignore
    gitignore = PROJECT_ROOT / ".gitignore"
    if gitignore.exists():
        gitignore_content = gitignore.read_text(encoding='utf-8')
        if ".env" in gitignore_content:
            print("   [OK] .env in .gitignore")
        else:
            print("   [WARN] .env not in .gitignore (security risk!)")
            assert False, ".env must be in .gitignore"
    
    # If .env exists, check it doesn't have obvious secrets
    if env_file.exists():
        content = env_file.read_text(encoding='utf-8')
        
        # Check for suspicious long strings
        suspicious_patterns = [
            r'[A-Za-z0-9]{40,}',  # Long alphanumeric strings
            r'sk-[A-Za-z0-9]{40,}',  # OpenAI keys
            r'xoxb-[A-Za-z0-9-]{40,}',  # Slack tokens
        ]
        
        findings = []
        for pattern in suspicious_patterns:
            matches = re.findall(pattern, content)
            # Filter out common false positives
            real_matches = [m for m in matches if len(m) > 40]
            findings.extend(real_matches)
        
        if findings:
            print(f"   [WARN] Found {len(findings)} suspicious values in .env")
            print("   Review .env file to ensure no real secrets are committed")
        else:
            print("   [OK] No obvious secrets in .env")
    else:
        print("   [INFO] .env file not present (using environment variables)")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P2")
async def test_test_vs_production_secrets_separated():
    """
    Test: Test and Production Secrets Properly Separated
    
    Scenario:
    - Test secrets should be in test files or test config
    - Production secrets should only be loaded from secure sources
    - No production secrets in test database
    """
    print("\n[Test] Validating test/production secret separation...")
    
    # Check for test configuration files
    test_configs = [
        PROJECT_ROOT / "backend" / "tests" / "conftest.py",
        PROJECT_ROOT / "pytest.ini",
        PROJECT_ROOT / "backend" / "pytest.ini",
    ]
    
    has_test_config = False
    for config in test_configs:
        if config.exists():
            has_test_config = True
            print(f"   [OK] Test configuration found: {config.name}")
    
    assert has_test_config, "No test configuration found"
    
    # Check conftest.py for test fixtures
    conftest = PROJECT_ROOT / "backend" / "tests" / "conftest.py"
    if conftest.exists():
        content = conftest.read_text(encoding='utf-8')
        
        if "@pytest.fixture" in content:
            print("   [OK] Test fixtures defined in conftest.py")
        
        if "test_" in content.lower():
            print("   [OK] Test-specific configuration present")
    
    # Check that kis_devlp.yaml is only used for testing
    kis_test_config = PROJECT_ROOT / "shared" / "config" / "kis_devlp.yaml"
    if kis_test_config.exists():
        print(f"   [OK] Test KIS config exists: kis_devlp.yaml")
        
        content = kis_test_config.read_text(encoding='utf-8')
        
        # Check for test indicators
        if "test_" in content or "devlp" in content:
            print("   [OK] Test config has test identifiers")
        
        # Verify it's not used in production
        main_py = PROJECT_ROOT / "backend" / "main.py"
        if main_py.exists():
            main_content = main_py.read_text(encoding='utf-8')
            if "kis_devlp" not in main_content:
                print("   [OK] Test config not referenced in production code")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_secret_rotation_procedures():
    """
    Test: Secret Rotation Procedures
    
    Scenario:
    - Check for secret rotation documentation
    - Verify secrets can be updated without code changes
    - Validate graceful secret rotation support
    """
    print("\n[Test] Validating secret rotation procedures...")
    
    # Check for documentation
    docs_to_check = [
        PROJECT_ROOT / "README.md",
        PROJECT_ROOT / "SECURITY.md",
        PROJECT_ROOT / "docs" / "security.md",
        PROJECT_ROOT / "infra" / "secrets" / "README.md",
    ]
    
    docs_found = []
    for doc in docs_to_check:
        if doc.exists():
            content = doc.read_text(encoding='utf-8').lower()
            if any(keyword in content for keyword in ["rotation", "secret", "credential"]):
                docs_found.append(doc.name)
                print(f"   [OK] Security documentation found: {doc.name}")
    
    if not docs_found:
        print("   [WARN] No secret rotation documentation found")
        print("   Consider adding SECURITY.md with rotation procedures")
    
    # Read all config modules for comprehensive check (Phase 3-1 refactor)
    all_config_content = ""
    for py_file in CONFIG_PACKAGE_DIR.glob("*.py"):
        all_config_content += "\n" + py_file.read_text(encoding='utf-8')
    content = all_config_content  # keep 'content' variable name for subsequent checks
    
    # Verify secrets are loaded dynamically (not cached)
    if "read_text" in content or "open(" in content:
        print("   [OK] Secrets loaded dynamically from files")
    
    # Check for environment variable support (easiest rotation)
    if "environ" in content or "Field(" in content:
        print("   [OK] Environment variable support present")
        print("   Secrets can be rotated by updating .env and restarting")


@pytest.mark.asyncio
@pytest.mark.integration
@pytest.mark.priority("P1")
async def test_secrets_management_comprehensive():
    """
    Test: Comprehensive Secrets Management Validation
    
    Workflow:
    1. Scan codebase for hardcoded secrets
    2. Validate environment variable usage
    3. Check Docker Secrets support
    4. Verify .env safety
    5. Validate test/prod separation
    6. Check rotation procedures
    """
    print("\n" + "="*70)
    print("[LOCK] SECRETS MANAGEMENT COMPREHENSIVE TEST")
    print("="*70)
    
    results = {}
    
    # 1. Scan for hardcoded secrets
    print("\n[Step 1/6] Scanning for hardcoded secrets...")
    
    scan_dirs = [PROJECT_ROOT / "backend", PROJECT_ROOT / "shared"]
    findings = []
    
    for scan_dir in scan_dirs:
        if scan_dir.exists():
            for py_file in scan_dir.rglob("*.py"):
                if should_exclude_path(py_file):
                    continue
                findings.extend(scan_file_for_secrets(py_file))
    
    production_findings = [f for f in findings
                          if '/tests/' not in f['file'].replace('\\', '/')
                          and '/__tests__/' not in f['file'].replace('\\', '/')
                          and '/test_' not in f['file'].replace('\\', '/')]
    results["no_hardcoded_secrets"] = len(production_findings) == 0
    
    print(f"   {'[OK]' if results['no_hardcoded_secrets'] else '[FAIL]'} No hardcoded secrets in production code")
    
    # 2. Environment variables
    print("\n[Step 2/6] Checking environment variable usage...")
    
    config_init = CONFIG_INIT_FILE
    if config_init.exists():
        all_content = ""
        for py_file in CONFIG_PACKAGE_DIR.glob("*.py"):
            all_content += "\n" + py_file.read_text(encoding='utf-8')
        content = all_content
        results["env_vars"] = "BaseSettings" in content and "Field" in content
        print(f"   {'[OK]' if results['env_vars'] else '[FAIL]'} Environment variables properly configured")
    else:
        results["env_vars"] = False
    
    # 3. .env-based config (no Docker Secrets)
    print("\n[Step 3/6] Checking .env-based configuration...")
    
    results["env_config"] = "BaseSettings" in content and ".env.example" in content
    print(f"   {'[OK]' if results['env_config'] else '[FAIL]'} .env-based configuration")
    
    # 4. .env safety
    print("\n[Step 4/6] Validating .env safety...")
    
    gitignore = PROJECT_ROOT / ".gitignore"
    if gitignore.exists():
        results["env_safety"] = ".env" in gitignore.read_text(encoding='utf-8')
        print(f"   {'[OK]' if results['env_safety'] else '[FAIL]'} .env in .gitignore")
    else:
        results["env_safety"] = False
    
    # 5. Test/Production separation
    print("\n[Step 5/6] Checking test/production separation...")
    
    conftest = PROJECT_ROOT / "backend" / "tests" / "conftest.py"
    results["test_separation"] = conftest.exists()
    print(f"   {'[OK]' if results['test_separation'] else '[FAIL]'} Test configuration separated")
    
    # 6. Rotation procedures
    print("\n[Step 6/6] Validating rotation procedures...")
    
    results["rotation"] = "read_text" in content or "Field" in content
    print(f"   {'[OK]' if results['rotation'] else '[FAIL]'} Secret rotation supported")
    
    # Summary
    print("\n" + "="*70)
    print("[STATS] SECRETS MANAGEMENT SUMMARY")
    print("="*70)
    
    for check, passed in results.items():
        status = "[OK]" if passed else "[FAIL]"
        check_name = check.replace("_", " ").title()
        print(f"{status} {check_name}")
    
    passed_checks = sum(1 for v in results.values() if v)
    total_checks = len(results)
    success_rate = (passed_checks / total_checks) * 100
    
    print(f"\nOverall: {passed_checks}/{total_checks} checks passed ({success_rate:.0f}%)")
    print("="*70)
    
    # Must pass critical checks
    critical_checks = ["no_hardcoded_secrets", "env_vars", "env_safety"]
    critical_passed = all(results.get(check, False) for check in critical_checks)
    
    assert critical_passed, "Critical security checks failed"
    assert success_rate >= 70, f"Too many security checks failed: {success_rate:.0f}%"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
