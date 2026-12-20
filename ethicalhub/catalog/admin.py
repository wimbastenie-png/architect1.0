from django.contrib import admin

from . import services
from .models import Category, License, ModerationAction, OutboundClick, Rating, Report, Tag, Tool, ToolVersion


class ToolVersionInline(admin.TabularInline):
    model = ToolVersion
    extra = 0


@admin.register(Tool)
class ToolAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "status", "is_hidden", "is_curated", "submitted_by", "created_at")
    list_filter = ("status", "is_hidden", "is_curated", "category", "level")
    search_fields = ("name", "summary", "source_url")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("tags",)
    inlines = [ToolVersionInline]
    readonly_fields = ("flag_reasons", "submitted_by", "reviewed_by", "reviewed_at", "created_at", "updated_at")
    actions = ["approve", "reject", "hide"]

    def _bulk(self, request, queryset, action):
        for tool in queryset:
            services.moderate_tool(tool=tool, moderator=request.user, action=action, note="via admin")

    @admin.action(description="Goedkeuren", permissions=["change"])
    def approve(self, request, queryset):
        self._bulk(request, queryset.exclude(submitted_by=request.user), "approve")

    @admin.action(description="Weigeren", permissions=["change"])
    def reject(self, request, queryset):
        self._bulk(request, queryset, "reject")

    @admin.action(description="Verbergen", permissions=["change"])
    def hide(self, request, queryset):
        self._bulk(request, queryset, "hide")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "order", "requires_disclosure_context")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ("tool", "reason", "reporter", "status", "created_at")
    list_filter = ("status", "reason")
    search_fields = ("tool__name", "reporter__username", "details")


@admin.register(ModerationAction)
class ModerationActionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "tool", "actor", "note")
    list_filter = ("action",)

    def has_change_permission(self, request, obj=None):
        return False  # Audit trail is append-only.

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OutboundClick)
class OutboundClickAdmin(admin.ModelAdmin):
    list_display = ("created_at", "tool", "kind", "user", "ip_hash")
    list_filter = ("kind",)
    date_hierarchy = "created_at"

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register([License, Tag, Rating, ToolVersion])
