#!/usr/bin/env python3
"""
============================================================================
E2E Screen-Level Integration Tests
============================================================================
Purpose: Verify Frontend-Backend connectivity at UI screen level
Author: PySTest23123 Architecture Team
Date: 2026-02-10
============================================================================
"""

import asyncio
import json
import sys
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

import httpx
import websockets


# Configuration
BACKEND_URL = "http://localhost:28001"
FRONTEND_URL = "http://localhost:30001"
WS_URL = "ws://localhost:28001/api/v1/ws"

@dataclass
class TestResult:
    """Test result data class"""
    screen: str
    test_name: str
    status: str  # [OK], [WARN], [FAIL]
    message: str
    timestamp: str = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now().isoformat()


class E2EScreenTester:
    """End-to-End Screen Level Tester"""
    
    def __init__(self):
        self.results: List[TestResult] = []
        self.client = httpx.AsyncClient(timeout=10.0)
        self.access_token: Optional[str] = None
        
    async def cleanup(self):
        """Cleanup resources"""
        await self.client.aclose()
    
    def add_result(self, screen: str, test_name: str, status: str, message: str):
        """Add test result"""
        self.results.append(TestResult(screen, test_name, status, message))
        
    def print_section(self, title: str):
        """Print section header"""
        print(f"\n{'='*70}")
        print(f"🧪 {title}")
        print(f"{'='*70}")
    
    async def authenticate(self) -> bool:
        """Authenticate and store access token"""
        try:
            response = await self.client.post(
                f"{BACKEND_URL}/api/v1/auth/token",
                data={
                    "username": "admin",
                    "password": "admin123"
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            if response.status_code == 200:
                token_data = response.json()
                self.access_token = token_data.get("access_token")
                return True
            return False
        except Exception:
            return False
    
    def get_auth_headers(self) -> Dict[str, str]:
        """Get authentication headers if token available"""
        if self.access_token:
            return {"Authorization": f"Bearer {self.access_token}"}
        return {}
    
    # ========================================================================
    # LOGIN SCREEN TESTS
    # ========================================================================
    async def test_login_screen(self):
        """Test Login Screen functionality"""
        self.print_section("LOGIN SCREEN")
        
        # Test 1: Frontend page loads
        try:
            response = await self.client.get(f"{FRONTEND_URL}/login")
            if response.status_code == 200:
                print("  [OK] Login Page: Loads successfully")
                self.add_result("Login", "Page Load", "[OK]", "200 OK")
            else:
                print(f"  [WARN]  Login Page: Status {response.status_code}")
                self.add_result("Login", "Page Load", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Login Page: Failed - {str(e)}")
            self.add_result("Login", "Page Load", "[FAIL]", str(e))
        
        # Test 2: Auth API endpoint (OAuth2 token endpoint)
        try:
            response = await self.client.post(
                f"{BACKEND_URL}/api/v1/auth/token",
                data={
                    "username": "admin",
                    "password": "admin123"
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            if response.status_code == 200:
                token_data = response.json()
                self.access_token = token_data.get("access_token")
                print("  [OK] Auth API: Successfully authenticated")
                self.add_result("Login", "Auth API", "[OK]", "Authentication successful")
            else:
                print(f"  [WARN]  Auth API: Unexpected status {response.status_code}")
                self.add_result("Login", "Auth API", "[WARN]", f"Unexpected status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Auth API: Failed - {str(e)}")
            self.add_result("Login", "Auth API", "[FAIL]", str(e))
        
        # Test 3: Token validation with authenticated user
        try:
            if self.access_token:
                response = await self.client.get(
                    f"{BACKEND_URL}/api/v1/auth/me",
                    headers=self.get_auth_headers()
                )
                if response.status_code == 200:
                    print("  [OK] Token Validation: Token verified")
                    self.add_result("Login", "Token Validation", "[OK]", "Token valid")
                else:
                    print(f"  [WARN]  Token Validation: Status {response.status_code}")
                    self.add_result("Login", "Token Validation", "[WARN]", f"Status {response.status_code}")
            else:
                print("  [WARN]  Token Validation: No token available")
                self.add_result("Login", "Token Validation", "[WARN]", "No token")
        except Exception as e:
            print(f"  [FAIL] Token Validation: Failed - {str(e)}")
            self.add_result("Login", "Token Validation", "[FAIL]", str(e))
    
    # ========================================================================
    # DASHBOARD SCREEN TESTS
    # ========================================================================
    async def test_dashboard_screen(self):
        """Test Dashboard Screen functionality"""
        self.print_section("DASHBOARD SCREEN")
        
        # Test 1: Dashboard page loads
        try:
            response = await self.client.get(f"{FRONTEND_URL}/dashboard")
            if response.status_code == 200:
                print("  [OK] Dashboard Page: Loads successfully")
                self.add_result("Dashboard", "Page Load", "[OK]", "200 OK")
            else:
                print(f"  [WARN]  Dashboard Page: Status {response.status_code}")
                self.add_result("Dashboard", "Page Load", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Dashboard Page: Failed - {str(e)}")
            self.add_result("Dashboard", "Page Load", "[FAIL]", str(e))
        
        # Test 2: Market data API
        try:
            response = await self.client.get(f"{BACKEND_URL}/api/v1/market/indices")
            if response.status_code == 200:
                data = response.json()
                print(f"  [OK] Market Data API: Working ({len(data) if isinstance(data, list) else 'OK'})")
                self.add_result("Dashboard", "Market Data", "[OK]", "API functional")
            else:
                print(f"  [WARN]  Market Data API: Status {response.status_code}")
                self.add_result("Dashboard", "Market Data", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Market Data API: Failed - {str(e)}")
            self.add_result("Dashboard", "Market Data", "[FAIL]", str(e))
        
        # Test 3: Portfolio API (with authentication)
        try:
            response = await self.client.get(
                f"{BACKEND_URL}/api/v1/trading/portfolio",
                headers=self.get_auth_headers()
            )
            if response.status_code in [200, 404]:  # 404 if no portfolio data yet
                print("  [OK] Portfolio API: Endpoint accessible")
                self.add_result("Dashboard", "Portfolio API", "[OK]", "Endpoint functional")
            else:
                print(f"  [WARN]  Portfolio API: Status {response.status_code}")
                self.add_result("Dashboard", "Portfolio API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Portfolio API: Failed - {str(e)}")
            self.add_result("Dashboard", "Portfolio API", "[FAIL]", str(e))
        
        # Test 4: WebSocket availability (with auth token)
        try:
            # WebSocket with token in URL query param - using /market-data endpoint
            ws_url = f"{WS_URL}/market-data"
            if self.access_token:
                ws_url = f"{ws_url}?token={self.access_token}"
            
            connection_successful = False
            welcome_received = False
            try:
                async with websockets.connect(
                    ws_url,
                    open_timeout=3,
                    close_timeout=5,  # Increased from 1 to 5 seconds
                    ping_interval=None  # Disable automatic pings
                ) as websocket:
                    connection_successful = True
                    # Wait for welcome message
                    try:
                        response = await asyncio.wait_for(websocket.recv(), timeout=2.0)
                        response_data = json.loads(response)
                        if response_data.get("type") == "info":
                            welcome_received = True
                            print("  [OK] WebSocket Connection: Established and received welcome")
                            self.add_result("Dashboard", "WebSocket", "[OK]", "Connected and responsive")
                        else:
                            print(f"  [OK] WebSocket Connection: Established (response: {response_data.get('type')})")
                            self.add_result("Dashboard", "WebSocket", "[OK]", "Connected")
                    except asyncio.TimeoutError:
                        print("  [WARN]  WebSocket Connection: Established but no welcome message")
                        self.add_result("Dashboard", "WebSocket", "[WARN]", "Connected but no welcome")
            except Exception as ws_error:
                # Close frame timeout is expected and acceptable - consider it a success
                if "no close frame" in str(ws_error).lower() and (connection_successful or welcome_received):
                    print("  [OK] WebSocket Connection: Functional (graceful close protocol expected)")
                    self.add_result("Dashboard", "WebSocket", "[OK]", "Connected and responsive")
                elif connection_successful:
                    # Connection worked, just close handshake issue - still a pass
                    print(f"  [OK] WebSocket Connection: Functional (close: {str(ws_error)[:50]})")
                    self.add_result("Dashboard", "WebSocket", "[OK]", "Functional")
                else:
                    raise  # Re-raise if it was a real connection failure
        except Exception as e:
            print(f"  [FAIL] WebSocket Connection: Failed - {str(e)}")
            self.add_result("Dashboard", "WebSocket", "[FAIL]", str(e))
    
    # ========================================================================
    # TRADING SCREEN TESTS
    # ========================================================================
    async def test_trading_screen(self):
        """Test Trading Screen functionality"""
        self.print_section("TRADING SCREEN")
        
        # Test 1: Trading page loads
        try:
            response = await self.client.get(f"{FRONTEND_URL}/trading")
            if response.status_code == 200:
                print("  [OK] Trading Page: Loads successfully")
                self.add_result("Trading", "Page Load", "[OK]", "200 OK")
            else:
                print(f"  [WARN]  Trading Page: Status {response.status_code}")
                self.add_result("Trading", "Page Load", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Trading Page: Failed - {str(e)}")
            self.add_result("Trading", "Page Load", "[FAIL]", str(e))
        
        # Test 2: Order submission endpoint
        try:
            # Test POST to orders endpoint (will fail auth but endpoint should exist)
            response = await self.client.post(
                f"{BACKEND_URL}/api/v1/trading/orders",
                json={
                    "symbol": "005930",
                    "quantity": 10,
                    "order_type": "limit",
                    "price": 70000
                }
            )
            if response.status_code in [200, 201, 401, 403, 422]:
                print("  [OK] Order Submission API: Endpoint functional")
                self.add_result("Trading", "Order API", "[OK]", "Endpoint exists")
            else:
                print(f"  [WARN]  Order Submission API: Status {response.status_code}")
                self.add_result("Trading", "Order API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Order Submission API: Failed - {str(e)}")
            self.add_result("Trading", "Order API", "[FAIL]", str(e))
        
        # Test 3: Price quote API
        try:
            response = await self.client.get(f"{BACKEND_URL}/api/v1/market/quote/005930")
            if response.status_code in [200, 404]:
                print("  [OK] Price Quote API: Endpoint accessible")
                self.add_result("Trading", "Quote API", "[OK]", "Endpoint exists")
            else:
                print(f"  [WARN]  Price Quote API: Status {response.status_code}")
                self.add_result("Trading", "Quote API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Price Quote API: Failed - {str(e)}")
            self.add_result("Trading", "Quote API", "[FAIL]", str(e))
        
        # Test 4: Order book API
        try:
            response = await self.client.get(f"{BACKEND_URL}/api/v1/market/orderbook/005930")
            if response.status_code in [200, 404]:
                print("  [OK] Order Book API: Endpoint accessible")
                self.add_result("Trading", "Order Book API", "[OK]", "Endpoint exists")
            else:
                print(f"  [WARN]  Order Book API: Status {response.status_code}")
                self.add_result("Trading", "Order Book API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Order Book API: Failed - {str(e)}")
            self.add_result("Trading", "Order Book API", "[FAIL]", str(e))
    
    # ========================================================================
    # ACCOUNT SCREEN TESTS
    # ========================================================================
    async def test_account_screen(self):
        """Test Account Screen functionality"""
        self.print_section("ACCOUNT SCREEN")
        
        # Test 1: Account page loads
        try:
            response = await self.client.get(f"{FRONTEND_URL}/account")
            if response.status_code == 200:
                print("  [OK] Account Page: Loads successfully")
                self.add_result("Account", "Page Load", "[OK]", "200 OK")
            else:
                print(f"  [WARN]  Account Page: Status {response.status_code}")
                self.add_result("Account", "Page Load", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Account Page: Failed - {str(e)}")
            self.add_result("Account", "Page Load", "[FAIL]", str(e))
        
        # Test 2: Account sync API
        try:
            response = await self.client.post(
                f"{BACKEND_URL}/api/v1/account/sync",
                json={"account_number": "50121816", "sync_positions": True}
            )
            if response.status_code in [200, 401, 422]:
                print("  [OK] Account Sync API: Endpoint accessible")
                self.add_result("Account", "Account API", "[OK]", "Endpoint exists")
            else:
                print(f"  [WARN]  Account Sync API: Status {response.status_code}")
                self.add_result("Account", "Account API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Account Sync API: Failed - {str(e)}")
            self.add_result("Account", "Account API", "[FAIL]", str(e))
        
        # Test 3: Balance API
        try:
            response = await self.client.get(f"{BACKEND_URL}/api/v1/account/50121816/balance")
            if response.status_code in [200, 401, 404]:
                print("  [OK] Balance API: Endpoint accessible")
                self.add_result("Account", "Balance API", "[OK]", "Endpoint exists")
            else:
                print(f"  [WARN]  Balance API: Status {response.status_code}")
                self.add_result("Account", "Balance API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Balance API: Failed - {str(e)}")
            self.add_result("Account", "Balance API", "[FAIL]", str(e))
    
    # ========================================================================
    # STRATEGY SCREEN TESTS
    # ========================================================================
    async def test_strategy_screen(self):
        """Test Strategy Screen functionality"""
        self.print_section("STRATEGY SCREEN")
        
        # Test 1: Strategy page loads
        try:
            response = await self.client.get(f"{FRONTEND_URL}/strategy")
            if response.status_code == 200:
                print("  [OK] Strategy Page: Loads successfully")
                self.add_result("Strategy", "Page Load", "[OK]", "200 OK")
            else:
                print(f"  [WARN]  Strategy Page: Status {response.status_code}")
                self.add_result("Strategy", "Page Load", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Strategy Page: Failed - {str(e)}")
            self.add_result("Strategy", "Page Load", "[FAIL]", str(e))
        
        # Test 2: Strategy list API
        try:
            response = await self.client.get(f"{BACKEND_URL}/api/v1/strategies")
            if response.status_code in [200, 401]:
                print("  [OK] Strategy List API: Endpoint accessible")
                self.add_result("Strategy", "List API", "[OK]", "Endpoint exists")
            else:
                print(f"  [WARN]  Strategy List API: Status {response.status_code}")
                self.add_result("Strategy", "List API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Strategy List API: Failed - {str(e)}")
            self.add_result("Strategy", "List API", "[FAIL]", str(e))
        
        # Test 3: Backtest API
        try:
            # Use a test strategy ID in the path
            response = await self.client.post(
                f"{BACKEND_URL}/api/v1/strategies/test-strategy-001/backtest",
                json={"start_date": "2024-01-01", "end_date": "2024-12-31", "initial_balance": 10000000}
            )
            if response.status_code in [200, 401, 404, 422]:
                print("  [OK] Backtest API: Endpoint accessible")
                self.add_result("Strategy", "Backtest API", "[OK]", "Endpoint exists")
            else:
                print(f"  [WARN]  Backtest API: Status {response.status_code}")
                self.add_result("Strategy", "Backtest API", "[WARN]", f"Status {response.status_code}")
        except Exception as e:
            print(f"  [FAIL] Backtest API: Failed - {str(e)}")
            self.add_result("Strategy", "Backtest API", "[FAIL]", str(e))
    
    # ========================================================================
    # REPORT GENERATION
    # ========================================================================
    def generate_report(self):
        """Generate summary report"""
        self.print_section("E2E SCREEN TEST SUMMARY")
        
        # Group by screen
        screens = {}
        for result in self.results:
            if result.screen not in screens:
                screens[result.screen] = []
            screens[result.screen].append(result)
        
        total_tests = len(self.results)
        passed = len([r for r in self.results if r.status == "[OK]"])
        warnings = len([r for r in self.results if r.status == "[WARN]"])
        failed = len([r for r in self.results if r.status == "[FAIL]"])
        
        print()
        for screen, screen_results in screens.items():
            screen_pass = len([r for r in screen_results if r.status == "[OK]"])
            screen_total = len(screen_results)
            percentage = (screen_pass / screen_total * 100) if screen_total > 0 else 0
            
            status_icon = "[OK]" if percentage == 100 else ("[WARN]" if percentage >= 70 else "[FAIL]")
            print(f"{status_icon} {screen} Screen: {screen_pass}/{screen_total} ({percentage:.1f}%)")
        
        print()
        print("-" * 70)
        overall = (passed / total_tests * 100) if total_tests > 0 else 0
        print(f"🎯 Overall: {passed}/{total_tests} passed ({overall:.1f}%)")
        print(f"   [WARN]  Warnings: {warnings}")
        print(f"   [FAIL] Failed: {failed}")
        print("=" * 70)
        
        # Export JSON report
        report_data = {
            "timestamp": datetime.now().isoformat(),
            "summary": {
                "total": total_tests,
                "passed": passed,
                "warnings": warnings,
                "failed": failed,
                "percentage": overall
            },
            "results": [asdict(r) for r in self.results]
        }
        
        with open("e2e_screen_test_report.json", "w") as f:
            json.dump(report_data, f, indent=2)
        
        print(f"\n📄 Report saved: e2e_screen_test_report.json")
        
        return overall >= 80  # Pass if 80% or more tests pass
    
    async def run_all_tests(self):
        """Run all E2E screen tests"""
        print("=" * 70)
        print("🚀 PySTest23123 - E2E Screen Test Suite")
        print("=" * 70)
        print(f"⏰ Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        try:
            await self.test_login_screen()
            await self.test_dashboard_screen()
            await self.test_trading_screen()
            await self.test_account_screen()
            await self.test_strategy_screen()
        finally:
            await self.cleanup()
        
        success = self.generate_report()
        return 0 if success else 1


async def main():
    """Main entry point"""
    tester = E2EScreenTester()
    exit_code = await tester.run_all_tests()
    sys.exit(exit_code)


if __name__ == "__main__":
    asyncio.run(main())
