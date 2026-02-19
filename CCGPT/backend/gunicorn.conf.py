"""
Gunicorn configuration for production.
Run from backend directory:
  gunicorn -k uvicorn.workers.UvicornWorker -c gunicorn.conf.py app.main:app
Workers and timeout are configurable via environment variables.
"""

import os

# Application (app is passed on CLI: app.main:app)
bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")
worker_class = "uvicorn.workers.UvicornWorker"

# Workers: configurable by environment (default 4)
workers = int(os.getenv("GUNICORN_WORKERS", "4"))

# Timeouts
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
graceful_timeout = int(os.getenv("GUNICORN_GRACEFUL_TIMEOUT", "30"))
keepalive = 5

# Production: no reload, no debug
reload = False

# Logging: no debug in production
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info").lower()
if loglevel == "debug":
    loglevel = "info"
accesslog = "-"
errorlog = "-"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# Process naming
proc_name = "customercaregpt"

# Graceful shutdown: wait for workers to finish requests
def on_exit(server):
    # Called when gunicorn is shutting down
    pass
