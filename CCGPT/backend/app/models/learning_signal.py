"""
Learning signals for product intelligence: questions not answered well,
empty retrieval, low similarity, repeated questions, knowledge gaps.
Scoped by workspace_id. No cross-tenant data.
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, Float, Boolean, ForeignKey
from sqlalchemy.sql import func
from app.core.database import Base
from app.core.uuid_type import UUID


class LearningSignal(Base):
    """One row per signal; used for knowledge gaps, top questions, and improvement loops."""
    __tablename__ = "learning_signals"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(UUID(), nullable=False, index=True)
    signal_type = Column(String(64), nullable=False, index=True)
    query = Column(Text, nullable=False)
    similarity_score = Column(Float, nullable=True)
    knowledge_gap = Column(Boolean, default=False, nullable=False)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Signal types: empty_retrieval, low_similarity, repeated_question, out_of_faq_scope, unanswered_well
