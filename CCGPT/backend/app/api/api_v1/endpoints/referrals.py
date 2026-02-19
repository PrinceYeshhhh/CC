"""
Referral endpoints for GTM growth loop.
Give 1 free month for referral. Track referral count.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func
import secrets
import string

from app.core.database import get_db
from app.models.user import User
from app.models.referral import Referral
from app.api.api_v1.dependencies import get_current_user

router = APIRouter()


def _generate_referral_code() -> str:
    """Generate 8-char alphanumeric referral code."""
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(8))


@router.get("/code")
def get_my_referral_code(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get or create my referral code and share link."""
    user = current_user
    if not user.referral_code:
        user.referral_code = _generate_referral_code()
        while db.query(User).filter(User.referral_code == user.referral_code).first():
            user.referral_code = _generate_referral_code()
        db.commit()
        db.refresh(user)
    
    # Build signup URL with ref param
    from app.core.config import settings
    base = getattr(settings, "FRONTEND_BASE_URL", "") or (settings.API_BASE_URL or "").replace("/api/v1", "").rstrip("/") or "https://customercaregpt.com"
    share_url = f"{base}/register?ref={user.referral_code}"
    
    return {
        "referral_code": user.referral_code,
        "share_url": share_url,
    }


@router.get("/")
def get_my_referrals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get my referrals and count. Referrer gets 1 free month per successful referral."""
    count = db.query(Referral).filter(Referral.referrer_id == current_user.id).count()
    referrals = (
        db.query(Referral)
        .filter(Referral.referrer_id == current_user.id)
        .order_by(Referral.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "referral_count": count,
        "referrals": [
            {
                "referred_email": r.referred_email,
                "referral_code": r.referral_code,
                "bonus_applied": r.bonus_applied,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in referrals
        ],
        "bonus_per_referral": "1 free month",
    }
