"""Beta feedback schemas."""

from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class FeedbackCreate(BaseModel):
    """Submit feedback (something broke, response wrong, UI confusing, other)."""
    category: str = Field(..., description="e.g. something_broke, response_wrong, ui_confusing, other")
    message: str = Field(..., min_length=1, max_length=5000)
    related_chat_id: Optional[str] = None


class FeedbackResponse(BaseModel):
    id: int
    user_id: int
    category: str
    message: str
    related_chat_id: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True
