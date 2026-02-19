# PHASE 7: Pre-Launch Validation & Runtime Safety Lockdown

**Objective:** Transform the system from "works in ideal flow" into "resilient under imperfect real-world usage" for first paying users.

**Scope:** Runtime safety validation only. No new features, no redesign, no unnecessary optimization.

---

## 1. Input Validation Hardening

### Summary of Validations Added or Confirmed

| Area | Validation | Location |
|------|------------|----------|
| **Chat input length** | `message` min_length=1, max_length=10000 (prevents 20k char spam) | `schemas/chat.py` – `ChatRequest`, `ChatMessageBase` |
| **RAG query length** | `query` min_length=1, max_length=10000 | `schemas/rag.py` – `RAGQueryRequest` |
| **RAG top_k** | top_k ge=1, le=20 | `schemas/rag.py` – `RAGQueryRequest` |
| **Vector search** | query max_length=10000, top_k 1–20 | `schemas/vector_search.py`, `vector_search.py` GET |
| **File upload** | Max size by plan; dangerous extensions blocked; optional strict allowlist | `utils/file_validation.py` – `FileValidator` |
| **File types (strict)** | When `ALLOWED_FILE_EXTENSIONS_STRICT` is set (e.g. `"pdf,docx,csv"`), only those extensions allowed | `utils/file_validation.py` – `_get_strict_extensions()` |
| **Pagination** | Documents: limit 1–100, offset ≥ 0. Chunks: limit 1–100. Chat sessions: limit 1–100, skip ≥ 0 | `documents.py`, `chat_sessions.py` |
| **Document update** | Payload must be dict; only `title`/`description`; string fields max 500 chars | `documents.py` – `update_document_metadata` |
| **Production RAG /search** | Query required, length ≤ 10000; top_k 1–20 (runtime check) | `production_rag.py` – `search_documents` |

### Config Additions

- **CHAT_MAX_INPUT_LENGTH** = 10000  
- **RAG_MAX_QUERY_LENGTH** = 10000  
- **ALLOWED_FILE_EXTENSIONS_STRICT** = None (set e.g. `"pdf,docx,csv"` in production to restrict)

Invalid input is rejected early with **400** or **422**; no silent failures.

---

## 2. Edge Cases Handled

| Scenario | Handling |
|----------|----------|
| User asks before embeddings ready | Empty vector search → generic customer-service context used (`support_context_service.get_generic_customer_service_context`) |
| User deletes file mid-processing | `process_document`: file read failure → status set to `"error"`, rollback, no crash |
| Gemini API timeout | `GEMINI_REQUEST_TIMEOUT` (20s); `asyncio.wait_for` + fallback response on timeout |
| Gemini malformed/empty response | Safe access to `response.text`; fallback message if missing or empty |
| Database temporarily unavailable | `OperationalError` → 503 "Database temporarily unavailable" (`error_handling.py`) |
| Worker crash during embedding | Job status remains; worker/job timeout (e.g. 10m) in queue config; idempotent reprocess available |
| Empty vector search result | RAG uses generic context and still returns a response |
| Duplicate file uploads | Allowed (new document id); plan document limit and upload rate limit apply |
| Expired JWT | `verify_token` returns None → `get_current_user` raises 401 "Invalid token" |
| Concurrent uploads by same user | Upload rate limit (e.g. 20/hour) and plan document limit enforced |

All of the above yield **graceful responses** (4xx/5xx or fallback content); no server crash or unhandled exception.

---

## 3. Timeout Enforcement

| Component | Timeout | Config / Location |
|-----------|--------|-------------------|
| **Gemini API** | 20 s | `GEMINI_REQUEST_TIMEOUT` = 20 in `config.py`; used in `gemini_service.py` with `asyncio.wait_for` |
| **DB pool** | 60 s | `DB_POOL_TIMEOUT` |
| **DB statement** | 30 s | `statement_timeout=30000` (Postgres) in `core/database.py` |
| **Worker jobs** | 10 m | `job_timeout='10m'` in `document_service.py` for enqueued jobs |
| **Queue job** | 10–30 m | `core/queue.py` (e.g. 600s default, 1800 for ingest) |
| **Redis** | 2 s socket | `core/database.py` / rate limiter fallback |
| **WebSocket send** | 5 s | `websocket_service.py` – backpressure timeout |

No infinite wait on LLM, DB, or queue.

---

## 4. Memory & Resource Safety

| Item | Limit / Behavior |
|------|-------------------|
| **Conversation / messages** | `CHAT_MAX_MESSAGES` = 50; chat sessions list limited (e.g. limit=100) |
| **Stored messages** | Bounded by session and list endpoints (pagination) |
| **RAG response cache** | Redis with TTL (e.g. 10 min); no unbounded in-memory cache |
| **Vector cache** | `VECTOR_CACHE_MAX_SIZE` = 1000, TTL configured |
| **Error monitor** | Recent errors capped (e.g. last 100) in `error_monitoring.py` |
| **File upload** | Read into memory (BytesIO) then passed to service; no temp file left on disk for in-process upload path |

