"""Business rules for submissions, reports and moderation (kept out of views for testability)."""

import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from .models import ModerationAction, Report, Tag, Tool
from .screening import flag_reasons

logger = logging.getLogger("security")


def unique_slug(name: str) -> str:
    base = slugify(name)[:100] or "tool"
    slug, n = base, 2
    while Tool.objects.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    return slug


@transaction.atomic
def create_submission(*, user, data: dict, tag_names: list[str]) -> Tool:
    tool = Tool(
        name=data["name"],
        slug=unique_slug(data["name"]),
        category=data["category"],
        license=data.get("license"),
        summary=data["summary"],
        purpose=data["purpose"],
        legal_notes=data["legal_notes"],
        install_instructions=data["install_instructions"],
        practice_environment=data["practice_environment"],
        disclosure_context=data.get("disclosure_context", ""),
        homepage_url=data.get("homepage_url", ""),
        source_url=data["source_url"],
        docs_url=data.get("docs_url", ""),
        platforms=data.get("platforms", ""),
        level=data["level"],
        status=Tool.Status.PENDING,  # Community submissions are never published directly.
        submitted_by=user,
        is_curated=False,
    )
    tool.flag_reasons = "\n".join(flag_reasons(data))
    tool.save()
    for name in tag_names:
        tag, _ = Tag.objects.get_or_create(slug=slugify(name), defaults={"name": name})
        tool.tags.add(tag)
    ModerationAction.objects.create(tool=tool, actor=user, action=ModerationAction.Action.SUBMITTED,
                                    note=("Automatische signalen: " + tool.flag_reasons.replace("\n", "; "))[:500] if tool.flag_reasons else "")
    logger.info("submission tool=%s user=%s flagged=%s", tool.pk, user.pk, bool(tool.flag_reasons))
    return tool


@transaction.atomic
def create_report(*, tool: Tool, reporter, reason: str, details: str) -> Report:
    report = Report.objects.create(tool=tool, reporter=reporter, reason=reason, details=details)
    # Only established, unrestricted accounts without low reputation count:
    # throwaway or abusive accounts cannot hide a tool on their own.
    min_joined = timezone.now() - timezone.timedelta(hours=settings.REPORT_MIN_ACCOUNT_AGE_HOURS)
    severe_reporters = (
        Report.objects.filter(tool=tool, status=Report.Status.OPEN, reason__in=Report.SEVERE_REASONS,
                              reporter__date_joined__lte=min_joined, reporter__profile__is_restricted=False,
                              reporter__profile__reputation__gt=settings.LOW_REPUTATION_THRESHOLD)
        .values("reporter").distinct().count()
    )
    if severe_reporters >= settings.REPORT_AUTO_HIDE_THRESHOLD and not tool.is_hidden:
        if tool.is_curated:
            # Curated, well-known tools are not auto-hidden (protects against brigading);
            # the case is escalated to moderators instead.
            if not tool.moderation_actions.filter(action=ModerationAction.Action.ESCALATE, created_at__gte=timezone.now() - timezone.timedelta(days=1)).exists():
                ModerationAction.objects.create(tool=tool, report=report, action=ModerationAction.Action.ESCALATE,
                                                note=f"{severe_reporters} ernstige meldingen")
        else:
            tool.is_hidden = True
            tool.hidden_reason = "Tijdelijk verborgen na meerdere meldingen, in afwachting van moderatie."
            tool.save(update_fields=["is_hidden", "hidden_reason", "updated_at"])
            ModerationAction.objects.create(tool=tool, report=report, action=ModerationAction.Action.AUTO_HIDE,
                                            note=f"{severe_reporters} ernstige meldingen")
            logger.warning("auto_hide tool=%s reports=%s", tool.pk, severe_reporters)
    return report


@transaction.atomic
def moderate_tool(*, tool: Tool, moderator, action: str, note: str = "") -> None:
    A = ModerationAction.Action
    if action == A.APPROVE:
        tool.status, tool.is_hidden, tool.hidden_reason = Tool.Status.APPROVED, False, ""
    elif action == A.REJECT:
        tool.status = Tool.Status.REJECTED
    elif action == A.HIDE:
        tool.is_hidden, tool.hidden_reason = True, (note or "Verborgen door moderatie")[:200]
    elif action == A.RESTORE:
        tool.is_hidden, tool.hidden_reason = False, ""
    else:
        raise ValueError(f"Unknown action {action!r}")
    tool.reviewed_by, tool.reviewed_at = moderator, timezone.now()
    tool.save()
    ModerationAction.objects.create(tool=tool, actor=moderator, action=action, note=note[:500])
    logger.info("moderation tool=%s action=%s by=%s", tool.pk, action, moderator.pk)
    _notify_submitter(tool, action, note, moderator)
    if action in (A.APPROVE, A.REJECT):
        from moderation.services import after_decision

        after_decision(tool)


SUBMITTER_MESSAGES = {
    "approve": "Je inzending {name} is goedgekeurd en staat nu in de catalogus.",
    "reject": "Je inzending {name} is geweigerd.",
    "hide": "Je tool {name} is verborgen door de moderatie.",
    "restore": "Je tool {name} is weer zichtbaar.",
}


def _notify_submitter(tool: Tool, action: str, note: str, moderator) -> None:
    from moderation.services import notify

    if tool.submitted_by_id is None or tool.submitted_by_id == moderator.pk or action not in SUBMITTER_MESSAGES:
        return
    message = SUBMITTER_MESSAGES[action].format(name=tool.name)
    if note and action in ("reject", "hide"):
        message += f" Reden: {note}"
    if action in ("reject", "hide"):
        message += " Je kunt bezwaar maken via je account."
    notify(tool.submitted_by, message, tool.get_absolute_url())


@transaction.atomic
def handle_report(*, report: Report, moderator, resolve: bool, note: str = "") -> None:
    report.status = Report.Status.RESOLVED if resolve else Report.Status.DISMISSED
    report.handled_by, report.handled_at, report.resolution_note = moderator, timezone.now(), note[:500]
    report.save()
    action = ModerationAction.Action.RESOLVE_REPORT if resolve else ModerationAction.Action.DISMISS_REPORT
    ModerationAction.objects.create(tool=report.tool, report=report, actor=moderator, action=action, note=note[:500])
    from moderation.reputation import recompute
    from moderation.services import notify

    outcome = "is behandeld en er is actie ondernomen" if resolve else "is bekeken; er was geen actie nodig"
    notify(report.reporter, f"Je melding over {report.tool.name} {outcome}.", "/account/")
    recompute(report.reporter)
