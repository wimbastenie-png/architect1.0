from django.conf import settings
from django.db import models
from django.db.models import Q

from catalog.models import Tool


class ReviewVote(models.Model):
    """A trusted reviewer's recommendation on a pending submission. Moderators still decide."""

    class Recommendation(models.TextChoices):
        APPROVE = "approve", "Goedkeuren"
        REJECT = "reject", "Weigeren"

    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="review_votes")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="review_votes")
    recommendation = models.CharField(max_length=10, choices=Recommendation.choices)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["tool", "reviewer"], name="one_vote_per_reviewer_per_tool")]

    def __str__(self):
        return f"{self.reviewer} → {self.tool}: {self.recommendation}"


class Appeal(models.Model):
    """Objection by a submitter against rejection or hiding of their tool."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        UPHELD = "upheld", "Gegrond"
        DENIED = "denied", "Ongegrond"

    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="appeals")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appeals")
    # Snapshot of the decision being appealed, so the history stays readable.
    decision = models.CharField(max_length=200)
    reason = models.TextField(max_length=2000)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="handled_appeals")
    handled_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["tool"], condition=Q(status="open"), name="one_open_appeal_per_tool")]

    def __str__(self):
        return f"Bezwaar {self.get_status_display()} – {self.tool}"


class Notification(models.Model):
    """In-app message to a user about a decision that concerns them."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=300)
    url = models.CharField(max_length=300, blank=True, help_text="Interne link (pad), nooit een externe URL.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "read_at"])]

    def __str__(self):
        return f"{self.user}: {self.message[:40]}"


class DigestLog(models.Model):
    """Last moderator digests sent, so an unchanged situation is not mailed again."""

    sent_at = models.DateTimeField(auto_now_add=True)
    signature = models.CharField(max_length=64)
    recipients = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-sent_at"]
