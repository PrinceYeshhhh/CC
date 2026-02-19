"""
Beta feedback model for user-submitted feedback.
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.core.database import Base


class Feedback(Base):
    """User feedback (beta): something broke, response wrong, UI confusing, free text."""
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    category = Column(String(64), nullable=False)  # e.g. "something_broke", "response_wrong", "ui_confusing", "other"
    message = Column(Text, nullable=False)
    related_chat_id = Column(String(36), nullable=True)  # optional session or message id
    created_at = Column(DateTime(timezone=True), server_default=func.now())
