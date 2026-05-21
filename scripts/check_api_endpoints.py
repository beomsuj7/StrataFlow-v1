"""Quick diagnostic: check all API endpoints the dashboard needs."""
import urllib.request
import json
import sys

BASE = "http://localhost:30001"

def api(method, path, token=None, data=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(f"{BASE}{path}", data=body, headers=headers, method=method)
    try:
        r = urllib.request.urlopen(req, timeout=10)
        return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()) if e.readable() else str(e)
    except Exception as e:
        return 0, str(e)

# 1. Login
status, body = api("POST", "/api/v1/auth/login", data={"username": "admin", "password": "admin123"})
print(f"[LOGIN] {status}")
if status != 200:
    print(f"  ERROR: {body}")
    sys.exit(1)
token = body["access_token"]

# 2. Check all endpoints
endpoints = [
    ("GET", "/api/v1/market/overview", "MarketOverview"),
    ("GET", "/api/v1/market/gainers?limit=20", "TopMovers/Gainers"),
    ("GET", "/api/v1/market/sentiment", "Sentiment"),
    ("GET", "/api/v1/bot/status", "BotStatus"),
    ("GET", "/api/v1/ai/news/latest?limit=3&hours=48", "LatestNews"),
    ("GET", "/api/v1/account/50160561-01/balance", "AccountBalance"),
    ("GET", "/api/v1/account/50160561-01/positions", "Positions"),
    ("GET", "/api/v1/strategies", "Strategies"),
]

for method, path, name in endpoints:
    status, body = api(method, path, token=token)
    if status == 200:
        if isinstance(body, dict):
            keys = list(body.keys())[:5]
            print(f"[{name}] {status} OK -- keys: {keys}")
            # Show specific values for key endpoints
            if name == "Sentiment":
                print(f"  overall={body.get('overall')}, fgi={body.get('fearGreedIndex')}")
            elif name == "BotStatus":
                print(f"  status={body.get('status')}, mode={body.get('mode')}")
            elif name == "LatestNews":
                articles = body.get("articles", [])
                print(f"  {len(articles)} articles")
                if articles:
                    a = articles[0]
                    print(f"  first: title={a.get('title','')[:40]}, source={a.get('source')}, sentiment={a.get('sentiment')}")
            elif name == "MarketOverview":
                indices = body.get("indices", [])
                print(f"  {len(indices)} indices: {[i.get('name') for i in indices]}")
        elif isinstance(body, list):
            print(f"[{name}] {status} OK -- {len(body)} items")
            if body and name == "TopMovers/Gainers":
                print(f"  first: symbol={body[0].get('symbol')}, name={body[0].get('name')}, price={body[0].get('price')}")
        else:
            print(f"[{name}] {status} OK -- {str(body)[:80]}")
    else:
        print(f"[{name}] {status} ERROR -- {str(body)[:100]}")

print("\nDone.")
