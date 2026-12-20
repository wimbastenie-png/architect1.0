"""Liveness/readiness check for load balancers, uptime monitors and the container HEALTHCHECK."""

import logging
import uuid

from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger("security")


def run_checks() -> dict[str, bool]:
    """True per dependency that works. Never raises; details go to the log, not the response."""
    results = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            results["database"] = cursor.fetchone() == (1,)
    except Exception:  # noqa: BLE001 - any failure means unhealthy
        logger.exception("healthcheck database failed")
        results["database"] = False
    try:
        key, token = "healthcheck", uuid.uuid4().hex
        cache.set(key, token, timeout=10)
        results["cache"] = cache.get(key) == token
    except Exception:  # noqa: BLE001
        logger.exception("healthcheck cache failed")
        results["cache"] = False
    return results


@never_cache
@require_GET
def healthz(request):
    results = run_checks()
    ok = all(results.values())
    return JsonResponse({"status": "ok" if ok else "error", **results}, status=200 if ok else 503)
