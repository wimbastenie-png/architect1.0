from django.conf import settings
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "EthicalHub beheer"
admin.site.site_title = "EthicalHub beheer"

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
