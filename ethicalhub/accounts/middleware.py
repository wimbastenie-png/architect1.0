from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect
from django.urls import Resolver404, resolve

from . import twofactor

EXEMPT_VIEWS = {
    "accounts:2fa_setup", "accounts:2fa_verify", "accounts:logout", "accounts:login",
    "core:terms", "core:policy", "core:privacy",
}


class TwoFactorEnforcementMiddleware:
    """Moderators, staff and superusers must use 2FA, and their session must have passed it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and twofactor.requires_2fa(user) and not request.path.startswith("/" + settings.STATIC_URL.lstrip("/")):
            try:
                view_name = resolve(request.path_info).view_name
            except Resolver404:
                view_name = ""
            if view_name not in EXEMPT_VIEWS:
                if not twofactor.is_enabled(user):
                    messages.warning(request, "Je account heeft extra rechten: stel eerst tweestapsverificatie in.")
                    return redirect("accounts:2fa_setup")
                if not request.session.get(twofactor.SESSION_VERIFIED):
                    # Session was created without passing 2FA (e.g. before it became mandatory).
                    logout(request)
                    return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        return self.get_response(request)
