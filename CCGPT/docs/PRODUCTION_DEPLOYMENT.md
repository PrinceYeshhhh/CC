# Production Deployment — CustomerCareGPT SaaS

This document is the **final deliverable** for production hardening: deployment command, security checklist, required environment variables, and confirmations.

---

## 1. Production deployment command

### Backend (recommended: Gunicorn + Uvicorn workers)

From the **backend** directory:

```bash
export ENVIRONMENT=production
# Set all required env vars (see Section 3) then:
gunicorn -k uvicorn.workers.UvicornWorker -c gunicorn.conf.py app.main:app
```

With Docker (from repository root):

```bash
docker build -f backend/Dockerfile --target production -t customercaregpt-backend ./backend
docker run --rm -p 8000:8000 \
  -e ENVIRONMENT=production \
  -e DATABASE_URL="postgresql://..." \
  -e REDIS_URL="redis://..." \
  -e SECRET_KEY="..." \
  -e JWT_SECRET="..." \
  -e GEMINI_API_KEY="..." \
  -e PUBLIC_BASE_URL="https://your-domain.com" \
  -e API_BASE_URL="https://api.your-domain.com" \
  -e CORS_ORIGINS="https://your-domain.com,https://app.your-domain.com" \
  -e ALLOWED_HOSTS="your-domain.com,api.your-domain.com" \
  customercaregpt-backend
```

### Frontend (build + serve via nginx or CDN)

```bash
cd frontend
export VITE_API_URL=https://api.your-domain.com
npm ci && npm run build
# Serve the contents of dist/ via nginx, Vercel, or similar.
```

Docker frontend:

```bash
docker build -f frontend/Dockerfile --build-arg VITE_API_URL=https://api.your-domain.com --target production -t customercaregpt-frontend ./frontend
docker run --rm -p 80:80 customercaregpt-frontend
```

---

## 2. Security checklist summary

| Item | Status |
|------|--------|
| **CORS** | No wildcard in production; `CORS_ORIGINS` must be explicit; app fails to start if `*` is set in prod. |
| **JWT** | Expiration enforced (`verify_exp`); access token TTL configurable via `ACCESS_TOKEN_EXPIRE_MINUTES`. |
| **Passwords** | Bcrypt via passlib; no plaintext; password history/reuse checks in place. |
| **Admin / internal** | `/debug/*` router not mounted in production; if mounted elsewhere, debug routes return 404 in prod. Backup/admin endpoints require `current_user.is_admin`. |
| **File upload** | Size limits by plan; allowlist of MIME types; dangerous extensions blocked (e.g. .exe, .py, .sh); content-type vs magic validation; no arbitrary file execution. |
| **Secrets** | No hardcoded secrets; Gemini, DB, Redis, JWT, Stripe from environment; placeholders rejected in prod. |
| **Rate limiting** | Active (auth, chat, upload, API tiers); configurable via env; 429 + Retry-After. |
| **Structured logging** | JSON in production; request_id/correlation_id; sensitive fields redacted; no DEBUG logs in prod. |
| **Error responses** | No stack traces or internal details in production; generic message + error_id. |

---

## 3. Environment variables required (production)

**Required (app will not start in production without these):**

- `ENVIRONMENT=production`
- `DATABASE_URL` — PostgreSQL connection string
- `REDIS_URL` — Redis connection string
- `SECRET_KEY` — App secret (long, random)
- `JWT_SECRET` — JWT signing secret (long, random)
- `GEMINI_API_KEY` — Google Gemini API key
- `PUBLIC_BASE_URL` — Public base URL (e.g. https://your-domain.com)
- `API_BASE_URL` — Backend API URL (e.g. https://api.your-domain.com)
- `CORS_ORIGINS` — Comma-separated list of allowed origins (no `*`)
- `ALLOWED_HOSTS` — Comma-separated list of allowed hosts

**Optional but recommended:**

- `GUNICORN_WORKERS` — Number of workers (default 4)
- `GUNICORN_TIMEOUT` — Worker timeout in seconds (default 120)
- `GEMINI_REQUEST_TIMEOUT` — Timeout for Gemini calls (default 60)
- `RATE_LIMIT_CHAT_PER_MIN` — Chat/RAG limit (default 30)
- `RATE_LIMIT_UPLOAD_PER_HOUR` — Uploads per user/hour (default 20)
- `RATE_LIMIT_LOGIN_ATTEMPTS` — Login attempts per minute (default 10)
- `SENTRY_DSN` — For error tracking
- `LOG_LEVEL=INFO` — Do not set DEBUG in production

**Frontend (build-time):**

- `VITE_API_URL` — Backend API base URL (e.g. https://api.your-domain.com)

---

## 4. Confirmations

- **Secrets removed from code**  
  Yes. All API keys, DB credentials, and JWT/Stripe secrets are read from the environment. No production secrets are committed; placeholders are rejected at startup in production.

- **Health endpoint works**  
  Yes. `GET /health` runs a lightweight DB check and returns JSON `{"status":"ok","database":"connected"}` with 200, or 503 when unhealthy. No heavy checks; suitable for load balancers and liveness probes.

- **Rate limiting active**  
  Yes. Middleware applies per-identifier limits for auth, chat/RAG, upload, and general API. Responses include `X-RateLimit-*` headers; 429 with `Retry-After` when exceeded.

- **Structured logging implemented**  
  Yes. Production logs are JSON; request_id and correlation_id are set per request and included in logs; sensitive data (e.g. password, email in login logs) is redacted; DEBUG logs are disabled in production.

- **Production simulation**  
  Run: `python backend/scripts/production_simulation.py --base-url http://localhost:8000` against a running backend (with `ENVIRONMENT=production` and required env vars). It checks: health, root, rate-limit headers, register, login, profile, RAG rate-limit, and that `/debug/*` is 404. Pass = no crashes, stable behavior.

---

## 5. Post-deploy checks

1. **Health:** `curl -s https://api.your-domain.com/health` → 200 and `"status":"ok"` when DB is up.
2. **No debug:** `curl -s -o /dev/null -w "%{http_code}" https://api.your-domain.com/debug/errors` → 404 in production.
3. **Rate limit:** Send multiple auth requests; confirm 429 and `X-RateLimit-*` / `Retry-After`.
4. **Logs:** Confirm JSON lines and presence of `request_id` / `correlation_id` in log output.

---

*Stability over cleverness. Clarity over complexity. Safety over speed.*
