# Step 7 — Controlled Validation After Stabilization

Use this checklist after the performance stabilization changes to confirm the backend is non-blocking and stable.

## 1. Start the backend

**Development (single worker):**
```bash
cd CCGPT/backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Production-like (multiple workers):**
```bash
gunicorn -k uvicorn.workers.UvicornWorker -w 4 app.main:app --bind 0.0.0.0:8000
```

- [ ] Process starts without errors
- [ ] No restart loops (process stays up)
- [ ] Startup completes in a few seconds (no long hangs)

## 2. Hit endpoints manually

Test at least:

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/health` or `/api/v1/health` | GET | Lightweight health |
| `/api/docs` | GET | Swagger UI load |
| `/api/v1/auth/me` (with auth) | GET | Authenticated path |
| `/api/v1/documents` (with auth) | GET | List documents |
| `/api/v1/chat/sessions` (with auth) | GET | Chat list |

- [ ] No freezing (UI or request hangs)
- [ ] No 5+ second delay on normal requests
- [ ] Responses return within a few hundred ms for simple GETs

## 3. Check latency logs

After each request, logs should show:

- `request_finished` with `path`, `method`, `status_code`, `start_time`, `end_time`, `duration_ms`
- If any request takes **>500ms**, a `slow_request` warning with `duration_ms` and `threshold_ms=500`

Use this to spot hidden blocking:

- [ ] Normal endpoints log duration_ms well below 500
- [ ] Any endpoint that consistently logs `slow_request` should be investigated (blocking or heavy work)

## 4. Stability over time

- [ ] **Memory**: Leave the server running; memory does not grow unbounded over 5–10 minutes of light traffic
- [ ] **CPU**: Idle CPU is low; no sustained 100% spikes during normal requests
- [ ] **No server restart loops**: Process does not exit and restart repeatedly

## 5. Before vs after latency (template)

Fill in after testing:

| Endpoint / scenario | Before (ms) | After (ms) | Notes |
|--------------------|-------------|------------|--------|
| GET /health        |             |            |       |
| GET /api/v1/documents |          |            |       |
| POST /api/v1/documents/upload | |        | Should return quickly; processing in background |
| GET /api/v1/chat/sessions |    |            |       |

**Before:** Pre-stabilization (if you have baseline numbers).  
**After:** Post-stabilization; use `duration_ms` from logs or browser dev tools.

---

If any of the checks fail (freezing, 5+ s delays, restart loops, or runaway memory/CPU), treat as a regression and investigate before considering stabilization complete.
