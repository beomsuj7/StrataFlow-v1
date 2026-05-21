"""
Crawler structure and import validation tests
"""
from pathlib import Path

import pytest


class TestCrawlerStructure:
    """Test crawler module structure and imports"""

    def test_crawler_directory_exists(self):
        """Test that crawler directory exists"""
        # Get the crawler directory based on this file's location
        # File is at crawler/tests/structure/test_crawler_structure.py -> 3 levels up
        test_file = Path(__file__).resolve()
        crawler_dir = test_file.parent.parent.parent  # crawler directory
        
        assert crawler_dir.name == "crawler", f"Expected 'crawler' dir, got {crawler_dir.name}"
        assert (crawler_dir / "app").exists(), f"app directory not found in {crawler_dir}"
        assert (crawler_dir / "main.py").exists(), f"main.py not found in {crawler_dir}"

    def test_app_modules_exist(self):
        """Test that all app modules exist"""
        test_file = Path(__file__).resolve()
        crawler_dir = test_file.parent.parent.parent
        app_dir = crawler_dir / "app"
        
        required_modules = [
            "api",
            "collectors"
        ]
        
        for module in required_modules:
            module_path = app_dir / module
            assert module_path.exists(), f"Module {module} does not exist"
            assert (module_path / "__init__.py").exists(), f"Module {module} missing __init__.py"

    def test_api_endpoints_exist(self):
        """Test that API endpoints exist"""
        test_file = Path(__file__).resolve()
        crawler_dir = test_file.parent.parent.parent
        api_dir = crawler_dir / "app" / "api"
        
        if api_dir.exists():
            assert (api_dir / "__init__.py").exists()
            # Check for news endpoint
            if (api_dir / "news.py").exists():
                print("[OK] News API endpoint exists")
            else:
                pytest.skip("News endpoint file not created yet")

    def test_collectors_exist(self):
        """Test that collectors exist"""
        test_file = Path(__file__).resolve()
        crawler_dir = test_file.parent.parent.parent
        collectors_dir = crawler_dir / "app" / "collectors"
        
        if collectors_dir.exists():
            assert (collectors_dir / "__init__.py").exists()
            if (collectors_dir / "news.py").exists():
                print("[OK] News collector exists")


class TestCrawlerImports:
    """Test crawler can import shared modules"""

    def test_can_import_shared_config(self):
        """Test that crawler can import shared.core.config"""
        try:
            from shared.core.config import settings
            assert settings is not None
            print("[OK] Shared config import successful")
        except ImportError as e:
            pytest.fail(f"Failed to import shared config: {e}")

    def test_can_import_shared_logger(self):
        """Test that crawler can import shared.core.logger"""
        try:
            from shared.core.logger import get_logger
            logger = get_logger("test")
            assert logger is not None
            print("[OK] Shared logger import successful")
        except ImportError as e:
            pytest.fail(f"Failed to import shared logger: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
