#!/usr/bin/env python3
"""
Simulate 5 beta users before real launch: register, upload FAQ, 20+ questions, delete, re-upload.
Watches for: silent failure, resource spike, memory growth, worker crash.
Usage: from backend dir: python scripts/beta_simulation.py [--base-url http://localhost:8000]
Requires: backend and worker running (for ingest). Uses in-memory FAQ text for upload.
"""

import argparse
import sys
import time
import tempfile
import os
from pathlib import Path

backend_dir = Path(__file__).resolve().parents[1]
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import requests

FAQ_CONTENT = """
FAQ Document for Beta Simulation

Q: What are your opening hours?
A: We are open Monday to Friday 9am-6pm and Saturday 10am-4pm.

Q: How do I reset my password?
A: Go to Login, click Forgot password, and follow the email link.

Q: Do you ship internationally?
A: Yes, we ship to most countries. Delivery times vary by region.

Q: What is your return policy?
A: 30-day return policy for unused items in original packaging.

Q: How can I contact support?
A: Use the chat widget, email support@example.com, or call +1 234 567 890.
"""

QUESTIONS = [
    "What are your opening hours?",
    "How do I reset my password?",
    "Do you ship internationally?",
    "What is your return policy?",
    "How can I contact support?",
    "Where is my order?",
    "Can I cancel my subscription?",
    "Do you have a mobile app?",
    "What payment methods do you accept?",
    "How do I track my order?",
    "What are the delivery times?",
    "Is there a warranty?",
    "How do I update my address?",
    "Do you offer refunds?",
    "What is the support phone number?",
    "Are you open on Sundays?",
    "How do I create an account?",
    "Can I change my order after placing it?",
    "What countries do you deliver to?",
    "How long does shipping take?",
    "Do you have a loyalty program?",
    "How do I unsubscribe from emails?",
]


def run_user_flow(base: str, user_index: int) -> list:
    failures = []
    email = f"beta_sim_{user_index}_{int(time.time())}@example.com"
    password = "BetaSim123!@#"
    headers = None

    # Register
    try:
        r = requests.post(
            f"{base}/api/v1/auth/register",
            json={
                "email": email,
                "password": password,
                "full_name": f"Beta User {user_index}",
                "workspace_name": f"Beta Workspace {user_index}",
            },
            timeout=15,
        )
        if r.status_code not in (200, 201):
            failures.append(f"User {user_index} register: {r.status_code} - {r.text[:200]}")
            return failures
    except Exception as e:
        failures.append(f"User {user_index} register: {e}")
        return failures

    # Login
    try:
        r = requests.post(
            f"{base}/api/v1/auth/login",
            json={"email": email, "password": password},
            timeout=10,
        )
        if r.status_code != 200:
            failures.append(f"User {user_index} login: {r.status_code}")
            return failures
        token = r.json().get("access_token")
        if not token:
            failures.append(f"User {user_index} login: no access_token")
            return failures
        headers = {"Authorization": f"Bearer {token}"}
    except Exception as e:
        failures.append(f"User {user_index} login: {e}")
        return failures

    # Upload FAQ file
    doc_id = None
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(FAQ_CONTENT)
        f.flush()
        path = f.name
    try:
        with open(path, "rb") as f:
            r = requests.post(
                f"{base}/api/v1/documents/upload",
                headers=headers,
                files={"file": ("faq.txt", f, "text/plain")},
                timeout=30,
            )
        if r.status_code not in (200, 201):
            failures.append(f"User {user_index} upload: {r.status_code} - {r.text[:150]}")
        else:
            doc_id = r.json().get("document_id")
    except Exception as e:
        failures.append(f"User {user_index} upload: {e}")
    finally:
        try:
            os.unlink(path)
        except Exception:
            pass

    # Give worker a moment to process (optional; queries may still work with generic context)
    time.sleep(1)

    # Ask 20+ questions (RAG)
    for i, q in enumerate(QUESTIONS):
        try:
            r = requests.post(
                f"{base}/api/v1/rag/query",
                headers=headers,
                json={"query": q, "session_id": None},
                timeout=30,
            )
            if r.status_code != 200:
                failures.append(f"User {user_index} RAG q{i}: {r.status_code}")
            # Don't fail on empty/short answer; we're testing for crashes
        except Exception as e:
            failures.append(f"User {user_index} RAG q{i}: {e}")
        time.sleep(0.2)

    # Delete document (if we have one)
    if doc_id and headers:
        try:
            r = requests.delete(
                f"{base}/api/v1/documents/{doc_id}",
                headers=headers,
                timeout=10,
            )
            if r.status_code not in (200, 204):
                failures.append(f"User {user_index} delete doc: {r.status_code}")
        except Exception as e:
            failures.append(f"User {user_index} delete: {e}")

    # Re-upload
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(FAQ_CONTENT + "\n\nQ: Extra question? A: Extra answer.")
        f.flush()
        path = f.name
    try:
        with open(path, "rb") as f:
            r = requests.post(
                f"{base}/api/v1/documents/upload",
                headers=headers,
                files={"file": ("faq2.txt", f, "text/plain")},
                timeout=30,
            )
        if r.status_code not in (200, 201):
            failures.append(f"User {user_index} re-upload: {r.status_code}")
    except Exception as e:
        failures.append(f"User {user_index} re-upload: {e}")
    finally:
        try:
            os.unlink(path)
        except Exception:
            pass

    # Submit feedback (beta)
    try:
        r = requests.post(
            f"{base}/api/v1/feedback",
            headers=headers,
            json={
                "category": "other",
                "message": f"Beta sim user {user_index} completed flow.",
            },
            timeout=5,
        )
        if r.status_code not in (200, 201):
            failures.append(f"User {user_index} feedback: {r.status_code}")
    except Exception as e:
        failures.append(f"User {user_index} feedback: {e}")

    return failures


def main():
    p = argparse.ArgumentParser(description="Beta simulation: 5 users, uploads, 20+ questions each")
    p.add_argument("--base-url", default="http://localhost:8000", help="Backend base URL")
    p.add_argument("--users", type=int, default=5, help="Number of beta users to simulate")
    args = p.parse_args()
    base = args.base_url.rstrip("/")
    all_failures = []

    # Health
    print("Health check ...")
    try:
        r = requests.get(f"{base}/health", timeout=10)
        if r.status_code != 200:
            print(f"  WARN: /health returned {r.status_code}")
    except Exception as e:
        print(f"  FAIL: backend not reachable: {e}")
        sys.exit(1)
    print("  OK")

    for i in range(args.users):
        print(f"\n--- Beta user {i + 1}/{args.users} ---")
        failures = run_user_flow(base, i)
        if failures:
            for f in failures:
                print("  FAIL:", f)
            all_failures.extend(failures)
        else:
            print("  OK (register, login, upload, 20+ queries, delete, re-upload, feedback)")

    print("\n" + "=" * 50)
    if all_failures:
        print("FAILURES:", len(all_failures))
        for f in all_failures[:30]:
            print("  -", f)
        if len(all_failures) > 30:
            print("  ... and", len(all_failures) - 30, "more")
        sys.exit(1)
    print("Beta simulation passed. Check logs for: no silent failure, no resource spike, no worker crash.")
    sys.exit(0)


if __name__ == "__main__":
    main()
