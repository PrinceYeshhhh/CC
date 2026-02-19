# Phase 10: Defensibility, Scale & Strategic Moat

## 1. Multi-tenancy validation summary

| Layer | Scope | Verification |
|-------|--------|--------------|
| **Documents** | All list/get/delete/upload use `workspace_id` from `current_user.workspace_id` or document record. | `documents.py`: filter by workspace_id; get_document(document_id, workspace_id). |
| **Chat sessions** | Sessions and messages filtered by `user_id` (and optionally workspace_id). | `chat_sessions.py`: `ChatSession.user_id == current_user.id`; messages by session_id (session owned by user). |
| **RAG / Vector** | Every vector search and cache key includes `workspace_id`. | `vector_service.py`: `where={"workspace_id": workspace_id}`; cache key `vector_search:{workspace_id}:...`. |
| **RAG response cache** | Key is `workspace_id + normalized question`. | `rag_response_cache.py`: `_cache_key(workspace_id, question)`. |
| **Learning signals** | All rows have `workspace_id`; queries filter by workspace_id. | `learning_signals_service.py`: all reads/writes scoped by workspace_id. |
| **Subscription / Billing** | By workspace_id. | Quota and billing use `current_user.workspace_id`. |

**No global vector search**: Chroma/vector queries use `where={"workspace_id": workspace_id}`. No cross-user retrieval. **Zero leakage tolerance**: All document, chat, and signal access is tenant-scoped.

## 2. Data isolation verification

- **Embeddings**: Stored with `workspace_id` in metadata; search filters by workspace_id.
- **Analytics**: Usage and cost metrics are per-workspace in admin endpoints (tenant-metrics, intelligence).
- **Cache keys**: Always include `workspace_id` (and optionally normalized query); never global.
- **File access**: Paths and storage keys are workspace/document scoped; no shared pool.

## 3. Learning signals implementation

- **Table**: `learning_signals` (workspace_id, signal_type, query, similarity_score, knowledge_gap, metadata_json, created_at).
- **Signal types**: `empty_retrieval`, `low_similarity`, and optionally repeated/out_of_faq_scope.
- **Recording**: After each RAG retrieval, `record_rag_signal()` writes one row when retrieval is empty or best similarity < 0.5 (knowledge_gap=True).
- **Product intelligence**: Feeds admin "Top 5 questions this week", "Questions not in FAQ", "Most common issue category".

## 4. Knowledge gap detection

- **Logic**: If no chunks returned, or best similarity score < `KNOWLEDGE_GAP_SIMILARITY_THRESHOLD` (0.5), then `knowledge_gap = True`.
- **Stored**: In `learning_signals` with `knowledge_gap=True` and `signal_type` empty_retrieval or low_similarity.
- **Response**: RAG response `metadata.knowledge_gap` is set so the UI can show "This may not be covered in your FAQ."
- **Admin**: `GET /api/v1/admin/intelligence` returns `questions_not_covered_in_faq` (knowledge gaps) and `most_common_issue_category`.

## 5. Versioned knowledge base

- **DocumentChunk.is_active**: New column; default True. When a document is reprocessed (or re-upload processed), existing chunks for that document are set to `is_active=False` before new chunks are added.
- **No hard delete**: Old chunks remain in DB for rollback and history; vector store can still replace by document (delete + add new) for index efficiency if desired.
- **Lightweight**: No full version history table; only active/inactive per chunk.

## 6. LLM provider abstraction

- **Interface**: `app.services.llm_provider.LLMProvider` with `generate_response_async(user_message, context, sources, ...)`.
- **Implementation**: `GeminiService` implements `LLMProvider`; RAG uses `get_llm_provider().generate_response_async(...)`.
- **Confirmation**: RAG pipeline does not call Gemini directly; it uses `self.llm_provider`. Future: swap implementation (OpenAI, hybrid, cost-optimized) without changing RAG flow.

## 7. Tenant-level cost monitoring

- **Admin**: `GET /api/v1/admin/cost-metrics` (global) and `GET /api/v1/admin/tenant-metrics` (per-workspace).
- **Per tenant**: workspace_id, chat_count_this_month, total_tokens_this_month, avg_tokens_per_question, estimated_cost_usd.
- **Use**: Pricing and cost efficiency; no in-app state, computed from DB.

## 8. Competitive moat (intelligence surface)

- **Admin intelligence**: `GET /api/v1/admin/intelligence?workspace_id=...`
  - **Top 5 customer questions this week**: From learning_signals, grouped by query, ordered by count.
  - **Questions not covered in your FAQ**: Knowledge gap events (empty_retrieval, low_similarity).
  - **Most common issue category**: By signal_type (e.g. empty_retrieval vs low_similarity).
- **Positioning**: Transforms the product from "chatbot" to "AI Support Intelligence" and supports retention through improvement loops.

## 9. Horizontal scaling readiness

- **Stateless API**: No in-memory-only critical state; JWT-based auth; session and quota in DB/Redis.
- **Shared state**: DB and Redis are shared; workers use queue and DB; no per-process-only session store.
- **Multiple instances**: Safe to run multiple backend instances behind a load balancer; no global in-memory reliance.

## 10. Scalability risk notes (1000-tenant mental model)

| Area | Risk | Mitigation / note |
|------|------|-------------------|
| **DB queries** | High QPS and connection usage with many tenants. | Connection pooling (existing); index on workspace_id everywhere; consider read replicas if needed. |
| **Vector index** | Single Chroma collection with many workspaces; filter by workspace_id. | Chroma handles metadata filter; if volume grows, consider per-tenant collections or dedicated vector service. |
| **Usage tracking** | Subscription.queries_this_period and learning_signals row growth. | Periodic aggregation/archival; learning_signals can be trimmed by date. |
| **Logs** | High log volume with many requests. | Structured logging and log level; sampling or log aggregation in production. |
| **Worker queue** | Ingest jobs per document; burst of uploads. | Queue already decoupled; scale workers horizontally; monitor queue depth. |

**No overengineering**: No Kubernetes or sharding added; only structural readiness and documentation. Revisit scaling when approaching real limits.

---

**Deliverable summary**: Multi-tenancy validated, data isolated, learning signals and knowledge gaps implemented, versioned KB (is_active), LLM abstracted, tenant cost and intelligence endpoints added, scaling risks documented. System is defensible and scale-ready within current architecture.
