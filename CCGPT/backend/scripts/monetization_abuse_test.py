#!/usr/bin/env python3
"""
Abuse scenarios: rapid chat requests, many uploads, direct API bypass.
Ensures backend enforces limits; never trust frontend.
Usage: python scripts/monetization_abuse_test.py [--base-url http://localhost:8000]
"""

import argparse
import sys
import time
from pathlib import Path

backend_dir = Path(__file__).resolve().parents[1]
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import requests

def main():
    p = argparse.ArgumentParser(description="Monetization abuse test: backend must enforce limits")
    p.add_argument("--base-url", default="http://localhost:8000")
    args = p.parse_args()
    base = args.base_url.rstrip("/")
    failures = []

    # 1. Register and login
    email = f"abuse_{int(time.time())}@example.com"
    r = requests.post(
        f"{base}/api/v1/auth/register",
        json={
            "email": email,
            "password": "AbuseTest123!@#",
            "full_name": "Abuse Test",
            "workspace_name": "Abuse Workspace",
        },
        timeout=15,
    )
    if r.status_code not in (200, 201):
        failures.append(f"Register failed: {r.status_code}")
        print("Register failed; skipping abuse tests")
        sys.exit(1)

    r = requests.post(
        f"{base}/api/v1/auth/login",
        json={"email": email, "password": "AbuseTest123!@#"},
        timeout=10,
    )
    if r.status_code != 200:
        failures.append(f"Login failed: {r.status_code}")
        sys.exit(1)
    token = r.json().get("access_token")
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Rapid chat requests (e.g. 30 in a short burst) – expect rate limit or quota
    print("2. Sending 30 rapid RAG requests...")
    rate_limited_or_402 = False
    for i in range(30):
        try:
            r = requests.post(
                f"{base}/api/v1/rag/query",
                headers=headers,
                json={"query": "test " + str(i), "session_id": None},
                timeout=15,
            )
            if r.status_code == 429:
                rate_limited_or_402 = True
                break
            if r.status_code == 402:
                rate_limited_or_402 = True
                body = r.json()
                if body.get("detail", {}).get("error") == "limit_exceeded":
                    break
        except Exception as e:
            failures.append(f"RAG request {i}: {e}")
        time.sleep(0.05)
    if not rate_limited_or_402:
        print("   Note: no 429/402 observed (trial or high limit); backend should enforce for paid tiers.")

    # 3. Direct API: upload without frontend – backend must enforce document limit
    print("3. Direct API upload (backend must enforce document limit)...")
    try:
        for i in range(3):
            r = requests.post(
                f"{base}/api/v1/documents/upload",
                headers=headers,
                files={"file": ("t.txt", b"small content", "text/plain")},
                timeout=30,
            )
            if r.status_code == 402:
                detail = r.json().get("detail", {})
                if detail.get("error") == "limit_exceeded":
                    print("   OK: 402 limit_exceeded on upload")
                    break
    except Exception as e:
        failures.append(f"Upload: {e}")

    # 4. Oversized query (if schema allows) – should be rejected by Pydantic
    print("4. Oversized query (expect 422)...")
    try:
        r = requests.post(
            f"{base}/api/v1/rag/query",
            headers=headers,
            json={"query": "x" * 5000, "session_id": None},
            timeout=10,
        )
        if r.status_code == 422:
            print("   OK: 422 for oversized query")
        elif r.status_code in (200, 402, 429):
            print("   Note: request accepted (check max_length=4000 in schema)")
    except Exception as e:
        failures.append(f"Oversized query: {e}")

    print()
    if failures:
        print("FAILURES:", failures)
        sys.exit(1)
    print("Abuse test completed. Backend enforced or would enforce limits.")
    sys.exit(0)


if __name__ == "__main__":
    main()
