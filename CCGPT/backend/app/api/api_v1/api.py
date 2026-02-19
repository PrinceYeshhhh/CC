"""
API v1 router configuration.
MVP: Auth, File upload, RAG, Chat, Billing, Basic analytics only.
Enterprise modules (disaster_recovery, ab_testing, performance) archived in enterprise_archive/.
"""

from fastapi import APIRouter
from app.api.api_v1.endpoints import (
    auth,
    referrals,
    documents,
    chat,
    vector_search,
    rag_query,
    chat_sessions,
    workspace,
    white_label,
    health,
    pricing,
    settings,
    widget_status,
    support,
    worker_health,
    backup,
    user,
    organization,
    admin,
    feedback,
)
from app.modules.analytics import router as analytics_router
from app.modules.billing import router as billing_router
from app.modules.embed import router as embed_router

api_router = APIRouter()

# --- MVP core ---
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(referrals.router, prefix="/referrals", tags=["referrals"])
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(chat_sessions.router, prefix="/chat", tags=["chat-sessions"])
api_router.include_router(embed_router, prefix="/embed", tags=["embed"])
api_router.include_router(analytics_router, prefix="/analytics", tags=["analytics"])
api_router.include_router(billing_router, prefix="/billing", tags=["billing"])
api_router.include_router(rag_query.router, prefix="/rag", tags=["rag"])

# --- Supporting (required for app) ---
api_router.include_router(workspace.router, prefix="/workspace", tags=["workspace"])
api_router.include_router(white_label.router, prefix="/white-label", tags=["white-label"])
api_router.include_router(health.router, tags=["health"])
api_router.include_router(pricing.router, prefix="/pricing", tags=["pricing"])
api_router.include_router(settings.router, prefix="/settings", tags=["settings"])
api_router.include_router(user.router, prefix="/user", tags=["user"])
api_router.include_router(organization.router, prefix="/organization", tags=["organization"])
api_router.include_router(widget_status.router, prefix="/widget", tags=["widget-status"])
api_router.include_router(support.router, prefix="/support", tags=["support"])
api_router.include_router(worker_health.router, prefix="/workers", tags=["worker-health"])
api_router.include_router(vector_search.router, prefix="/vector", tags=["vector-search"])
api_router.include_router(backup.router, prefix="/backup", tags=["backup"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(feedback.router, prefix="/feedback", tags=["feedback"])
