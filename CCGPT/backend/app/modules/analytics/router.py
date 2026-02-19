"""
Single analytics router - all analytics endpoints in one place.
Consolidates: analytics, analytics_enhanced, analytics_detailed, analytics_dashboard, analytics_comprehensive.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, date
from typing import Any, Dict, List, Optional
import structlog

from app.core.database import get_db
from app.api.api_v1.dependencies import get_current_user
from app.models.user import User
from app.services.analytics_service import AnalyticsService as DashboardService
from app.services.analytics import AnalyticsService as InsightsService
from app.schemas.analytics import (
    AnalyticsOverview,
    DocumentAnalytics,
    SessionAnalytics,
    MessageAnalytics,
    UsageStats,
    EmbedCodeAnalytics,
    HourlyStat,
    SatisfactionStat,
    KPISummary,
)
from app.schemas.common import BaseResponse

logger = structlog.get_logger()
router = APIRouter()


def _workspace_id(user: User) -> str:
    return str(user.workspace_id)


# ---- Overview & KPIs (dashboard-style) ----
@router.get("/overview")
async def get_overview(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return top-line KPIs for the dashboard. Uses workspace-scoped metrics."""
    try:
        service = DashboardService(db)
        metrics = await service.get_dashboard_metrics(_workspace_id(current_user), days)
        return {
            "total_messages": metrics.get("total_queries", 0),
            "active_sessions": metrics.get("unique_users", 0),
            "avg_response_time": metrics.get("avg_response_time", 0),
            "top_questions": metrics.get("top_questions", []),
            "period_days": days,
        }
    except Exception as e:
        logger.error("analytics_overview failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to load overview")


