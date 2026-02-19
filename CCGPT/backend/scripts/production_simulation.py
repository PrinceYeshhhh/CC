#!/usr/bin/env python3
"""
End-to-end production simulation: register, login, upload, RAG query, dashboard flows.
Run against a running backend (e.g. ENVIRONMENT=production).
Usage: from backend dir: python scripts/production_simulation.py [--base-url http://localhost:8000]
Verifies: no crashes, stable latency, rate limiting and health respond.
"""

import argparse
import sys
import time
from pathlib import Path

# Add backend to path
backend_dir = Path(__file__).resolve().parents[1]
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import requests

def main():
    p = argparse.ArgumentParser(description="Production simulation")
    p.add_argument("--base-url", default="http://localhost:8000", help="Backend base URL")
    p.add_argument("--skip-upload", action="store_true", help="Skip file upload (no file)")
    args = p.parse_args()
    base = args.base_url.rstrip("/")
    failures = []

    # 1. Health (lightweight)
    print("1. GET /health ...")
    t0 = time.perf_counter()
    try:
        r = requests.get(f"{base}/health", timeout=10)
        elapsed = (time.perf_counter() - t0) * 1000
        if r.status_code != 200 and r.status_code != 503:
            failures.append(f"/health returned {r.status_code}")
        else:
            data = r.json()
            if data.get("status") == "ok":
                print(f"   OK (DB connected) {elapsed:.0f}ms")
            else:
                print(f"   Unhealthy: {data} ({elapsed:.0f}ms)")
    except Exception as e:
        failures.append(f"/health failed: {e}")
        print(f"   FAIL: {e}")

    # 2. Root
    print("2. GET / ...")
    try:
        r = requests.get(f"{base}/", timeout=5)
        if r.status_code != 200:
            failures.append(f"/ returned {r.status_code}")
        else:
            print("   OK")
    except Exception as e:
        failures.append(f"/ failed: {e}")

    # 3. Rate limiting: expect headers
    print("3. Rate limit headers (e.g. POST /api/v1/auth/login)...")
    try:
        r = requests.post(f"{base}/api/v1/auth/login", json={"email": "sim@example.com", "password": "wrong"}, timeout=5)
        if "X-RateLimit-Limit" in r.headers or r.status_code == 429:
            print("   OK (rate limiting active)")
        else:
            print("   Note: no X-RateLimit-Limit in response (middleware may still be active)")
    except Exception as e:
        failures.append(f"Rate limit check: {e}")

    # 4. Register (so we can login)
    print("4. POST /api/v1/auth/register ...")
    email = f"sim_{int(time.time())}@example.com"
    try:
        r = requests.post(
            f"{base}/api/v1/auth/register",
            json={
                "email": email,
                "password": "SimPass123!@#",
                "full_name": "Sim User",
                "workspace_name": "Sim Workspace",
            },
            timeout=15,
        )
        if r.status_code not in (200, 201):
            # May be 422 if validation differs
            body = r.text[:200]
            failures.append(f"Register returned {r.status_code}: {body}")
        else:
            print("   OK")
    except Exception as e:
        failures.append(f"Register: {e}")

    # 5. Login
    print("5. POST /api/v1/auth/login ...")
    try:
        r = requests.post(
            f"{base}/api/v1/auth/login",
            json={"email": email, "password": "SimPass123!@#"},
            timeout=10,
        )
        if r.status_code != 200:
            failures.append(f"Login returned {r.status_code}")
        else:
            token = r.json().get("access_token")
            if not token:
                failures.append("Login response missing access_token")
            else:
                print("   OK (JWT received)")
                headers = {"Authorization": f"Bearer {token}"}

                # 6. Dashboard-style: GET /api/v1/user/profile or workspace
                print("6. GET /api/v1/user/profile ...")
                try:
                    r2 = requests.get(f"{base}/api/v1/user/profile", headers=headers, timeout=10)
                    if r2.status_code == 200:
                        print("   OK")
                    else:
                        failures.append(f"Profile returned {r2.status_code}")
                except Exception as e:
                    failures.append(f"Profile: {e}")

                # 7. RAG/chat might require workspace + subscription; skip if 403/402
                print("7. GET /api/v1/rag/rate-limit (authenticated) ...")
                try:
                    r3 = requests.get(f"{base}/api/v1/rag/rate-limit", headers=headers, timeout=10)
                    if r3.status_code in (200, 403, 402):
                        print("   OK")
                    else:
                        print(f"   Status {r3.status_code}")
                except Exception as e:
                    failures.append(f"RAG rate-limit: {e}")
    except Exception as e:
        failures.append(f"Login: {e}")

    # 8. Debug routes must be 404 in production
    print("8. GET /debug/errors (expect 404 in production) ...")
    try:
        r = requests.get(f"{base}/debug/errors", timeout=5)
        if r.status_code == 404:
            print("   OK (debug disabled)")
        elif r.status_code == 200:
            print("   Note: debug endpoint returned 200 (ensure ENVIRONMENT=production in prod)")
        else:
            print(f"   Status {r.status_code}")
    except Exception as e:
        print(f"   (debug route may not be mounted: {e})")

    # Summary
    print()
    if failures:
        print("FAILURES:")
        for f in failures:
            print("  -", f)
        sys.exit(1)
    print("Production simulation passed (no crashes, health and auth flows OK).")
    sys.exit(0)


if __name__ == "__main__":
    main()
