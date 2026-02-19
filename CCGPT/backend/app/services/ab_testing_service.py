# A/B testing module archived in enterprise_archive/ab_testing.
# Stub so embed_service can import without A/B logic (MVP: no A/B testing).

from typing import Dict, Any
from sqlalchemy.orm import Session


class ABTestingService:
    """Stub: A/B testing disabled for MVP. apply_variants_to_config returns config unchanged."""

    def __init__(self, db: Session):
        self.db = db

    def apply_variants_to_config(self, config: Dict[str, Any], user_id: str) -> Dict[str, Any]:
        return config
