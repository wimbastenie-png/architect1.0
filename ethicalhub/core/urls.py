from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("voorwaarden/", views.terms, name="terms"),
    path("beleid/", views.policy, name="policy"),
    path("privacy/", views.privacy, name="privacy"),
]
