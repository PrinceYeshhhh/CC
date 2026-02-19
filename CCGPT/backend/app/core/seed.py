"""
Development seed - creates demo user for local login.
"""

import os
import uuid
import structlog
from sqlalchemy.orm import Session

logger = structlog.get_logger()

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "demo123"


def seed_demo_user(db: Session) -> bool:
    """Create demo user in development if it doesn't exist. Returns True if created."""
    if os.getenv("ENVIRONMENT", "development").lower() != "development":
        return False
    if os.getenv("TESTING") == "true":
        return False

    from app.models.user import User
    from app.models.workspace import Workspace
    from app.utils.password import get_password_hash

    # Check if demo user already exists
    existing = db.query(User).filter(User.email == DEMO_EMAIL).first()
    if existing:
        return False

    try:
        # Ensure we have a workspace
        workspace = db.query(Workspace).first()
        if not workspace:
            workspace = Workspace(
                id=str(uuid.uuid4()),
                name="Demo Workspace",
                custom_domain="demo.example.com",
            )
            db.add(workspace)
            db.commit()
            db.refresh(workspace)

        user = User(
            email=DEMO_EMAIL,
            hashed_password=get_password_hash(DEMO_PASSWORD),
            full_name="Demo User",
            workspace_id=workspace.id,
            is_active=True,
            email_verified=True,
        )
        db.add(user)
        db.commit()
        logger.info("Demo user created", email=DEMO_EMAIL)
        return True
    except Exception as e:
        logger.warning("Could not seed demo user", error=str(e))
        db.rollback()
        return False
