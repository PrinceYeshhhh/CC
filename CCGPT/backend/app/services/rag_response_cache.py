"""
Lightweight cache for repeated RAG queries.
Cache key: user/workspace_id + normalized question.
TTL: 10 minutes (within 5-30 min target).
"""

import hashlib
import json
import re
from typing import Optional, Dict, Any

import structlog

from app.core.config import settings

logger = structlog.get_logger()

# TTL: 10 minutes (middle of 5-30 range)
RAG_CACHE_TTL = 600


def _normalize_question(q: str) -> str:
    """Normalize question for cache key: strip, lower, collapse whitespace."""
    s = (q or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def _cache_key(workspace_id: str, question: str) -> str:
    """Generate cache key: workspace_id + normalized question hash."""
    norm = _normalize_question(question)
    h = hashlib.sha256(norm.encode()).hexdigest()[:16]
    return f"rag_response:{workspace_id}:{h}"


async def get_cached_response(workspace_id: str, question: str) -> Optional[Dict[str, Any]]:
    """Get cached RAG response if available. Returns None on miss or Redis unavailable."""
    try:
        import redis.asyncio as aioredis
        redis_url = getattr(settings, "REDIS_URL", None)
        if not redis_url:
            return None
        client = aioredis.from_url(redis_url, decode_responses=True, encoding="utf-8")
        try:
            key = _cache_key(workspace_id, question)
            data = await client.get(key)
            if data:
                out = json.loads(data)
                logger.info("RAG cache hit", workspace_id=workspace_id, query_preview=question[:50])
                return out
        finally:
            await client.aclose()
    except Exception as e:
        logger.warning("RAG cache get failed", error=str(e), workspace_id=workspace_id)
    return None


async def set_cached_response(
    workspace_id: str,
    question: str,
    response: Dict[str, Any],
    ttl: int = RAG_CACHE_TTL,
) -> None:
    """Cache RAG response. No-op on Redis unavailable."""
    try:
        import redis.asyncio as aioredis
        redis_url = getattr(settings, "REDIS_URL", None)
        if not redis_url:
            return
        client = aioredis.from_url(redis_url, decode_responses=True, encoding="utf-8")
        try:
            key = _cache_key(workspace_id, question)
            # RAGQueryResponse-compatible dict
            data = json.dumps(response, default=str)
            await client.setex(key, ttl, data)
            logger.debug("RAG cache set", workspace_id=workspace_id, query_preview=question[:50])
        finally:
            await client.aclose()
    except Exception as e:
        logger.warning("RAG cache set failed", error=str(e), workspace_id=workspace_id)
