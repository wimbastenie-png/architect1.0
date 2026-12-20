from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, Q
from django.urls import reverse


class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    order = models.PositiveSmallIntegerField(default=100)
    # Offensive categories (e.g. exploitation) demand a disclosure/use context on submission.
    requires_disclosure_context = models.BooleanField(default=False)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name


class License(models.Model):
    name = models.CharField(max_length=120, unique=True)
    spdx_id = models.CharField(max_length=64, blank=True, help_text="SPDX-identifier, bv. GPL-2.0-only")
    url = models.URLField(blank=True)
    is_open_source = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.spdx_id or self.name


class Tag(models.Model):
    name = models.CharField(max_length=40, unique=True)
    slug = models.SlugField(max_length=40, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class ToolQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(status=Tool.Status.APPROVED, is_hidden=False)

    def with_rating(self):
        return self.annotate(avg_rating=Avg("ratings__score"), num_ratings=Count("ratings", distinct=True))


class Tool(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "In moderatie"
        APPROVED = "approved", "Goedgekeurd"
        REJECTED = "rejected", "Geweigerd"

    class Level(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Gevorderd"
        ADVANCED = "advanced", "Expert"

    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="tools")
    tags = models.ManyToManyField(Tag, blank=True, related_name="tools")
    license = models.ForeignKey(License, on_delete=models.SET_NULL, null=True, blank=True, related_name="tools")

    summary = models.CharField(max_length=200)
    purpose = models.TextField(help_text="Waarvoor dient de tool, en voor welke legitieme tests?")
    legal_notes = models.TextField(help_text="Juridische kanttekeningen bij gebruik.")
    install_instructions = models.TextField()
    practice_environment = models.TextField(help_text="Veilige, legale plek om te oefenen.")
    disclosure_context = models.TextField(blank=True, help_text="Verplicht in gevoelige categorieën.")

    homepage_url = models.URLField(blank=True, max_length=300)
    source_url = models.URLField(blank=True, max_length=300, help_text="Officiële repository.")
    docs_url = models.URLField(blank=True, max_length=300)
    platforms = models.CharField(max_length=100, blank=True, help_text="bv. Linux, Windows, macOS")
    level = models.CharField(max_length=20, choices=Level.choices, default=Level.INTERMEDIATE)

    is_curated = models.BooleanField(default=False, help_text="Door de redactie toegevoegd en nagekeken.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    is_hidden = models.BooleanField(default=False, help_text="Tijdelijk verborgen (bv. na meldingen).")
    hidden_reason = models.CharField(max_length=200, blank=True)
    flag_reasons = models.TextField(blank=True, help_text="Automatische signalen voor moderatoren.")

    # --- Source integrity (filled by `manage.py check_sources`) ---
    class SourceStatus(models.TextChoices):
        UNCHECKED = "", "Nog niet gecontroleerd"
        OK = "ok", "In orde"
        ARCHIVED = "archived", "Gearchiveerd door de makers"
        RENAMED = "renamed", "Hernoemd (zelfde eigenaar)"
        TRANSFERRED = "transferred", "Overgedragen aan een andere eigenaar"
        REPLACED = "replaced", "Vervangen door een andere repository"
        MISSING = "missing", "Niet meer gevonden"
        ERROR = "error", "Controle mislukt (tijdelijk)"
        UNSUPPORTED = "unsupported", "Codehost niet automatisch controleerbaar"

    source_status = models.CharField(max_length=20, choices=SourceStatus.choices, default="", blank=True, db_index=True)
    source_checked_at = models.DateTimeField(null=True, blank=True)
    source_pushed_at = models.DateTimeField(null=True, blank=True, help_text="Laatste activiteit in de repository.")
    # Baseline approved by a moderator: a different id or owner means the link now points elsewhere.
    source_repo_id = models.CharField(max_length=40, blank=True)
    source_full_name = models.CharField(max_length=200, blank=True)
    source_review_needed = models.BooleanField(default=False, db_index=True)
    source_note = models.CharField(max_length=300, blank=True)

    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="submitted_tools")
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_tools")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ToolQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        permissions = [
            ("moderate_tool", "Kan tools en meldingen modereren"),
            ("review_tool", "Kan inzendingen beoordelen met een aanbeveling (vertrouwde reviewer)"),
        ]
        indexes = [models.Index(fields=["status", "is_hidden"])]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:tool_detail", args=[self.slug])

    @property
    def is_visible(self) -> bool:
        return self.status == self.Status.APPROVED and not self.is_hidden

    def latest_version(self):
        return self.versions.order_by("-is_latest", "-released_on", "-id").first()

    def link_for(self, kind: str) -> str:
        return {"homepage": self.homepage_url, "source": self.source_url, "docs": self.docs_url}.get(kind, "")


class ToolVersion(models.Model):
    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="versions")
    version = models.CharField(max_length=40)
    released_on = models.DateField(null=True, blank=True)
    release_notes_url = models.URLField(blank=True, max_length=300)
    is_latest = models.BooleanField(default=False)

    class Meta:
        ordering = ["-released_on", "-id"]
        constraints = [models.UniqueConstraint(fields=["tool", "version"], name="unique_tool_version")]

    def __str__(self):
        return f"{self.tool} {self.version}"


