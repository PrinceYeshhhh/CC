"""
Referral model for growth loop.
Give 1 free month for referral. Track referral count.
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.core.database import Base


class Referral(Base):
    """Referral: referrer refers a new user. Referrer gets 1 free month when referred user converts."""
    __tablename__ = "referrals"

    id = Column(Integer, primary_key=True, index=True)
    referrer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    referred_email = Column(String(255), nullable=False, index=True)
    referral_code = Column(String(32), nullable=False, index=True)
    bonus_applied = Column(Boolean, default=False)  # True when referrer got 1 free month
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    referrer = relationship("User", backref="referrals_made")


# Referral code stored on User for easy lookup
# User.referral_code added via migration or manual column add
