"""Validation and automatic screening of community submissions."""

import ipaddress
import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError

from core.policy import ALLOWED_SOURCE_HOSTS, BLOCKED_HOSTS, BLOCKED_URL_EXTENSIONS, FLAG_TERMS


def _host_matches(host: str, candidates) -> bool:
    return any(host == c or host.endswith("." + c) for c in candidates)


def validate_public_url(url: str, *, require_code_host: bool = False) -> str:
    """Reject URLs that are not plain HTTPS links to a public, non-binary resource."""
    if not url:
        return url
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValidationError("Alleen https-links zijn toegestaan.")
    if parts.username or parts.password or parts.port not in (None, 443):
        raise ValidationError("Links met inloggegevens of afwijkende poorten zijn niet toegestaan.")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host or "." not in host:
        raise ValidationError("Ongeldige host.")
    try:
        ipaddress.ip_address(host)
        raise ValidationError("Gebruik een domeinnaam, geen IP-adres.")
    except ValueError:
        pass
    if host.endswith((".onion", ".local", ".internal", ".localhost")):
        raise ValidationError("Dit domein is niet toegestaan.")
    if _host_matches(host, BLOCKED_HOSTS):
        raise ValidationError("Links naar paste-sites, anonieme filehosts of URL-verkorters zijn niet toegestaan.")
    if parts.path.lower().endswith(BLOCKED_URL_EXTENSIONS):
        raise ValidationError(
            "Link naar de projectpagina of repository, niet rechtstreeks naar een bestand of binary."
        )
    if require_code_host and not _host_matches(host, ALLOWED_SOURCE_HOSTS):
        allowed = ", ".join(sorted(ALLOWED_SOURCE_HOSTS))
        raise ValidationError(f"De broncode moet op een erkende codehost staan ({allowed}).")
    return url


def flag_reasons(text_fields: dict) -> list[str]:
    """Return human-readable signals that push a submission to priority review."""
    haystack = " ".join(str(v) for v in text_fields.values() if v).lower()
    reasons = []
    for term in FLAG_TERMS:
        if re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", haystack):
            reasons.append(f"trefwoord: {term}")
    if re.search(r"cve-\d{4}-\d{4,}", haystack) and "patch" not in haystack and "disclos" not in haystack:
        reasons.append("CVE vermeld zonder patch- of disclosurecontext")
    return reasons
