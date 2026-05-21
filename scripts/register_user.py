"""Register test users for development with proper scope assignment.

Creates three test users via the registration API, then elevates their
scopes directly in PostgreSQL so that:
  - admin  -> ["read", "trade", "admin"]  (full access)
  - trader -> ["read", "trade"]           (can execute trades)
  - viewer -> ["read"]                    (read-only, default)

This solves the chicken-and-egg problem where the admin role-change API
(PUT /admin/users/{id}/role) itself requires admin scope, which no user
starts with after a fresh registration.

Usage:
    python scripts/register_user.py                         # default localhost:8000
    BASE_URL=http://localhost:28001 python scripts/register_user.py  # custom URL
"""
import os
import subprocess
import urllib.request
import json
import sys

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")

# Docker DB connection settings (matches docker-compose.yml)
DB_CONTAINER = os.environ.get("DB_CONTAINER", "trading_db")
DB_USER = os.environ.get("DB_USER", "trading_user")
DB_NAME = os.environ.get("DB_NAME", "trading_db")

users = [
    {"username": "admin", "email": "admin@test.com", "password": os.environ.get("ADMIN_PASSWORD", "admin123")},
    {"username": "trader", "email": "trader@test.com", "password": os.environ.get("TRADER_PASSWORD", "trader123")},
    {"username": "viewer", "email": "viewer@test.com", "password": os.environ.get("VIEWER_PASSWORD", "viewer123")},
]

# Scope mapping: username -> required scopes (production-ready)
SCOPE_MAP = {
    "admin": '["read","trade","admin"]',
    "trader": '["read","trade"]',
    "viewer": '["read"]',
}


# -- Step 1: Register users via API ------------------------------------------

print("=" * 60)
print("Step 1: Register users via API")
print("=" * 60)

for user in users:
    data = json.dumps(user).encode()
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/auth/register",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    try:
        resp = urllib.request.urlopen(req, timeout=10)
        body = resp.read().decode()
        print(f"  OK {resp.status} {user['username']}: {body[:100]}")
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"  ERR {e.code} {user['username']}: {body[:100]}")
    except Exception as e:
        print(f"  FAIL {user['username']}: {type(e).__name__}: {e}")


# -- Step 2: Elevate scopes directly in PostgreSQL --------------------------

print()
print("=" * 60)
print("Step 2: Elevate user scopes in PostgreSQL")
print("=" * 60)

for username, scopes in SCOPE_MAP.items():
    # Use dollar-quoting ($$) to avoid shell escaping issues with JSON
    sql = f"UPDATE users SET scopes = $${scopes}$$ WHERE username = $${username}$$;"
    try:
        result = subprocess.run(
            ["docker", "exec", "-i", DB_CONTAINER, "psql", "-U", DB_USER, "-d", DB_NAME],
            input=sql,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0 and "UPDATE" in result.stdout:
            print(f"  OK {username}: scopes -> {scopes}")
        else:
            stderr = result.stderr.strip()
            print(f"  WARN {username}: {result.stdout.strip()} {stderr}")
    except FileNotFoundError:
        print(f"  SKIP {username}: docker not found (non-Docker environment)")
        break
    except subprocess.TimeoutExpired:
        print(f"  FAIL {username}: psql timeout")
    except Exception as e:
        print(f"  FAIL {username}: {type(e).__name__}: {e}")


# -- Step 3: Verify ---------------------------------------------------------

print()
print("=" * 60)
print("Step 3: Verify scopes")
print("=" * 60)

for user in users:
    try:
        login_data = json.dumps(
            {"username": user["username"], "password": user["password"]}
        ).encode()
        login_req = urllib.request.Request(
            f"{BASE_URL}/api/v1/auth/login",
            data=login_data,
            headers={"Content-Type": "application/json"},
        )
        login_resp = urllib.request.urlopen(login_req, timeout=10)
        token = json.loads(login_resp.read().decode())["access_token"]

        me_req = urllib.request.Request(
            f"{BASE_URL}/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        me_resp = urllib.request.urlopen(me_req, timeout=10)
        me_data = json.loads(me_resp.read().decode())
        print(f"  [OK] {user['username']}: scopes={me_data.get('scopes', '?')}")
    except Exception as e:
        print(f"  [FAIL] {user['username']}: {type(e).__name__}: {e}")

print()
print("Done. Users are production-ready.")
