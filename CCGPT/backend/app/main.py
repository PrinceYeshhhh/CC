"""
CustomerCareGPT - Main FastAPI Application
"""

from fastapi import FastAPI, HTTPException, Request
from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
import structlog
import os

from app.core.config import settings
from app.api.api_v1.api import api_router
from app.api.websocket.chat_ws import router as websocket_router
from app.db.session import engine
from app.db.base import Base
from app.middleware.security import (
    InputValidationMiddleware,
    RateLimitMiddleware,
    RequestLoggingMiddleware,
    SecurityExceptionHandler,
    CSRFProtectionMiddleware
)
from app.middleware.logging_middleware import RequestContextMiddleware
from app.middleware.latency_middleware import LatencyLoggingMiddleware
from app.middleware.error_handler_middleware import GlobalErrorHandlerMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware as NewSecurityHeadersMiddleware
from app.utils.error_monitoring import error_monitor, create_error_response
from app.utils.observability import init_observability
from app.utils.backup_init import initialize_backup_system, shutdown_backup_system

# Configure structured logging
from app.utils.logging_config import configure_logging
configure_logging()

# Check dependencies
from app.utils.dependency_checker import dependency_checker
dependency_checker.log_dependency_status()

logger = structlog.get_logger()

# Rely on Alembic migrations for schema management in all environments

# Initialize observability (safe no-op if disabled)
init_observability("customercaregpt-backend")

# Background task for connection monitoring
import asyncio
from app.core.database import db_manager

async def connection_monitor():
    """Periodic connection monitoring and cleanup"""
    while True:
        try:
            db_manager.monitor_connections()
            await asyncio.sleep(300)  # Check every 5 minutes
        except Exception as e:
            logger.error("Connection monitoring task failed", error=str(e))
            await asyncio.sleep(60)  # Wait 1 minute before retrying

# Connection monitoring will be started in the startup event

