import sys

from django.core.management.base import BaseCommand

from core.health import run_checks


class Command(BaseCommand):
    help = "Controleer database en cache; exitcode 1 bij een probleem (voor Docker HEALTHCHECK en monitoring)."

    def handle(self, *args, **options):
        results = run_checks()
        for name, ok in results.items():
            self.stdout.write(f"{name}: {'ok' if ok else 'FOUT'}")
        if not all(results.values()):
            sys.exit(1)