@router.get("/usage-stats")
async def get_usage_stats(
    days: int = Query(30, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Daily usage counts for charts."""
    try:
        if days < 1:
            raise HTTPException(status_code=422, detail="'days' must be >= 1")
        insights = InsightsService(db)
        stats = insights.get_usage_stats(current_user.id, days=days)
        if not isinstance(stats, list):
            return stats
        return [{"date": (s.get("date") or "").isoformat() if hasattr(s.get("date"), "isoformat") else str(s.get("date", "")), "messages_count": s.get("messages_count", 0)} for s in stats]
    except HTTPException:
        raise
    except Exception as e:
        logger.error("analytics_usage_stats failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to load usage stats")


@router.get("/kpis", response_model=KPISummary)
async def get_kpis(
    days: int = Query(30, ge=7, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """KPI deltas for the last period."""
    try:
        insights = InsightsService(db)
        data = insights.get_kpis(current_user.id, days=days)
        return KPISummary(**data)
    except Exception as e:
        logger.error("analytics_kpis failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to load KPIs")


# ---- Schema-based insights (documents, sessions, messages, embed-codes, hourly, satisfaction) ----
@router.get("/overview/schema", response_model=AnalyticsOverview)
async def get_analytics_overview_schema(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get analytics overview (schema response)."""
    try:
        insights = InsightsService(db)
        overview = insights.get_user_overview(current_user.id)
        return AnalyticsOverview(**overview)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("get_analytics_overview failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve analytics overview")


@router.get("/documents", response_model=List[DocumentAnalytics])
async def get_document_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        insights = InsightsService(db)
        documents = insights.get_document_analytics(current_user.id)
        return [DocumentAnalytics.from_orm(d) for d in documents]
    except Exception as e:
        logger.error("get_document_analytics failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve document analytics")


@router.get("/sessions", response_model=List[SessionAnalytics])
async def get_session_analytics(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        insights = InsightsService(db)
        sessions = insights.get_session_analytics(
            user_id=current_user.id, skip=skip, limit=limit,
            start_date=start_date, end_date=end_date,
        )
        return [SessionAnalytics.from_orm(s) for s in sessions]
    except Exception as e:
        logger.error("get_session_analytics failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve session analytics")


@router.get("/messages", response_model=List[MessageAnalytics])
async def get_message_analytics(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    flagged_only: bool = Query(False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        insights = InsightsService(db)
        messages = insights.get_message_analytics(
            user_id=current_user.id, skip=skip, limit=limit, flagged_only=flagged_only,
        )
        return [MessageAnalytics.from_orm(m) for m in messages]
    except Exception as e:
        logger.error("get_message_analytics failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve message analytics")


@router.get("/embed-codes", response_model=List[EmbedCodeAnalytics])
async def get_embed_code_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        insights = InsightsService(db)
        codes = insights.get_embed_code_analytics(current_user.id)
        return [EmbedCodeAnalytics.from_orm(c) for c in codes]
    except Exception as e:
        logger.error("get_embed_code_analytics failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve embed code analytics")


@router.get("/hourly", response_model=List[HourlyStat])
async def get_hourly_trends(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        insights = InsightsService(db)
        data = insights.get_hourly_trends(current_user.id, days=days)
        return [HourlyStat(**row) for row in data]
    except Exception as e:
        logger.error("get_hourly_trends failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve hourly trends")


@router.get("/satisfaction", response_model=List[SatisfactionStat])
async def get_satisfaction_stats(
    days: int = Query(30, ge=1, le=180),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        insights = InsightsService(db)
        data = insights.get_satisfaction_stats(current_user.id, days=days)
        return [SatisfactionStat(**row) for row in data]
    except Exception as e:
        logger.error("get_satisfaction_stats failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve satisfaction statistics")


@router.get("/export")
async def export_analytics(
    format: str = Query("json", pattern="^(json|csv)$"),
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        insights = InsightsService(db)
        export_data = insights.export_analytics(
            user_id=current_user.id, format=format,
            start_date=start_date, end_date=end_date,
        )
        if format == "csv":
            return {"data": export_data, "content_type": "text/csv"}
        return {"data": export_data, "content_type": "application/json"}
    except Exception as e:
        logger.error("export_analytics failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to export analytics data")


@router.post("/performance", response_model=BaseResponse)
async def track_performance_event(
    event_data: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Track performance event."""
    try:
        logger.info("Performance event tracked", user_id=current_user.id, event_type=event_data.get("event_type"), event_data=event_data)
        return BaseResponse(success=True, message="Performance event tracked successfully")
    except Exception as e:
        logger.error("track_performance_event failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to track performance event")


# ---- Summary & time-series (from enhanced) ----
@router.get("/summary")
async def get_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Analytics summary for dashboard overview."""
    try:
        service = DashboardService(db)
        metrics = await service.get_dashboard_metrics(_workspace_id(current_user), 30)
        return {
            "total_queries": metrics.get("total_queries", 0),
            "unique_users": metrics.get("unique_users", 0),
            "avg_response_time": metrics.get("avg_response_time", 0),
            "satisfaction_rate": metrics.get("satisfaction_rate", 0),
            "workspace_id": _workspace_id(current_user),
            "period_days": 30,
        }
    except Exception as e:
        logger.error("get_summary failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve analytics summary")


# ---- Dashboard & realtime (from dashboard) ----
@router.get("/dashboard")
async def get_dashboard(
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        metrics = await service.get_dashboard_metrics(_workspace_id(current_user), days)
        return {"status": "success", "data": metrics}
    except Exception as e:
        logger.error("get_dashboard failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve dashboard metrics")


@router.get("/realtime")
async def get_realtime(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        metrics = await service.get_real_time_metrics(_workspace_id(current_user))
        return {"status": "success", "data": metrics}
    except Exception as e:
        logger.error("get_realtime failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve real-time metrics")


@router.post("/track-event")
async def track_event(
    event_type: str,
    event_data: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        success = await service.track_event(_workspace_id(current_user), event_type, event_data)
        if success:
            return {"status": "success", "message": "Event tracked successfully"}
        raise HTTPException(status_code=500, detail="Failed to track event")
    except HTTPException:
        raise
    except Exception as e:
        logger.error("track_event failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to track event")


# ---- Detailed exports (from detailed/comprehensive) ----
@router.get("/detailed-overview")
async def get_detailed_overview(
    days: int = Query(30, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        metrics = await service.get_dashboard_metrics(_workspace_id(current_user), days)
        return {"status": "success", "data": metrics}
    except Exception as e:
        logger.error("get_detailed_overview failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve analytics overview")


@router.get("/detailed-usage-stats")
async def get_detailed_usage_stats(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        stats = await service._get_usage_metrics(_workspace_id(current_user), start_date, end_date)
        return {"status": "success", "data": stats}
    except Exception as e:
        logger.error("get_detailed_usage_stats failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve usage statistics")


@router.get("/detailed-hourly")
async def get_detailed_hourly(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        data = await service._get_hourly_metrics(_workspace_id(current_user), start_date, end_date)
        return {"status": "success", "data": data}
    except Exception as e:
        logger.error("get_detailed_hourly failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve hourly trends")


@router.get("/detailed-satisfaction")
async def get_detailed_satisfaction(
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        data = await service._get_satisfaction_metrics(_workspace_id(current_user), start_date, end_date)
        return {"status": "success", "data": data}
    except Exception as e:
        logger.error("get_detailed_satisfaction failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve satisfaction statistics")


@router.get("/detailed-top-questions")
async def get_detailed_top_questions(
    days: int = Query(7, ge=1, le=90),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        data = await service._get_top_questions(_workspace_id(current_user), start_date, end_date, limit)
        return {"status": "success", "data": data}
    except Exception as e:
        logger.error("get_detailed_top_questions failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to retrieve top questions")


@router.get("/detailed-export")
async def get_detailed_export(
    format: str = Query("json", pattern="^(json|csv)$"),
    days: int = Query(30, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        service = DashboardService(db)
        export_data = await service.export_analytics_data(_workspace_id(current_user), days, format)
        return {"status": "success", "data": export_data, "format": format}
    except Exception as e:
        logger.error("get_detailed_export failed", error=str(e))
        raise HTTPException(status_code=500, detail="Failed to export analytics data")
