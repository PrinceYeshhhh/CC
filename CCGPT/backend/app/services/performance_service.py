# Advanced performance dashboard archived in enterprise_archive/performance.
# Stub so any remaining imports work (MVP: no performance dashboard).


class PerformanceService:
    """Stub: performance monitoring disabled for MVP."""

    def start(self):
        pass

    def stop(self):
        pass

    def record_request(self, duration: float, status_code: int):
        pass


performance_service = PerformanceService()
