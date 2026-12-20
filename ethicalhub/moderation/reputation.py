"""Reputation: a transparent score derived only from moderation outcomes.

It is recomputed from scratch (not incremented), so reversing a decision (e.g. an upheld
appeal) automatically reverses its effect. Weights are deliberately simple and documented
on the policy page.
"""

from django.conf import settings
from django.utils import timezone

WEIGHTS = {
    "approved_submission": 10,
    "rejected_submission": -5,
    "report_upheld": 3,
    "report_dismissed": -2,
    "vote_agreed": 2,
    "vote_disagreed": -1,
}

TIER_LABELS = {
    "restricted": "Beperkt",
    "low": "Lage reputatie",
    "new": "Nieuw",
    "member": "Lid",
    "trusted": "Vertrouwd",
}


def compute(user) -> int:
    from catalog.models import Report, Tool
    from moderation.models import ReviewVote

    submitted = Tool.objects.filter(submitted_by=user)
    score = submitted.filter(status=Tool.Status.APPROVED).count() * WEIGHTS["approved_submission"]
    score += submitted.filter(status=Tool.Status.REJECTED).count() * WEIGHTS["rejected_submission"]
    reports = Report.objects.filter(reporter=user)
    score += reports.filter(status=Report.Status.RESOLVED).count() * WEIGHTS["report_upheld"]
    score += reports.filter(status=Report.Status.DISMISSED).count() * WEIGHTS["report_dismissed"]
    for rec, status in ReviewVote.objects.filter(reviewer=user).exclude(tool__status=Tool.Status.PENDING).values_list("recommendation", "tool__status"):
        agreed = (rec == "approve") == (status == Tool.Status.APPROVED)
        score += WEIGHTS["vote_agreed"] if agreed else WEIGHTS["vote_disagreed"]
    return score


def recompute(user) -> int:
    from accounts.models import Profile

    if user is None:
        return 0
    score = compute(user)
    Profile.objects.update_or_create(user=user, defaults={"reputation": score})
    return score


def tier_for(profile) -> str:
    if profile.is_restricted:
        return "restricted"
    if profile.reputation <= settings.LOW_REPUTATION_THRESHOLD:
        return "low"
    age_days = (timezone.now() - profile.user.date_joined).days
    if profile.reputation >= settings.TRUSTED_REPUTATION and age_days >= settings.TRUSTED_MIN_ACCOUNT_DAYS:
        return "trusted"
    if age_days < 7 and profile.reputation == 0:
        return "new"
    return "member"


def daily_submission_cap(profile) -> int:
    tier = tier_for(profile)
    if tier == "trusted":
        return settings.TRUSTED_SUBMISSIONS_PER_DAY
    if tier == "low":
        return 1
    return settings.SUBMISSIONS_PER_DAY
