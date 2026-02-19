# Multi-layer tracing archived in enterprise_archive/tracing.
# Stub so alerting_service can import (MVP: no distributed tracing).

from contextlib import contextmanager
from typing import Dict, Any


class TracingService:
    """Stub: tracing disabled for MVP."""

    async def get_tracing_stats(self) -> Dict[str, Any]:
        return {}

    @contextmanager
    def start_span(self, operation_name: str = "", span_type=None, tags=None):
        yield


_instance: TracingService = None


def get_tracing_service_instance() -> TracingService:
    global _instance
    if _instance is None:
        _instance = TracingService()
    return _instance


async def get_tracing_service() -> TracingService:
    return get_tracing_service_instance()
