"""Gunicorn settings for the production API container."""

import os

bind = "0.0.0.0:8000"
worker_class = "uvicorn.workers.UvicornWorker"
workers = int(os.environ.get("API_WORKERS", "2"))
# SSE connections stay open; the worker heartbeat runs independently of requests.
timeout = 60
graceful_timeout = 10
keepalive = 75
accesslog = None
errorlog = "-"
