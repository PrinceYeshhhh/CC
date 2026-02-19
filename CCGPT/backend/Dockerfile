# Multi-stage Dockerfile for CustomerCareGPT Backend
# Build: docker build --target production -t backend .
# Run: docker run -e DATABASE_URL=... -e SECRET_KEY=... -p 8000:8000 backend

FROM python:3.11-slim as base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Production stage: minimal image, no dev dependencies
FROM base as production

# Install runtime + production server only (no pytest, etc.)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn[uvicorn]

COPY app ./app
COPY gunicorn.conf.py ./
RUN mkdir -p /app/uploads && useradd --create-home --shell /bin/bash app && chown -R app:app /app
USER app

EXPOSE 8000

# Healthcheck: lightweight /health (DB check)
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f -s http://localhost:8000/health || exit 1

# Environment variables injected at runtime (no secrets in image)
ENV GUNICORN_WORKERS=4 \
    GUNICORN_TIMEOUT=120
CMD ["sh", "-c", "gunicorn -k uvicorn.workers.UvicornWorker -c gunicorn.conf.py app.main:app"]

# Development stage (build with --target development)
FROM base as development
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt pytest pytest-asyncio httpx
COPY . .
RUN useradd --create-home --shell /bin/bash app 2>/dev/null || true && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]