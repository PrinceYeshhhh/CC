"""
Single performance router - all performance endpoints (dashboard, metrics, alerts, summary, trends).
Consolidates: performance, performance_dashboard.
"""
from app.api.api_v1.endpoints.performance import router

__all__ = ["router"]
