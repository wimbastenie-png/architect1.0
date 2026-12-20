from django.conf import settings
from django.db import models
from django.urls import reverse

from catalog.models import Tool


class LearningPathQuerySet(models.QuerySet):
    def published(self):
        return self.filter(is_published=True)


class LearningPath(models.Model):
    """A curated, ordered route through tools and exercises for one role and level."""

    class Role(models.TextChoices):
        STUDENT = "student", "Student / starter"
        PENTESTER = "pentester", "Pentester"
        BUGBOUNTY = "bugbounty", "Bug bounty"
        BLUETEAM = "blueteam", "SOC / blue team"
        CTF = "ctf", "CTF-speler"

    title = models.CharField(max_length=120)
    slug = models.SlugField(max_length=120, unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, db_index=True)
    level = models.CharField(max_length=20, choices=Tool.Level.choices, default=Tool.Level.BEGINNER)
    summary = models.CharField(max_length=240)
    introduction = models.TextField(help_text="Wat leer je, wat heb je nodig, en welke spelregels gelden.")
    estimated_hours = models.PositiveSmallIntegerField(default=4)
    order = models.PositiveSmallIntegerField(default=100)
    # Only editors create paths (via admin/seed); unpublished paths are drafts.
    is_published = models.BooleanField(default=True)

    objects = LearningPathQuerySet.as_manager()

    class Meta:
        ordering = ["order", "title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("learning:path_detail", args=[self.slug])


class PathStep(models.Model):
    path = models.ForeignKey(LearningPath, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=120)
    # Optional: some steps are about method (scope, reporting) rather than a tool.
    tool = models.ForeignKey(Tool, on_delete=models.SET_NULL, null=True, blank=True, related_name="path_steps")
    explanation = models.TextField(help_text="Waarom deze stap en wat je leert.")
    exercise = models.TextField(help_text="Concrete opdracht, uitsluitend in een eigen lab of toegestane oefenomgeving.")

    class Meta:
        ordering = ["path", "order"]
        constraints = [models.UniqueConstraint(fields=["path", "order"], name="unique_step_order_per_path")]

    def __str__(self):
        return f"{self.path} – {self.order}. {self.title}"

    def visible_tool(self):
        """The linked tool, but only while it is publicly visible in the catalogue."""
        return self.tool if self.tool is not None and self.tool.is_visible else None


class StepProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="step_progress")
    step = models.ForeignKey(PathStep, on_delete=models.CASCADE, related_name="progress")
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "step"], name="one_progress_per_user_step")]
