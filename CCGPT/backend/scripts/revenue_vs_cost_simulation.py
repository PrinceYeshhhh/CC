#!/usr/bin/env python3
"""
Revenue vs cost simulation: 5 Starter, 3 Pro, 1 heavy user.
Compute total chats, estimated Gemini cost, revenue from subscriptions; confirm Revenue > Cost.
Usage: python scripts/revenue_vs_cost_simulation.py [--base-url http://localhost:8000]
"""

import argparse
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parents[1]
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

# Use tier_config for single source of truth
from app.core.tier_config import get_tier_limits

def main():
    p = argparse.ArgumentParser(description="Revenue vs cost simulation")
    p.add_argument("--base-url", default="http://localhost:8000")
    args = p.parse_args()

    # Simulated usage (no live API)
    STARTER_MONTHLY_USD = 29
    PRO_MONTHLY_USD = 99
    AGENCY_MONTHLY_USD = 299

    # 5 Starter, 3 Pro, 1 Agency
    revenue = 5 * STARTER_MONTHLY_USD + 3 * PRO_MONTHLY_USD + 1 * AGENCY_MONTHLY_USD

    # Simulated chats per tier (e.g. 80% of limit)
    starter_limit = get_tier_limits("starter").get("chats_per_month", 200)
    pro_limit = get_tier_limits("pro").get("chats_per_month", 2000)
    agency_limit = get_tier_limits("agency").get("chats_per_month", 20000)

    chats_starter = int(0.8 * starter_limit) * 5
    chats_pro = int(0.8 * pro_limit) * 3
    chats_agency_heavy = int(0.9 * agency_limit)  # 1 heavy user
    total_chats = chats_starter + chats_pro + chats_agency_heavy

    # Rough tokens per chat (input + output), then cost
    AVG_TOKENS_PER_CHAT = 1500
    COST_PER_1K = 0.0005
    total_tokens = total_chats * AVG_TOKENS_PER_CHAT
    cost_usd = (total_tokens / 1000.0) * COST_PER_1K

    print("Revenue vs cost simulation")
    print("  Tiers: 5 Starter, 3 Pro, 1 Agency (heavy)")
    print("  Revenue (month):", revenue, "USD")
    print("  Total chats (simulated):", total_chats)
    print("  Estimated tokens:", total_tokens)
    print("  Estimated Gemini cost (month):", round(cost_usd, 2), "USD")
    print("  Margin:", round(revenue - cost_usd, 2), "USD")
    if revenue > cost_usd:
        print("  Result: Revenue > Cost (OK)")
        sys.exit(0)
    else:
        print("  Result: Cost exceeds revenue – adjust limits or pricing")
        sys.exit(1)


if __name__ == "__main__":
    main()