class Rating(models.Model):
    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="ratings")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ratings")
    score = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["tool", "user"], name="one_rating_per_user"),
            models.CheckConstraint(condition=Q(score__gte=1, score__lte=5), name="score_1_to_5"),
        ]

    def __str__(self):
        return f"{self.user} → {self.tool}: {self.score}"


class Report(models.Model):
    class Reason(models.TextChoices):
        MALWARE = "malware", "Malware, stealer of ransomware"
        UNDISCLOSED_EXPLOIT = "undisclosed_exploit", "Exploit voor niet-gepatchte kwetsbaarheid zonder disclosure"
        ILLEGAL = "illegal", "Illegale inhoud of gestolen data"
        FAKE_LINK = "fake_link", "Link wijst niet naar de officiële bron (mogelijk namaak)"
        WRONG_INFO = "wrong_info", "Foute of verouderde informatie"
        COPYRIGHT = "copyright", "Auteursrecht of licentie"
        OTHER = "other", "Andere"

    SEVERE_REASONS = {Reason.MALWARE, Reason.UNDISCLOSED_EXPLOIT, Reason.ILLEGAL, Reason.FAKE_LINK}

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Opgelost (actie genomen)"
        DISMISSED = "dismissed", "Afgewezen"

    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reports")
    reason = models.CharField(max_length=30, choices=Reason.choices)
    details = models.TextField(max_length=2000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="handled_reports")
    handled_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["tool", "reporter"], condition=Q(status="open"), name="one_open_report_per_user_per_tool"
            )
        ]

    @property
    def is_severe(self) -> bool:
        return self.reason in self.SEVERE_REASONS

    def __str__(self):
        return f"Melding {self.get_reason_display()} over {self.tool}"


class OutboundClick(models.Model):
    """Log of every click to an external source ('download'). Only a keyed IP hash is stored."""

    class Kind(models.TextChoices):
        HOMEPAGE = "homepage", "Website"
        SOURCE = "source", "Broncode"
        DOCS = "docs", "Documentatie"

    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="clicks")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    ip_hash = models.CharField(max_length=64, db_index=True)
    user_agent = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class ModerationAction(models.Model):
    """Append-only audit trail of moderator (and automatic) decisions."""

    class Action(models.TextChoices):
        SUBMITTED = "submitted", "Ingezonden"
        APPROVE = "approve", "Goedgekeurd"
        REJECT = "reject", "Geweigerd"
        HIDE = "hide", "Verborgen"
        RESTORE = "restore", "Hersteld"
        AUTO_HIDE = "auto_hide", "Automatisch verborgen na meldingen"
        ESCALATE = "escalate", "Geëscaleerd na meldingen"
        SOURCE_FLAG = "source_flag", "Broncontrole: herbeoordeling nodig"
        SOURCE_OK = "source_ok", "Broncontrole: bron akkoord"
        APPEAL_UPHELD = "appeal_upheld", "Bezwaar gegrond"
        APPEAL_DENIED = "appeal_denied", "Bezwaar ongegrond"
        RESOLVE_REPORT = "resolve_report", "Melding opgelost"
        DISMISS_REPORT = "dismiss_report", "Melding afgewezen"

    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="moderation_actions")
    report = models.ForeignKey(Report, on_delete=models.SET_NULL, null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=20, choices=Action.choices)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_action_display()} – {self.tool}"


class SourceCheck(models.Model):
    """History of automated source checks (one row per check)."""

    tool = models.ForeignKey(Tool, on_delete=models.CASCADE, related_name="source_checks")
    checked_at = models.DateTimeField(auto_now_add=True, db_index=True)
    status = models.CharField(max_length=20, choices=Tool.SourceStatus.choices, blank=True)
    http_status = models.PositiveSmallIntegerField(null=True, blank=True)
    repo_id = models.CharField(max_length=40, blank=True)
    full_name = models.CharField(max_length=200, blank=True)
    archived = models.BooleanField(default=False)
    latest_release = models.CharField(max_length=80, blank=True)
    note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-checked_at", "-id"]

    def __str__(self):
        return f"{self.tool} {self.get_status_display()} ({self.checked_at:%Y-%m-%d})"
