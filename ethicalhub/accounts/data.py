"""Data-subject rights: export (access/portability) and account deletion (erasure).

Deletion anonymises instead of hard-deleting the user row: submissions, reports, appeals and the
moderation audit trail stay intact (abuse evidence, GDPR art. 17(3)(e)) but are no longer linked
to an identifiable person. Data that only serves the user is removed outright.
"""

import logging

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger("security")

DELETED_PREFIX = "verwijderd-"


def _dt(value):
    return value.isoformat() if value else None


def export_user_data(user) -> dict:
    """Everything stored about `user`, in a machine-readable form. Never includes secrets."""
    from catalog.models import OutboundClick
    from learning.models import StepProgress

    from .models import TwoFactorDevice

    profile = getattr(user, "profile", None)
    device = TwoFactorDevice.objects.filter(user=user).first()
    return {
        "exported_at": _dt(timezone.now()),
        "account": {
            "username": user.username,
            "email": user.email,
            "date_joined": _dt(user.date_joined),
            "last_login": _dt(user.last_login),
            "is_staff": user.is_staff,
            "groups": sorted(user.groups.values_list("name", flat=True)),
        },
        "profile": profile and {
            "terms_version": profile.terms_version,
            "terms_accepted_at": _dt(profile.terms_accepted_at),
            "reputation": profile.reputation,
            "is_restricted": profile.is_restricted,
        },
        "terms_acceptances": [
            {"version": t.version, "accepted_at": _dt(t.accepted_at), "ip_hash": t.ip_hash,
             "confirmed_authorization": t.confirmed_authorization}
            for t in user.terms_acceptances.all()
        ],
        "two_factor": {
            "enabled": bool(device and device.confirmed),
            "confirmed_at": _dt(device.confirmed_at) if device else None,
            "unused_recovery_codes": user.recovery_codes.filter(used_at__isnull=True).count(),
        },
        "submitted_tools": [
            {"name": t.name, "slug": t.slug, "status": t.status, "is_hidden": t.is_hidden, "created_at": _dt(t.created_at)}
            for t in user.submitted_tools.all()
        ],
        "ratings": [
            {"tool": r.tool.slug, "score": r.score, "comment": r.comment, "updated_at": _dt(r.updated_at)}
            for r in user.ratings.select_related("tool")
        ],
        "reports": [
            {"tool": r.tool.slug, "reason": r.reason, "details": r.details, "status": r.status,
             "created_at": _dt(r.created_at), "resolution_note": r.resolution_note}
            for r in user.reports.select_related("tool")
        ],
        "appeals": [
            {"tool": a.tool.slug, "decision": a.decision, "reason": a.reason, "status": a.status,
             "created_at": _dt(a.created_at), "decision_note": a.decision_note}
            for a in user.appeals.select_related("tool")
        ],
        "review_votes": [
            {"tool": v.tool.slug, "recommendation": v.recommendation, "note": v.note, "updated_at": _dt(v.updated_at)}
            for v in user.review_votes.select_related("tool")
        ],
        "notifications": [
            {"message": n.message, "url": n.url, "created_at": _dt(n.created_at), "read_at": _dt(n.read_at)}
            for n in user.notifications.all()
        ],
        "learning_progress": [
            {"path": p.step.path.slug, "step": p.step.order, "completed_at": _dt(p.completed_at)}
            for p in StepProgress.objects.filter(user=user).select_related("step__path")
        ],
        "outbound_clicks": [
            {"tool": c.tool.slug, "kind": c.kind, "created_at": _dt(c.created_at)}
            for c in OutboundClick.objects.filter(user=user).select_related("tool")
        ],
    }


@transaction.atomic
def anonymize_user(user) -> None:
    """Erase identifying data and personal-only records; keep moderation evidence unlinked."""
    from catalog.models import OutboundClick
    from learning.models import StepProgress
    from moderation.models import Notification

    from .models import RecoveryCode, TwoFactorDevice

    pk = user.pk
    TwoFactorDevice.objects.filter(user=user).delete()
    RecoveryCode.objects.filter(user=user).delete()
    Notification.objects.filter(user=user).delete()
    StepProgress.objects.filter(user=user).delete()
    user.ratings.all().delete()
    OutboundClick.objects.filter(user=user).update(user=None)

    User = get_user_model()
    User.objects.filter(pk=pk).update(
        username=f"{DELETED_PREFIX}{pk}", email="", first_name="", last_name="",
        is_active=False, is_staff=False, is_superuser=False,
    )
    user.refresh_from_db()
    user.set_unusable_password()
    user.save(update_fields=["password"])
    user.groups.clear()
    user.user_permissions.clear()
    logger.info("account_deleted user=%s", pk)


def is_deleted(user) -> bool:
    return user.username.startswith(DELETED_PREFIX) and not user.is_active
