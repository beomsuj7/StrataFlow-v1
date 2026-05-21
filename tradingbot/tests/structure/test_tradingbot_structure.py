"""
Trading Bot structure and import validation tests
"""
from pathlib import Path

import pytest


class TestTradingBotStructure:
    """Test tradingbot module structure and imports"""

    @staticmethod
    def _get_bot_dir() -> Path:
        """Resolve the tradingbot root directory from this test file's location."""
        # __file__ is tradingbot/tests/structure/test_tradingbot_structure.py
        return Path(__file__).resolve().parent.parent.parent

    def test_tradingbot_directory_exists(self):
        """Test that tradingbot directory exists"""
        bot_dir = self._get_bot_dir()
        
        assert bot_dir.name == "tradingbot", f"Expected 'tradingbot' dir, got {bot_dir.name}"
        assert (bot_dir / "app").exists(), f"app directory not found in {bot_dir}"
        assert (bot_dir / "main.py").exists(), f"main.py not found in {bot_dir}"

    def test_app_modules_exist(self):
        """Test that all app modules exist"""
        bot_dir = self._get_bot_dir()
        app_dir = bot_dir / "app"
        
        required_modules = [
            "services",
            "strategies",
        ]
        
        for module in required_modules:
            module_path = app_dir / module
            assert module_path.exists(), f"Module {module} does not exist"
            assert (module_path / "__init__.py").exists(), f"Module {module} missing __init__.py"
            print(f"[OK] Module {module} exists")

    def test_strategies_exist(self):
        """Test that strategies exist"""
        bot_dir = self._get_bot_dir()
        strategies_dir = bot_dir / "app" / "strategies"
        
        if strategies_dir.exists():
            assert (strategies_dir / "__init__.py").exists()
            print("[OK] Strategies directory exists")
            
            # Check for any strategy files
            strategy_files = list(strategies_dir.glob("*.py"))
            print(f"Found {len(strategy_files)} strategy file(s)")

    def test_services_exist(self):
        """Test that services exist"""
        bot_dir = self._get_bot_dir()
        services_dir = bot_dir / "app" / "services"
        
        if services_dir.exists():
            assert (services_dir / "__init__.py").exists()
            print("[OK] Services directory exists")
            
            # Check for service files
            service_files = list(services_dir.glob("*.py"))
            if service_files:
                print(f"Found {len(service_files)} service file(s)")

    def test_websocket_exists(self):
        """Test that websocket module exists (skipped if not yet created)"""
        bot_dir = self._get_bot_dir()
        websocket_dir = bot_dir / "app" / "websocket"
        
        if websocket_dir.exists():
            assert (websocket_dir / "__init__.py").exists()
            print("[OK] WebSocket directory exists")


class TestTradingBotImports:
    """Test tradingbot can import shared modules"""

    def test_can_import_shared_logger(self):
        """Test that bot can import shared.core.logger"""
        try:
            from shared.core.logger import get_logger
            logger = get_logger("test")
            assert logger is not None
            print("[OK] Shared logger import successful")
        except ImportError as e:
            pytest.fail(f"Failed to import shared logger: {e}")

    def test_can_import_kis_client(self):
        """Test that bot can import KIS client"""
        try:
            # Try importing KIS client module
            import shared.clients.kis
            print("[OK] KIS client module available")
        except ImportError:
            pytest.skip("KIS client module not yet implemented")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
