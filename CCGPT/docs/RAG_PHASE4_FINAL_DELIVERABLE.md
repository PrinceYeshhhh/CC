# Phase 4: RAG Pipeline Optimization — Final Deliverable

Production-ready RAG: Speed, correctness, efficiency, stability.

---

## ✅ Confirmations

### Embeddings only run in background

| Trigger | Where | Status |
|---------|-------|--------|
| File upload | `ingest_worker.process_document` | ✅ Embeddings via `add_document_chunks_async` → `embeddings_service.embed_chunks` in background worker |
| Chat query | `_perform_vector_search` | ✅ Only **query embedding** for user question; no document embedding at query time |
| Dashboard / API init | — | ✅ No embedding generation |

### Vector index exists

| Component | Index | Metric |
|-----------|-------|--------|
| ChromaDB (main RAG) | HNSW | `hnsw:space: cosine` in collection metadata |
| ChromaDB (production_vector) | HNSW | `hnsw:space: cosine` |

### top_k value used

| Path | top_k |
|------|-------|
| Main RAG (`/api/v1/rag/query`) | **5** |
| Vector search API max | 10 |
| SearchConfig default | 5 |
| RAGConfig default | 5 |

### No blocking LLM calls

| Call | Implementation |
|------|----------------|
| `generate_response_async` | `model.generate_content()` run via `asyncio.run_in_executor(None, ...)` so it does not block the event loop |

### RAG target: &lt; 2 sec average response

- Latency logging added for search, LLM, and total time
- Warnings logged when any step &gt; 1 sec
- Cache for repeated queries (10 min TTL)
- Slim prompts to cut token use
- `top_k` limited to 3–5 for faster retrieval

---

## Before vs After

### Latency (target: retrieval &lt; 150 ms, total &lt; 2 s)

| Metric | Before | After |
|--------|--------|-------|
| Blocking LLM | Sync `generate_content` blocked event loop | Async via `run_in_executor` |
| Empty context to LLM | Streaming path could send empty context | Fallback context used |
| Latency visibility | No structured timing | `RAG latency` log with total_ms, search_ms, llm_ms |
| Slow-step alerting | None | Warning if any step &gt; 1 s |

### Token usage reduction

| Change | Effect |
|--------|--------|
| Slim RAG prompt when `source_type=document` | ~600+ fewer tokens per RAG request (no persona, tone, few-shots) |
| `top_k` 10 → 5 | Fewer chunks in context |
| `rerank_top_k` 5 | Smaller rerank set |
| BM25 candidate cap 50 → 15 | Fewer candidates to process |

### Concurrency and isolation (Step 9)

| Item | Status |
|------|--------|
| Per-request instances | ✅ `rag_query` creates new `RAGService(db)` per request |
| Isolated services | ✅ Each `RAGService` has its own `VectorService`, `GeminiService` |
| Shared singletons | `embeddings_service`, `support_context_service` — stateless / read-only |
| Caches | Redis keyed by workspace+query — no per-request shared state |
| DB session | Per request via FastAPI `Depends(get_db)` |

---

## Step 8: Latency logging

- **Embedding time:** `vector_service._perform_vector_search` logs `embed_ms`; warning if &gt; 1 s
- **Vector search time:** `vector_service` logs `query_ms`; warning if &gt; 1 s  
- **LLM time:** `rag_service` logs `llm_time_ms`; warning if &gt; 1 s
- **Total time:** `rag_service` logs `total_ms`, `search_ms`, `llm_ms`; warning if total &gt; 1 s

---

## Step 10: End-to-end validation

### Test flow

1. Upload file: `POST /api/v1/documents/upload`
2. Wait for processing (background worker)
3. Ask a question: `POST /api/v1/rag/query`
4. In logs, check:
   - `RAG latency total_ms=... search_ms=... llm_ms=...`
   - No `RAG vector search slow` or `RAG LLM call slow` unless intentionally slow

### Success criteria

- [ ] Retrieval time &lt; 150 ms (typical)
- [ ] Total response &lt; 2 s (typical)
- [ ] No freezing or server hang
- [ ] Stable latency under load
- [ ] No blocking in logs (no long sync stalls)

---

## Summary of changes (Phase 4)

| Step | Change |
|------|--------|
| 1 | Embedding pipeline separated; `add_document_chunks_async` used in ingest worker |
| 2 | `top_k` 5; ChromaDB cosine; BM25 cap 15; filters applied |
| 3 | LLM calls run in `run_in_executor` |
| 4 | Slim RAG prompt when document context present |
| 5 | RAG response cache (Redis, 10 min TTL) |
| 6 | Fallback context for empty retrieval; no empty context to LLM |
| 7 | Chunk size 2000 chars (~500 tokens); overlap 200 chars (~50 tokens) |
| 8 | Latency logging for embed, search, LLM, total; warnings if &gt; 1 s |
| 9 | Verified: per-request isolation, no global mutable RAG state |
| 10 | Validation flow documented above |
