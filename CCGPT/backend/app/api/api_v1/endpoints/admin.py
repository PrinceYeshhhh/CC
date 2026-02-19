"""
Admin-only endpoints: errors view, beta dashboard metrics, feedback list.
Protected by get_current_superuser. No sensitive data in responses.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
from typing import List, Optional

from app.core.database import get_db
from app.core.dependencies import get_current_superuser
from app.models.user import User
from app.models.feedback import Feedback
from app.utils.error_monitoring import error_monitor
from app.utils.beta_metrics import beta_metrics_store

router = APIRouter(dependencies=[Depends(get_current_superuser)])


@router.get("/errors")
async def admin_list_errors(limit: int = 50):
    """
    List recent errors (sanitized: no stack trace, no sensitive data).
    For beta: quickly see route, error_type, user_id, request_id, timestamp.
    """
    summary = error_monitor.get_error_summary()
    recent = summary.get("recent_errors", [])[-limit:] if limit else summary.get("recent_errors", [])
    return {
        "total_errors": summary.get("total_errors", 0),
        "error_types": summary.get("error_types", {}),
        "recent_errors": list(reversed(recent)),
        "timestamp": summary.get("timestamp"),
    }


@router.get("/metrics")
async def admin_dashboard_metrics(db: Session = Depends(get_db)):
    """
    Lightweight admin dashboard: total users, beta users, chats today,
    failed chats, avg response time, file uploads, embedding jobs, health.
    """
    from app.models.document import Document
    from app.models.chat import ChatMessage

    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Total users
    total_users = db.query(func.count(User.id)).scalar() or 0
    # Beta users (is_beta_user flag)
    beta_count = db.query(func.count(User.id)).filter(User.is_beta_user == True).scalar() or 0

    # Chats today: count chat messages created today (approximation for "chats today")
    try:
        chats_today = db.query(func.count(ChatMessage.id)).filter(ChatMessage.created_at >= today_start).scalar() or 0
    except Exception:
        chats_today = 0

    # Embedding jobs in progress: documents with status 'processing'
    try:
        jobs_in_progress = db.query(func.count(Document.id)).filter(Document.status == "processing").scalar() or 0
    except Exception:
        jobs_in_progress = 0

    # Survival metrics from in-memory store
    snapshot = beta_metrics_store.get_snapshot()
    user_rates = beta_metrics_store.get_user_soft_rates()

    return {
        "total_users": total_users,
        "active_beta_users": beta_count,
        "chats_today": chats_today,
        "failed_chats_today": snapshot.get("chat_failed", 0),
        "average_chat_response_time_ms": snapshot.get("avg_chat_response_time_ms", 0),
        "file_uploads_success": snapshot.get("file_upload_success", 0),
        "file_uploads_failure": snapshot.get("file_upload_failure", 0),
        "embedding_jobs_in_progress": jobs_in_progress,
        "gemini_failures": snapshot.get("gemini_failures", 0),
        "retrieval_empty_count": snapshot.get("retrieval_empty_count", 0),
        "retrieval_empty_pct": round(snapshot.get("retrieval_empty_pct", 0), 2),
        "chat_failed_pct": round(snapshot.get("chat_failed_pct", 0), 2),
        "timestamp": now.isoformat(),
        "per_user_soft_rates": user_rates,
    }


@router.get("/cost-metrics")
async def admin_cost_metrics(db: Session = Depends(get_db)):
    """
    Cost awareness (admin only): estimated Gemini usage cost, revenue estimate, margin.
    Protects margin: know if you are profitable per user.
    """
    from app.models.chat import ChatMessage, ChatSession
    from app.models.subscriptions import Subscription

    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    # Sum tokens from assistant messages (this month and today)
    try:
        q = db.query(func.coalesce(func.sum(ChatMessage.tokens_used), 0)).join(
            ChatSession, ChatMessage.session_id == ChatSession.id
        ).filter(ChatMessage.role == "assistant", ChatMessage.tokens_used.isnot(None))
        tokens_month = q.filter(ChatMessage.created_at >= month_start).scalar() or 0
        tokens_today = q.filter(ChatMessage.created_at >= today_start).scalar() or 0
    except Exception:
        tokens_month = tokens_today = 0

    # Chat counts for avg cost per chat
    try:
        chats_month = db.query(func.count(ChatMessage.id)).join(
            ChatSession, ChatMessage.session_id == ChatSession.id
        ).filter(ChatMessage.role == "user", ChatMessage.created_at >= month_start).scalar() or 0
    except Exception:
        chats_month = 0

    # Rough Gemini cost (blended $ per 1k tokens; adjust to your pricing)
    COST_PER_1K_TOKENS = 0.0005  # example blended
    cost_month = (tokens_month / 1000.0) * COST_PER_1K_TOKENS
    cost_today = (tokens_today / 1000.0) * COST_PER_1K_TOKENS
    avg_cost_per_chat = (cost_month / chats_month) if chats_month else 0

    # Revenue estimate: active subscriptions * tier price (example monthly prices in USD)
    TIER_MONTHLY_USD = {"starter": 29, "pro": 99, "agency": 299, "enterprise": 499, "white_label": 199}
    try:
        active_subs = db.query(Subscription).filter(
            Subscription.status.in_(("active", "trialing"))
        ).all()
        revenue_month = sum(TIER_MONTHLY_USD.get((s.tier or "").lower(), 0) for s in active_subs)
    except Exception:
        revenue_month = 0

    return {
        "tokens_this_month": int(tokens_month),
        "tokens_today": int(tokens_today),
        "chats_this_month": int(chats_month),
        "estimated_gemini_cost_month_usd": round(cost_month, 4),
        "estimated_gemini_cost_today_usd": round(cost_today, 4),
        "average_cost_per_chat_usd": round(avg_cost_per_chat, 6),
        "revenue_estimate_month_usd": revenue_month,
        "margin_estimate_month_usd": round(revenue_month - cost_month, 2),
        "timestamp": now.isoformat(),
    }


@router.get("/profitability")
async def admin_profitability(db: Session = Depends(get_db)):
    """
    Lean Founder KPI dashboard. Track weekly: MRR, active users, churn %, gross margin,
    support tickets, avg cost per user. Ignore vanity metrics.
    """
    from app.models.chat import ChatMessage, ChatSession
    from app.models.subscriptions import Subscription
    from app.models.document import Document
    from app.models.workspace import Workspace
    from datetime import timedelta

    now = datetime.utcnow()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    prev_month_start = (month_start - timedelta(days=1)).replace(day=1)
    seven_days_ago = now - timedelta(days=7)

    TIER_MONTHLY_USD = {"starter": 29, "pro": 99, "agency": 299, "enterprise": 499, "white_label": 199}
    COST_PER_1K_TOKENS = 0.0005
    INFRA_COST_MONTH_USD = 100  # Adjust for your hosting

    # Tokens + Gemini cost
    try:
        tokens_month = db.query(func.coalesce(func.sum(ChatMessage.tokens_used), 0)).join(
            ChatSession, ChatMessage.session_id == ChatSession.id
        ).filter(
            ChatMessage.role == "assistant",
            ChatMessage.tokens_used.isnot(None),
            ChatMessage.created_at >= month_start,
        ).scalar() or 0
    except Exception:
        tokens_month = 0

    cost_month = (tokens_month / 1000.0) * COST_PER_1K_TOKENS
    total_cost_month = cost_month + INFRA_COST_MONTH_USD

    # MRR
    try:
        active_subs = db.query(Subscription).filter(
            Subscription.status.in_(("active", "trialing"))
        ).all()
        mrr = sum(TIER_MONTHLY_USD.get((s.tier or "").lower(), 0) for s in active_subs)
    except Exception:
        mrr = 0

    # Active users: workspace has docs > 0 AND queries this month > 0
    active_workspace_ids = set()
    try:
        workspaces_with_docs = set(
            r[0] for r in db.query(Document.workspace_id).group_by(Document.workspace_id).all() if r[0]
        )
        for ws_id in workspaces_with_docs:
            q = db.query(func.count(ChatMessage.id)).join(ChatSession, ChatMessage.session_id == ChatSession.id).filter(
                ChatSession.workspace_id == ws_id,
                ChatMessage.role == "user",
                ChatMessage.created_at >= month_start,
            ).scalar() or 0
            if q > 0:
                active_workspace_ids.add(str(ws_id))
        active_users = len(active_workspace_ids)
    except Exception:
        active_users = 0

    # Churn: canceled this month / active prev month (approximation)
    try:
        canceled_this_month = db.query(Subscription).filter(
            Subscription.status.in_(("canceled", "unpaid")),
            Subscription.updated_at >= month_start,
        ).count()
        prev_active = db.query(Subscription).filter(
            Subscription.status.in_(("active", "trialing")),
            Subscription.created_at < month_start,
        ).count()
        churn_pct = (canceled_this_month / prev_active * 100) if prev_active else 0
    except Exception:
        churn_pct = 0

    gross_margin_pct = ((mrr - total_cost_month) / mrr * 100) if mrr > 0 else 0
    avg_cost_per_user = (total_cost_month / active_users) if active_users else 0

    # Support tickets (feedback count as proxy)
    try:
        support_count = db.query(Feedback).filter(Feedback.created_at >= seven_days_ago).count()
    except Exception:
        support_count = 0

    return {
        "mrr_usd": round(mrr, 2),
        "active_users": active_users,
        "churn_pct": round(churn_pct, 2),
        "gross_margin_pct": round(gross_margin_pct, 2),
        "support_tickets_7d": support_count,
        "avg_cost_per_user_usd": round(avg_cost_per_user, 4),
        "estimated_gemini_cost_month_usd": round(cost_month, 4),
        "infra_cost_month_usd": INFRA_COST_MONTH_USD,
        "timestamp": now.isoformat(),
    }


@router.get("/usage-drop")
async def admin_usage_drop(
    db: Session = Depends(get_db),
    days: int = Query(7, ge=1, le=30),
):
    """
    Usage drop alert: workspaces with no chat activity in the last N days.
    Use for churn prevention outreach.
    """
    from app.models.chat import ChatSession, ChatMessage
    from app.models.document import Document
    from app.models.workspace import Workspace
    from datetime import timedelta

    since = datetime.utcnow() - timedelta(days=days)

    # Workspaces with at least 1 doc (they were onboarded)
    ws_with_docs = db.query(Document.workspace_id).group_by(Document.workspace_id).all()
    ws_ids = [str(r[0]) for r in ws_with_docs if r[0]]

    inactive = []
    for ws_id in ws_ids:
        # Last activity = most recent ChatMessage in sessions for this workspace
        last_activity = (
            db.query(func.max(ChatMessage.created_at))
            .join(ChatSession, ChatMessage.session_id == ChatSession.id)
            .filter(ChatSession.workspace_id == ws_id)
            .scalar()
        )
        if not last_activity or last_activity < since:
            ws = db.query(Workspace).filter(Workspace.id == ws_id).first()
            inactive.append({
                "workspace_id": ws_id,
                "name": ws.name if ws else None,
                "last_activity": last_activity.isoformat() if last_activity else None,
            })

    return {
        "inactive_count": len(inactive),
        "days_threshold": days,
        "inactive_workspaces": inactive[:50],
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/intelligence")
async def admin_intelligence(
    db: Session = Depends(get_db),
    workspace_id: Optional[str] = Query(None),
    days: int = Query(7, ge=1, le=90),
):
    """
    AI Support Intelligence: top questions this week, questions not in FAQ, most common issue.
    Defensible product intelligence for business owners. Scoped by workspace_id if provided.
    """
    from app.models.learning_signal import LearningSignal
    from app.services.learning_signals_service import (
        get_top_questions_for_workspace,
        get_knowledge_gaps_for_workspace,
    )
    from sqlalchemy import func, desc
    from datetime import timedelta

    since = datetime.utcnow() - timedelta(days=days)
    workspaces = [workspace_id] if workspace_id else None
    if not workspace_id:
        rows = db.query(LearningSignal.workspace_id).distinct().all()
        workspaces = [str(r[0]) for r in rows if r[0]]

    top_questions = []
    questions_not_in_faq = []
    common_category = []

    for ws in (workspaces or [None]):
        if ws is None:
            continue
        top_questions.extend(
            get_top_questions_for_workspace(db, ws, days=min(7, days), limit=5)
        )
        questions_not_in_faq.extend(
            get_knowledge_gaps_for_workspace(db, ws, days=days, limit=20)
        )

    # Most common issue category: by signal_type (empty_retrieval, low_similarity)
    try:
        q = (
            db.query(LearningSignal.signal_type, func.count(LearningSignal.id).label("c"))
            .filter(LearningSignal.created_at >= since)
        )
        if workspace_id:
            q = q.filter(LearningSignal.workspace_id == workspace_id)
        q = q.group_by(LearningSignal.signal_type).order_by(desc(func.count(LearningSignal.id))).limit(5)
        common_category = [{"signal_type": r[0], "count": r[1]} for r in q.all()]
    except Exception:
        common_category = []

    return {
        "top_5_questions_this_week": top_questions[:5],
        "questions_not_covered_in_faq": questions_not_in_faq[:30],
        "most_common_issue_category": common_category,
        "workspace_id_filter": workspace_id,
        "days": days,
    }


@router.get("/tenant-metrics")
async def admin_tenant_metrics(db: Session = Depends(get_db)):
    """
    Per-tenant (workspace) cost efficiency: avg token per question, avg retrieval latency, cost estimate.
    For future pricing adjustments. Scoped by workspace.
    """
    from app.models.chat import ChatMessage, ChatSession
    from app.models.learning_signal import LearningSignal

    month_start = datetime.utcnow().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    # Per workspace: chat count, token sum, avg tokens per message
    try:
        q = (
            db.query(
                ChatSession.workspace_id,
                func.count(ChatMessage.id).label("chat_count"),
                func.coalesce(func.sum(ChatMessage.tokens_used), 0).label("tokens"),
            )
            .join(ChatMessage, ChatMessage.session_id == ChatSession.id)
            .filter(ChatMessage.role == "assistant", ChatMessage.created_at >= month_start)
            .group_by(ChatSession.workspace_id)
        )
        rows = q.all()
    except Exception:
        rows = []

    COST_PER_1K = 0.0005
    out = []
    for r in rows:
        ws = str(r[0])
        chat_count = r[1] or 0
        tokens = int(r[2] or 0)
        avg_tokens = (tokens / chat_count) if chat_count else 0
        cost_estimate = (tokens / 1000.0) * COST_PER_1K
        out.append({
            "workspace_id": ws,
            "chat_count_this_month": chat_count,
            "total_tokens_this_month": tokens,
            "avg_tokens_per_question": round(avg_tokens, 1),
            "estimated_cost_usd": round(cost_estimate, 4),
        })
    return {"tenants": out, "timestamp": datetime.utcnow().isoformat()}


@router.get("/feedback")
async def admin_list_feedback(
    db: Session = Depends(get_db),
    limit: int = Query(100, le=500),
    skip: int = Query(0, ge=0),
):
    """List recent beta feedback for learning loop."""
    items = db.query(Feedback).order_by(Feedback.created_at.desc()).offset(skip).limit(limit).all()
    return {
        "items": [
            {
                "id": f.id,
                "user_id": f.user_id,
                "category": f.category,
                "message": f.message[:2000],
                "related_chat_id": f.related_chat_id,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            }
            for f in items
        ],
        "count": len(items),
    }
