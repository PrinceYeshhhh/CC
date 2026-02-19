"""
Learning signals: record empty retrieval, low similarity, knowledge gaps.
Scoped by workspace_id. Product intelligence for improvement loops.
"""

import json
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, desc

from app.models.learning_signal import LearningSignal

KNOWLEDGE_GAP_SIMILARITY_THRESHOLD = 0.5


def record_signal(
    db: Session,
    workspace_id: str,
    signal_type: str,
    query: str,
    *,
    similarity_score: Optional[float] = None,
    knowledge_gap: bool = False,
    metadata_dict: Optional[Dict[str, Any]] = None,
) -> None:
    """Append one learning signal. No cross-tenant data."""
    try:
        meta_json = json.dumps(metadata_dict, default=str) if metadata_dict else None
        sig = LearningSignal(
            workspace_id=workspace_id,
            signal_type=signal_type,
            query=(query or "")[:4000],
            similarity_score=similarity_score,
            knowledge_gap=knowledge_gap,
            metadata_json=meta_json,
        )
        db.add(sig)
        db.commit()
    except Exception:
        db.rollback()


def record_rag_signal(
    db: Session,
    workspace_id: str,
    query: str,
    similar_chunks: List[Dict[str, Any]],
    *,
    retrieval_latency_ms: Optional[int] = None,
) -> bool:
    """
    Record learning signal after RAG retrieval. Returns True if knowledge_gap.
    - Empty retrieval -> empty_retrieval, knowledge_gap=True
    - Has chunks but best similarity < threshold -> low_similarity, knowledge_gap=True
    """
    if not similar_chunks:
        record_signal(
            db,
            workspace_id,
            "empty_retrieval",
            query,
            knowledge_gap=True,
            metadata_dict={"retrieval_latency_ms": retrieval_latency_ms},
        )
        return True
    best_sim = None
    for c in similar_chunks:
        s = c.get("similarity_score") or c.get("score")
        if s is not None:
            best_sim = max(best_sim, s) if best_sim is not None else s
    if best_sim is not None and best_sim < KNOWLEDGE_GAP_SIMILARITY_THRESHOLD:
        record_signal(
            db,
            workspace_id,
            "low_similarity",
            query,
            similarity_score=best_sim,
            knowledge_gap=True,
            metadata_dict={"retrieval_latency_ms": retrieval_latency_ms},
        )
        return True
    return False


def get_top_questions_for_workspace(
    db: Session,
    workspace_id: str,
    days: int = 7,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """Top 5 questions this week by count (from learning_signals + dedup by query)."""
    from datetime import datetime, timedelta
    since = datetime.utcnow() - timedelta(days=days)
    rows = (
        db.query(LearningSignal.query, func.count(LearningSignal.id).label("cnt"))
        .filter(
            LearningSignal.workspace_id == workspace_id,
            LearningSignal.created_at >= since,
        )
        .group_by(LearningSignal.query)
        .order_by(desc(func.count(LearningSignal.id)))
        .limit(limit)
        .all()
    )
    return [{"query": r[0], "count": r[1]} for r in rows]


def get_knowledge_gaps_for_workspace(
    db: Session,
    workspace_id: str,
    days: int = 30,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Questions not covered in FAQ (knowledge_gap=True)."""
    from datetime import datetime, timedelta
    since = datetime.utcnow() - timedelta(days=days)
    rows = (
        db.query(LearningSignal)
        .filter(
            LearningSignal.workspace_id == workspace_id,
            LearningSignal.knowledge_gap == True,
            LearningSignal.created_at >= since,
        )
        .order_by(desc(LearningSignal.created_at))
        .limit(limit)
        .all()
    )
    return [
        {
            "query": r.query,
            "signal_type": r.signal_type,
            "similarity_score": r.similarity_score,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
