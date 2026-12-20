from django.contrib import admin

from .models import LearningPath, PathStep


class PathStepInline(admin.StackedInline):
    model = PathStep
    extra = 0
    autocomplete_fields = ["tool"]


@admin.register(LearningPath)
class LearningPathAdmin(admin.ModelAdmin):
    list_display = ("title", "role", "level", "estimated_hours", "is_published", "order")
    list_filter = ("role", "level", "is_published")
    prepopulated_fields = {"slug": ("title",)}
    inlines = [PathStepInline]
