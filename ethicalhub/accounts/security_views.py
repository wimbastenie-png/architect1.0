"""Account security: two-step login, TOTP setup/disable, recovery codes, password change/reset."""

import logging
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_http_methods, require_POST

from core.ratelimit import rate_limit

from . import totp, twofactor
from .twofactor import SESSION_PENDING, SESSION_VERIFIED

logger = logging.getLogger("security")

PENDING_MAX_AGE = 300  # Seconds between password step and code step.
MAX_CODE_ATTEMPTS = 5


def _notify(user, message):
    from moderation.services import notify

    notify(user, message, "/account/beveiliging/")


@require_http_methods(["GET", "POST"])
@rate_limit("2fa")
def verify(request):
    """Second login step. The user is NOT logged in until a valid code is entered."""
    pending = request.session.get(SESSION_PENDING)
    if not pending or time.time() - pending.get("ts", 0) > PENDING_MAX_AGE:
        request.session.pop(SESSION_PENDING, None)
        messages.info(request, "Log opnieuw in.")
        return redirect("accounts:login")
    if request.method == "POST":
        user = get_user_model().objects.filter(pk=pending["uid"], is_active=True).first()
        result = twofactor.check_code(user, request.POST.get("code", "")) if user else None
        if result:
            del request.session[SESSION_PENDING]
            login(request, user, backend=pending["backend"])
            request.session[SESSION_VERIFIED] = True
            logger.info("login_2fa user=%s method=%s", user.pk, result)
            if result == "recovery":
                left = twofactor.remaining_recovery_codes(user)
                messages.warning(request, f"Je hebt een herstelcode gebruikt. Nog {left} over: maak nieuwe aan als dat er weinig zijn.")
                _notify(user, "Er is ingelogd met een herstelcode. Was jij dit niet? Wijzig meteen je wachtwoord.")
            return redirect(pending.get("next") or settings.LOGIN_REDIRECT_URL)
        pending["attempts"] = pending.get("attempts", 0) + 1
        logger.warning("login_2fa_failed uid=%s attempts=%s", pending["uid"], pending["attempts"])
        if pending["attempts"] >= MAX_CODE_ATTEMPTS:
            request.session.pop(SESSION_PENDING, None)
            messages.error(request, "Te veel foute codes. Log opnieuw in.")
            return redirect("accounts:login")
        request.session[SESSION_PENDING] = pending
        messages.error(request, "Ongeldige code.")
    return render(request, "accounts/2fa_verify.html")


@login_required
@require_http_methods(["GET", "POST"])
def setup(request):
    if twofactor.is_enabled(request.user):
        return redirect("accounts:security")
    device = twofactor.start_setup(request.user)
    if request.method == "POST":
        codes = twofactor.confirm_setup(request.user, request.POST.get("code", ""))
        if codes:
            request.session[SESSION_VERIFIED] = True
            _notify(request.user, "Tweestapsverificatie is ingeschakeld op je account.")
            return render(request, "accounts/2fa_recovery_codes.html", {"codes": codes, "first_time": True})
        messages.error(request, "Die code klopt niet. Controleer of de tijd op je telefoon juist staat en probeer opnieuw.")
    uri = totp.provisioning_uri(device.secret, request.user.username, settings.SITE_NAME)
    grouped = " ".join(device.secret[i:i + 4] for i in range(0, len(device.secret), 4))
    return render(request, "accounts/2fa_setup.html", {
        "qr": twofactor.qr_svg_data_uri(uri), "secret": grouped, "required": twofactor.requires_2fa(request.user),
    })


@login_required
def security(request):
    return render(request, "accounts/security.html", {
        "enabled": twofactor.is_enabled(request.user),
        "required": twofactor.requires_2fa(request.user),
        "remaining": twofactor.remaining_recovery_codes(request.user),
        "has_email": bool(request.user.email),
    })


@login_required
@require_POST
@rate_limit("2fa")
def disable(request):
    user = request.user
    if twofactor.requires_2fa(user):
        messages.error(request, "Voor moderatoren en beheerders is tweestapsverificatie verplicht.")
        return redirect("accounts:security")
    if not user.check_password(request.POST.get("password", "")) or not twofactor.check_code(user, request.POST.get("code", "")):
        messages.error(request, "Wachtwoord of code onjuist.")
        return redirect("accounts:security")
    twofactor.disable(user)
    request.session.pop(SESSION_VERIFIED, None)
    _notify(user, "Tweestapsverificatie is uitgeschakeld op je account. Was jij dit niet? Wijzig meteen je wachtwoord.")
    messages.success(request, "Tweestapsverificatie is uitgeschakeld.")
    return redirect("accounts:security")


@login_required
@require_POST
@rate_limit("2fa")
def regenerate_codes(request):
    if twofactor.check_code(request.user, request.POST.get("code", "")) != "totp":
        messages.error(request, "Geef een geldige code uit je authenticator-app.")
        return redirect("accounts:security")
    codes = twofactor.new_recovery_codes(request.user)
    _notify(request.user, "Er zijn nieuwe herstelcodes aangemaakt; de oude werken niet meer.")
    return render(request, "accounts/2fa_recovery_codes.html", {"codes": codes, "first_time": False})


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:security")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Je wachtwoord is gewijzigd.")
        _notify(self.request.user, "Je wachtwoord is gewijzigd. Was jij dit niet? Neem contact op via het misbruikadres.")
        return response


@method_decorator(rate_limit("password_reset"), name="dispatch")
class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    email_template_name = "accounts/password_reset_email.txt"
    subject_template_name = "accounts/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")
    extra_email_context = {"site_name": settings.SITE_NAME}


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")
    post_reset_login = False  # Log in normally afterwards, so 2FA still applies.


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"
