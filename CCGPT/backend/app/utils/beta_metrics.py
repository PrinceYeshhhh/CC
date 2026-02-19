"""
Lightweight survival analytics for beta launch.
Tracks: requests per endpoint, chat counts, failures, file uploads, response times.
Not enterprise analytics - minimal in-memory + optional DB for dashboard.
"""

import time
import threading
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Dict, Any, Optional
import structlog

logger = structlog.get_logger()


class BetaMetricsStore:
    """Thread-safe in-memory store for beta survival metrics."""

    def __init__(self, window_hours: int = 24):
        self._lock = threading.Lock()
        self._window_hours = window_hours
        # Endpoint request counts (method:path -> count)
        self._requests: Dict[str, int] = defaultdict(int)
        # Chat
        self._chat_requests = 0
        self._chat_failed = 0
        self._chat_response_times: list = []  # rolling last N ms values
        self._max_response_times = 1000
        # Gemini
        self._gemini_failures = 0
        # File upload
        self._file_upload_success = 0
        self._file_upload_failure = 0
        # Embedding (processing time samples)
        self._embedding_times: list = []
        self._max_embedding_times = 500
        # Per-user soft rate (no enforcement): user_id -> { "chat_count_1h": n, "uploads_today": n, "embedding_chunks_today": n }
        self._user_activity: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"chat_count_1h": [], "uploads_today": 0, "embedding_chunks_today": 0, "last_upload_date": None})
        # Chat quality: retrieval_empty count (for RAG)
        self._retrieval_empty_count = 0
        self._retrieval_total_count = 0

    def _normalize_path(self, path: str) -> str:
        import re
        path = re.sub(r'/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', '/{id}', path)
        path = re.sub(r'/\d+', '/{id}', path)
        return path

    def record_request(self, method: str, path: str, status_code: int, duration_ms: float):
        """Record an HTTP request."""
        key = f"{method}:{self._normalize_path(path)}:{status_code}"
        with self._lock:
            self._requests[key] += 1

    def record_chat_request(self, user_id: Optional[str] = None):
        with self._lock:
            self._chat_requests += 1
            if user_id:
                now = time.time()
                u = self._user_activity[str(user_id)]
                # keep last hour of timestamps for chat count per hour
                u["chat_count_1h"] = [t for t in u["chat_count_1h"] if now - t < 3600]
                u["chat_count_1h"].append(now)

    def record_chat_failed(self, user_id: Optional[str] = None):
        with self._lock:
            self._chat_failed += 1

    def record_chat_response_time(self, duration_ms: float):
        with self._lock:
            self._chat_response_times.append(duration_ms)
            if len(self._chat_response_times) > self._max_response_times:
                self._chat_response_times.pop(0)

    def record_gemini_failure(self):
        with self._lock:
            self._gemini_failures += 1

    def record_file_upload(self, success: bool, user_id: Optional[str] = None):
        with self._lock:
            if success:
                self._file_upload_success += 1
                if user_id:
                    u = self._user_activity[str(user_id)]
                    today = datetime.utcnow().date().isoformat()
                    if u.get("last_upload_date") != today:
                        u["uploads_today"] = 0
                        u["last_upload_date"] = today
                    u["uploads_today"] += 1
            else:
                self._file_upload_failure += 1

    def record_embedding_time(self, duration_ms: float, user_id: Optional[str] = None, chunk_count: int = 0):
        with self._lock:
            self._embedding_times.append(duration_ms)
            if len(self._embedding_times) > self._max_embedding_times:
                self._embedding_times.pop(0)
            if user_id and chunk_count:
                u = self._user_activity[str(user_id)]
                today = datetime.utcnow().date().isoformat()
                if u.get("last_embed_date") != today:
                    u["embedding_chunks_today"] = 0
                    u["last_embed_date"] = today
                u["embedding_chunks_today"] = u.get("embedding_chunks_today", 0) + chunk_count

    def record_retrieval_empty(self):
        with self._lock:
            self._retrieval_total_count += 1
            self._retrieval_empty_count += 1

    def record_retrieval_used(self):
        with self._lock:
            self._retrieval_total_count += 1

    def get_snapshot(self) -> Dict[str, Any]:
        """Current snapshot for admin dashboard."""
        with self._lock:
            total_reqs = sum(self._requests.values())
            chat_times = self._chat_response_times[-100:] if self._chat_response_times else []
            avg_chat_ms = sum(chat_times) / len(chat_times) if chat_times else 0
            embed_times = self._embedding_times[-100:] if self._embedding_times else []
            avg_embed_ms = sum(embed_times) / len(embed_times) if embed_times else 0
            return {
                "total_requests": total_reqs,
                "requests_by_endpoint": dict(self._requests),
                "chat_requests": self._chat_requests,
                "chat_failed": self._chat_failed,
                "chat_failed_pct": (self._chat_failed / self._chat_requests * 100) if self._chat_requests else 0,
                "avg_chat_response_time_ms": round(avg_chat_ms, 2),
                "gemini_failures": self._gemini_failures,
                "file_upload_success": self._file_upload_success,
                "file_upload_failure": self._file_upload_failure,
                "avg_embedding_time_ms": round(avg_embed_ms, 2),
                "retrieval_empty_count": self._retrieval_empty_count,
                "retrieval_total_count": self._retrieval_total_count,
                "retrieval_empty_pct": (self._retrieval_empty_count / self._retrieval_total_count * 100) if self._retrieval_total_count else 0,
                "timestamp": datetime.utcnow().isoformat(),
            }

    def get_user_soft_rates(self) -> Dict[str, Dict[str, Any]]:
        """Per-user soft rate snapshot (for monitoring, not enforcement)."""
        with self._lock:
            now = time.time()
            out = {}
            for uid, u in self._user_activity.items():
                chat_1h = len([t for t in u.get("chat_count_1h", []) if now - t < 3600])
                out[uid] = {
                    "chat_count_last_hour": chat_1h,
                    "uploads_today": u.get("uploads_today", 0),
                    "embedding_chunks_today": u.get("embedding_chunks_today", 0),
                }
            return out


# Global store
beta_metrics_store = BetaMetricsStore()
