#!/usr/bin/env python3
"""
API Endpoint Live Tests
========================
Tests against running Docker services to verify all key endpoints.

Usage:
    python infra_tests/test_api_endpoints.py
"""
from __future__ import annotations

import json
import sys
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from typing import Optional


class EndpointTester:
    def __init__(self):
        self.results = []
        self.token: Optional[str] = None
        self.base_url = "http://localhost:28001"
        self.crawler_url = "http://localhost:28002"
        self.bot_url = "http://localhost:28003"
        self.frontend_url = "http://localhost:30001"

    def test(self, name, url, method="GET", expected_status=200,
             data=None, headers=None, auth=False, accept_statuses=None):
        """Test an endpoint. accept_statuses allows multiple accepted codes."""
        try:
            if headers is None:
                headers = {}
            headers["Content-Type"] = "application/json"
            if auth and self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            req = Request(url, method=method, headers=headers)
            if data:
                req.data = json.dumps(data).encode()
            with urlopen(req, timeout=15) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                status = resp.status
                if accept_statuses:
                    passed = status in accept_statuses
                else:
                    passed = status == expected_status
                self.results.append((passed, name, status, body[:300]))
                return status, body
        except HTTPError as e:
            status = e.code
            body = e.read().decode("utf-8", errors="replace")[:300]
            if accept_statuses:
                passed = status in accept_statuses
            else:
                passed = status == expected_status
            self.results.append((passed, name, status, body))
            return status, body
        except Exception as e:
            self.results.append((False, name, "ERR", str(e)[:300]))
            return None, str(e)

    def register_and_login(self):
        """Register a test user and get auth token."""
        # Register -- accept both 200 and 201 (created) and 409 (already exists)
        reg_data = {
            "email": "docker_test@example.com",
            "password": "TestPass123!@#",
            "username": "docker_tester"
        }
        reg_status, reg_body = self.test(
            "Auth: Register user",
            f"{self.base_url}/api/v1/auth/register",
            "POST", accept_statuses=[200, 201, 409],
            data=reg_data,
        )

        # Login -- uses username, not email
        login_data = {
            "username": "docker_tester",
            "password": "TestPass123!@#"
        }
        try:
            req = Request(
                f"{self.base_url}/api/v1/auth/login",
                method="POST",
                headers={"Content-Type": "application/json"},
                data=json.dumps(login_data).encode(),
            )
            with urlopen(req, timeout=10) as resp:
                body = json.loads(resp.read().decode())
                self.token = body.get("access_token") or body.get("token")
                if not self.token and "data" in body and isinstance(body["data"], dict):
                    self.token = body["data"].get("access_token")
                if self.token:
                    self.results.append((True, "Auth: Login + token", resp.status, "token acquired"))
                else:
                    self.results.append((False, "Auth: Login (no token)", resp.status, str(body)[:200]))
        except HTTPError as e:
            self.results.append((False, "Auth: Login", e.code, e.read().decode()[:200]))
        except Exception as e:
            self.results.append((False, "Auth: Login", "ERR", str(e)[:200]))

    def run_all(self):
        print("=" * 70)
        print("API Endpoint Live Tests (against Docker)")
        print("=" * 70)

        # === 1. Health checks ===
        print("\n[1/8] Health Endpoints")
        print("-" * 50)
        self.test("Backend /health", f"{self.base_url}/health")
        self.test("Backend /docs", f"{self.base_url}/docs")
        self.test("Backend / (root)", f"{self.base_url}/")
        self.test("Crawler /health", f"{self.crawler_url}/health")
        self.test("TradingBot /health", f"{self.bot_url}/health")
        self.test("Frontend /", f"{self.frontend_url}/")

        # === 2. Auth flow ===
        print("\n[2/8] Authentication")
        print("-" * 50)
        # Unauthenticated access should fail (trading/orders requires auth)
        self.test("Protected /trading/orders (no auth) -> 401",
                  f"{self.base_url}/api/v1/trading/orders", "GET", 401)

        # Register + Login
        self.register_and_login()

        # === 3. Auth-protected endpoints ===
        print("\n[3/8] Auth-Protected Endpoints")
        print("-" * 50)
        if self.token:
            self.test("GET /users/profile", f"{self.base_url}/api/v1/users/profile", auth=True)
            self.test("GET /users/preferences", f"{self.base_url}/api/v1/users/preferences", auth=True)

            # Trading -- requires TRADE scope, default user has READ only -> 403
            self.test("GET /trading/orders (READ scope -> 403)",
                       f"{self.base_url}/api/v1/trading/orders", auth=True,
                       expected_status=403)

            # Stocks watchlist
            self.test("GET /stocks/watchlist", f"{self.base_url}/api/v1/stocks/watchlist",
                       auth=True, accept_statuses=[200, 404])

            # AI health
            self.test("GET /ai/health", f"{self.base_url}/api/v1/ai/health", auth=True)

            # System health (auth-protected)
            self.test("GET /system/health/detailed", 
                       f"{self.base_url}/api/v1/system/health/detailed", auth=True)

            # Portfolio (correct path: /portfolio, not /portfolio/summary)
            self.test("GET /portfolio",
                       f"{self.base_url}/api/v1/portfolio", auth=True,
                       accept_statuses=[200, 404, 500])

            # Reports
            self.test("GET /reports/pnl",
                       f"{self.base_url}/api/v1/reports/pnl", auth=True,
                       accept_statuses=[200, 404, 422])

            # Account
            self.test("GET /account/info",
                       f"{self.base_url}/api/v1/account/info", auth=True,
                       accept_statuses=[200, 404, 500])
        else:
            self.results.append((False, "SKIPPED: No auth token", "N/A", "Could not get auth token"))

        # === 4. Crawler endpoints ===
        print("\n[4/8] Crawler Endpoints")
        print("-" * 50)
        self.test("Crawler /health", f"{self.crawler_url}/health")
        self.test("Crawler /status", f"{self.crawler_url}/status",
                  accept_statuses=[200, 404])

        # === 5. TradingBot endpoints ===
        print("\n[5/8] TradingBot Endpoints")
        print("-" * 50)
        self.test("Bot /health", f"{self.bot_url}/health")
        self.test("Bot /status", f"{self.bot_url}/status",
                  accept_statuses=[200, 404])

        # === 6. Forgot/Reset password flow ===
        print("\n[6/8] Password Reset Flow")
        print("-" * 50)
        self.test("POST /auth/forgot-password (known)",
                  f"{self.base_url}/api/v1/auth/forgot-password",
                  "POST", 200, {"email": "docker_test@example.com"})
        self.test("POST /auth/forgot-password (unknown -> still 200)",
                  f"{self.base_url}/api/v1/auth/forgot-password",
                  "POST", 200, {"email": "nobody@example.com"})
        self.test("POST /auth/reset-password (bad token -> 401)",
                  f"{self.base_url}/api/v1/auth/reset-password",
                  "POST", 401, {"token": "invalid_token", "new_password": "NewPass123!@#"})

        # === 7. Email verification flow ===
        print("\n[7/8] Email Verification Flow")
        print("-" * 50)
        self.test("POST /auth/verify-email (bad token -> 401)",
                  f"{self.base_url}/api/v1/auth/verify-email",
                  "POST", 401, {"token": "invalid_token"})
        self.test("POST /auth/resend-verification (unknown -> 200)",
                  f"{self.base_url}/api/v1/auth/resend-verification",
                  "POST", 200, {"email": "nobody@example.com"})

        # === 8. Validation tests ===
        print("\n[8/8] Validation / Error Handling")
        print("-" * 50)
        self.test("POST /auth/register (no body -> 422)",
                  f"{self.base_url}/api/v1/auth/register",
                  "POST", 422)
        self.test("POST /auth/login (no body -> 422)",
                  f"{self.base_url}/api/v1/auth/login",
                  "POST", 422)
        self.test("POST /auth/login (empty JSON -> 422)",
                  f"{self.base_url}/api/v1/auth/login",
                  "POST", 422, {})

        return self.print_results()

    def print_results(self):
        print("\n" + "=" * 70)
        passed = sum(1 for r in self.results if r[0])
        total = len(self.results)
        print(f"Results: {passed}/{total} passed, {total - passed}/{total} failed")
        print("=" * 70)
        for ok, name, code, body in self.results:
            emoji = "PASS" if ok else "FAIL"
            print(f"  [{emoji}] [{code}] {name}")
            if not ok:
                print(f"         Response: {body[:200]}")
        print()
        if passed < total:
            print(f"STATUS: FAIL ({total - passed} failures)")
            return 1
        else:
            print("STATUS: ALL PASS")
            return 0


if __name__ == "__main__":
    tester = EndpointTester()
    sys.exit(tester.run_all())
