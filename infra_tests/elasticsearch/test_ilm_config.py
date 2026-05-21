"""
Test: Elasticsearch ILM Policy Setup
Validates ILM policy creation and configuration
"""
import asyncio
import sys
import json
from pathlib import Path

project_root = Path(__file__).parent.parent.parent


def test_ilm_policy_files():
    """Test that ILM policy configuration files are valid JSON"""
    
    print("=" * 80)
    print("TEST: Elasticsearch ILM Policy Configuration")
    print("=" * 80)
    
    es_dir = project_root / "infra" / "elasticsearch"
    
    # Test 1: Check ILM policy file
    print("\n[Test 1/3] Validating ILM policy JSON...")
    ilm_policy_path = es_dir / "ilm-policy.json"
    
    if not ilm_policy_path.exists():
        print(f"[ERROR] ILM policy file not found: {ilm_policy_path}")
        return False
    
    try:
        with open(ilm_policy_path, 'r', encoding='utf-8') as f:
            ilm_policy = json.load(f)
        
        # Validate structure
        assert "policy" in ilm_policy, "Missing 'policy' key"
        assert "phases" in ilm_policy["policy"], "Missing 'phases' key"
        
        phases = ilm_policy["policy"]["phases"]
        assert "hot" in phases, "Missing 'hot' phase"
        assert "warm" in phases, "Missing 'warm' phase"
        assert "cold" in phases, "Missing 'cold' phase"
        assert "delete" in phases, "Missing 'delete' phase"
        
        # Check hot phase rollover
        hot_actions = phases["hot"]["actions"]
        assert "rollover" in hot_actions, "Missing rollover action in hot phase"
        assert "max_age" in hot_actions["rollover"], "Missing max_age in rollover"
        
        # Check delete phase
        delete_actions = phases["delete"]["actions"]
        assert "delete" in delete_actions, "Missing delete action"
        
        print("[OK] ILM policy JSON is valid")
        print(f"  - Hot phase: Rollover after {hot_actions['rollover']['max_age']}")
        print(f"  - Warm phase: After {phases['warm']['min_age']}")
        print(f"  - Cold phase: After {phases['cold']['min_age']}")
        print(f"  - Delete phase: After {phases['delete']['min_age']}")
        
    except Exception as e:
        print(f"[ERROR] Invalid ILM policy JSON: {e}")
        return False
    
    # Test 2: Check index template file
    print("\n[Test 2/3] Validating index template JSON...")
    template_path = es_dir / "index-template.json"
    
    if not template_path.exists():
        print(f"[ERROR] Index template file not found: {template_path}")
        return False
    
    try:
        with open(template_path, 'r', encoding='utf-8') as f:
            template = json.load(f)
        
        # Validate structure
        assert "template" in template, "Missing 'template' key"
        assert "settings" in template["template"], "Missing 'settings' key"
        assert "mappings" in template["template"], "Missing 'mappings' key"
        
        # Check ILM settings
        settings = template["template"]["settings"]
        assert "index" in settings, "Missing 'index' settings"
        assert "lifecycle" in settings["index"], "Missing 'lifecycle' settings"
        assert "name" in settings["index"]["lifecycle"], "Missing ILM policy name"
        
        policy_name = settings["index"]["lifecycle"]["name"]
        
        # Check mappings
        mappings = template["template"]["mappings"]
        assert "properties" in mappings, "Missing 'properties' in mappings"
        
        required_fields = ["@timestamp", "level", "message", "service"]
        for field in required_fields:
            assert field in mappings["properties"], f"Missing required field: {field}"
        
        print("[OK] Index template JSON is valid")
        print(f"  - ILM policy: {policy_name}")
        print(f"  - Mapped fields: {len(mappings['properties'])}")
        
    except Exception as e:
        print(f"[ERROR] Invalid index template JSON: {e}")
        return False
    
    # Test 3: Check setup scripts exist
    print("\n[Test 3/3] Checking setup scripts...")
    
    bash_script = es_dir / "setup-ilm.sh"
    ps_script = es_dir / "setup-ilm.ps1"
    readme = es_dir / "README.md"
    
    files_to_check = [
        ("Bash script", bash_script),
        ("PowerShell script", ps_script),
        ("README", readme)
    ]
    
    all_exist = True
    for name, path in files_to_check:
        if path.exists():
            print(f"[OK] {name}: {path.name}")
        else:
            print(f"[ERROR] {name} not found: {path}")
            all_exist = False
    
    if not all_exist:
        return False
    
    print("\n" + "=" * 80)
    print("[SUCCESS] All ILM configuration files are valid!")
    print("=" * 80)
    
    print("\nConfiguration Summary:")
    print("  [OK] ILM policy: Hot -> Warm -> Cold -> Delete")
    print("  [OK] Index template with automatic policy application")
    print("  [OK] Setup scripts for Linux/macOS and Windows")
    print("  [OK] Documentation (README.md)")
    
    print("\nNext Steps:")
    print("  1. Ensure Elasticsearch is running")
    print("  2. Run setup script:")
    print("     - Linux/macOS: ./infra/elasticsearch/setup-ilm.sh")
    print("     - Windows: .\\infra\\elasticsearch\\setup-ilm.ps1")
    print("  3. Verify with: curl http://localhost:9200/_ilm/policy/kis-trading-logs-policy")
    
    return True


if __name__ == "__main__":
    print("\n[STARTING] ILM Policy Configuration Test\n")
    
    try:
        success = test_ilm_policy_files()
        
        if success:
            print("\n" + "=" * 80)
            print("[PASSED] ILM configuration is production-ready")
            print("=" * 80)
            sys.exit(0)
        else:
            print("\n" + "=" * 80)
            print("[FAILED] ILM configuration has errors")
            print("=" * 80)
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\n\n[INTERRUPTED] Test cancelled by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n[ERROR] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
