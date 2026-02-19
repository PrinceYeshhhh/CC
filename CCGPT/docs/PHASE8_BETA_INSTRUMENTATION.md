# Phase 8: Controlled Beta Launch – Instrumentation Summary

## 1. Runtime metrics added

- **Total requests per endpoint** – Recorded in `LatencyLoggingMiddleware` into `beta_metrics_store` (method + path + status_code).
- **Chat requests count** – `record_chat_request()` in RAG query endpoint.
- **Failed chat responses** – `record_chat_failed()` on RAG exception or fallback response.
- **Gemini API failures** – `record_gemini_failure()` in RAG service exception path.
- **File upload success/failure** – `record_file_upload(success, user_id)` in documents upload endpoint.
- **Average chat response time** – Rolling window in `beta_metrics_store.record_chat_response_time(duration_ms)`.
- **Embedding processing time** – `record_embedding_time()` in beta_metrics (wire from ingest/vector service if needed).
- **Retrieval empty** – `record_retrieval_empty()` / `record_retrieval_used()` in RAG service.

Storage: in-memory only (`app.utils.beta_metrics.BetaMetricsStore`). No DB for metrics; dashboard reads from this store.

## 2. Error capture layer

- **Structured error logging** – `error_monitor.log_error()` already used; extended with:
  - `request_id` (from `request.state` or `X-Request-ID`),
  - `route` / `path` / `method`,
  - `client_ip`, `user_agent` (truncated).
- **No sensitive data** – Headers and traceback are not stored in the recent-errors list; only a short `error_message_preview` (500 chars).
- **No stack trace to user** – `create_error_response()` unchanged; debug details only when `DEBUG=True`.
- **Protected admin route** – `GET /api/v1/admin/errors` (requires superuser). Returns last N errors (sanitized).

## 3. Beta user flagging

- **Model** – `User.is_beta_user` (Boolean, default False) in `app.models.user`.
- **Migration** – `010_beta_is_beta_user_and_feedback.py` adds column and feedback table.
- **Usage** – Admin dashboard uses it for “active beta users” count; can be used to gate features or filter logs.

## 4. Feedback collection

- **Table** – `feedback`: `user_id`, `category`, `message`, `related_chat_id`, `created_at`.
- **Endpoint** – `POST /api/v1/feedback` (authenticated). Body: `category` (something_broke | response_wrong | ui_confusing | other), `message`, optional `related_chat_id`.
- **Admin** – `GET /api/v1/admin/feedback` (superuser) to list recent feedback.

## 5. Chat quality signal logging

For each RAG response (in `rag_service.process_query`):

- **Log event** `chat_quality` with: `retrieval_latency_ms`, `llm_latency_ms`, `tokens_used`, `retrieval_empty`, `response_length`, `workspace_id`.
- **Metrics** – `record_retrieval_empty()` / `record_retrieval_used()`; dashboard shows `retrieval_empty_count` and `retrieval_empty_pct`.

## 6. Soft rate monitoring

- **Per-user** – In `beta_metrics_store`: `chat_count_last_hour`, `uploads_today`, `embedding_chunks_today` (no enforcement).
- **Exposed** – `GET /api/v1/admin/metrics` → `per_user_soft_rates`.

## 7. Admin dashboard metrics

- **Route** – `GET /api/v1/admin/metrics` (superuser only).
- **Payload** – Total users, active beta users, chats today, failed chats today, average chat response time (ms), file uploads success/failure, embedding jobs in progress, Gemini failures, retrieval empty count/pct, chat failed pct, timestamp, per_user_soft_rates.

## 8. Beta simulation

- **Script** – `scripts/beta_simulation.py`.
- **Usage** – `python scripts/beta_simulation.py [--base-url http://localhost:8000] [--users 5]`.
- **Flow** – For each user: register → login → upload FAQ → 20+ RAG queries → delete document → re-upload → submit feedback.
- **Goal** – Confirm no silent failure, no resource spike, no worker crash.

## 9. Beta success criteria

- Document: `docs/BETA_SUCCESS_CRITERIA.md`.
- Criteria: &lt;3% failed chat, avg response &lt;2.5s, no crashes, no DB lock issues, no token explosion.
- Verification via admin metrics and simulation script.

## 10. Beta feedback loop plan

- Document: `docs/BETA_FEEDBACK_LOOP.md`.
- Weekly: review errors, failed chats, empty retrieval, user feedback → pick top 3 issues → fix only those (no feature creep).

## Applying the migration

From the backend directory:

```bash
alembic upgrade head
```

This creates the `is_beta_user` column on `users` and the `feedback` table.

## Confirmation

- Runtime metrics: implemented and wired to RAG, documents, and request middleware.
- Feedback system: table, migration, POST feedback, admin list.
- Admin dashboard: `/api/v1/admin/metrics` and `/api/v1/admin/errors`, `/api/v1/admin/feedback`.
- Error logging: structured, with request_id and route; no sensitive data in stored errors.
- Beta simulation: script runnable against a live backend; success criteria and feedback loop documented.

System is ready for 5–20 real beta users with monitoring, feedback capture, and a defined success and feedback process.
