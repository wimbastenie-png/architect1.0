from django.contrib import admin

from . import services
from .models import Category, License, ModerationAction, OutboundClick, Rating, Report, SourceCheck, Tag, Tool, ToolVersion


class ToolVersionInline(admin.TabularInline):
    model = ToolVersion
    extra = 0


@admin.register(Tool)
class ToolAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "status", "is_hidden", "is_curated", "submitted_by", "created_at")
    list_filter = ("status", "is_hidden", "is_curated", "source_status", "source_review_needed", "category", "level")
    search_fields = ("name", "summary", "source_url")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("tags",)
    inlines = [ToolVersionInline]
    readonly_fields = ("flag_reasons", "submitted_by", "reviewed_by", "reviewed_at", "created_at", "updated_at",
                       "source_status", "source_checked_at", "source_pushed_at", "source_repo_id", "source_full_name",
                       "source_review_needed", "source_note")
    actions = ["approve", "reject", "hide"]

    def save_model(self, request, obj, form, change):
        if change and "source_url" in form.changed_data:
            # New link: forget the old baseline so the next check starts fresh.
            obj.source_repo_id = obj.source_full_name = obj.source_note = obj.source_status = ""
            obj.source_review_needed = False
        super().save_model(request, obj, form, change)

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


@admin.register(SourceCheck)
class SourceCheckAdmin(admin.ModelAdmin):
    list_display = ("checked_at", "tool", "status", "http_status", "full_name", "latest_release")
    list_filter = ("status",)
    search_fields = ("tool__name", "full_name")

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register([License, Tag, Rating, ToolVersion])
