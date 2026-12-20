from django.contrib import admin

from .models import Profile, TermsAcceptance


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "reputation", "terms_version", "terms_accepted_at", "is_restricted")
    readonly_fields = ("reputation",)
    list_filter = ("is_restricted", "terms_version")
    search_fields = ("user__username",)
    list_editable = ("is_restricted",)


@admin.register(TermsAcceptance)
class TermsAcceptanceAdmin(admin.ModelAdmin):
    list_display = ("user", "version", "accepted_at", "confirmed_authorization")
    list_filter = ("version",)
    search_fields = ("user__username",)
    readonly_fields = ("user", "version", "accepted_at", "ip_hash", "confirmed_authorization")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
