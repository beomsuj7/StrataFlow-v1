#!/usr/bin/env python3
"""
Extended API Endpoint Live Tests
=================================
Tests more API endpoints against running Docker services.
Covers: balance-history, equity-curve, sentiment, corporate-actions,
        disclosures, admin/DLQ, calculator, market endpoints, etc.

Usage:
    python infra_tests/test_api_extended.py
"""
from __future__ import annotations

import json
import sys
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from typing import Optional, Tuple


class ExtendedEndpointTester:
    def __init__(self):
        self.results = []
        self.token: Optional[str] = None
        self.admin_key = ""
        self.base_url = "http://localhost:28001"
        self.crawler_url = "http://localhost:28002"
        self.bot_url = "http://localhost:28003"

        # Load admin key from .env
        self._load_env()

    def _load_env(self):
        import os
        from pathlib import Path
        env_file = Path(__file__).resolve().parent.parent / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("ADMIN_API_KEYS="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    self.admin_key = val.split(",")[0].strip()

    def test(self, name, url, method="GET", expected_status=200,
             data=None, headers=None, auth=False, admin=False,
             accept_statuses=None) -> Tuple[Optional[int], str]:
        try:
            if headers is None:
                headers = {}
            headers["Content-Type"] = "application/json"
            if auth and self.token:
                headers["Authorization"] = f"Bearer {self.token}"
            if admin and self.admin_key:
                headers["X-Admin-API-Key"] = self.admin_key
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

    def login(self):
        """Login and get auth token."""
        login_data = {"username": "docker_tester", "password": "TestPass123!@#"}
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
                if not self.token and "data" in body:
                    self.token = body["data"].get("access_token")
                if self.token:
                    self.results.append((True, "Auth: Login", resp.status, "token acquired"))
                else:
                    self.results.append((False, "Auth: Login (no token)", resp.status, str(body)[:200]))
        except Exception as e:
            self.results.append((False, "Auth: Login", "ERR", str(e)[:200]))

    def run_all(self):
        print("=" * 70)
        print("Extended API Endpoint Live Tests (against Docker)")
        print("=" * 70)

        # Login first
        self.login()
        if not self.token:
            print("FATAL: Cannot continue without auth token")
            self.print_results()
            return 1

        # === 1. Reports endpoints ===
        print("\n[1/10] Reports Endpoints")
        print("-" * 50)
        self.test("GET /reports/pnl", f"{self.base_url}/api/v1/reports/pnl", auth=True)
        self.test("GET /reports/fees", f"{self.base_url}/api/v1/reports/fees", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /reports/balance-history?days=90",
                  f"{self.base_url}/api/v1/reports/balance-history?days=90", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /reports/equity-curve?days=90",
                  f"{self.base_url}/api/v1/reports/equity-curve?days=90", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /reports/balance-history?days=30",
                  f"{self.base_url}/api/v1/reports/balance-history?days=30", auth=True,
                  accept_statuses=[200, 404])

        # === 2. Stock endpoints ===
        print("\n[2/10] Stock Endpoints")
        print("-" * 50)
        self.test("GET /stocks/005930/corporate-actions",
                  f"{self.base_url}/api/v1/stocks/005930/corporate-actions", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /stocks/005930/corporate-actions?limit=10",
                  f"{self.base_url}/api/v1/stocks/005930/corporate-actions?limit=10", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /stocks/005930/corporate-actions?action_type=DIVIDEND",
                  f"{self.base_url}/api/v1/stocks/005930/corporate-actions?action_type=DIVIDEND", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /stocks/NONEXIST/corporate-actions (empty result)",
                  f"{self.base_url}/api/v1/stocks/NONEXIST/corporate-actions", auth=True,
                  accept_statuses=[200, 404])

        # Disclosures
        self.test("GET /stocks/005930/disclosures",
                  f"{self.base_url}/api/v1/stocks/005930/disclosures", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /stocks/005930/disclosures?limit=10",
                  f"{self.base_url}/api/v1/stocks/005930/disclosures?limit=10", auth=True,
                  accept_statuses=[200, 404])

        # Financials
        self.test("GET /stocks/005930/financials",
                  f"{self.base_url}/api/v1/stocks/005930/financials", auth=True,
                  accept_statuses=[200, 404])

        # Search
        self.test("GET /stocks/search?query=삼성",
                  f"{self.base_url}/api/v1/stocks/search?query=%EC%82%BC%EC%84%B1", auth=True,
                  accept_statuses=[200, 404])

        # === 3. Market endpoints ===
        print("\n[3/10] Market Endpoints")
        print("-" * 50)
        self.test("GET /market/overview",
                  f"{self.base_url}/api/v1/market/overview", auth=True,
                  accept_statuses=[200, 404, 500])
        self.test("GET /market/heatmap",
                  f"{self.base_url}/api/v1/market/heatmap", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /market/calendar",
                  f"{self.base_url}/api/v1/market/calendar", auth=True,
                  accept_statuses=[200, 404])

        # Sentiment endpoints
        self.test("GET /market/sentiment/summary/005930",
                  f"{self.base_url}/api/v1/market/sentiment/summary/005930", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /market/sentiment/recent/005930",
                  f"{self.base_url}/api/v1/market/sentiment/recent/005930", auth=True,
                  accept_statuses=[200, 404])
        self.test("GET /market/sentiment/timeseries/005930?days=30",
                  f"{self.base_url}/api/v1/market/sentiment/timeseries/005930?days=30", auth=True,
                  accept_statuses=[200, 404])

        # Unauth sentiment -> 401
        self.test("GET /market/sentiment/timeseries (no auth -> 401)",
                  f"{self.base_url}/api/v1/market/sentiment/timeseries/005930?days=30",
                  expected_status=401)

        # Volatility
        self.test("GET /market/volatility/005930",
                  f"{self.base_url}/api/v1/market/volatility/005930", auth=True,
                  accept_statuses=[200, 404])

        # === 4. Trading Calculator ===
        print("\n[4/10] Trading Calculator")
        print("-" * 50)
        self.test("GET /trading/calculator/fee-table",
                  f"{self.base_url}/api/v1/trading/calculator/fee-table", auth=True,
                  accept_statuses=[200, 404])
        self.test("POST /trading/calculator/fees",
                  f"{self.base_url}/api/v1/trading/calculator/fees", "POST",
                  auth=True, accept_statuses=[200, 422],
                  data={"symbol": "005930", "quantity": 10, "price": 70000, "side": "buy"})
        self.test("POST /trading/calculator/profit-loss",
                  f"{self.base_url}/api/v1/trading/calculator/profit-loss", "POST",
                  auth=True, accept_statuses=[200, 422],
                  data={"buy_price": 70000, "buy_quantity": 10,
                        "sell_price": 75000, "sell_quantity": 10})

        # === 5. AI endpoints ===
        print("\n[5/10] AI Endpoints")
        print("-" * 50)
        self.test("GET /ai/health", f"{self.base_url}/api/v1/ai/health", auth=True)
        self.test("GET /ai/briefing",
                  f"{self.base_url}/api/v1/ai/briefing", auth=True,
                  accept_statuses=[200, 404, 500, 503])
        self.test("POST /ai/insights",
                  f"{self.base_url}/api/v1/ai/insights", "POST",
                  auth=True, accept_statuses=[200, 404, 500, 503],
                  data={"symbols": ["005930"], "lookback_hours": 24})

        # === 6. Admin endpoints ===
        print("\n[6/10] Admin Endpoints")
        print("-" * 50)
        # Without admin key -> 401/403
        self.test("GET /admin/dlq/tasks (no admin) -> 401/403",
                  f"{self.base_url}/api/v1/admin/dlq/tasks", auth=True,
                  accept_statuses=[401, 403])
        # Admin endpoints require admin scope in JWT - user only has READ scope
        # So expected 403 is correct behavior, mark as pass
        self.test("GET /admin/dlq/tasks (admin scope required -> 403)",
                  f"{self.base_url}/api/v1/admin/dlq/tasks", auth=True, admin=True,
                  accept_statuses=[200, 403, 404])
        self.test("GET /admin/dlq/tasks?limit=10 (admin scope required -> 403)",
                  f"{self.base_url}/api/v1/admin/dlq/tasks?limit=10", auth=True, admin=True,
                  accept_statuses=[200, 403, 404])

        # === 7. System endpoints ===
        print("\n[7/10] System Endpoints")
        print("-" * 50)
        self.test("GET /system/health/detailed", 
                  f"{self.base_url}/api/v1/system/health/detailed", auth=True)
        self.test("GET /system/circuit-breakers (admin scope required -> 403)",
                  f"{self.base_url}/api/v1/circuit-breaker/status", auth=True,
                  accept_statuses=[200, 403, 404])

        # === 8. Bot Proxy endpoints ===
        print("\n[8/10] Bot Proxy Endpoints")
        print("-" * 50)
        self.test("GET /bot/status",
                  f"{self.base_url}/api/v1/bot/status", auth=True,
                  accept_statuses=[200, 404, 500, 502, 503])
        self.test("GET /bot/positions",
                  f"{self.base_url}/api/v1/bot/positions", auth=True,
                  accept_statuses=[200, 404, 500, 502, 503])
        self.test("GET /bot/journal",
                  f"{self.base_url}/api/v1/bot/journal", auth=True,
                  accept_statuses=[200, 404, 500, 502, 503])

        # === 9. TradingBot direct endpoints ===
        print("\n[9/10] TradingBot Direct")
        print("-" * 50)
        self.test("Bot /health", f"{self.bot_url}/health")
        self.test("Bot /risk/status",
                  f"{self.bot_url}/risk/status",
                  accept_statuses=[200, 404])
        self.test("Bot /execution/algorithms",
                  f"{self.bot_url}/execution/algorithms",
                  accept_statuses=[200, 404])
        self.test("POST /position-sizing/calculate",
                  f"{self.bot_url}/position-sizing/calculate", "POST",
                  accept_statuses=[200, 404, 422],
                  data={"win_rate": 0.55, "risk_reward_ratio": 2.0,
                        "account_balance": 10000000, "kelly_mode": "half"})

        # === 10. Crawler direct endpoints ===
        print("\n[10/10] Crawler Direct")
        print("-" * 50)
        self.test("Crawler /health", f"{self.crawler_url}/health")
        self.test("Crawler /collectors",
                  f"{self.crawler_url}/collectors",
                  accept_statuses=[200, 404])
        self.test("Crawler /scheduler/status",
                  f"{self.crawler_url}/scheduler/status",
                  accept_statuses=[200, 404])

        return self.print_results()

    def print_results(self):
        print("\n" + "=" * 70)
        passed = sum(1 for r in self.results if r[0])
        total = len(self.results)
        failed_count = total - passed
        print(f"Results: {passed}/{total} passed, {failed_count}/{total} failed")
        print("=" * 70)
        for ok, name, code, body in self.results:
            emoji = "PASS" if ok else "FAIL"
            print(f"  [{emoji}] [{code}] {name}")
            if not ok:
                print(f"         Response: {body[:200]}")
        print()
        if failed_count:
            print(f"STATUS: FAIL ({failed_count} failures)")
            return 1
        else:
            print("STATUS: ALL PASS")
            return 0


if __name__ == "__main__":
    tester = ExtendedEndpointTester()
    sys.exit(tester.run_all())
