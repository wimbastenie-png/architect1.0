from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from catalog.models import Category, License, Tag, Tool, ToolVersion
from catalog.seed_data import CATEGORIES, LICENSES, TOOLS


class Command(BaseCommand):
    help = "Load the curated starter catalogue and create the 'Moderatoren' and 'Reviewers' groups (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        for order, (slug, name, desc, sensitive) in enumerate(CATEGORIES):
            Category.objects.update_or_create(slug=slug, defaults={
                "name": name, "description": desc, "order": order * 10, "requires_disclosure_context": sensitive,
            })
        licenses = {}
        for name, spdx, url, oss in LICENSES:
            lic, _ = License.objects.update_or_create(name=name, defaults={"spdx_id": spdx, "url": url, "is_open_source": oss})
            licenses[spdx] = lic

        for data in TOOLS:
            data = dict(data)
            tags = data.pop("tags")
            version = data.pop("version")
            data["category"] = Category.objects.get(slug=data["category"])
            data["license"] = licenses.get(data["license"]) if data["license"] else licenses[""]
            tool, _ = Tool.objects.update_or_create(slug=data["slug"], defaults={
                **data, "status": Tool.Status.APPROVED, "is_curated": True, "is_hidden": False,
            })
            tool.tags.set([Tag.objects.get_or_create(slug=slugify(t), defaults={"name": t})[0] for t in tags])
            if version:
                ToolVersion.objects.filter(tool=tool).update(is_latest=False)
                ToolVersion.objects.update_or_create(tool=tool, version=version, defaults={"is_latest": True})

        group, _ = Group.objects.get_or_create(name="Moderatoren")
        group.permissions.add(Permission.objects.get(codename="moderate_tool", content_type__app_label="catalog"))
        reviewers, _ = Group.objects.get_or_create(name="Reviewers")
        reviewers.permissions.add(Permission.objects.get(codename="review_tool", content_type__app_label="catalog"))
        if options["verbosity"]:
            self.stdout.write(self.style.SUCCESS(f"Seeded {len(CATEGORIES)} categories and {len(TOOLS)} tools."))
        call_command("seed_learning", verbosity=options["verbosity"])
