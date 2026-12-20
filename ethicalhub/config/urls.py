from django.conf import settings
from django.contrib import admin
from django.contrib.auth.views import redirect_to_login
from django.urls import include, path, reverse

admin.site.site_header = "EthicalHub beheer"
admin.site.site_title = "EthicalHub beheer"


def _admin_login(request, extra_context=None):
    # The admin has its own login form that would skip 2FA: always use ours.
    return redirect_to_login(request.GET.get("next") or f"/{settings.ADMIN_URL_PATH}", reverse("accounts:login"))


admin.site.login = _admin_login

urlpatterns = [
    path(settings.ADMIN_URL_PATH, admin.site.urls),
    path("account/", include("accounts.urls")),
    path("leerpaden/", include("learning.urls")),
    path("", include("moderation.urls")),
    path("", include("catalog.urls")),
    path("", include("core.urls")),
]

handler403 = "core.views.error_403"
handler404 = "core.views.error_404"
