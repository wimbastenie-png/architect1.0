import hashlib

from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.db.models import Q

from catalog.models import Report, Tool
from moderation.models import Appeal, DigestLog


def moderators():
    perm = Q(groups__permissions__codename="moderate_tool") | Q(user_permissions__codename="moderate_tool") | Q(is_superuser=True)
    return User.objects.filter(perm, is_active=True).exclude(email="").distinct()


def open_items() -> dict:
    return {
        "Inzendingen in de wachtrij": Tool.objects.filter(status=Tool.Status.PENDING).count(),
        "  waarvan met automatische signalen": Tool.objects.filter(status=Tool.Status.PENDING).exclude(flag_reasons="").count(),
        "Open ernstige meldingen": Report.objects.filter(status=Report.Status.OPEN, reason__in=Report.SEVERE_REASONS).count(),
        "Andere open meldingen": Report.objects.filter(status=Report.Status.OPEN).exclude(reason__in=Report.SEVERE_REASONS).count(),
        "Automatisch verborgen tools": Tool.objects.filter(status=Tool.Status.APPROVED, is_hidden=True).count(),
        "Broncontrole: herbeoordeling nodig": Tool.objects.filter(source_review_needed=True).exclude(status=Tool.Status.REJECTED).count(),
        "Open bezwaren": Appeal.objects.filter(status=Appeal.Status.OPEN).count(),
    }


class Command(BaseCommand):
    help = ("E-mail moderators a summary of open work. Skips sending when nothing is open or nothing changed "
            "since the last digest. Schedule e.g. every 4 hours.")

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Print the digest; send nothing.")
        parser.add_argument("--force", action="store_true", help="Send even if unchanged since the last digest.")

    def handle(self, *args, **opts):
        items = open_items()
        if not any(items.values()):
            self.stdout.write("Niets open: geen digest verstuurd.")
            return
        signature = hashlib.sha256(repr(sorted(items.items())).encode()).hexdigest()
        last = DigestLog.objects.first()
        if last and last.signature == signature and not opts["force"] and not opts["dry_run"]:
            self.stdout.write("Ongewijzigd sinds de vorige digest: niets verstuurd.")
            return
        lines = [f"{label}: {count}" for label, count in items.items() if count]
        body = ("Open moderatiewerk op EthicalHub:\n\n" + "\n".join(lines)
                + f"\n\nWachtrij: {settings.SITE_URL}/moderatie/\n")
        recipients = list(moderators().values_list("email", flat=True))
        if opts["dry_run"]:
            self.stdout.write(body + f"\n[dry-run] {len(recipients)} ontvanger(s)")
            return
        if not recipients:
            self.stdout.write(self.style.WARNING("Geen moderatoren met een e-mailadres."))
            return
        # One mail per moderator, so addresses are not disclosed to each other.
        for address in recipients:
            send_mail("EthicalHub: open moderatiewerk", body, settings.DEFAULT_FROM_EMAIL, [address])
        DigestLog.objects.create(signature=signature, recipients=len(recipients))
        self.stdout.write(self.style.SUCCESS(f"Digest verstuurd naar {len(recipients)} moderator(en)."))
