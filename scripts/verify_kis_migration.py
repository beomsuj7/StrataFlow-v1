"""
Verification test for KIS API migration completion
Run this to verify all migrated components are accessible
"""
from pathlib import Path


def test_function_imports():
    """Verify all KIS function modules can be imported"""
    try:
        from shared.clients.kis.functions import domestic_stock_functions
        from shared.clients.kis.functions import domestic_bond_functions
        from shared.clients.kis.functions import overseas_stock_functions
        from shared.clients.kis.functions import elw_functions
        from shared.clients.kis.functions import etfetn_functions
        print("[OK] All function modules imported successfully")
        return True
    except ImportError as e:
        print(f"[FAIL] Import failed: {e}")
        return False


def test_auth_module():
    """Verify auth module is accessible"""
    try:
        from shared.clients.kis.auth import get_auth_manager
        from shared.clients.kis.client import KISAPIClient
        print("[OK] Auth and client modules imported successfully")
        return True
    except ImportError as e:
        print(f"[FAIL] Auth import failed: {e}")
        return False


def test_stock_master_utils():
    """Verify stock master utilities are accessible"""
    try:
        from shared.database.stock_master_utils import StockMasterDownloader, get_stock_master
        print("[OK] Stock master utilities imported successfully")
        return True
    except ImportError as e:
        print(f"[FAIL] Stock master utils import failed: {e}")
        return False


def test_legacy_docs():
    """Verify legacy documentation was archived"""
    from pathlib import Path
    
    legacy_readme = Path("resources/legacy_docs/KIS_OPEN_API_README.md")
    legacy_convention = Path("resources/legacy_docs/KIS_API_CONVENTION.md")
    
    if legacy_readme.exists() and legacy_convention.exists():
        print("[OK] Legacy documentation archived successfully")
        return True
    else:
        print("[FAIL] Legacy documentation missing")
        return False


def test_no_migration_folder():
    """Verify open-trading-api-main folder was deleted"""
    from pathlib import Path
    
    if not Path("open-trading-api-main").exists():
        print("[OK] Migration source folder successfully deleted")
        return True
    else:
        print("[FAIL] Migration source folder still exists")
        return False


def run_all_tests():
    """Run all verification tests"""
    print("\n" + "="*60)
    print("KIS API MIGRATION VERIFICATION")
    print("="*60 + "\n")
    
    tests = [
        test_function_imports,
        test_auth_module,
        test_stock_master_utils,
        test_legacy_docs,
        test_no_migration_folder,
    ]
    
    results = []
    for test in tests:
        result = test()
        results.append(result)
        print()
    
    print("="*60)
    passed = sum(results)
    total = len(results)
    
    if all(results):
        print(f"[OK] ALL TESTS PASSED ({passed}/{total})")
        print("\n🎉 MIGRATION SUCCESSFULLY COMPLETED!")
    else:
        print(f"[WARN]  SOME TESTS FAILED ({passed}/{total} passed)")
        print("\n[WARN]  Please review failed components")
    
    print("="*60 + "\n")
    return all(results)


if __name__ == "__main__":
    success = run_all_tests()
    exit(0 if success else 1)
