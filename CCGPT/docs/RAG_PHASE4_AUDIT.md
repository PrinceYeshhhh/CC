# Phase 4: RAG Pipeline Audit — Steps 1 & 2

## Step 1: Embedding Pipeline Separation

### ✅ CORRECT: Embedding generation happens ONLY during

| Trigger | Where | Flow |
|---------|-------|------|
| **File upload** | `ingest_worker.process_document` | DocumentService.upload_document → enqueue job → ingest_worker → VectorService.add_document_chunks_async → embeddings_service.embed_chunks. Runs in **background**, not in request. |
| **Background processing** | Same as above | RQ/worker processes document; embeddings generated in worker. |

### ✅ CORRECT: Query flow (no document embedding at query time)

- **Main RAG** (`/api/v1/rag/query`): RAGService → VectorService.search_similar_chunks_async → _perform_vector_search → **embeddings_service.generate_single_embedding(query)** only for the question → ChromaDB query → top-k → LLM.
- **Chat**: ChatService → VectorService.search_similar_chunks_async → same flow.
- Query flow is: **User question → Generate question embedding → Vector search → Top-k context → LLM → Response**. ✅

### ✅ No embedding generation during

- Dashboard load
- API initialization (embeddings load on first use via singleton)

### ✅ Fixed: Ingest worker method name

- `ingest_worker` now calls `add_document_chunks_async` (was incorrectly `add_document_chunks`). Embeddings are generated only during background processing.

---

## Step 2: Vector Search Optimization

### Vector store: ChromaDB (not pgvector)

- **ChromaDB** uses HNSW; no pgvector in this app. `production_vector_service` sets `metadata={"hnsw:space": "cosine"}` ✅.
- **VectorService** (main RAG): Uses default ChromaDB collection; ChromaDB default distance is L2. For cosine, collection metadata should include `hnsw:space: cosine` or equivalent.

### Filters

| Filter | VectorService | ProductionVectorService |
|--------|---------------|-------------------------|
| workspace_id | ✅ `where={"workspace_id": workspace_id}` | ✅ `where_clause = {"workspace_id": workspace_id}` |
| document_id / file_id | ✅ `where_clause["document_id"] = {"$in": document_ids}` | ✅ Via filter_by_metadata |

### top_k / LIMIT

| Component | Current | Target (3–5) |
|-----------|---------|--------------|
| RAGService (rag_query) | top_k=6 | 5 |
| SearchConfig default | 10 | 5 |
| production_rag | 10 | 5 |
| BM25 candidate fetch | max(50, top_k) | Cap at 10 for BM25 corpus |

### Fixes applied

1. Default top_k = 5 in RAGConfig, SearchConfig, production_rag.
2. RAG query top_k = 5 (was 6).
3. BM25 candidate fetch capped at `min(15, max(5, config.top_k * 2))` instead of 50.
4. ChromaDB collection in VectorService: `hnsw:space: cosine` added to metadata.
5. vector_search API: top_k max capped at 10 (was 50).

---

## Step 3: Async LLM Calls

### Issue
- Gemini uses `google.generativeai` (genai) SDK. `model.generate_content(prompt)` is **synchronous** and blocks the event loop.
- RAGService, ChatService, production_rag_service all call this during async request handling, blocking other requests.

### Fix applied
- `generate_response_async` now runs `model.generate_content(prompt)` inside `asyncio.run_in_executor(None, ...)` so it does not block the event loop.
- RAGService, production_rag_service, enhanced_rag_service switched from `generate_response` to `generate_response_async`.

---

## Step 4: Reduce Token Waste

### Issue
- Gemini `_build_prompt` included ~800+ tokens per request: persona_block, tone_block, fallback_block, language_instruction, 4 few-shot examples.
- Redundant for RAG when document context is present.

### Fix applied
- Added `_build_rag_slim_prompt`: minimal system instruction + retrieved chunks + user question.
- When `source_type == "document"` and context is present, use slim prompt instead of full prompt.
- Saves ~600+ tokens per RAG request.

---

## Step 5: Cache Repeated Queries

### Implementation
- Added `app/services/rag_response_cache.py`: lightweight cache for identical/frequently asked questions.
- Cache key: `rag_response:{workspace_id}:{sha256(normalized_question)[:16]}`.
- Normalization: strip, lower, collapse whitespace.
- TTL: 10 minutes (within 5–30 min target).
- Uses Redis (aioredis) when available; no-op if Redis unavailable.

### Integration
- `rag_query` endpoint: check cache before processing; store response after processing.

---

## Step 6: Protect Against Empty Retrieval

### Issue
- When vector search returns 0 results, sending empty context to the LLM can cause hallucination.

### Current behavior
- **rag_service process_query**: Uses `support_context_service.get_generic_customer_service_context()` when no docs — good.
- **production_rag_service**: Returns `_create_no_results_response` immediately — no LLM call.
- **chat**: Uses generic fallback context — good.
- **rag_service process_query_stream**: Was sending empty context to LLM when no results.

### Fix applied
- `process_query_stream` now uses `support_context_service` fallback when `similar_chunks` is empty (same as `process_query`).
- Gemini `_build_prompt`: Uses slim RAG only when context is non-empty (`context and context.strip()`).

---

## Step 7: Optimize Chunking Strategy

### Target
- Chunk size: 300–800 tokens
- Overlap: 50–100 tokens

### Changes
- **RAGConfig / production_rag**: chunk_size 1000 → 2000 chars (~500 tokens), chunk_overlap 200 (~50 tokens).
- **ProductionFileProcessor**: Defaults 2000 / 200.
- **document_service**: TextChunker chunk_size 500 → 2000.
- **chunker / file_processing**: Default chunk_size 500 → 2000.
- **semantic_chunking_service**: Defaults 2000 / 200.
- **config**: MAX_CHUNK_TOKENS 512 → 600, CHUNK_OVERLAP_TOKENS 50 → 75.

---

## Step 8: Latency Logging

### Added
- **rag_service.process_query**: Timers for search_time_ms, llm_time_ms, total; `logger.info("RAG latency", ...)`; `logger.warning` if any step > 1 s.
- **vector_service._perform_vector_search**: Timers for embed_ms, query_ms; `logger.warning` if embedding or query > 1 s; `logger.debug` for timing.

---

## Step 9: Concurrent Query Safety

### Verified
- Each `rag_query` request creates new `RAGService(db)` → new `VectorService()`, `GeminiService()`.
- No global mutable per-request state in RAG pipeline.
- Caches (Redis) keyed by workspace+query; stateless.
- DB session per request via FastAPI `Depends(get_db)`.
