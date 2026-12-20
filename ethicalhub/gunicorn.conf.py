"""Gunicorn settings. Values can be overridden with environment variables."""

import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
workers = int(os.environ.get("GUNICORN_WORKERS", "3"))
threads = int(os.environ.get("GUNICORN_THREADS", "2"))
timeout = int(os.environ.get("GUNICORN_TIMEOUT", "30"))
graceful_timeout = 20
max_requests = 1000  # Recycle workers regularly (limits impact of leaks).
max_requests_jitter = 100
limit_request_line = 4094
limit_request_fields = 50
errorlog = "-"
# Access logs contain IP addresses: off by default (privacy statement promises minimal logging).
accesslog = "-" if os.environ.get("GUNICORN_ACCESS_LOG", "0") == "1" else None
access_log_format = '%(t)s "%(r)s" %(s)s %(b)s %(M)sms'  # No client IP or user agent when enabled.
forwarded_allow_ips = os.environ.get("GUNICORN_FORWARDED_ALLOW_IPS", "*")
