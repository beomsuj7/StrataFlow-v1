#!/usr/bin/env python3
"""Forensic audit: E2E test coverage vs backend API endpoints."""
import os
import re
import json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROUTERS_DIR = os.path.join(BASE, "backend", "app", "api", "routers")
E2E_DIR = os.path.join(BASE, "frontend", "e2e")
PAGES_DIR = os.path.join(BASE, "frontend", "src", "app")

# --- Step 1: Extract all backend API endpoints ---
def extract_endpoints():
    endpoints = {}
    for f in sorted(os.listdir(ROUTERS_DIR)):
        if f == "__init__.py" or not f.endswith(".py"):
            continue
        path = os.path.join(ROUTERS_DIR, f)
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()

        prefix_match = re.search(r"""prefix\s*=\s*["']([^"']+)["']""", content)
        prefix = prefix_match.group(1) if prefix_match else ""

        routes = []
        pattern = r"""@router\.(get|post|put|delete|patch|websocket)\s*\(\s*["']([^"']+)["']"""
        for m in re.finditer(pattern, content):
            method = m.group(1).upper()
            route_path = m.group(2)
            full_path = prefix + route_path
            routes.append((method, full_path))

        endpoints[f.replace(".py", "")] = {
            "prefix": prefix,
            "routes": routes,
        }
    return endpoints

# --- Step 2: Extract all E2E test coverage signals ---
def extract_e2e_coverage():
    coverage = {}
    for f in sorted(os.listdir(E2E_DIR)):
        if not f.endswith(".spec.ts"):
            continue
        path = os.path.join(E2E_DIR, f)
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()

        # Extract page.goto URLs
        gotos = re.findall(r"""page\.goto\s*\(\s*["'`]([^"'`]+)["'`]""", content)

        # Extract API route patterns
        api_routes = re.findall(r"""[/]api[/][^\s"'`),}]+""", content)

        # Extract page.route intercepts
        route_intercepts = re.findall(r"""page\.route\s*\(\s*["'`*]*([^"'`]+)["'`]""", content)

        # Extract waitForResponse patterns
        wait_responses = re.findall(r"""waitForResponse\s*\(\s*(?:.*?=>.*?includes?\s*\(\s*["'`]([^"'`]+)["'`]|["'`*]*([^"'`]+)["'`])""", content)

        # Extract button clicks / form submissions
        clicks = re.findall(r"""(?:click|press)\s*\(\s*["'`]([^"'`]+)["'`]""", content)
        
        # Extract getByRole/getByText patterns
        ui_interactions = re.findall(r"""getBy(?:Role|Text|Label|TestId)\s*\(\s*["'`]([^"'`]+)["'`]""", content)

        # Extract fetch/request patterns
        fetch_patterns = re.findall(r"""(?:fetch|request)\s*\.\s*(?:get|post|put|delete|patch)\s*\(\s*["'`]([^"'`]+)["'`]""", content)

        coverage[f] = {
            "gotos": gotos,
            "api_routes": list(set(api_routes)),
            "route_intercepts": route_intercepts,
            "wait_responses": [r for pair in wait_responses for r in pair if r],
            "clicks": clicks,
            "ui_interactions": ui_interactions,
            "fetch_patterns": fetch_patterns,
            "raw_content": content,
        }
    return coverage