# Initialize FastAPI app

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan event handler for startup and shutdown"""
    # Startup
    """Initialize system on startup"""
    logger.info("Starting CustomerCareGPT Scaled System")
    
    try:
        # Initialize database with performance optimizations
        from app.core.database import initialize_database, redis_manager
        await initialize_database()
        await redis_manager.connect()
        logger.info("Database initialization completed")

        # Seed demo user in development for demo/demo123 login
        if os.getenv("ENVIRONMENT", "development").lower() == "development" and os.getenv("TESTING") != "true":
            try:
                from app.core.database import SessionLocal
                from app.core.seed import seed_demo_user
                db = SessionLocal()
                try:
                    seed_demo_user(db)
                finally:
                    db.close()
            except Exception as _e:
                logger.warning("Demo user seed skipped", error=str(_e))
        # In testing, ensure all tables exist on the application's engine so endpoints work
        if os.getenv("TESTING") == "true" or os.getenv("ENVIRONMENT") in {"testing", "test"}:
            try:
                from app.core.database import Base, engine
                Base.metadata.create_all(bind=engine)
                logger.info("Database tables created for testing mode")
            except Exception as _e:
                logger.error("Failed to create tables in testing mode", error=str(_e))
        
        is_testing = os.getenv("TESTING") == "true" or os.getenv("ENVIRONMENT") in {"testing", "test"}
        is_development = os.getenv("ENVIRONMENT", "development").lower() == "development"
        skip_heavy_services = is_testing or is_development  # Fast startup for local dev

        # In testing, ensure security-related shared state starts clean for deterministic tests
        if is_testing:
            try:
                # Reset AuthService shared login-attempts store
                from app.services.auth import AuthService as _AuthService
                _AuthService._shared_login_attempts.clear()
            except Exception as _e:
                logger.warning("Failed to reset AuthService shared state in testing mode", error=str(_e))
            try:
                # Reset MockRedis/Redis state when using mock client
                from app.core.database import redis_manager as _redis_manager
                _client = _redis_manager.get_client()
                if hasattr(_client, "flushdb"):
                    _client.flushdb()
            except Exception as _e:
                logger.warning("Failed to reset Redis state in testing mode", error=str(_e))

        # Initialize backup system (skip in tests and development for fast startup)
        if not skip_heavy_services:
            await initialize_backup_system()
            logger.info("Backup system initialization completed")
        else:
            logger.info("Skipping backup system initialization (development/test mode)")

        # Start connection monitoring task (skip in tests and development)
        if not skip_heavy_services:
            asyncio.create_task(connection_monitor())
            logger.info("Connection monitoring started")
        else:
            logger.info("Skipping connection monitor (development/test mode)")
        
        logger.info("System startup completed successfully")
        
    except Exception as e:
        logger.error(f"System startup failed: {e}")
        raise

# Shutdown event
    
    yield
    
    # Shutdown
    """Cleanup on shutdown"""
    logger.info("Shutting down CustomerCareGPT Scaled System")
    
    try:
        # Stop background workers
        from app.worker.enhanced_worker import enhanced_worker
        enhanced_worker.stop()
        
        # Shutdown backup system
        await shutdown_backup_system()
        logger.info("Backup system shutdown completed")

        logger.info("System shutdown completed")
        
    except Exception as e:
        logger.error(f"System shutdown error: {e}")

app = FastAPI(
    title="CustomerCareGPT API",
    description="Intelligent customer support automation platform",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan
)

# CORS: no wildcard origins in production
if settings.ENABLE_CORS:
    _origins = settings.CORS_ORIGINS if isinstance(settings.CORS_ORIGINS, list) else [str(settings.CORS_ORIGINS)]
    if settings.ENVIRONMENT.lower() in ("production", "staging") and ("*" in _origins or any(o.strip() == "*" for o in _origins)):
        raise ValueError("CORS_ORIGINS must not contain '*' in production. Set explicit origins.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=settings.CORS_ALLOW_METHODS,
        allow_headers=settings.CORS_ALLOW_HEADERS,
    )

# Security headers (keep)
if settings.ENABLE_SECURITY_HEADERS:
    app.add_middleware(NewSecurityHeadersMiddleware)

# Basic error handling only (minimal stack for low latency)
# DISABLED: ErrorMetricsMiddleware, ErrorRecoveryMiddleware (analytics / disaster recovery)
app.add_middleware(GlobalErrorHandlerMiddleware)

# Minimal latency logging: start, end, duration; warn if >500ms (spot hidden blocking)
app.add_middleware(LatencyLoggingMiddleware)

# Logging: request context only (minimal)
# DISABLED: PerformanceLoggingMiddleware, SecurityLoggingMiddleware (performance/usage logging)
app.add_middleware(RequestContextMiddleware)

if settings.ENABLE_REQUEST_LOGGING:
    app.add_middleware(RequestLoggingMiddleware)

# Auth and security (keep)
if settings.ENABLE_INPUT_VALIDATION:
    app.add_middleware(InputValidationMiddleware)
if settings.ENABLE_RATE_LIMITING:
    app.add_middleware(RateLimitMiddleware)
if settings.ENVIRONMENT == "production":
    app.add_middleware(CSRFProtectionMiddleware)

# Add trusted host middleware (skip in testing)
if not os.getenv("TESTING"):
    allowed_hosts = getattr(settings, "ALLOWED_HOSTS", ["*"])
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=allowed_hosts
    )

# CORS already installed earlier

# Mount static files (skip in testing)
if not os.getenv("TESTING"):
    # Resolve uploads directory relative to project structure and ensure it exists
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    uploads_dir = os.path.abspath(os.path.join(base_dir, "uploads"))
    os.makedirs(uploads_dir, exist_ok=True)
    app.mount("/static", StaticFiles(directory=uploads_dir), name="static")

# Include API router
app.include_router(api_router, prefix="/api/v1")

# Include WebSocket router
app.include_router(websocket_router, prefix="/ws")

# Debug router: disabled in production (no open admin/internal routes)
if settings.ENVIRONMENT.lower() not in ("production", "staging"):
    from app.utils.error_monitoring import router as debug_router
    app.include_router(debug_router, prefix="/debug")

# Add exception handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """Handle HTTP exceptions with security considerations"""
    return SecurityExceptionHandler.handle_security_exception(request, exc)

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """Handle general exceptions with enhanced error monitoring"""
    logger.error(f"Unhandled exception: {exc}", path=request.url.path)
    
    # Log error with full context
    error_context = error_monitor.log_error(
        error=exc,
        context={"path": request.url.path, "method": request.method},
        request=request
    )
    
    # Return standardized error response
    return create_error_response(
        error=exc,
        context={"debug": settings.DEBUG, "error_id": error_context["error_count"]},
        request=request
    )

# Add custom error handlers
from app.utils.error_handling import handle_exception, CustomError, ValidationError, AuthenticationError, AuthorizationError, NotFoundError, DatabaseError, ExternalAPIError, RateLimitError

@app.exception_handler(CustomError)
async def custom_error_handler(request: Request, exc: CustomError):
    """Handle custom errors"""
    return handle_exception(exc, request)

@app.exception_handler(ValidationError)
async def validation_error_handler(request: Request, exc: ValidationError):
    """Handle validation errors"""
    return handle_exception(exc, request)

@app.exception_handler(AuthenticationError)
async def authentication_error_handler(request: Request, exc: AuthenticationError):
    """Handle authentication errors"""
    return handle_exception(exc, request)

@app.exception_handler(AuthorizationError)
async def authorization_error_handler(request: Request, exc: AuthorizationError):
    """Handle authorization errors"""
    return handle_exception(exc, request)

@app.exception_handler(NotFoundError)
async def not_found_error_handler(request: Request, exc: NotFoundError):
    """Handle not found errors"""
    return handle_exception(exc, request)

@app.exception_handler(DatabaseError)
async def database_error_handler(request: Request, exc: DatabaseError):
    """Handle database errors"""
    return handle_exception(exc, request)

@app.exception_handler(ExternalAPIError)
async def external_api_error_handler(request: Request, exc: ExternalAPIError):
    """Handle external API errors"""
    return handle_exception(exc, request)

@app.exception_handler(RateLimitError)
async def rate_limit_error_handler(request: Request, exc: RateLimitError):
    """Handle rate limit errors"""
    return handle_exception(exc, request)

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "CustomerCareGPT API",
        "version": "1.0.0",
        "status": "running"
    }

@app.get("/health")
async def health_check():
    """Lightweight health check: DB connectivity only, simple JSON. For load balancers and liveness."""
    from fastapi.responses import JSONResponse
    from app.utils.health import get_health_status_light
    data = await get_health_status_light()
    status_code = 200 if data.get("status") == "ok" else 503
    return JSONResponse(content=data, status_code=status_code)

@app.get("/ready")
async def readiness_check():
    """Readiness check (readiness probe)"""
    from app.utils.health import get_readiness_status
    return await get_readiness_status()

@app.get("/health/detailed")
async def detailed_health_check():
    """Detailed health check with performance metrics"""
    from app.utils.health import get_detailed_health_status
    return await get_detailed_health_status()

@app.get("/health/external")
async def external_services_health_check():
    """Check external services like Gemini API, Stripe, etc."""
    from app.utils.health import get_external_services_status
    return await get_external_services_status()

@app.get("/health/startup")
async def startup_health_check():
    """Startup health check for application initialization"""
    from app.utils.health import get_startup_checks
    return await get_startup_checks()

@app.get("/health/dependencies")
async def dependencies_health_check():
    """Check dependency health and availability"""
    from app.utils.dependency_checker import get_available_dependencies
    return get_available_dependencies()

@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint"""
    from app.utils.metrics import get_metrics, get_metrics_content_type
    from fastapi.responses import Response
    
    return Response(
        content=get_metrics(),
        media_type=get_metrics_content_type()
    )

# Startup event
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
