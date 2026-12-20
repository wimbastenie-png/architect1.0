"""Small fixed-window rate limiter backed by Django's cache.

Use a shared cache (Redis) in production; LocMemCache is per-process.
"""

import functools
import logging
import time

from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render

from .utils import request_fingerprint

logger = logging.getLogger("security")


def _identity(request) -> str:
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return f"u{user.pk}"
    return f"ip{request_fingerprint(request)}"


def hit(request, scope: str) -> bool:
    """Register one hit for `scope`. Returns True when the limit is exceeded."""
    limit, window = settings.RATE_LIMITS[scope]
    bucket = int(time.time() // window)
    key = f"rl:{scope}:{_identity(request)}:{bucket}"
    if cache.add(key, 1, timeout=window):
        count = 1
    else:
        try:
            count = cache.incr(key)
        except ValueError:  # Key expired between add() and incr().
            cache.set(key, 1, timeout=window)
            count = 1
    if count > limit:
        logger.warning("rate_limited scope=%s id=%s count=%s", scope, _identity(request), count)
        return True
    return False


def rate_limit(scope: str, methods=("POST",)):
    """View decorator: limit the given HTTP methods per user (or hashed IP)."""

    def decorator(view):
        @functools.wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method in methods and hit(request, scope):
                return render(request, "core/429.html", status=429)
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
