"""Retention rules for personal data (storage limitation, GDPR art. 5(1)(e)).

Single source of truth: `purge()` enforces the rules and the privacy statement renders them,
so the published retention periods cannot drift from what the code actually does.
"""

from dataclasses import dataclass
from datetime import timedelta
from importlib import import_module

from django.conf import settings
from django.db import transaction
from django.utils import timezone


@dataclass(frozen=True)
class Rule:
    key: str
    data: str  # What is affected (Dutch, shown in the privacy statement).
    effect: str  # What happens after the period.

    @property
    def days(self) -> int:
        return settings.RETENTION_DAYS[self.key]


RULES = [
    Rule("outbound_clicks", "Kliklog naar externe bronnen (IP-hash, browser, account)", "verwijderd"),
    Rule("terms_ip_hash", "IP-hash bij je akkoordverklaring", "gewist; datum en versie van het akkoord blijven bewaard"),
    Rule("read_notifications", "Gelezen berichten", "verwijderd"),
    Rule("unread_notifications", "Ongelezen berichten", "verwijderd"),
    Rule("used_recovery_codes", "Gebruikte 2FA-herstelcodes (hash)", "verwijderd"),
    Rule("unconfirmed_2fa", "Niet-afgeronde 2FA-instelling", "verwijderd"),
    Rule("digest_logs", "Log van moderatorendigests (geen persoonsgegevens)", "verwijderd"),
]


def _cutoff(now, key):
    return now - timedelta(days=settings.RETENTION_DAYS[key])


def _querysets(now):
    """(key, queryset, action) per rule. Imports are local to keep core free of app imports at load."""
    from accounts.models import RecoveryCode, TermsAcceptance, TwoFactorDevice
    from catalog.models import OutboundClick
    from moderation.models import DigestLog, Notification

    return [
        ("outbound_clicks", OutboundClick.objects.filter(created_at__lt=_cutoff(now, "outbound_clicks")), "delete"),
        (
            "terms_ip_hash",
            TermsAcceptance.objects.filter(accepted_at__lt=_cutoff(now, "terms_ip_hash")).exclude(ip_hash=""),
            "clear_ip",
        ),
        (
            "read_notifications",
            Notification.objects.filter(read_at__isnull=False, created_at__lt=_cutoff(now, "read_notifications")),
            "delete",
        ),
        (
            "unread_notifications",
            Notification.objects.filter(read_at__isnull=True, created_at__lt=_cutoff(now, "unread_notifications")),
            "delete",
        ),
        (
            "used_recovery_codes",
            RecoveryCode.objects.filter(used_at__lt=_cutoff(now, "used_recovery_codes")),
            "delete",
        ),
        (
            "unconfirmed_2fa",
            TwoFactorDevice.objects.filter(confirmed=False, created_at__lt=_cutoff(now, "unconfirmed_2fa")),
            "delete",
        ),
        ("digest_logs", DigestLog.objects.filter(sent_at__lt=_cutoff(now, "digest_logs")), "delete"),
    ]


def purge(now=None, dry_run: bool = False) -> dict[str, int]:
    """Apply every retention rule. Returns the number of affected rows per rule."""
    now = now or timezone.now()
    counts = {}
    with transaction.atomic():
        for key, qs, action in _querysets(now):
            if dry_run:
                counts[key] = qs.count()
            elif action == "clear_ip":
                counts[key] = qs.update(ip_hash="")
            else:
                # Count rows of the model itself, not cascaded related rows.
                counts[key] = qs.delete()[1].get(qs.model._meta.label, 0)
    if not dry_run:
        # Expired sessions (contain the 'terms_ack' flag and login state).
        import_module(settings.SESSION_ENGINE).SessionStore.clear_expired()
    return counts
