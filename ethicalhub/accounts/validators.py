"""Reject passwords that appear in known data breaches (Have I Been Pwned, k-anonymity).

Only the first 5 hex characters of the password's SHA-1 hash leave the server; the API
returns all suffixes with that prefix (padded) and the comparison happens locally.
If the service is unreachable the check is skipped (fail-open) and logged, so an outage
never blocks signups.
"""

import hashlib
import logging
import urllib.error
import urllib.request

from django.core.exceptions import ValidationError

logger = logging.getLogger("security")

API = "https://api.pwnedpasswords.com/range/"


def fetch_range(prefix: str, timeout: float) -> str:
    req = urllib.request.Request(API + prefix, headers={"User-Agent": "EthicalHub-password-check", "Add-Padding": "true"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(2_000_000).decode("utf-8", "replace")


class PwnedPasswordValidator:
    def __init__(self, timeout: float = 3.0):
        self.timeout = timeout

    def validate(self, password, user=None):
        digest = hashlib.sha1(password.encode("utf-8"), usedforsecurity=False).hexdigest().upper()
        prefix, suffix = digest[:5], digest[5:]
        try:
            body = fetch_range(prefix, self.timeout)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            logger.warning("pwned_check_unavailable error=%s", str(exc)[:100])
            return
        for line in body.splitlines():
            candidate, _, count = line.strip().partition(":")
            if candidate == suffix and count.strip().isdigit() and int(count) > 0:  # Padding lines have count 0.
                raise ValidationError(
                    "Dit wachtwoord komt voor in gelekte wachtwoordlijsten. Kies een ander wachtwoord.",
                    code="password_pwned",
                )

    def get_help_text(self):
        return "Je wachtwoord mag niet voorkomen in bekende datalekken."
