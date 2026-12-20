from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.models import Tool
from learning.models import LearningPath, PathStep
from learning.seed_data import PATHS


class Command(BaseCommand):
    help = "Load the curated starter learning paths (idempotent; run after seed_catalog)."

    @transaction.atomic
    def handle(self, *args, **options):
        tools = {t.slug: t for t in Tool.objects.all()}
        for data in PATHS:
            data = dict(data)
            steps = data.pop("steps")
            path, _ = LearningPath.objects.update_or_create(slug=data.pop("slug"), defaults=data)
            for order, (title, tool_slug, explanation, exercise) in enumerate(steps, start=1):
                # Update in place by position so existing user progress is kept.
                PathStep.objects.update_or_create(path=path, order=order, defaults={
                    "title": title, "tool": tools.get(tool_slug) if tool_slug else None,
                    "explanation": explanation, "exercise": exercise,
                })
            path.steps.filter(order__gt=len(steps)).delete()
        if options["verbosity"]:
            self.stdout.write(self.style.SUCCESS(f"Seeded {len(PATHS)} learning paths."))