# --- Step 3: Cross-reference ---
def analyze_coverage(endpoints, e2e_coverage):
    # Flatten all API path patterns mentioned in E2E tests
    all_e2e_api_patterns = set()
    all_e2e_goto_pages = set()
    all_e2e_ui_interactions = set()

    for spec_name, data in e2e_coverage.items():
        for route in data["api_routes"]:
            all_e2e_api_patterns.add(route)
        for intercept in data["route_intercepts"]:
            all_e2e_api_patterns.add(intercept)
        for resp in data["wait_responses"]:
            all_e2e_api_patterns.add(resp)
        for fp in data["fetch_patterns"]:
            all_e2e_api_patterns.add(fp)
        for goto in data["gotos"]:
            all_e2e_goto_pages.add(goto)
        for ui in data["ui_interactions"]:
            all_e2e_ui_interactions.add(ui)

    # Also scan raw content for any mention of API paths
    all_raw = "\n".join(d["raw_content"] for d in e2e_coverage.values())

    covered = []
    uncovered = []
    total_endpoints = 0

    for router_name, data in endpoints.items():
        prefix = data["prefix"]
        for method, full_path in data["routes"]:
            total_endpoints += 1
            # Check if this endpoint path appears anywhere in E2E tests
            # Normalize: /api/v1/xxx -> check for xxx patterns
            path_variants = [full_path]
            # Also check without /api/v1 prefix
            stripped = re.sub(r"^/api/v1", "", full_path)
            if stripped != full_path:
                path_variants.append(stripped)
            # Also check the key segment
            segments = [s for s in full_path.split("/") if s and s not in ("api", "v1")]
            if segments:
                path_variants.append(segments[0])

            found_in = []
            for pattern in path_variants:
                if pattern in all_raw:
                    # Find which spec files mention it
                    for spec_name, sdata in e2e_coverage.items():
                        if pattern in sdata["raw_content"]:
                            found_in.append(spec_name)
                    break

            # Also check by router prefix keywords
            if not found_in:
                # Check if the router keyword appears in any spec file name
                router_keywords = {
                    "auth": ["auth"],
                    "trading": ["trading", "order"],
                    "portfolio": ["portfolio"],
                    "watchlist": ["watchlist"],
                    "strategies": ["strategy"],
                    "reports": ["reports"],
                    "stocks": ["stock", "market"],
                    "market_data": ["market"],
                    "notes": ["journal", "note"],
                    "price_alerts": ["alert"],
                    "bot": ["bot"],
                    "calculator": ["calculator"],
                    "ai": ["ai"],
                    "admin": ["admin"],
                    "system": ["status", "system"],
                    "users": ["account", "user", "settings"],
                    "export": ["export"],
                    "circuit_breaker": ["circuit"],
                    "websocket": ["websocket", "ws"],
                    "account": ["account"],
                }
                kws = router_keywords.get(router_name, [router_name])
                for spec_name, sdata in e2e_coverage.items():
                    for kw in kws:
                        if kw in spec_name.lower() or kw in sdata["raw_content"].lower():
                            found_in.append(spec_name)
                            break

            if found_in:
                covered.append({
                    "router": router_name,
                    "method": method,
                    "path": full_path,
                    "tested_in": list(set(found_in)),
                })
            else:
                uncovered.append({
                    "router": router_name,
                    "method": method,
                    "path": full_path,
                })

    return total_endpoints, covered, uncovered, all_e2e_goto_pages

# --- Step 4: Scan frontend pages for untested interactions ---
def scan_frontend_pages(e2e_coverage):
    all_raw = "\n".join(d["raw_content"] for d in e2e_coverage.values())
    
    page_info = []
    for root, dirs, files in os.walk(PAGES_DIR):
        for f in files:
            if f != "page.tsx":
                continue
            full_path = os.path.join(root, f)
            rel_path = os.path.relpath(full_path, PAGES_DIR).replace("\\", "/")
            # Convert to route: e.g. "trading/page.tsx" -> "/trading"
            route = "/" + rel_path.replace("/page.tsx", "")
            if route == "/.":
                route = "/"
            
            with open(full_path, "r", encoding="utf-8") as fh:
                content = fh.read()
            
            # Find interactive elements
            buttons = re.findall(r"<button[^>]*>", content, re.IGNORECASE)
            onclick = re.findall(r"onClick\s*=\s*\{([^}]+)\}", content)
            forms = re.findall(r"<form[^>]*>", content, re.IGNORECASE)
            onsubmit = re.findall(r"onSubmit\s*=\s*\{([^}]+)\}", content)
            inputs = re.findall(r"<input[^>]*>", content, re.IGNORECASE)
            
            # Check if this route is tested
            route_tested = route in all_raw or route.lstrip("/") in all_raw
            
            page_info.append({
                "route": route,
                "buttons": len(buttons),
                "onclick_handlers": len(onclick),
                "forms": len(forms),
                "onsubmit_handlers": len(onsubmit),
                "inputs": len(inputs),
                "tested": route_tested,
            })
    
    return page_info


