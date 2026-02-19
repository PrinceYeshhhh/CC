"""
Error monitoring and debugging utilities for production deployment
"""

import structlog
import traceback
import json
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
import asyncio
import aiohttp
import os

from app.core.config import settings

logger = structlog.get_logger()

# Initialize Sentry if configured
try:
    if settings.SENTRY_DSN:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
        from sentry_sdk.integrations.redis import RedisIntegration
        from sentry_sdk.integrations.starlette import StarletteIntegration
        
        sentry_sdk.init(
            dsn=settings.SENTRY_DSN,
            integrations=[
                FastApiIntegration(auto_enabling_instrumentations=True),
                SqlalchemyIntegration(),
                RedisIntegration(),
                StarletteIntegration(),
            ],
            traces_sample_rate=0.1,  # 10% of transactions
            profiles_sample_rate=0.1,  # 10% of transactions
            environment=settings.ENVIRONMENT,
            release=f"customercaregpt@{settings.ENVIRONMENT}",
            attach_stacktrace=True,
            send_default_pii=False,  # Don't send personally identifiable information
        )
        SENTRY_AVAILABLE = True
        logger.info("Sentry initialized successfully")
    else:
        SENTRY_AVAILABLE = False
        logger.info("Sentry DSN not configured, skipping initialization")
except Exception as e:
    SENTRY_AVAILABLE = False
    logger.warning(f"Failed to initialize Sentry: {e}")

