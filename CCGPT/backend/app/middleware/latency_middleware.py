"""
Minimal request latency logging for stabilization.
Logs start time, end time, execution duration; warns if >500ms to spot hidden blocking.
Records survival metrics for beta (requests per endpoint).
"""

import time
from typing import Callable
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

logger = structlog.get_logger()

SLOW_REQUEST_MS = 500


class LatencyLoggingMiddleware(BaseHTTPMiddleware):
    """Log request start, end, duration; warn if duration > 500ms. Record beta metrics."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        start = time.perf_counter()
        start_iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(start))
        status_code = 500

        try:
            response = await call_next(request)
            status_code = response.status_code
            end = time.perf_counter()
            duration_ms = (end - start) * 1000
            end_iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(end))

            try:
                from app.utils.beta_metrics import beta_metrics_store
                beta_metrics_store.record_request(request.method, request.url.path, status_code, duration_ms)
            except Exception:
                pass

            logger.info(
                "request_finished",
                path=request.url.path,
                method=request.method,
                status_code=status_code,
                start_time=start_iso,
                end_time=end_iso,
                duration_ms=round(duration_ms, 2),
            )
            if duration_ms > SLOW_REQUEST_MS:
                logger.warning(
                    "slow_request",
                    path=request.url.path,
                    method=request.method,
                    duration_ms=round(duration_ms, 2),
                    threshold_ms=SLOW_REQUEST_MS,
                )
            return response
        except Exception:
            end = time.perf_counter()
            duration_ms = (end - start) * 1000
            end_iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(end))
            try:
                from app.utils.beta_metrics import beta_metrics_store
                beta_metrics_store.record_request(request.method, request.url.path, status_code, duration_ms)
            except Exception:
                pass
            logger.info(
                "request_finished",
                path=request.url.path,
                method=request.method,
                status_code=500,
                start_time=start_iso,
                end_time=end_iso,
                duration_ms=round(duration_ms, 2),
                error=True,
            )
            if duration_ms > SLOW_REQUEST_MS:
                logger.warning(
                    "slow_request",
                    path=request.url.path,
                    method=request.method,
                    duration_ms=round(duration_ms, 2),
                    threshold_ms=SLOW_REQUEST_MS,
                )
            raise
