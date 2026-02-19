"""
User service
"""

from sqlalchemy.orm import Session
from typing import Optional
from app.models.user import User
from app.schemas.user import UserCreate
from app.utils.password import get_password_hash


class UserService:
    """User service for database operations"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_user_by_id(self, user_id: int) -> Optional[User]:
        """Get user by ID"""
        return self.db.query(User).filter(User.id == user_id).first()
    
    def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        return self.db.query(User).filter(User.email == email).first()
    
    def get_user_by_mobile(self, mobile_phone: str) -> Optional[User]:
        """Get user by mobile phone number"""
        return self.db.query(User).filter(User.mobile_phone == mobile_phone).first()
    
    def create_user(self, user_data: UserCreate, phone_verified: bool = False, workspace_id: str = None, referral_code: str = None) -> User:
        """Create a new user. If referral_code provided, create Referral record for referrer."""
        hashed_password = get_password_hash(user_data.password)
        ref_code = referral_code or getattr(user_data, "referral_code", None)
        
        # If workspace_id is provided via user_data (testing mode), use it
        if hasattr(user_data, 'workspace_id') and user_data.workspace_id:
            workspace_id = user_data.workspace_id
        
        # If no workspace_id provided, handle testing vs production differently
        if not workspace_id:
            import os
            is_testing = os.getenv("TESTING") == "true" or os.getenv("ENVIRONMENT") in {"testing", "test"}
            if is_testing:
                # Avoid touching workspace table in tests to prevent missing-table errors
                workspace_id = "test-workspace"
            else:
                from app.models.workspace import Workspace
                import uuid
                workspace = self.db.query(Workspace).first()
                if not workspace:
                    workspace = Workspace(
                        id=str(uuid.uuid4()),
                        name="Default Workspace",
                        domain="default.example.com"
                    )
                    self.db.add(workspace)
                    self.db.commit()
                    self.db.refresh(workspace)
                workspace_id = workspace.id
        
        db_user = User(
            email=user_data.email,
            hashed_password=hashed_password,
            full_name=user_data.full_name,
            business_name=user_data.business_name,
            business_domain=user_data.business_domain,
            mobile_phone=user_data.mobile_phone,
            phone_verified=phone_verified,
            workspace_id=workspace_id
        )
        
        self.db.add(db_user)
        self.db.commit()
        self.db.refresh(db_user)

        # Referral: if referral_code provided, find referrer and create Referral record
        if ref_code:
            try:
                from app.models.referral import Referral
                referrer = self.db.query(User).filter(User.referral_code == ref_code.strip()).first()
                if referrer and referrer.id != db_user.id:
                    r = Referral(
                        referrer_id=referrer.id,
                        referred_email=db_user.email,
                        referral_code=ref_code,
                        bonus_applied=False,  # Manual: apply 1 free month when referred user converts
                    )
                    self.db.add(r)
                    self.db.commit()
            except Exception:
                pass  # Don't fail registration on referral tracking error

        return db_user
    
    def update_user(self, user_id: int, user_data: dict) -> Optional[User]:
        """Update user information"""
        user = self.get_user_by_id(user_id)
        if not user:
            return None
        
        for field, value in user_data.items():
            if hasattr(user, field) and value is not None:
                setattr(user, field, value)
        
        self.db.commit()
        self.db.refresh(user)
        return user
    
    def deactivate_user(self, user_id: int) -> bool:
        """Deactivate a user"""
        user = self.get_user_by_id(user_id)
        if not user:
            return False
        
        user.is_active = False
        self.db.commit()
        return True
