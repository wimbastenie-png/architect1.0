from django.contrib import admin

from .models import Appeal, DigestLog, Notification, ReviewVote


@admin.register(ReviewVote)
class ReviewVoteAdmin(admin.ModelAdmin):
    list_display = ("tool", "reviewer", "recommendation", "updated_at")
    list_filter = ("recommendation",)
    search_fields = ("tool__name", "reviewer__username")


@admin.register(Appeal)
class AppealAdmin(admin.ModelAdmin):
    list_display = ("tool", "user", "status", "created_at", "handled_by")
    list_filter = ("status",)
    search_fields = ("tool__name", "user__username", "reason")
    readonly_fields = ("tool", "user", "decision", "reason", "created_at", "handled_by", "handled_at", "decision_note", "status")

    def has_add_permission(self, request):
        return False  # Appeals are decided in the moderation queue (four-eyes check lives there).


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "message", "created_at", "read_at")
    search_fields = ("user__username", "message")


admin.site.register(DigestLog)
