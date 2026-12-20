from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("registreren/", views.signup, name="signup"),
    path("inloggen/", views.RateLimitedLoginView.as_view(), name="login"),
    path("uitloggen/", auth_views.LogoutView.as_view(), name="logout"),  # POST only (Django 5).
    path("voorwaarden-accepteren/", views.accept_terms, name="accept_terms"),
    path("", views.dashboard, name="dashboard"),
]
