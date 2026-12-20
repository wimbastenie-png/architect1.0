import time

from django.core.management.base import BaseCommand
from django.db.models import F

from catalog.models import Tool
from catalog.sourcecheck import apply_check, classify, fetch_repo_info


class Command(BaseCommand):
    help = ("Check tool source repositories (exists, archived, transferred, replaced) and sync latest releases. "
            "Run daily from cron or a systemd timer. Set GITHUB_TOKEN for a higher GitHub rate limit.")

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100, help="Max tools per run (least recently checked first).")
        parser.add_argument("--tool", help="Check only the tool with this slug.")
        parser.add_argument("--sleep", type=float, default=1.0, help="Seconds between tools (be polite to APIs).")
        parser.add_argument("--dry-run", action="store_true", help="Show what would happen; change nothing.")

    def handle(self, *args, **opts):
        tools = Tool.objects.exclude(status=Tool.Status.REJECTED).exclude(source_url="")
        if opts["tool"]:
            tools = tools.filter(slug=opts["tool"])
        tools = tools.order_by(F("source_checked_at").asc(nulls_first=True), "pk")[: opts["limit"]]
        counts = {}
        for i, tool in enumerate(tools):
            if i and opts["sleep"]:
                time.sleep(opts["sleep"])
            info = fetch_repo_info(tool.source_url)
            status = classify(tool, info)[0] if opts["dry_run"] else apply_check(tool, info)
            counts[status or "?"] = counts.get(status or "?", 0) + 1
            release = f" release={info.release_tag}" if info.release_tag else ""
            self.stdout.write(f"{tool.slug:28} {status or '-':12} {info.full_name or info.error}{release}")
        summary = ", ".join(f"{k}={v}" for k, v in sorted(counts.items())) or "niets te controleren"
        self.stdout.write(self.style.SUCCESS(("[dry-run] " if opts["dry_run"] else "") + summary))
