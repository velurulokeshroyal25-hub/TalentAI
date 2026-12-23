"""Gunicorn production configuration for TalentAI."""

import multiprocessing
import os

bind = os.getenv("GUNICORN_BIND", "127.0.0.1:8000")
workers = int(os.getenv("GUNICORN_WORKERS", str(max(2, multiprocessing.cpu_count() * 2 + 1))))
worker_class = "sync"
threads = 2
timeout = 60
graceful_timeout = 30
keepalive = 5

# Process naming & logging
proc_name = "talentai"
accesslog = os.getenv("GUNICORN_ACCESS_LOG", "-")
errorlog = os.getenv("GUNICORN_ERROR_LOG", "-")
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")

# Recycle workers periodically to avoid memory growth during heavy PDF/DOCX parsing
max_requests = 1000
max_requests_jitter = 100

# Security limits
limit_request_line = 4094
limit_request_fields = 100
limit_request_field_size = 8190