No unbounded in-memory growth identified for normal operation.

---

## 5. Concurrency & Blocking

- **RAG/Gemini:** Blocking `generate_content` run in executor with timeout → event loop not blocked.
- **Rate limits:** Applied on chat, RAG, embed, and upload; Redis or in-memory fallback.
- **DB:** Per-request session via `Depends(get_db)`; pool size and timeouts configured.
- **Upload:** Validation and enqueue; heavy processing in worker, so concurrent uploads are throttled by rate and plan, not by blocking the API.

Recommended manual/load test: 5 concurrent chat requests, 3 concurrent uploads, 2 concurrent dashboard loads to confirm no deadlock, worker starvation, or corrupted state.

---

## 6. API Contract Stability

- **Consistent error shape:** `create_error_response` and `error_handler` return JSON with `error`, `message`, `error_id`; optional `request_id`, `details`.
- **No stack trace in responses:** Traceback only in server logs and Sentry; in production (`DEBUG=False`) response does not include `error_type`/`error_message`.
- **Status codes:** 400 (bad request), 401 (unauthorized), 403 (forbidden), 404 (not found), 422 (validation), 429 (rate limit), 500 (server error), 502/503/504 (gateway/timeout) used as appropriate.
- **Request ID:** `X-Request-ID` (and optionally in body) for correlation; set in `RequestContextMiddleware` and attached to error responses.

Frontend can rely on consistent JSON and status codes.

---

## 7. Billing & Abuse Protection

| Mechanism | Detail |
|-----------|--------|
| **Rate limiting – chat/RAG** | 60/min per workspace (RAG); configurable `RATE_LIMIT_CHAT_PER_MIN` (e.g. 30) |
| **Rate limiting – upload** | `RATE_LIMIT_UPLOAD_PER_HOUR` = 20; path `/api/v1/documents/upload` |
| **Rate limiting – embed** | Per-IP, per-embed, per-workspace limits in embed router |
| **Token budget** | Daily/monthly token limits and checks on RAG |
| **Quota / plan** | Document limit per plan; subscription and quota checks before upload and RAG |

Unlimited LLM or upload spam is prevented by rate limits and token/quota enforcement.

---

## 8. Logging & Observability

- **Request ID:** Set per request (or from `X-Request-ID`), stored in `request.state.request_id` and structlog context; included in error response when available.
- **Errors:** Logged with context; no sensitive data in response; traceback server-side only.
- **Structured logging:** structlog with `request_id`, `correlation_id`, method, path, client_ip, etc.

Triggering an error confirms it is logged with request_id and not exposed to the client beyond safe message and status.

---

## 9. Embed Widget Safety

- **Rate limiting:** IP and per-embed limits on widget chat endpoint.
- **Input:** Message length capped (e.g. 1000 in embed router); sanitization (script tags, etc.).
- **Auth:** API key and embed code validated; active and expiry checked.
- **CORS:** Optional origin check when `allowed_origins` is configured.

For cross-origin, slow backend, or network failure: frontend embed script should handle timeouts and errors (e.g. show a message, avoid infinite spinner). Backend returns 4xx/5xx with consistent JSON.

---

## 10. Full Real-User Simulation Checklist

Simulate:

1. Register → Login  
2. Upload file → Wait for embedding completion  
3. Ask multiple questions (e.g. 10)  
4. Navigate dashboard  
5. Generate embed code → Use widget externally  
6. Logout → Login again  

Verify:

- No crash, no unhandled exception, no hanging request  
- No token or secret in responses/logs  
- No sustained memory spike  
- Worker completes jobs or fails gracefully with job timeout  

---

## Final Deliverable Summary

| Category | Status |
|----------|--------|
| Input validations added | ✅ Chat/RAG/vector length and top_k; file strict allowlist; document update; production RAG /search |
| Edge cases handled | ✅ Embeddings not ready; file deleted mid-process; Gemini timeout/malformed; DB down; empty search; expired JWT; concurrent uploads |
| Timeout configuration | ✅ Gemini 20s; DB pool/statement; worker/job; HTTP/Redis |
| Resource limits | ✅ Chat max messages; vector cache size; error list cap; no unbounded caches |
| Concurrency | ✅ Non-blocking Gemini path; rate limits; recommended load test described |
| Billing/rate limit | ✅ Chat, upload, embed rate limits; token budget; plan quota |
| Logging / request_id | ✅ Request ID in context and error responses; no stack trace in responses |
| Full simulation | ✅ Checklist provided; confirm in your environment |

**Production hardening:** Set `ALLOWED_FILE_EXTENSIONS_STRICT=pdf,docx,csv` if you want to allow only those file types. Ensure `DEBUG=False` and required env vars (e.g. `SECRET_KEY`, `JWT_SECRET`, `DATABASE_URL`, `REDIS_URL`, `GEMINI_API_KEY`, `PUBLIC_BASE_URL`, `API_BASE_URL`, `CORS_ORIGINS`, `ALLOWED_HOSTS`) are set for production/staging.

This phase is intended to reduce risk of crashes, unexpected bills, and midnight debugging when the first real users go live.
