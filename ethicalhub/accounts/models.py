from django.conf import settings
from django.db import models
from django.utils import timezone


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    terms_version = models.CharField(max_length=32, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    # Moderators can restrict a user without deleting the account (keeps the audit trail).
    is_restricted = models.BooleanField(default=False, help_text="Mag niets meer inzenden, melden of beoordelen.")
    # Derived from moderation outcomes (see moderation/reputation.py); never edited by hand.
    reputation = models.IntegerField(default=0)

    def has_current_terms(self) -> bool:
        return self.terms_version == settings.TERMS_VERSION

    def account_age_hours(self) -> float:
        return (timezone.now() - self.user.date_joined).total_seconds() / 3600

    @property
    def tier(self) -> str:
        from moderation.reputation import tier_for

        return tier_for(self)

    def __str__(self):
        return f"Profiel van {self.user}"


class TermsAcceptance(models.Model):
    """Immutable log of every acceptance: evidence of what a user agreed to and when."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="terms_acceptances")
    version = models.CharField(max_length=32)
    accepted_at = models.DateTimeField(default=timezone.now)
    ip_hash = models.CharField(max_length=64)
    confirmed_authorization = models.BooleanField(default=False)

    class Meta:
        ordering = ["-accepted_at"]

    def __str__(self):
        return f"{self.user} accepteerde {self.version}"


def record_acceptance(user, request, confirmed_authorization: bool):
    from core.utils import request_fingerprint

    now = timezone.now()
    profile, _ = Profile.objects.get_or_create(user=user)
    profile.terms_version = settings.TERMS_VERSION
    profile.terms_accepted_at = now
    profile.save(update_fields=["terms_version", "terms_accepted_at"])
    TermsAcceptance.objects.create(
        user=user,
        version=settings.TERMS_VERSION,
        accepted_at=now,
        ip_hash=request_fingerprint(request),
        confirmed_authorization=confirmed_authorization,
    )
