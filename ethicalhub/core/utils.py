import hashlib
import hmac

from django.conf import settings


def client_ip(request) -> str:
    """Return the client IP, honouring X-Forwarded-For only for trusted proxies."""
    proxies = settings.TRUSTED_PROXY_COUNT
    if proxies > 0:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if len(parts) >= proxies:
            return parts[-proxies]
    return request.META.get("REMOTE_ADDR", "0.0.0.0")


def hash_ip(ip: str) -> str:
    """Keyed hash of an IP address: lets us correlate abuse without storing raw IPs."""
    return hmac.new(settings.IP_HASH_SALT.encode(), ip.encode(), hashlib.sha256).hexdigest()[:32]


def request_fingerprint(request) -> str:
    return hash_ip(client_ip(request))
