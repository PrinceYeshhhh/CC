# Backend Deployment & Runtime

## Concurrency & Workers

**Use async workers.** Running a single process blocks under concurrent load.

### Development

```bash
uvicorn app.main:app --reload
```

### Production

Run with multiple workers so requests are handled concurrently:

```bash
gunicorn -k uvicorn.workers.UvicornWorker -w 4 app.main:app
```

- `-k uvicorn.workers.UvicornWorker`: async ASGI worker (required for FastAPI).
- `-w 4`: number of worker processes. Tune per CPU (e.g. 2–4 × cores). More workers = more concurrency and memory.

**Single-worker bottleneck:** Running with one worker (e.g. `uvicorn app.main:app` with no gunicorn) limits the app to one request at a time for CPU-bound or blocking work and will not scale. Prefer gunicorn + multiple `UvicornWorker` processes in production.

---

## Startup (Lightweight)

Startup is kept minimal so the process becomes ready quickly:

- **No migrations at startup** – run Alembic separately: `alembic upgrade head`.
- **No embedding validation** – embedding/vector services initialize on first use.
- **No analytics computation** – analytics run on demand or in background jobs.
- **No heavy health checks** – only a quick DB/Redis connectivity check; no large-table scans.

Heavy or optional services (backup scheduler, performance monitoring, connection monitor) are started only when not in development/test and do not block readiness.

---

## Database & Indexes

- **Indexes** are applied via Alembic migrations (`alembic upgrade head`). Startup does not create or modify indexes.
- **Embeddings** are stored in ChromaDB (vector store), not in PostgreSQL. There is no pgvector column in the app DB; vector search uses ChromaDB’s own indexing.
