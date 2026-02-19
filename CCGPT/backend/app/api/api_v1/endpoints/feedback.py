"""
Beta feedback collection: allow users to submit "something broke", "response wrong", "UI confusing", free text.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.api.api_v1.dependencies import get_current_user
from app.models.user import User
from app.models.feedback import Feedback
from app.schemas.feedback import FeedbackCreate, FeedbackResponse

router = APIRouter()


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    body: FeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit beta feedback. Categories: something_broke, response_wrong, ui_confusing, other."""
    allowed = ("something_broke", "response_wrong", "ui_confusing", "other")
    if body.category not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"category must be one of: {', '.join(allowed)}",
        )
    feedback = Feedback(
        user_id=current_user.id,
        category=body.category,
        message=body.message,
        related_chat_id=body.related_chat_id,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return feedback