class ErrorMonitor:
    """Centralized error monitoring and logging with Sentry integration
    Test-friendly API: maintains `errors` list and `capture_exception` method.
    """
    
    def __init__(self):
        self.error_count = 0
        self.error_types = {}
        self.recent_errors = []
        self.errors = []  # list of dicts to satisfy unit tests
    
    def log_error(self, 
                  error: Exception, 
                  context: Optional[Dict[str, Any]] = None,
                  request: Optional[Request] = None,
                  user_id: Optional[str] = None):
        """Log an error with full context and send to Sentry"""
        
        self.error_count += 1
        error_type = type(error).__name__
        self.error_types[error_type] = self.error_types.get(error_type, 0) + 1
        
        # Build error context
        error_context = {
            "timestamp": datetime.utcnow().isoformat(),
            "error_type": error_type,
            "error_message": str(error),
            "traceback": traceback.format_exc(),
            "error_count": self.error_count,
            "user_id": user_id,
            "context": context or {}
        }
        
        # Add request context if available (no sensitive data: no auth/cookie headers)
        if request:
            request_id = getattr(request.state, "request_id", None) or request.headers.get("X-Request-ID")
            error_context["request_id"] = request_id
            error_context["route"] = request.url.path
            error_context["method"] = request.method
            error_context["path"] = request.url.path
            error_context["client_ip"] = request.client.host if request.client else None
            error_context["user_agent"] = (request.headers.get("user-agent") or "")[:200]
            # Do not store full headers (may contain auth/cookies)
        
        # Store recent errors (keep last 100); no traceback, no full message (safety)
        store_copy = {k: v for k, v in error_context.items() if k not in ("traceback", "error_message")}
        store_copy["error_message_preview"] = (str(error)[:500] if error else "")
        self.recent_errors.append(store_copy)
        if len(self.recent_errors) > 100:
            self.recent_errors.pop(0)
        
        # Send to Sentry if available
        if SENTRY_AVAILABLE:
            try:
                import sentry_sdk
                
                # Set user context
                if user_id:
                    sentry_sdk.set_user({"id": user_id})
                
                # Set additional context
                if context:
                    sentry_sdk.set_context("custom_context", context)
                
                # Set request context
                if request:
                    sentry_sdk.set_context("request", {
                        "method": request.method,
                        "url": str(request.url),
                        "headers": dict(request.headers),
                        "client_ip": request.client.host if request.client else None,
                    })
                
                # Set tags
                sentry_sdk.set_tag("error_type", error_type)
                sentry_sdk.set_tag("environment", settings.ENVIRONMENT)
                
                # Capture the exception
                sentry_sdk.capture_exception(error)
                
            except Exception as sentry_error:
                logger.warning(f"Failed to send error to Sentry: {sentry_error}")
        
        # Log with structured logging
        logger.error(
            "Error occurred",
            error_type=error_type,
            error_message=str(error),
            traceback=traceback.format_exc(),
            context=context,
            user_id=user_id,
            request_method=request.method if request else None,
            request_url=str(request.url) if request else None,
            sentry_available=SENTRY_AVAILABLE
        )
        
        return error_context
    
    def capture_exception(self, error: Exception, context: Optional[Dict[str, Any]] = None):
        """Test-friendly capture storing minimal error info."""
        self.error_count += 1
        info = {
            "type": type(error).__name__,
            "message": str(error),
            "context": context or {}
        }
        self.errors.append(info)
        return info

    def get_error_summary(self) -> Dict[str, Any]:
        """Get summary of recent errors"""
        return {
            "total_errors": self.error_count,
            "error_types": self.error_types,
            "recent_errors": self.recent_errors[-10:],  # Last 10 errors
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def clear_errors(self):
        """Clear error history"""
        self.error_count = 0
        self.error_types = {}
        self.recent_errors = []

# Global error monitor instance
error_monitor = ErrorMonitor()

def create_error_response(error: Exception,
                         status_code: int = 500,
                         context: Optional[Dict[str, Any]] = None,
                         request: Optional[Request] = None,
                         user_id: Optional[str] = None) -> JSONResponse:
    """Create a standardized error response. Never expose tracebacks or internal details in production."""
    error_context = error_monitor.log_error(error, context, request, user_id)

    error_response = {
        "error": True,
        "message": "An internal server error occurred",
        "error_id": error_context["error_count"],
        "timestamp": error_context["timestamp"]
    }
    if request:
        request_id = getattr(request.state, "request_id", None) or request.headers.get("X-Request-ID")
        if request_id:
            error_response["request_id"] = request_id

    # Only in development: add type and message. Never expose traceback in API response.
    if settings.DEBUG:
        error_response["error_type"] = error_context["error_type"]
        error_response["error_message"] = error_context["error_message"]
        # Traceback stays server-side only (already in logs/Sentry)

    return JSONResponse(
        status_code=status_code,
        content=error_response
    )

async def test_api_connectivity(base_url: str) -> Dict[str, Any]:
    """Test API connectivity and return results"""
    results = {
        "base_url": base_url,
        "tests": {},
        "overall_status": "unknown"
    }
    
    test_endpoints = [
        ("/health", "Health Check"),
        ("/api/v1/", "API Root"),
        ("/api/v1/auth/", "Auth Endpoint"),
        ("/api/v1/documents/", "Documents Endpoint")
    ]
    
    async with aiohttp.ClientSession() as session:
        for endpoint, name in test_endpoints:
            try:
                url = f"{base_url}{endpoint}"
                async with session.get(url, timeout=5) as response:
                    results["tests"][name] = {
                        "status": "success",
                        "status_code": response.status,
                        "url": url,
                        "response_time": "N/A"  # Could add timing
                    }
            except Exception as e:
                results["tests"][name] = {
                    "status": "error",
                    "error": str(e),
                    "url": url
                }
    
    # Determine overall status
    successful_tests = sum(1 for test in results["tests"].values() if test["status"] == "success")
    total_tests = len(results["tests"])
    
    if successful_tests == total_tests:
        results["overall_status"] = "healthy"
    elif successful_tests > 0:
        results["overall_status"] = "partial"
    else:
        results["overall_status"] = "unhealthy"
    
    return results

def log_api_call(request: Request, response, duration_ms: float):
    """Log API call details for debugging"""
    logger.info(
        "API call",
        method=request.method,
        url=str(request.url),
        status_code=response.status_code,
        duration_ms=duration_ms,
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent")
    )

def log_database_operation(operation: str, table: str, duration_ms: float, success: bool):
    """Log database operations for debugging"""
    logger.info(
        "Database operation",
        operation=operation,
        table=table,
        duration_ms=duration_ms,
        success=success
    )

def log_redis_operation(operation: str, key: str, duration_ms: float, success: bool):
    """Log Redis operations for debugging"""
    logger.info(
        "Redis operation",
        operation=operation,
        key=key,
        duration_ms=duration_ms,
        success=success
    )

def log_chromadb_operation(operation: str, collection: str, duration_ms: float, success: bool):
    """Log ChromaDB operations for debugging"""
    logger.info(
        "ChromaDB operation",
        operation=operation,
        collection=collection,
        duration_ms=duration_ms,
        success=success
    )

# Error monitoring endpoints (only mounted when ENVIRONMENT is not production; see main.py)
from fastapi import APIRouter
router = APIRouter()

def _debug_disabled() -> bool:
    return getattr(settings, "ENVIRONMENT", "").lower() in ("production", "staging")

@router.get("/debug/errors")
async def get_error_summary():
    """Get error summary for debugging. Returns 404 in production."""
    if _debug_disabled():
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    return error_monitor.get_error_summary()

@router.get("/debug/health")
async def get_debug_health():
    """Get detailed health information for debugging. Returns 404 in production."""
    if _debug_disabled():
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    health_info = {
        "timestamp": datetime.utcnow().isoformat(),
        "environment": settings.ENVIRONMENT,
        "debug_mode": settings.DEBUG,
        "database_url": settings.DATABASE_URL[:20] + "..." if settings.DATABASE_URL else None,
        "redis_url": settings.REDIS_URL[:20] + "..." if settings.REDIS_URL else None,
        "chroma_url": settings.CHROMA_URL,
        "cors_origins": settings.CORS_ORIGINS,
        "error_summary": error_monitor.get_error_summary()
    }
    return health_info

def _sync_check_db() -> None:
    """Sync DB check for run_in_executor."""
    from sqlalchemy import text
    from app.core.database import get_db
    gen = get_db()
    db = next(gen)
    try:
        db.execute(text("SELECT 1"))
    finally:
        db.close()


def _sync_check_redis() -> None:
    """Sync Redis check for run_in_executor."""
    import redis
    r = redis.from_url(settings.REDIS_URL)
    r.ping()


@router.get("/debug/test-connectivity")
async def test_connectivity():
    """Test connectivity to all services (non-blocking). Returns 404 in production."""
    if _debug_disabled():
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=404, content={"detail": "Not Found"})
    from app.core.config import settings
    import httpx

    results = {
        "timestamp": datetime.utcnow().isoformat(),
        "tests": {}
    }
    loop = asyncio.get_event_loop()

    # Test database (run sync in executor)
    try:
        await loop.run_in_executor(None, _sync_check_db)
        results["tests"]["database"] = {"status": "success", "message": "Database connected"}
    except Exception as e:
        results["tests"]["database"] = {"status": "error", "message": str(e)}

    # Test Redis (run sync in executor)
    try:
        await loop.run_in_executor(None, _sync_check_redis)
        results["tests"]["redis"] = {"status": "success", "message": "Redis connected"}
    except Exception as e:
        results["tests"]["redis"] = {"status": "error", "message": str(e)}

    # Test ChromaDB (async HTTP)
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{settings.CHROMA_URL}/api/v1/heartbeat")
            if response.status_code == 200:
                results["tests"]["chromadb"] = {"status": "success", "message": "ChromaDB connected"}
            else:
                results["tests"]["chromadb"] = {"status": "error", "message": f"Status {response.status_code}"}
    except Exception as e:
        results["tests"]["chromadb"] = {"status": "error", "message": str(e)}

    return results