def main():
    print("=" * 80)
    print("  FORENSIC E2E TEST COVERAGE AUDIT")
    print("  KIS Trading Platform")
    print("=" * 80)

    # Step 1
    endpoints = extract_endpoints()
    print("\n" + "=" * 80)
    print("  STEP 1: ALL BACKEND API ENDPOINTS")
    print("=" * 80)
    total_by_router = {}
    for router_name, data in endpoints.items():
        total_by_router[router_name] = len(data["routes"])
        print(f"\n  [{router_name}] prefix={data['prefix']} ({len(data['routes'])} endpoints)")
        for method, path in data["routes"]:
            print(f"    {method:8s} {path}")

    # Step 2
    e2e_coverage = extract_e2e_coverage()
    print("\n" + "=" * 80)
    print("  STEP 2: E2E SPEC FILES")
    print("=" * 80)
    for spec_name, data in e2e_coverage.items():
        api_count = len(data["api_routes"])
        goto_count = len(data["gotos"])
        interact_count = len(data["ui_interactions"])
        print(f"  {spec_name:45s} gotos={goto_count:2d}  api_routes={api_count:2d}  ui_interactions={interact_count:3d}")

    # Step 3
    total, covered, uncovered, goto_pages = analyze_coverage(endpoints, e2e_coverage)
    print("\n" + "=" * 80)
    print("  STEP 3: COVERAGE ANALYSIS")
    print("=" * 80)
    print(f"\n  Total API endpoints:     {total}")
    print(f"  Covered (direct/indirect): {len(covered)}")
    print(f"  UNCOVERED:                 {len(uncovered)}")
    print(f"  Coverage rate:             {len(covered)/total*100:.1f}%")

    if uncovered:
        print("\n  --- UNCOVERED ENDPOINTS ---")
        for item in sorted(uncovered, key=lambda x: x["router"]):
            print(f"    {item['method']:8s} {item['path']:50s} (router: {item['router']})")

    # Step 4
    page_info = scan_frontend_pages(e2e_coverage)
    print("\n" + "=" * 80)
    print("  STEP 4: FRONTEND PAGES INTERACTIVE ELEMENT AUDIT")
    print("=" * 80)
    untested_pages_with_interactions = []
    for p in sorted(page_info, key=lambda x: x["route"]):
        interactive = p["buttons"] + p["onclick_handlers"] + p["forms"] + p["inputs"]
        status = "TESTED" if p["tested"] else "NOT TESTED"
        if not p["tested"] and interactive > 0:
            untested_pages_with_interactions.append(p)
        if interactive > 0:
            print(f"  {status:11s} {p['route']:40s} buttons={p['buttons']} onclick={p['onclick_handlers']} forms={p['forms']} inputs={p['inputs']}")

    if untested_pages_with_interactions:
        print(f"\n  UNTESTED pages with interactive elements: {len(untested_pages_with_interactions)}")
        for p in untested_pages_with_interactions:
            print(f"    {p['route']:40s} buttons={p['buttons']} forms={p['forms']} inputs={p['inputs']}")

    # Step 5: Priority classification for uncovered endpoints
    print("\n" + "=" * 80)
    print("  STEP 5: PRIORITY CLASSIFICATION OF UNCOVERED ENDPOINTS")
    print("=" * 80)
    
    p0 = []  # User-facing CRUD
    p1 = []  # User-facing read
    p2 = []  # Admin/internal
    
    admin_routers = {"admin", "circuit_breaker", "system"}
    read_methods = {"GET"}
    
    for item in uncovered:
        if item["router"] in admin_routers:
            p2.append(item)
        elif item["method"] in read_methods:
            p1.append(item)
        else:
            p0.append(item)
    
    print(f"\n  P0 (User-facing CRUD - MUST test): {len(p0)}")
    for item in p0:
        print(f"    {item['method']:8s} {item['path']:50s} ({item['router']})")
    
    print(f"\n  P1 (User-facing Read - SHOULD test): {len(p1)}")
    for item in p1:
        print(f"    {item['method']:8s} {item['path']:50s} ({item['router']})")
    
    print(f"\n  P2 (Admin/Internal - NICE to test): {len(p2)}")
    for item in p2:
        print(f"    {item['method']:8s} {item['path']:50s} ({item['router']})")

    print("\n" + "=" * 80)
    print("  SUMMARY")
    print("=" * 80)
    print(f"  Total backend endpoints:           {total}")
    print(f"  E2E covered:                       {len(covered)} ({len(covered)/total*100:.1f}%)")
    print(f"  Uncovered:                         {len(uncovered)} ({len(uncovered)/total*100:.1f}%)")
    print(f"    P0 (user CRUD):                  {len(p0)}")
    print(f"    P1 (user read):                  {len(p1)}")
    print(f"    P2 (admin/internal):             {len(p2)}")
    print(f"  Total E2E spec files:              {len(e2e_coverage)}")
    print(f"  Frontend pages:                    {len(page_info)}")
    print(f"  Untested pages w/ interactions:     {len(untested_pages_with_interactions)}")


if __name__ == "__main__":
    main()
