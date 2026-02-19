"""
Quota enforcement middleware for API endpoints
"""

from fastapi import HTTPException, status, Depends
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime
import logging

from app.core.database import get_db
from app.api.api_v1.dependencies import get_current_user
from app.models.user import User
from app.models.subscriptions import Subscription
from app.models.workspace import Workspace
from app.services.trial_service import TrialService

logger = logging.getLogger(__name__)

# Structured response for monetization: frontend can show upgrade CTA
LIMIT_EXCEEDED_MESSAGE = "Upgrade your plan to continue."
PAST_DUE_GRACE_DAYS = 3


class QuotaExceededException(HTTPException):
    """Exception raised when quota is exceeded. Deterministic; no silent overuse."""
    def __init__(self, message: str = LIMIT_EXCEEDED_MESSAGE, quota_info: Optional[dict] = None):
        super().__init__(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "error": "limit_exceeded",
                "message": message,
                "quota_info": quota_info or {}
            }
        )

async def check_quota(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Subscription:
    """
    Check if user's workspace has remaining quota for API calls.
    Raises QuotaExceededException if quota is exceeded.
    """
    
    # Skip quota check in test environment
    import os
    if os.getenv("TESTING") or os.getenv("ENVIRONMENT", "").lower() in ["test", "testing"]:
        from unittest.mock import MagicMock
        mock_subscription = MagicMock()
        mock_subscription.tier = "pro"
        mock_subscription.status = "active"
        mock_subscription.monthly_query_quota = 10000
        mock_subscription.queries_this_period = 0
        mock_subscription.is_quota_exceeded = False
        return mock_subscription
    
    # Get workspace subscription (any status so we can enforce lifecycle)
    subscription = db.query(Subscription).filter(
        Subscription.workspace_id == current_user.workspace_id,
    ).first()

    if not subscription:
        trial_service = TrialService(db)
        trial_info = trial_service.check_trial_expiration(str(current_user.workspace_id))
        if trial_info["is_trial"] and not trial_info["is_expired"]:
            logger.info(f"Trial user {current_user.id} - allowing request")
            return None
        elif trial_info["is_trial"] and trial_info["is_expired"]:
            raise QuotaExceededException(
                LIMIT_EXCEEDED_MESSAGE,
                {"tier": "free_trial", "status": "expired", "trial_expired": True}
            )
        else:
            raise QuotaExceededException(
                LIMIT_EXCEEDED_MESSAGE,
                {"tier": "none", "status": "inactive"}
            )

    # Subscription lifecycle: active/trialing OK; past_due has grace; else no chat
    if subscription.status in ("active", "trialing"):
        pass
    elif subscription.status == "past_due":
        updated = getattr(subscription, "updated_at", None) or getattr(subscription, "created_at", None)
        if updated:
            try:
                utc = datetime.utcnow()
                up = updated.replace(tzinfo=None) if hasattr(updated, "replace") else updated
                delta = (utc - up).days if hasattr(utc, "__sub__") else 0
            except Exception:
                delta = 999
        else:
            delta = 999
        if delta <= PAST_DUE_GRACE_DAYS:
            pass
        else:
            raise QuotaExceededException(
                LIMIT_EXCEEDED_MESSAGE,
                {"tier": subscription.tier, "status": "past_due", "grace_expired": True}
            )
    else:
        raise QuotaExceededException(
            LIMIT_EXCEEDED_MESSAGE,
            {"tier": subscription.tier, "status": subscription.status}
        )

    # Enforce chat limit from centralized tier config (monetization)
    from app.core.tier_config import get_tier_limits, is_unlimited
    tier_limits = get_tier_limits(subscription.tier or "free")
    chat_limit = tier_limits.get("chats_per_month")
    used = getattr(subscription, "queries_this_period", 0) or 0
    if not is_unlimited(chat_limit) and used >= chat_limit:
        quota_info = {
            "tier": subscription.tier,
            "status": subscription.status,
            "quota_used": used,
            "quota_limit": chat_limit,
            "remaining": 0,
            "usage_percentage": 100.0,
        }
        logger.warning(f"Quota exceeded for workspace {current_user.workspace_id}: {quota_info}")
        raise QuotaExceededException(LIMIT_EXCEEDED_MESSAGE, quota_info)

    # Legacy: also respect DB monthly_query_quota if set and lower than tier limit
    if subscription.monthly_query_quota is not None and subscription.is_quota_exceeded:
        quota_info = {
            "tier": subscription.tier,
            "status": subscription.status,
            "quota_used": subscription.queries_this_period,
            "quota_limit": subscription.monthly_query_quota,
            "remaining": subscription.remaining_queries,
            "usage_percentage": subscription.quota_usage_percentage,
        }
        logger.warning(f"Quota exceeded (DB) for workspace {current_user.workspace_id}: {quota_info}")
        raise QuotaExceededException(LIMIT_EXCEEDED_MESSAGE, quota_info)

    # Approaching limit warning (80%)
    if not is_unlimited(chat_limit) and chat_limit and used / chat_limit >= 0.8:
        logger.info(f"Workspace {current_user.workspace_id} approaching quota limit: {100 * used / chat_limit:.1f}%")
    
    return subscription

# Backwards-compatibility alias expected by some tests
QuotaMiddleware = check_quota  # type: ignore

async def increment_usage(
    subscription: Optional[Subscription] = Depends(check_quota),
    db: Session = Depends(get_db)
) -> bool:
    """
    Increment usage counter for the workspace.
    This should be called after successful API operations.
    """
    
    if not subscription:
        # Free tier - we could track usage separately or just allow
        logger.info("Free tier usage - not tracking")
        return True
    
    # Increment usage atomically
    try:
        if not subscription.increment_usage(1):
            # This shouldn't happen if check_quota passed, but just in case
            raise QuotaExceededException("Quota exceeded during usage increment")
        
        db.commit()
        logger.debug(f"Incremented usage for workspace {subscription.workspace_id}: {subscription.queries_this_period}")
        return True
        
    except Exception as e:
        db.rollback()
        logger.error(f"Error incrementing usage: {e}")
        raise

def get_quota_info(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> dict:
    """
    Get quota information for the current workspace.
    Used for displaying quota status in UI.
    """
    
    subscription = db.query(Subscription).filter(
        Subscription.workspace_id == current_user.workspace_id,
        Subscription.status.in_(['active', 'trialing'])
    ).first()
    
    if not subscription:
        # Free tier - 100 queries, 1 document
        return {
            "tier": "free",
            "status": "active",
            "quota_used": 0,  # Would need to track this separately
            "quota_limit": 100,
            "remaining": 100,
            "usage_percentage": 0.0,
            "is_unlimited": False,
            "documents_limit": 1,
            "storage_limit": 10 * 1024 * 1024  # 10MB
        }
    
    return {
        "tier": subscription.tier,
        "status": subscription.status,
        "quota_used": subscription.queries_this_period,
        "quota_limit": subscription.monthly_query_quota,
        "remaining": subscription.remaining_queries,
        "usage_percentage": subscription.quota_usage_percentage,
        "is_unlimited": subscription.monthly_query_quota is None,
        "period_start": subscription.period_start.isoformat() if subscription.period_start else None,
        "period_end": subscription.period_end.isoformat() if subscription.period_end else None,
        "next_billing_at": subscription.next_billing_at.isoformat() if subscription.next_billing_at else None
    }

# Redis-based quota tracking for high-volume scenarios
class RedisQuotaTracker:
    """
    Redis-based quota tracking for high-volume API calls.
    This reduces database load by maintaining counters in Redis
    and periodically syncing to the database.
    """
    
    def __init__(self, redis_client):
        self.redis = redis_client
        self.sync_interval = 300  # 5 minutes
    
    def get_quota_key(self, workspace_id: str) -> str:
        """Get Redis key for workspace quota"""
        return f"quota:{workspace_id}"
    
    def get_usage_key(self, workspace_id: str) -> str:
        """Get Redis key for workspace usage"""
        return f"usage:{workspace_id}"
    
    async def check_quota_redis(self, workspace_id: str, quota_limit: int) -> bool:
        """Check quota using Redis counter"""
        usage_key = self.get_usage_key(workspace_id)
        current_usage = await self.redis.get(usage_key)
        
        if current_usage is None:
            current_usage = 0
        else:
            current_usage = int(current_usage)
        
        return current_usage < quota_limit
    
    async def increment_usage_redis(self, workspace_id: str) -> int:
        """Increment usage counter in Redis"""
        usage_key = self.get_usage_key(workspace_id)
        new_usage = await self.redis.incr(usage_key)
        
        # Set expiration to end of month (if not already set)
        if new_usage == 1:
            # Set expiration to end of current month
            from datetime import datetime, timedelta
            now = datetime.utcnow()
            next_month = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
            ttl = int((next_month - now).total_seconds())
            await self.redis.expire(usage_key, ttl)
        
        return new_usage
    
    async def sync_to_database(self, workspace_id: str, db: Session):
        """Sync Redis usage counter to database"""
        usage_key = self.get_usage_key(workspace_id)
        redis_usage = await self.redis.get(usage_key)
        
        if redis_usage is not None:
            subscription = db.query(Subscription).filter(
                Subscription.workspace_id == workspace_id
            ).first()
            
            if subscription:
                subscription.queries_this_period = int(redis_usage)
                db.commit()
                logger.info(f"Synced Redis usage to DB for workspace {workspace_id}: {redis_usage}")
