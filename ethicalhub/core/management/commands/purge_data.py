from django.core.management.base import BaseCommand

from core.retention import RULES, purge


class Command(BaseCommand):
    help = "Verwijder of anonimiseer persoonsgegevens waarvan de bewaartermijn verstreken is (dagelijks inplannen)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Alleen tellen, niets wijzigen.")

    def handle(self, *args, dry_run=False, **options):
        counts = purge(dry_run=dry_run)
        prefix = "[dry-run] " if dry_run else ""
        for rule in RULES:
            self.stdout.write(f"{prefix}{rule.data} (> {rule.days} dagen): {counts.get(rule.key, 0)} {rule.effect}")
        self.stdout.write(self.style.SUCCESS(f"{prefix}Klaar: {sum(counts.values())} rijen."))
