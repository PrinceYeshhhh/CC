"""
Centralized subscription tier definitions for monetization enforcement.
All limit enforcement must use this config. No scattered magic numbers.
"""

from typing import Dict, Any
from enum import Enum


class Tier(str, Enum):
    FREE = "free"
    FREE_TRIAL = "free_trial"
    STARTER = "starter"
    PRO = "pro"
    AGENCY = "agency"
    ENTERPRISE = "enterprise"
    WHITE_LABEL = "white_label"


# Single source of truth: tier -> limits
# -1 or None means unlimited (use None for display, -1 for numeric checks)
TIER_LIMITS: Dict[str, Dict[str, Any]] = {
    Tier.FREE: {
        "max_documents": 0,
        "chats_per_month": 0,
        "embedding_chunks_per_month": 0,
        "token_budget_per_month": 0,
        "storage_bytes": 0,
        "analytics": "none",
        "rate_requests_per_minute": 0,
    },
    Tier.FREE_TRIAL: {
        "max_documents": 1,
        "chats_per_month": 100,
        "embedding_chunks_per_month": 500,
        "token_budget_per_month": 10_000,
        "storage_bytes": 10 * 1024 * 1024,  # 10MB
        "analytics": "basic",
        "rate_requests_per_minute": 10,
    },
    Tier.STARTER: {
        "max_documents": 1,
        "chats_per_month": 200,
        "embedding_chunks_per_month": 2000,
        "token_budget_per_month": 50_000,
        "storage_bytes": 50 * 1024 * 1024,  # 50MB
        "analytics": "basic",
        "rate_requests_per_minute": 60,
    },
    Tier.PRO: {
        "max_documents": 5,
        "chats_per_month": 2000,
        "embedding_chunks_per_month": 20_000,
        "token_budget_per_month": 200_000,
        "storage_bytes": 100 * 1024 * 1024,  # 100MB
        "analytics": "advanced",
        "rate_requests_per_minute": 120,
    },
    Tier.AGENCY: {
        "max_documents": 50,
        "chats_per_month": 20_000,
        "embedding_chunks_per_month": 200_000,
        "token_budget_per_month": 1_000_000,
        "storage_bytes": 500 * 1024 * 1024,  # 500MB
        "analytics": "advanced",
        "rate_requests_per_minute": 300,
    },
    Tier.ENTERPRISE: {
        "max_documents": -1,
        "chats_per_month": -1,
        "embedding_chunks_per_month": -1,
        "token_budget_per_month": -1,
        "storage_bytes": 10 * 1024 * 1024 * 1024,  # 10GB
        "analytics": "advanced",
        "rate_requests_per_minute": 1000,
    },
    Tier.WHITE_LABEL: {
        "max_documents": -1,
        "chats_per_month": -1,
        "embedding_chunks_per_month": -1,
        "token_budget_per_month": -1,
        "storage_bytes": -1,
        "analytics": "advanced",
        "rate_requests_per_minute": 1000,
    },
}


def get_tier_limits(tier: str) -> Dict[str, Any]:
    """Return limits for a tier. Normalizes tier name to enum."""
    try:
        t = Tier(tier.lower().strip()) if tier else Tier.FREE
    except ValueError:
        t = Tier.FREE
    limits = TIER_LIMITS.get(t, TIER_LIMITS[Tier.FREE]).copy()
    limits["tier"] = t.value
    return limits


def is_unlimited(limit_value: Any) -> bool:
    """True if limit is -1 or None (unlimited)."""
    return limit_value is None or limit_value == -1


def check_limit(current: int, limit: int) -> bool:
    """True if within limit. Unlimited (-1) always True."""
    if is_unlimited(limit):
        return True
    return current < limit
