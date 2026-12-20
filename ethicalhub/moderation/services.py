"""Community moderation rules: reviewer votes, appeals and user notifications."""

import logging

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from catalog.models import ModerationAction, Tool

from .models import Appeal, Notification, ReviewVote
from .reputation import recompute

logger = logging.getLogger("security")

A = ModerationAction.Action
# Decisions a submitter can object to.
APPEALABLE_ACTIONS = [A.REJECT, A.HIDE, A.AUTO_HIDE, A.SOURCE_FLAG]


def notify(user, message: str, url: str = "") -> None:
    if user is None:
        return
    if url and not url.startswith("/"):
        raise ValueError("Notifications may only link to internal paths.")
    Notification.objects.create(user=user, message=message[:300], url=url[:300])


# --- Reviewer votes -------------------------------------------------------------------------

@transaction.atomic
def cast_vote(*, tool: Tool, reviewer, recommendation: str, note: str = "") -> ReviewVote:
    if tool.status != Tool.Status.PENDING:
        raise ValidationError("Alleen inzendingen in moderatie kunnen beoordeeld worden.")
    if tool.submitted_by_id == reviewer.pk:
        raise PermissionDenied("Je kunt je eigen inzending niet beoordelen.")
    vote, _ = ReviewVote.objects.update_or_create(
        tool=tool, reviewer=reviewer, defaults={"recommendation": recommendation, "note": note[:500]}
    )
    logger.info("review_vote tool=%s reviewer=%s rec=%s", tool.pk, reviewer.pk, recommendation)
    return vote


def vote_tally(tool: Tool) -> dict:
    votes = list(tool.review_votes.select_related("reviewer"))
    return {
        "approve": sum(v.recommendation == "approve" for v in votes),
        "reject": sum(v.recommendation == "reject" for v in votes),
        "votes": votes,
    }


def after_decision(tool: Tool) -> None:
    """Refresh reputations touched by a final decision on `tool`."""
    recompute(tool.submitted_by)
    for reviewer in {v.reviewer for v in tool.review_votes.select_related("reviewer")}:
        recompute(reviewer)


# --- Appeals --------------------------------------------------------------------------------

def last_appealable_action(tool: Tool):
    return tool.moderation_actions.filter(action__in=APPEALABLE_ACTIONS).order_by("-created_at", "-id").first()


def appeal_block_reason(tool: Tool, user) -> str:
    """Empty string if `user` may appeal the current decision on `tool`, else why not."""
    if tool.submitted_by_id != user.pk:
        return "Alleen de indiener kan bezwaar maken."
    if not (tool.status == Tool.Status.REJECTED or tool.is_hidden):
        return "Deze inzending is niet geweigerd of verborgen."
    if tool.appeals.filter(status=Appeal.Status.OPEN).exists():
        return "Er loopt al een bezwaar."
    action = last_appealable_action(tool)
    if action and tool.appeals.filter(created_at__gte=action.created_at).exists():
        return "Je hebt al bezwaar gemaakt tegen deze beslissing."
    return ""


@transaction.atomic
def create_appeal(*, tool: Tool, user, reason: str) -> Appeal:
    blocked = appeal_block_reason(tool, user)
    if blocked:
        raise ValidationError(blocked)
    action = last_appealable_action(tool)
    decision = action.get_action_display() if action else ("Geweigerd" if tool.status == Tool.Status.REJECTED else "Verborgen")
    if action and action.note:
        decision = f"{decision}: {action.note}"
    appeal = Appeal.objects.create(tool=tool, user=user, reason=reason, decision=decision[:200])
    logger.info("appeal tool=%s user=%s", tool.pk, user.pk)
    return appeal


@transaction.atomic
def decide_appeal(*, appeal: Appeal, moderator, uphold: bool, note: str = "") -> None:
    if appeal.status != Appeal.Status.OPEN:
        raise ValidationError("Dit bezwaar is al behandeld.")
    action = last_appealable_action(appeal.tool)
    # Four-eyes: neither the appellant nor whoever made the contested decision may decide.
    if moderator.pk == appeal.user_id or (action and action.actor_id == moderator.pk):
        raise PermissionDenied("Een andere moderator moet dit bezwaar behandelen.")
    tool = appeal.tool
    if uphold:
        if tool.status == Tool.Status.REJECTED:
            tool.status = Tool.Status.PENDING  # Back into the queue for a fresh review.
        tool.is_hidden, tool.hidden_reason = False, ""
        tool.reviewed_by, tool.reviewed_at = moderator, timezone.now()
        tool.save()
    appeal.status = Appeal.Status.UPHELD if uphold else Appeal.Status.DENIED
    appeal.handled_by, appeal.handled_at, appeal.decision_note = moderator, timezone.now(), note[:500]
    appeal.save()
    ModerationAction.objects.create(tool=tool, actor=moderator, action=A.APPEAL_UPHELD if uphold else A.APPEAL_DENIED, note=note[:500])
    outcome = "gegrond verklaard" if uphold else "ongegrond verklaard"
    notify(appeal.user, f"Je bezwaar over {tool.name} is {outcome}." + (f" Toelichting: {note}" if note else ""), tool.get_absolute_url())
    recompute(appeal.user)
    logger.info("appeal_decided appeal=%s uphold=%s by=%s", appeal.pk, uphold, moderator.pk)
