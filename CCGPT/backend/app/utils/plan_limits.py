"""
Standardized plan limits and validation utilities.
Uses centralized app.core.tier_config for tier definitions.
"""

from typing import Dict, Any, Optional, Union
from enum import Enum

from app.core.tier_config import get_tier_limits, check_limit as _check_limit, is_unlimited

class PlanTier(str, Enum):
    FREE = "free"
    FREE_TRIAL = "free_trial"
    STARTER = "starter"
    PRO = "pro"
    AGENCY = "agency"
    ENTERPRISE = "enterprise"
    WHITE_LABEL = "white_label"


def _limits(plan_tier: Any) -> Dict[str, Any]:
    if plan_tier is None:
        return get_tier_limits("free")
    if hasattr(plan_tier, "value"):
        plan_tier = plan_tier.value
    return get_tier_limits(str(plan_tier) or "free")


class PlanLimits:
    """Standardized plan limits across the application. All enforcement uses tier_config."""

    @classmethod
    def get_limits(cls, plan_tier: Union[str, PlanTier, None]) -> Dict[str, Any]:
        """Get all limits for a plan tier. Returns both legacy and BillingService keys."""
        L = _limits(plan_tier)
        queries = L.get("chats_per_month", 0)
        docs = L.get("max_documents", 0)
        storage = L.get("storage_bytes", 0)
        # BillingService expects queries_limit, documents_limit, storage_limit (int; -1 = unlimited)
        return {
            "max_queries_per_month": queries if queries != -1 else None,
            "max_documents": docs,
            "max_storage_bytes": storage if storage != -1 else 0,
            "max_requests_per_minute": L.get("rate_requests_per_minute", 0),
            "is_unlimited": is_unlimited(queries),
            "queries_limit": queries if not is_unlimited(queries) else 999999,
            "documents_limit": docs if not is_unlimited(docs) else 999999,
            "storage_limit": storage if not is_unlimited(storage) else 10 * 1024 * 1024 * 1024,
        }

    @classmethod
    def check_query_limit(cls, plan_tier: Union[str, PlanTier], current_usage: int) -> bool:
        limit = _limits(plan_tier).get("chats_per_month", 0)
        return _check_limit(current_usage, limit)

    @classmethod
    def check_document_limit(cls, plan_tier: Union[str, PlanTier], current_count: int) -> bool:
        limit = _limits(plan_tier).get("max_documents", 0)
        return _check_limit(current_count, limit)

    @classmethod
    def check_storage_limit(cls, plan_tier: Union[str, PlanTier], current_usage: int) -> bool:
        limit = _limits(plan_tier).get("storage_bytes", 0)
        return _check_limit(current_usage, limit)

    @classmethod
    def get_remaining_queries(cls, plan_tier: Union[str, PlanTier], current_usage: int) -> int:
        limit = _limits(plan_tier).get("chats_per_month", 0)
        if is_unlimited(limit):
            return -1
        return max(0, limit - current_usage)

    @classmethod
    def get_remaining_documents(cls, plan_tier: Union[str, PlanTier], current_count: int) -> int:
        limit = _limits(plan_tier).get("max_documents", 0)
        if is_unlimited(limit):
            return -1
        return max(0, limit - current_count)

    @classmethod
    def get_remaining_storage(cls, plan_tier: Union[str, PlanTier], current_usage: int) -> int:
        limit = _limits(plan_tier).get("storage_bytes", 0)
        if is_unlimited(limit):
            return -1
        return max(0, limit - current_usage)
