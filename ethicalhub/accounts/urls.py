from django.contrib.auth import views as auth_views
from django.urls import path

from . import privacy_views, security_views, views

app_name = "accounts"

urlpatterns = [
    path("registreren/", views.signup, name="signup"),
    path("inloggen/", views.RateLimitedLoginView.as_view(), name="login"),
    path("inloggen/code/", security_views.verify, name="2fa_verify"),
    path("uitloggen/", auth_views.LogoutView.as_view(), name="logout"),  # POST only (Django 5).
    path("voorwaarden-accepteren/", views.accept_terms, name="accept_terms"),
    path("beveiliging/", security_views.security, name="security"),
    path("beveiliging/2fa/", security_views.setup, name="2fa_setup"),
    path("beveiliging/2fa/uitschakelen/", security_views.disable, name="2fa_disable"),
    path("beveiliging/2fa/herstelcodes/", security_views.regenerate_codes, name="2fa_regenerate"),
    path("beveiliging/wachtwoord/", security_views.PasswordChangeView.as_view(), name="password_change"),
    path("wachtwoord-vergeten/", security_views.PasswordResetView.as_view(), name="password_reset"),
    path("wachtwoord-vergeten/verstuurd/", security_views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("wachtwoord-herstellen/<uidb64>/<token>/", security_views.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
    path("wachtwoord-herstellen/klaar/", security_views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("gegevens/", privacy_views.my_data, name="my_data"),
    path("gegevens/export/", privacy_views.export, name="export"),
    path("gegevens/e-mail/", privacy_views.change_email, name="change_email"),
    path("gegevens/verwijderen/", privacy_views.delete_account, name="delete_account"),
    path("", views.dashboard, name="dashboard"),
]
